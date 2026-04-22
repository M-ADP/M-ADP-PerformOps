from abc import ABC, abstractmethod

from src.core.safe_mode.model import SafeMode


class SafeModeRepository(ABC):
    @abstractmethod
    async def create(self, project_id: int, app_deployment_name: str) -> SafeMode:
        raise NotImplementedError

    @abstractmethod
    async def delete(self, project_id: int, app_deployment_name: str) -> None:
        raise NotImplementedError

    @abstractmethod
    async def exists(self, project_id: int, app_deployment_name: str) -> bool:
        raise NotImplementedError
