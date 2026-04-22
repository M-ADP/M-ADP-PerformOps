from fastapi import APIRouter, Depends

from src.app.usecase.disable_safe_mode import DisableSafeModeUseCase
from src.app.usecase.enable_safe_mode import EnableSafeModeUseCase
from src.app.usecase.get_safe_mode_status import GetSafeModeStatusUseCase
from src.common.exceptions import NotFoundError
from src.common.schema import SuccessResponse
from src.core.safe_mode.model import SafeMode

safe_mode_router = APIRouter(tags=["safe-mode"])


@safe_mode_router.patch(
    "/safe-mode/{project_id}/{app_deployment_name}/enable",
    response_model=SuccessResponse[SafeMode],
    status_code=201,
)
async def enable_safe_mode(
    project_id: int,
    app_deployment_name: str,
    usecase: EnableSafeModeUseCase = Depends(EnableSafeModeUseCase),
):
    data = await usecase(project_id=project_id, app_deployment_name=app_deployment_name)
    return SuccessResponse(message="ok", data=data)


@safe_mode_router.patch(
    "/safe-mode/{project_id}/{app_deployment_name}/disable",
    response_model=SuccessResponse[None],
    status_code=202,
)
async def disable_safe_mode(
    project_id: int,
    app_deployment_name: str,
    usecase: DisableSafeModeUseCase = Depends(DisableSafeModeUseCase),
):
    try:
        await usecase(project_id=project_id, app_deployment_name=app_deployment_name)
    except NotFoundError as e:
        return SuccessResponse(message=str(e), data=None)
    return SuccessResponse(message="ok", data=None)


@safe_mode_router.get(
    "/safe-mode/{project_id}/{app_deployment_name}",
    response_model=SuccessResponse[bool],
)
async def get_safe_mode_status(
    project_id: int,
    app_deployment_name: str,
    usecase: GetSafeModeStatusUseCase = Depends(GetSafeModeStatusUseCase),
):
    data = await usecase(project_id=project_id, app_deployment_name=app_deployment_name)
    return SuccessResponse(message="ok", data=data)
