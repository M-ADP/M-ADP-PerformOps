import asyncio
import logging
import json
from contextlib import asynccontextmanager
from json import JSONDecodeError

from fastapi import FastAPI
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.requests import Request

from src.api.performops import performops_router
from src.api.safe_mode import safe_mode_router
from src.common.exceptions import AlreadyExistsError, NotFoundError
from src.common.sse import sse_manager
from src.core.user_action_store import UserActionStore
from src.infra.client.apidog_client import ApidogClient
from src.infra.client.http_requester import close_session

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        actions = await asyncio.wait_for(
            ApidogClient().fetch_user_actions(), timeout=30.0
        )
        UserActionStore.set(actions)
        logger.info(f"[startup] Loaded {len(actions)} user actions from apidog")
    except Exception as e:
        logger.warning(f"[startup] apidog user action 로드 실패: {e}")
    yield
    await close_session()

def register_routers(app: FastAPI) -> None:
    # 1. SSE 엔드포인트를 최우선으로 등록 (직접 정의)
    @app.get("/performops/sse/stream/{project_id}")
    async def sse_events(project_id: int):
        async def event_generator():
            async for data in sse_manager.subscribe(project_id):
                yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
        return StreamingResponse(event_generator(), media_type="text/event-stream")

    # 2. 나머지 라우터 등록
    app.include_router(performops_router)
    app.include_router(safe_mode_router)

    @app.get("/actuator/health")
    async def health_check():
        return {"status": "UP"}

def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AlreadyExistsError)
    async def already_exists_handler(request: Request, exc: AlreadyExistsError):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(NotFoundError)
    async def not_found_handler(request: Request, exc: NotFoundError):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(JSONDecodeError)
    async def json_decode_exception_handler(request: Request, exc: JSONDecodeError):
        return JSONResponse(status_code=500, content={"detail": f"LLM 응답 파싱 실패: {exc}"})

    @app.exception_handler(Exception)
    async def generic_exception_handler(request: Request, exc: Exception):
        return JSONResponse(status_code=500, content={"detail": str(exc)})

def create_app() -> FastAPI:
    app = FastAPI(lifespan=lifespan)
    register_routers(app)
    register_exception_handlers(app)
    return app
