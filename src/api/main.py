"""
FastAPI 앱 생성 + 미들웨어 설정

MiroFish 구조 적용:
- /api/graph: 지식 그래프 구축/조회
- /api/simulation: 시뮬레이션 관리
- /api/react: ReACT 사고 체인 실행
- /api/health: 헬스체크
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.config import get_settings
from src.utils.logger import setup_logging

from .routes import graph, react, simulation


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """앱 시작/종료 시 실행되는 lifespan 이벤트."""
    settings = get_settings()
    setup_logging(debug=settings.debug, json_format=not settings.debug)

    # Sentry 초기화
    if settings.sentry_dsn:
        import sentry_sdk
        sentry_sdk.init(dsn=settings.sentry_dsn)

    yield
    # 정리 작업


def create_app() -> FastAPI:
    """FastAPI 앱을 생성한다."""
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        description="MiroFish-inspired AI reasoning engine",
        version="0.1.0",
        lifespan=lifespan,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins.split(","),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 라우터 등록
    app.include_router(graph.router, prefix="/api/graph", tags=["graph"])
    app.include_router(simulation.router, prefix="/api/simulation", tags=["simulation"])
    app.include_router(react.router, prefix="/api/react", tags=["react"])

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
