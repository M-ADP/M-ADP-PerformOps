from fastapi import Depends

from src.app.abc.base_usecase import BaseUseCase
from src.common.exceptions import NotFoundError
from src.core.uow import UnitOfWork
from src.deps.get_uow import get_uow


class DisableSafeModeUseCase(BaseUseCase):
    def __init__(self, uow: UnitOfWork = Depends(get_uow)):
        self.uow = uow

    async def __call__(self, project_id: int, app_deployment_name: str) -> None:
        exists = await self.uow.safe_mode.exists(project_id, app_deployment_name)
        if not exists:
            raise NotFoundError(
                f"project_id={project_id}, app_deployment_name={app_deployment_name}에 대한 안전 모드가 설정되어 있지 않습니다."
            )
        await self.uow.safe_mode.delete(project_id, app_deployment_name)
