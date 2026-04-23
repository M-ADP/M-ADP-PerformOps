from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.common.id_generator import IdGenerator
from src.core.safe_mode.model import SafeMode
from src.core.safe_mode.repository import SafeModeRepository
from src.infra.db.safe_mode.model import PerformOpsSafeMode


class SafeModeRepositoryImpl(SafeModeRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, project_id: int, app_deployment_name: str) -> SafeMode:
        model = PerformOpsSafeMode(
            id=IdGenerator.generate_sonyflake_id(),
            project_id=project_id,
            app_deployment_name=app_deployment_name,
        )
        self.session.add(model)
        await self.session.flush()
        return self._to_domain(model)

    async def delete(self, project_id: int, app_deployment_name: str) -> None:
        query = select(PerformOpsSafeMode).where(
            PerformOpsSafeMode.project_id == project_id,
            PerformOpsSafeMode.app_deployment_name == app_deployment_name,
        )
        result = await self.session.execute(query)
        obj = result.scalars().first()
        if obj is not None:
            self.session.delete(obj)
            await self.session.flush()

    async def exists(self, project_id: int, app_deployment_name: str) -> bool:
        query = select(PerformOpsSafeMode.id).where(
            PerformOpsSafeMode.project_id == project_id,
            PerformOpsSafeMode.app_deployment_name == app_deployment_name,
        ).limit(1)
        result = await self.session.execute(query)
        return result.scalars().first() is not None

    def _to_domain(self, model: PerformOpsSafeMode) -> SafeMode:
        return SafeMode(
            id=model.id,
            project_id=model.project_id,
            app_deployment_name=model.app_deployment_name,
            created_at=model.created_at,
        )
