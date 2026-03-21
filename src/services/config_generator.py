"""
LLM 기반 설정 자동 생성기

MiroFish simulation_config_generator.py 핵심 패턴:
1. 요구사항 → LLM 단계별 설정 생성 (시간 → 이벤트 → 에이전트 → 플랫폼)
2. 분할 생성 전략으로 한 번에 전부가 아니라 단계별로 생성
3. generation_reasoning 필드로 설정 근거 추적
"""

from __future__ import annotations

import json
from typing import Any

from src.models.simulation import AgentProfile, SimulationState
from src.utils.llm_client import LLMClient
from src.utils.logger import get_logger

logger = get_logger("config_generator")

# ── 단계별 설정 생성 프롬프트 ──

TIME_CONFIG_PROMPT = """\
시뮬레이션 시간 설정을 생성하라.

시뮬레이션 요구사항: {requirement}
참여 에이전트 수: {agent_count}

다음 JSON 형식으로 출력:
```json
{{
    "total_rounds": "총 라운드 수 (3~20)",
    "time_per_round_description": "각 라운드가 나타내는 시간",
    "peak_activity_rounds": [활동이 가장 활발한 라운드 번호들],
    "reasoning": "이렇게 설정한 이유"
}}
```"""

EVENT_CONFIG_PROMPT = """\
시뮬레이션 이벤트 설정을 생성하라.

시뮬레이션 요구사항: {requirement}
시간 설정: {time_config}

다음 JSON 형식으로 출력:
```json
{{
    "initial_trigger": "시뮬레이션 시작 시 트리거 이벤트",
    "scheduled_events": [
        {{"round": 라운드번호, "event": "이벤트 설명"}}
    ],
    "hot_topics": ["핫 토픽 키워드1", "키워드2"],
    "reasoning": "이렇게 설정한 이유"
}}
```"""

AGENT_CONFIG_PROMPT = """\
시뮬레이션 에이전트 설정을 생성하라.

시뮬레이션 요구사항: {requirement}
문서 내용 (요약): {context}
엔티티 목록: {entities}

각 엔티티를 시뮬레이션 에이전트로 변환하라.
다음 JSON 형식으로 출력:
```json
{{
    "agents": [
        {{
            "name": "에이전트 이름",
            "role": "역할",
            "bio": "배경 설명",
            "personality": "성격 특성",
            "stance": "입장 (supportive/opposing/neutral/observer)",
            "influence_weight": 0.0~2.0,
            "sentiment_bias": -1.0~1.0
        }}
    ],
    "reasoning": "이렇게 설정한 이유"
}}
```"""


class ConfigGeneratorService:
    """
    LLM 기반 설정 자동 생성기.

    MiroFish 분할 생성 전략:
    Step 1: 시간 설정 생성
    Step 2: 이벤트 설정 생성 (Step 1 참조)
    Step 3: 에이전트 설정 생성 (배치 처리)
    각 단계의 reasoning을 수집하여 전체 근거를 추적
    """

    def __init__(self, llm: LLMClient | None = None) -> None:
        self._llm = llm or LLMClient()

    def generate_full_config(
        self,
        requirement: str,
        document_text: str,
        entities: list[dict[str, Any]],
        simulation_id: str = "",
    ) -> SimulationState:
        """
        전체 시뮬레이션 설정을 단계별로 생성한다.

        Returns:
            SimulationState: 설정이 완료된 시뮬레이션 상태
        """
        logger.info("config_generation_start", requirement=requirement[:100])
        all_reasoning: list[str] = []

        # Step 1: 시간 설정
        logger.info("step1_time_config")
        time_config = self._generate_time_config(requirement, len(entities))
        all_reasoning.append(f"[시간] {time_config.get('reasoning', '')}")

        # Step 2: 이벤트 설정 (Step 1 결과 참조)
        logger.info("step2_event_config")
        event_config = self._generate_event_config(
            requirement, json.dumps(time_config, ensure_ascii=False)
        )
        all_reasoning.append(f"[이벤트] {event_config.get('reasoning', '')}")

        # Step 3: 에이전트 설정 (배치 처리)
        logger.info("step3_agent_config")
        context = document_text[:5000] if len(document_text) > 5000 else document_text
        agent_config = self._generate_agent_config(requirement, context, entities)
        all_reasoning.append(f"[에이전트] {agent_config.get('reasoning', '')}")

        # 에이전트 프로필 변환
        agents: list[AgentProfile] = []
        for i, a in enumerate(agent_config.get("agents", [])):
            agents.append(AgentProfile(
                agent_id=i,
                name=a.get("name", f"Agent_{i}"),
                role=a.get("role", ""),
                bio=a.get("bio", ""),
                personality=a.get("personality", ""),
                stance=a.get("stance", "neutral"),
                influence_weight=float(a.get("influence_weight", 1.0)),
                sentiment_bias=float(a.get("sentiment_bias", 0.0)),
            ))

        # SimulationState 조립
        state = SimulationState(
            simulation_id=simulation_id or "sim_auto",
            total_rounds=int(time_config.get("total_rounds", 5)),
            agents=agents,
            config={
                "time": time_config,
                "events": event_config,
                "agent_config": agent_config,
            },
            config_reasoning="\n".join(all_reasoning),
        )

        logger.info(
            "config_generation_complete",
            agents=len(agents),
            rounds=state.total_rounds,
        )
        return state

    # ── 단계별 생성 ──

    def _generate_time_config(
        self, requirement: str, agent_count: int
    ) -> dict[str, Any]:
        prompt = TIME_CONFIG_PROMPT.format(
            requirement=requirement, agent_count=agent_count
        )
        return self._llm.chat_json(
            [{"role": "user", "content": prompt}],
            temperature=0.3,
        )

    def _generate_event_config(
        self, requirement: str, time_config: str
    ) -> dict[str, Any]:
        prompt = EVENT_CONFIG_PROMPT.format(
            requirement=requirement, time_config=time_config
        )
        return self._llm.chat_json(
            [{"role": "user", "content": prompt}],
            temperature=0.3,
        )

    def _generate_agent_config(
        self,
        requirement: str,
        context: str,
        entities: list[dict[str, Any]],
    ) -> dict[str, Any]:
        entities_str = json.dumps(entities[:30], ensure_ascii=False, indent=2)
        prompt = AGENT_CONFIG_PROMPT.format(
            requirement=requirement,
            context=context[:3000],
            entities=entities_str,
        )
        return self._llm.chat_json(
            [{"role": "user", "content": prompt}],
            temperature=0.4,
            max_tokens=4096,
        )
