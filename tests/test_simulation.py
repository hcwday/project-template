"""시뮬레이션 모델 테스트."""


from src.models.simulation import (
    AgentProfile,
    RoundSummary,
    SimulationInsight,
    SimulationState,
    SimulationStatus,
)


class TestAgentProfile:
    def test_defaults(self):
        profile = AgentProfile(agent_id=0, name="테스트 에이전트")
        assert profile.stance == "neutral"
        assert profile.influence_weight == 1.0
        assert profile.sentiment_bias == 0.0
        assert len(profile.active_hours) == 15  # 8~22

    def test_custom_profile(self):
        profile = AgentProfile(
            agent_id=1,
            name="찬성파",
            role="시민",
            stance="supportive",
            influence_weight=1.5,
            sentiment_bias=0.7,
        )
        assert profile.stance == "supportive"
        assert profile.influence_weight == 1.5


class TestSimulationState:
    def test_initial_state(self):
        state = SimulationState(simulation_id="sim_test")
        assert state.status == SimulationStatus.CREATED
        assert state.current_round == 0
        assert len(state.agents) == 0

    def test_state_with_agents(self):
        agents = [
            AgentProfile(agent_id=i, name=f"Agent_{i}")
            for i in range(5)
        ]
        state = SimulationState(
            simulation_id="sim_test",
            agents=agents,
            total_rounds=10,
        )
        assert len(state.agents) == 5
        assert state.total_rounds == 10


class TestRoundSummary:
    def test_round_summary(self):
        summary = RoundSummary(
            round_num=1,
            actions_count=10,
            active_agents=[0, 1, 2],
            emergent_topics=["경제", "정치"],
            sentiment_distribution={"positive": 0.3, "negative": 0.2, "neutral": 0.5},
        )
        assert summary.actions_count == 10
        assert "경제" in summary.emergent_topics


class TestSimulationInsight:
    def test_insight(self):
        insight = SimulationInsight(
            topic="여론 양극화",
            description="시뮬레이션에서 여론이 양극화되는 경향이 관찰되었다.",
            supporting_quotes=["찬성파: 우리는 지지한다", "반대파: 반대한다"],
            agent_perspectives={"Agent_0": "적극 지지", "Agent_1": "강력 반대"},
            confidence=0.85,
        )
        assert insight.confidence == 0.85
        assert len(insight.supporting_quotes) == 2
