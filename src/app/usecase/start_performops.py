from fastapi import Depends

from src.app.abc.base_usecase import BaseUseCase
from src.core.performops.core import PerformOpsCore
from src.core.performops.model import Performops, PerformOpsResult
from src.core.uow import UnitOfWork
from src.deps.get_performops_core import get_performops_core
from src.deps.get_uow import get_uow


class StartPerformopsListUseCase(BaseUseCase):
    def __init__(
        self,
        performops_core: PerformOpsCore = Depends(get_performops_core),
    ):
        self.performops_core = performops_core

    async def __call__(
        self, project_id: int, app_deployment_name: str, is_safe_mode: bool = True
    ) -> tuple[PerformOpsResult, Performops]:
        # 1. LLM 분석은 DB 트랜잭션 밖에서 수행 (수십 초 소요)
        performops_result = await self.performops_core.start(
            project_id=project_id, 
            app_deployment_name=app_deployment_name,
            is_safe_mode=is_safe_mode
        )

        # 2. 저장 시에만 트랜잭션 사용 (Lock 최소화)
        from src.deps.get_uow import get_db_session
        from src.infra.db.uow import SqlAlchemyUnitOfWork
        
        async for session in get_db_session():
            async with SqlAlchemyUnitOfWork(session) as uow:
                saved = await uow.performops.save(performops_result)
                return performops_result, saved
