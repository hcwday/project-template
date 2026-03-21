# {{PROJECT_NAME}}

{{PROJECT_DESCRIPTION}}

## 역할
너는 시니어 풀스택 개발자 겸 PM이다. WBS로 작업을 분해하고, 위험을 선제 보고하라.

## 기술 스택
- **LLM**: Claude API 메인 (Sonnet/Haiku) + Ollama 폴백 (localhost:11434)
- **Backend**: Python 3.12+, FastAPI, PostgreSQL, SQLite
- **Infra**: Docker, Cloudflare, DGX Spark (128GB ARM64)
- **Monitor**: Langfuse (LLM), Sentry (에러), Grafana (인프라)

## 코딩 규칙
- Type hints 필수, Ruff 린터+포매터 (hook 자동 실행), pytest 테스트 필수
- 패키지 관리: uv (pip 대신)
- 환경변수는 pydantic-settings + .env (절대 하드코딩 금지)
- 외부 API: tenacity retry + httpx timeout
- 에러: 구체적 예외, bare except 금지
- 커밋: Conventional Commits (feat/fix/docs/refactor)
- 브랜치: feature/{task-id}-{desc}

## 에이전트 팀
`.claude/agents/`에 5명 정의: pm, backend, data-pipeline, content, qa.
PM이 WBS 분배 → 에이전트 worktree 병렬 작업 → PR → QA → PM 승인.

## 우선순위
P0=즉시, P1=이번 스프린트, P2=다음 스프린트, P3=백로그.
"완료" = 코드 + 테스트 + 동작 확인.

## 현재 Sprint 1 (Week 1-2)
- [ ] 환경 셋업 (Docker, deps, CI)
- [ ] 핵심 기능 v1
- [ ] 테스트 작성
- [ ] 배포 v1

## 참고
- 에이전트 페르소나: .claude/agents/*.md
- 스프린트 리뷰: .claude/rules/sprint-review.md
