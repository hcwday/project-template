"""
멀티에이전트 시뮬레이션 (Swarm Intelligence) 엔진

MiroFish simulation_manager.py + simulation_runner.py 핵심 패턴:
1. 그래프 엔티티 → 독립 에이전트 프로필 자동 생성
2. 각 에이전트 독립 페르소나 + 기억 기반 행동
3. 라운드별 상호작용 → 집단 발현(emergent behavior) 포착
4. 시간 기반 기억 동적 업데이트
"""

from __future__ import annotations

from src.config import get_settings
from src.models.simulation import (
    AgentAction,
    AgentProfile,
    RoundSummary,
    SimulationInsight,
    SimulationState,
    SimulationStatus,
)
from src.utils.llm_client import LLMClient
from src.utils.logger import get_logger

logger = get_logger("swarm")

# ── 에이전트 행동 프롬프트 ──

AGENT_ACT_PROMPT = """\
너는 시뮬레이션 에이전트다. 아래 페르소나에 따라 행동하라.

【페르소나】
이름: {name}
역할: {role}
성격: {personality}
배경: {bio}
입장: {stance}

【현재 상황 (라운드 {round})】
{context}

【이전 행동 기록】
{memory}

【다른 에이전트의 최근 행동】
{other_actions}

위 상황에서 너의 반응을 JSON으로 출력하라:
```json
{{
    "action_type": "POST/REPLY/REACT/OBSERVE",
    "content": "너의 발언이나 행동 내용",
    "target": "반응 대상 에이전트 이름 (없으면 null)",
    "reasoning": "이렇게 행동한 이유"
}}
```"""

# ── 인사이트 추출 프롬프트 ──

INSIGHT_PROMPT = """\
시뮬레이션 결과를 분석하여 핵심 인사이트를 추출하라.

【시뮬레이션 요구사항】
{requirement}

【전체 행동 기록】
{actions_summary}

【에이전트 프로필】
{agent_profiles}

다음 JSON 형식으로 3~5개 인사이트를 추출하라:
```json
{{
    "insights": [
        {{
            "topic": "인사이트 주제",
            "description": "상세 설명",
            "supporting_quotes": ["근거가 되는 에이전트 발언1", "발언2"],
            "agent_perspectives": {{"에이전트명": "해당 에이전트의 관점 요약"}},
            "confidence": 0.0~1.0
        }}
    ]
}}
```"""


class SwarmEngine:
    """
    멀티에이전트 시뮬레이션 엔진.

    MiroFish의 핵심 설계 적용:
    - 각 에이전트는 독립적 LLM 호출로 행동 결정
    - 라운드별로 전체 에이전트가 순차 행동
    - 각 행동은 다른 에이전트의 기억에 반영
    - 집단 발현 패턴을 자동 포착
    """

    def __init__(self, llm: LLMClient | None = None) -> None:
        self._llm = llm or LLMClient()
        self._settings = get_settings()

    async def run_simulation(
        self,
        state: SimulationState,
        requirement: str = "",
        initial_context: str = "",
    ) -> SimulationState:
        """
        시뮬레이션을 실행한다.

        Args:
            state: 초기 시뮬레이션 상태 (에이전트 프로필 포함)
            requirement: 시뮬레이션 요구사항
            initial_context: 초기 상황 설명
        """
        state.status = SimulationStatus.RUNNING
        logger.info(
            "simulation_start",
            sim_id=state.simulation_id,
            agents=len(state.agents),
            rounds=state.total_rounds,
        )

        # 에이전트별 기억 저장소
        agent_memories: dict[int, list[str]] = {
            a.agent_id: [] for a in state.agents
        }

        # 전체 행동 기록
        all_actions: list[AgentAction] = []

        context = initial_context

        for round_num in range(1, state.total_rounds + 1):
            state.current_round = round_num
            logger.info("round_start", round=round_num)

            round_actions: list[AgentAction] = []

            for agent in state.agents:
                # 다른 에이전트의 최근 행동 수집
                recent_other = [
                    f"[{a.agent_name}] {a.action_type}: {a.content}"
                    for a in round_actions
                    if a.agent_id != agent.agent_id
                ][-10:]  # 최근 10개

                # 에이전트 행동 결정 (LLM 호출)
                action = self._agent_act(
                    agent=agent,
                    round_num=round_num,
                    context=context,
                    memory=agent_memories[agent.agent_id],
                    other_actions=recent_other,
                )

                round_actions.append(action)
                all_actions.append(action)

                # 에이전트 기억 업데이트
                agent_memories[agent.agent_id].append(
                    f"[라운드 {round_num}] 나의 행동: {action.action_type} - {action.content}"
                )

                # 다른 에이전트에게도 이 행동을 기억으로 주입
                for other in state.agents:
                    if other.agent_id != agent.agent_id:
                        agent_memories[other.agent_id].append(
                            f"[라운드 {round_num}] {agent.name}: {action.content[:100]}"
                        )
                        # 기억 크기 제한 (최근 50개)
                        agent_memories[other.agent_id] = agent_memories[other.agent_id][-50:]

            # 라운드 요약 생성
            summary = RoundSummary(
                round_num=round_num,
                actions_count=len(round_actions),
                active_agents=[a.agent_id for a in round_actions],
                emergent_topics=self._detect_topics(round_actions),
                sentiment_distribution=self._analyze_sentiment(round_actions),
            )
            state.rounds.append(summary)

            # 다음 라운드 컨텍스트 업데이트
            context = self._build_round_context(round_num, round_actions, context)

            logger.info(
                "round_complete",
                round=round_num,
                actions=len(round_actions),
                topics=summary.emergent_topics,
            )

        state.status = SimulationStatus.COMPLETED
        logger.info("simulation_complete", sim_id=state.simulation_id)
        return state

    async def extract_insights(
        self,
        state: SimulationState,
        requirement: str = "",
    ) -> list[SimulationInsight]:
        """시뮬레이션 결과에서 인사이트를 추출한다."""
        logger.info("extracting_insights", sim_id=state.simulation_id)

        # 행동 요약 생성
        actions_summary = ""
        for r in state.rounds:
            actions_summary += f"\n## 라운드 {r.round_num} ({r.actions_count}개 행동)\n"
            actions_summary += f"활성 에이전트: {len(r.active_agents)}명\n"
            actions_summary += f"토픽: {', '.join(r.emergent_topics)}\n"

        agent_profiles = "\n".join(
            f"- {a.name} ({a.role}): {a.bio[:80]}" for a in state.agents
        )

        prompt = INSIGHT_PROMPT.format(
            requirement=requirement,
            actions_summary=actions_summary,
            agent_profiles=agent_profiles,
        )

        raw = self._llm.chat_json([{"role": "user", "content": prompt}])
        insights = []
        for item in raw.get("insights", []):
            insights.append(SimulationInsight(
                topic=item.get("topic", ""),
                description=item.get("description", ""),
                supporting_quotes=item.get("supporting_quotes", []),
                agent_perspectives=item.get("agent_perspectives", {}),
                confidence=float(item.get("confidence", 0.5)),
            ))

        logger.info("insights_extracted", count=len(insights))
        return insights

    # ── 내부 메서드 ──

    def _agent_act(
        self,
        agent: AgentProfile,
        round_num: int,
        context: str,
        memory: list[str],
        other_actions: list[str],
    ) -> AgentAction:
        """에이전트의 행동을 LLM으로 결정한다."""
        prompt = AGENT_ACT_PROMPT.format(
            name=agent.name,
            role=agent.role,
            personality=agent.personality,
            bio=agent.bio,
            stance=agent.stance,
            round=round_num,
            context=context[:2000],
            memory="\n".join(memory[-10:]) or "없음",
            other_actions="\n".join(other_actions[-10:]) or "없음",
        )

        try:
            result = self._llm.chat_json(
                [{"role": "user", "content": prompt}],
                model=self._settings.llm_model_small,  # 비용 절약: Haiku 사용
                temperature=0.7,  # 다양성 확보
                max_tokens=512,
            )
        except Exception as e:
            logger.warning("agent_act_failed", agent=agent.name, error=str(e))
            result = {
                "action_type": "OBSERVE",
                "content": f"{agent.name}이(가) 상황을 관찰하고 있다.",
                "reasoning": "LLM 호출 실패로 관찰 행동 기본값 사용",
            }

        target_name = result.get("target")
        target_id = None
        if target_name:
            # 대상 에이전트 ID 찾기 (없으면 None)
            pass

        return AgentAction(
            round_num=round_num,
            agent_id=agent.agent_id,
            agent_name=agent.name,
            action_type=result.get("action_type", "OBSERVE"),
            content=result.get("content", ""),
            target_agent_id=target_id,
        )

    def _detect_topics(self, actions: list[AgentAction]) -> list[str]:
        """라운드 내 행동에서 주요 토픽을 추출한다."""
        all_content = " ".join(a.content for a in actions)
        if len(all_content) < 50:
            return []

        try:
            result = self._llm.chat_json(
                [{"role": "user", "content": (
                    f"다음 텍스트에서 핵심 토픽 3개를 JSON 배열로 추출하라:\n{all_content[:2000]}"
                )}],
                model=self._settings.llm_model_small,
                temperature=0.1,
                max_tokens=256,
            )
            if isinstance(result, list):
                return result[:3]
            return []
        except Exception:
            return []

    def _analyze_sentiment(self, actions: list[AgentAction]) -> dict[str, float]:
        """라운드 내 감정 분포를 분석한다."""
        total = len(actions) or 1
        # 단순 키워드 기반 분석 (빠른 근사)
        positive = sum(1 for a in actions if any(
            w in a.content for w in ["좋", "긍정", "지지", "찬성", "동의", "support"]
        ))
        negative = sum(1 for a in actions if any(
            w in a.content for w in ["나쁘", "부정", "반대", "비판", "우려", "oppose"]
        ))
        neutral = total - positive - negative
        return {
            "positive": round(positive / total, 2),
            "negative": round(negative / total, 2),
            "neutral": round(max(neutral, 0) / total, 2),
        }

    def _build_round_context(
        self,
        round_num: int,
        actions: list[AgentAction],
        prev_context: str,
    ) -> str:
        """다음 라운드를 위한 컨텍스트를 구성한다."""
        action_summary = "\n".join(
            f"- {a.agent_name} ({a.action_type}): {a.content[:100]}"
            for a in actions[:20]
        )
        return (
            f"{prev_context}\n\n"
            f"--- 라운드 {round_num} 요약 ---\n"
            f"{action_summary}"
        )[-5000:]  # 컨텍스트 크기 제한
