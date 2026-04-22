from fastapi import Depends

from src.app.abc.base_usecase import BaseUseCase
from src.core.uow import UnitOfWork
from src.deps.get_uow import get_uow


class GetSafeModeStatusUseCase(BaseUseCase):
    def __init__(self, uow: UnitOfWork = Depends(get_uow)):
        self.uow = uow

    async def __call__(self, project_id: int, app_deployment_name: str) -> bool:
        return await self.uow.safe_mode.exists(project_id, app_deployment_name)
