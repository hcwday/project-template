"""
ReACT (Reasoning + Acting) 사고 체인 파이프라인

MiroFish report_agent.py 핵심 패턴 적용:
1. Thought → Action(tool_call) → Observation → ... → Final Answer 루프
2. 섹션당 최소 3회, 최대 5회 도구 호출 강제
3. 다양한 도구 혼합 사용 유도 (unused tool hint)
4. 최대 반복 횟수 제한으로 무한 루프 방지
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from typing import Any

from src.config import get_settings
from src.models.react import (
    ReACTAction,
    ReACTResult,
    ReACTStep,
    ToolCall,
    ToolDefinition,
)
from src.utils.llm_client import LLMClient
from src.utils.logger import get_logger

logger = get_logger("react")

# ── 프롬프트 템플릿 ──

REACT_SYSTEM_PROMPT = """\
너는 체계적으로 사고하는 분석 에이전트다.
주어진 질문에 답하기 위해 도구를 사용하여 정보를 수집하고,
충분한 근거를 확보한 후 최종 답변을 생성한다.

═══════════════════════════════════════════════
【사용 가능한 도구】
═══════════════════════════════════════════════
{tools_description}

═══════════════════════════════════════════════
【작업 흐름 - 매 응답마다 아래 중 하나만 수행】
═══════════════════════════════════════════════

선택 A - 도구 호출:
먼저 Thought로 현재 사고를 정리한 뒤 도구를 호출한다:
<tool_call>
{{"name": "도구명", "parameters": {{"파라미터명": "값"}}}}
</tool_call>

선택 B - 최종 답변:
충분한 정보를 확보했으면 "Final Answer:" 로 시작하는 최종 답변을 출력한다.

⚠️ 금지사항:
- 한 응답에 도구 호출과 Final Answer를 동시에 포함하지 마라
- 도구 결과를 직접 작성하지 마라 (시스템이 주입한다)
- 한 번에 최대 1개 도구만 호출하라
"""

OBSERVATION_TEMPLATE = """\
Observation (도구 결과):

═══ {tool_name} 결과 ═══
{result}

═══════════════════════════════════════════════
도구 호출 {tool_calls_count}/{max_tool_calls}회 (사용: {used_tools_str}){unused_hint}
- 정보 충분 → "Final Answer:" 로 시작하여 최종 답변 출력
- 추가 정보 필요 → 도구 호출 계속
═══════════════════════════════════════════════"""

INSUFFICIENT_TOOLS_MSG = (
    "【주의】 도구를 {tool_calls_count}회만 호출했습니다. "
    "최소 {min_tool_calls}회 필요합니다. "
    "추가 도구를 호출하여 더 많은 정보를 수집하세요.{unused_hint}"
)

FORCE_FINAL_MSG = (
    "도구 호출 횟수 상한({max_tool_calls}회)에 도달했습니다. "
    '지금까지 수집한 정보를 바탕으로 "Final Answer:" 로 시작하는 최종 답변을 출력하세요.'
)

# ── 도구 호출 파서 ──

TOOL_CALL_PATTERN = re.compile(
    r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL
)


def parse_tool_call(text: str) -> ToolCall | None:
    """LLM 응답에서 <tool_call> 블록을 파싱한다."""
    match = TOOL_CALL_PATTERN.search(text)
    if not match:
        return None
    try:
        import json
        data = json.loads(match.group(1))
        return ToolCall(name=data["name"], parameters=data.get("parameters", {}))
    except (json.JSONDecodeError, KeyError):
        return None


def extract_final_answer(text: str) -> str:
    """'Final Answer:' 이후의 텍스트를 추출한다."""
    marker = "Final Answer:"
    idx = text.find(marker)
    if idx == -1:
        return text.strip()
    return text[idx + len(marker):].strip()


# ── 도구 설명 생성 ──

def format_tools_description(tools: list[ToolDefinition]) -> str:
    """도구 목록을 프롬프트용 텍스트로 포맷한다."""
    parts = []
    for tool in tools:
        parts.append(f"【{tool.name}】\n{tool.description}")
    return "\n\n".join(parts)


def get_unused_hint(tools: list[ToolDefinition], used: set[str]) -> str:
    """아직 사용하지 않은 도구에 대한 힌트를 생성한다."""
    unused = [t.name for t in tools if t.name not in used]
    if not unused:
        return ""
    unused_str = ", ".join(unused)
    return f"\n💡 아직 사용하지 않은 도구: {unused_str} — 다양한 관점의 정보 수집을 권장합니다"


# ── 핵심 ReACT 엔진 ──

ToolExecutor = Callable[[str, dict[str, Any]], Awaitable[str]]


class ReACTEngine:
    """
    ReACT 사고 체인 엔진.

    MiroFish ReportAgent의 핵심 루프를 일반화한 구현:
    - 최소/최대 도구 호출 강제
    - 미사용 도구 힌트
    - 최대 반복 제한
    """

    def __init__(
        self,
        llm: LLMClient | None = None,
        tools: list[ToolDefinition] | None = None,
        tool_executor: ToolExecutor | None = None,
    ) -> None:
        self._llm = llm or LLMClient()
        self._tools = tools or []
        self._tool_executor = tool_executor
        self._settings = get_settings()

    async def run(
        self,
        question: str,
        *,
        system_prompt: str | None = None,
        context: str = "",
        max_iterations: int | None = None,
        min_tool_calls: int | None = None,
        max_tool_calls: int | None = None,
    ) -> ReACTResult:
        """
        ReACT 루프를 실행한다.

        Args:
            question: 분석할 질문
            system_prompt: 커스텀 시스템 프롬프트 (없으면 기본값)
            context: 추가 컨텍스트
            max_iterations: 최대 반복 횟수
            min_tool_calls: 최소 도구 호출 횟수
            max_tool_calls: 최대 도구 호출 횟수
        """
        max_iter = max_iterations or self._settings.react_max_iterations
        min_calls = min_tool_calls or self._settings.react_min_tool_calls
        max_calls = max_tool_calls or self._settings.react_max_tool_calls

        # 시스템 프롬프트 구성
        tools_desc = format_tools_description(self._tools)
        sys_prompt = system_prompt or REACT_SYSTEM_PROMPT.format(
            tools_description=tools_desc
        )

        # 대화 히스토리
        messages: list[dict[str, str]] = []
        user_msg = question
        if context:
            user_msg = f"【배경 정보】\n{context}\n\n【질문】\n{question}"
        messages.append({"role": "user", "content": user_msg})

        # 상태 추적
        steps: list[ReACTStep] = []
        tool_calls_count = 0
        tools_used: set[str] = set()

        for iteration in range(1, max_iter + 1):
            logger.info("react_iteration", iteration=iteration, tool_calls=tool_calls_count)

            # LLM 호출
            response = self._llm.chat(messages, system=sys_prompt)

            # ① Final Answer 확인
            if "Final Answer:" in response:
                # 최소 도구 호출 미달 시 강제 추가 호출
                if tool_calls_count < min_calls:
                    unused_hint = get_unused_hint(self._tools, tools_used)
                    nudge = INSUFFICIENT_TOOLS_MSG.format(
                        tool_calls_count=tool_calls_count,
                        min_tool_calls=min_calls,
                        unused_hint=unused_hint,
                    )
                    messages.append({"role": "assistant", "content": response})
                    messages.append({"role": "user", "content": nudge})
                    steps.append(ReACTStep(
                        iteration=iteration,
                        action=ReACTAction.THOUGHT,
                        content="[시스템] 도구 호출 부족 — 추가 호출 요청",
                    ))
                    continue

                final = extract_final_answer(response)
                steps.append(ReACTStep(
                    iteration=iteration,
                    action=ReACTAction.FINAL_ANSWER,
                    content=final,
                ))
                return ReACTResult(
                    question=question,
                    final_answer=final,
                    steps=steps,
                    tool_calls_count=tool_calls_count,
                    tools_used=list(tools_used),
                )

            # ② 도구 호출 파싱
            tool_call = parse_tool_call(response)

            if tool_call and tool_calls_count < max_calls:
                # Thought 기록
                thought_text = TOOL_CALL_PATTERN.sub("", response).strip()
                if thought_text:
                    steps.append(ReACTStep(
                        iteration=iteration,
                        action=ReACTAction.THOUGHT,
                        content=thought_text,
                    ))

                # 도구 실행
                tool_calls_count += 1
                tools_used.add(tool_call.name)

                steps.append(ReACTStep(
                    iteration=iteration,
                    action=ReACTAction.TOOL_CALL,
                    tool_call=tool_call,
                ))

                logger.info("tool_call", tool=tool_call.name, params=tool_call.parameters)

                # 도구 실행
                if self._tool_executor:
                    result = await self._tool_executor(
                        tool_call.name, tool_call.parameters
                    )
                else:
                    result = f"[{tool_call.name}] 도구가 등록되지 않았습니다."

                steps.append(ReACTStep(
                    iteration=iteration,
                    action=ReACTAction.OBSERVATION,
                    tool_result=result,
                ))

                # Observation 메시지 구성
                unused_hint = get_unused_hint(self._tools, tools_used)
                obs_msg = OBSERVATION_TEMPLATE.format(
                    tool_name=tool_call.name,
                    result=result,
                    tool_calls_count=tool_calls_count,
                    max_tool_calls=max_calls,
                    used_tools_str=", ".join(sorted(tools_used)),
                    unused_hint=unused_hint,
                )

                messages.append({"role": "assistant", "content": response})
                messages.append({"role": "user", "content": obs_msg})

            elif tool_calls_count >= max_calls:
                # 도구 호출 상한 도달 → Final Answer 강제
                force_msg = FORCE_FINAL_MSG.format(max_tool_calls=max_calls)
                messages.append({"role": "assistant", "content": response})
                messages.append({"role": "user", "content": force_msg})

                steps.append(ReACTStep(
                    iteration=iteration,
                    action=ReACTAction.THOUGHT,
                    content="[시스템] 도구 호출 상한 도달 — Final Answer 강제",
                ))

            else:
                # 도구 호출도 Final Answer도 없는 경우 → Thought로 기록하고 계속
                steps.append(ReACTStep(
                    iteration=iteration,
                    action=ReACTAction.THOUGHT,
                    content=response,
                ))
                messages.append({"role": "assistant", "content": response})
                nudge_msg = "도구를 호출하거나 Final Answer를 출력하세요."
                messages.append({"role": "user", "content": nudge_msg})

        # 최대 반복 도달
        logger.warning("react_max_iterations_reached", iterations=max_iter)
        return ReACTResult(
            question=question,
            final_answer="[최대 반복 횟수 도달] " + (steps[-1].content if steps else ""),
            steps=steps,
            tool_calls_count=tool_calls_count,
            tools_used=list(tools_used),
            success=False,
            error="최대 반복 횟수에 도달했습니다.",
        )
