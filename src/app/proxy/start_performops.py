from fastapi import BackgroundTasks, Depends

from src.app.usecase.approve_performops import ApprovePerformopsUseCase
from src.app.abc.base_usecase import BaseUseCase
from src.app.usecase.start_performops import StartPerformopsListUseCase
from src.core.performops.model import PerformOpsResult
from src.core.uow import UnitOfWork
from src.deps.get_uow import get_uow


class StartPerformopsProxyUseCase(BaseUseCase):
    def __init__(
        self,
        uow: UnitOfWork = Depends(get_uow),
        start_usecase: StartPerformopsListUseCase = Depends(StartPerformopsListUseCase),
        approve_usecase: ApprovePerformopsUseCase = Depends(ApprovePerformopsUseCase),
    ):
        self.uow = uow
        self.start_usecase = start_usecase
        self.approve_usecase = approve_usecase

    async def __call__(
        self,
        project_id: int,
        app_deployment_name: str,
        background_tasks: BackgroundTasks,
    ) -> PerformOpsResult:
        is_safe_mode = await self.uow.safe_mode.exists(project_id, app_deployment_name)

        result, saved = await self.start_usecase(
            project_id=project_id, 
            app_deployment_name=app_deployment_name,
            is_safe_mode=is_safe_mode
        )

        if not is_safe_mode:
            # 리소스 조치 승인 (보안 조치는 이미 core 내부에서 안전 모드 여부에 따라 실행됨)
            action_ids = [a.id for a in saved.actions if a.id is not None]
            if action_ids:
                await self.approve_usecase(
                    performops_id=saved.id,
                    action_ids=action_ids,
                    background_tasks=background_tasks,
                )

        return result
