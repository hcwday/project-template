"""
FastAPI 의존성 주입

서비스 인스턴스의 생명주기를 관리한다.
"""

from __future__ import annotations

from functools import lru_cache

from src.services.config_generator import ConfigGeneratorService
from src.services.graph import GraphBuilderService
from src.services.retrieval import RetrievalService
from src.utils.llm_client import LLMClient


@lru_cache
def get_llm_client() -> LLMClient:
    return LLMClient()


@lru_cache
def get_graph_service() -> GraphBuilderService:
    return GraphBuilderService(llm=get_llm_client())


@lru_cache
def get_retrieval_service() -> RetrievalService:
    return RetrievalService(llm=get_llm_client())


@lru_cache
def get_config_generator() -> ConfigGeneratorService:
    return ConfigGeneratorService(llm=get_llm_client())
