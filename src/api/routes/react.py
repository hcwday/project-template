"""
ReACT 사고 체인 API 라우트

MiroFish report_agent.py 패턴:
- POST /analyze: ReACT 분석 실행
- POST /chat: ReACT 기반 대화
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from src.api.deps import get_llm_client, get_retrieval_service
from src.models.common import APIResponse
from src.models.react import ToolDefinition
from src.pipelines.react import ReACTEngine
from src.services.retrieval import RETRIEVAL_TOOLS, RetrievalService
from src.utils.llm_client import LLMClient

router = APIRouter()


class AnalyzeRequest(BaseModel):
    question: str
    context: str = ""
    graph_id: str | None = None
    max_iterations: int = 10
    min_tool_calls: int = 3
    max_tool_calls: int = 5


class ChatRequest(BaseModel):
    message: str
    history: list[dict[str, str]] = Field(default_factory=list)
    graph_id: str | None = None


@router.post("/analyze", response_model=APIResponse)
async def analyze(
    req: AnalyzeRequest,
    llm: LLMClient = Depends(get_llm_client),
    retrieval: RetrievalService = Depends(get_retrieval_service),
) -> APIResponse:
    """ReACT 사고 체인으로 질문을 분석한다."""
    tools = [
        ToolDefinition(name=t["name"], description=t["description"])
        for t in RETRIEVAL_TOOLS
    ]

    engine = ReACTEngine(
        llm=llm,
        tools=tools,
        tool_executor=retrieval.execute_tool,
    )

    result = await engine.run(
        req.question,
        context=req.context,
        max_iterations=req.max_iterations,
        min_tool_calls=req.min_tool_calls,
        max_tool_calls=req.max_tool_calls,
    )

    return APIResponse(
        data=result.model_dump(),
        meta={
            "tool_calls": result.tool_calls_count,
            "tools_used": result.tools_used,
            "success": result.success,
        },
    )


@router.post("/chat", response_model=APIResponse)
async def chat(
    req: ChatRequest,
    llm: LLMClient = Depends(get_llm_client),
    retrieval: RetrievalService = Depends(get_retrieval_service),
) -> APIResponse:
    """ReACT 기반 대화를 수행한다 (도구 호출 최소 1회)."""
    tools = [
        ToolDefinition(name=t["name"], description=t["description"])
        for t in RETRIEVAL_TOOLS
    ]

    engine = ReACTEngine(
        llm=llm,
        tools=tools,
        tool_executor=retrieval.execute_tool,
    )

    result = await engine.run(
        req.message,
        min_tool_calls=1,
        max_tool_calls=2,
        max_iterations=5,
    )

    return APIResponse(data={"answer": result.final_answer})
