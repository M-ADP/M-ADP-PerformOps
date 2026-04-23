import json
from typing import List

from fastapi import APIRouter, BackgroundTasks, Body, Depends
from fastapi.responses import StreamingResponse

from src.app.usecase.approve_performops import ApprovePerformopsUseCase
from src.app.usecase.get_list import GetPerformopsListUseCase
from src.app.usecase.get_list_by_app import GetPerformopsListByAppUseCase
from src.app.proxy.start_performops import StartPerformopsProxyUseCase
from src.common.schema import CursorPage, CursorRequest, SuccessResponse
from src.common.sse import sse_manager
from src.core.performops.model import Performops, PerformOpsResult

# prefix를 제거하고 각 경로에 직접 설정 (우선순위 제어 용이)
performops_router = APIRouter(tags=["performops"])

@performops_router.get("/performops/sse/stream/{project_id}")
async def sse_events(project_id: int):
    async def event_generator():
        async for data in sse_manager.subscribe(project_id):
            yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
    return StreamingResponse(event_generator(), media_type="text/event-stream")

@performops_router.get(
    "/performops/{project_id}",
    response_model=SuccessResponse[CursorPage[Performops]],
)
async def get_performops(
    project_id: int,
    cursor_request: CursorRequest = Depends(),
    usecase: GetPerformopsListUseCase = Depends(GetPerformopsListUseCase),
):
    data = await usecase(project_id=project_id, cursor_request=cursor_request)
    return SuccessResponse(message="ok", data=data)

@performops_router.get(
    "/performops/{project_id}/{app_deployment_name}",
    response_model=SuccessResponse[CursorPage[Performops]],
)
async def get_performops_by_app(
    project_id: int,
    app_deployment_name: str,
    cursor_request: CursorRequest = Depends(),
    usecase: GetPerformopsListByAppUseCase = Depends(GetPerformopsListByAppUseCase),
):
    data = await usecase(
        project_id=project_id,
        app_deployment_name=app_deployment_name,
        cursor_request=cursor_request,
    )
    return SuccessResponse(message="ok", data=data)

@performops_router.post(
    "/performops/{performops_id}/approve",
    response_model=SuccessResponse[Performops],
    status_code=202,
)
async def approve_performops(
    performops_id: int,
    background_tasks: BackgroundTasks,
    action_ids: List[int] = Body(..., description="action id list to execute"),
    usecase: ApprovePerformopsUseCase = Depends(ApprovePerformopsUseCase),
):
    data = await usecase(
        performops_id=performops_id,
        action_ids=action_ids,
        background_tasks=background_tasks,
    )
    return SuccessResponse(message="ok", data=data)

@performops_router.post(
    "/performops/{project_id}/{app_deployment_name}",
    response_model=SuccessResponse[PerformOpsResult],
)
async def start_performops(
    project_id: int,
    app_deployment_name: str,
    background_tasks: BackgroundTasks,
    usecase: StartPerformopsProxyUseCase = Depends(StartPerformopsProxyUseCase),
):
    result = await usecase(
        project_id=project_id,
        app_deployment_name=app_deployment_name,
        background_tasks=background_tasks,
    )
    return SuccessResponse(message="ok", data=result)
