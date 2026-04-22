from fastapi import Depends

from src.app.abc.base_usecase import BaseUseCase
from src.common.exceptions import AlreadyExistsError
from src.core.safe_mode.model import SafeMode
from src.core.uow import UnitOfWork
from src.deps.get_uow import get_uow


class EnableSafeModeUseCase(BaseUseCase):
    def __init__(self, uow: UnitOfWork = Depends(get_uow)):
        self.uow = uow

    async def __call__(self, project_id: int, app_deployment_name: str) -> SafeMode:
        already_exists = await self.uow.safe_mode.exists(project_id, app_deployment_name)
        if already_exists:
            raise AlreadyExistsError(
                f"project_id={project_id}, app_deployment_name={app_deployment_name}에 대한 안전 모드가 이미 활성화되어 있습니다."
            )
        return await self.uow.safe_mode.create(project_id, app_deployment_name)
