from abc import ABC, abstractmethod

from src.core.performops.model import (
    PerformOpsAnalysisResult,
    SecurityAnalysisResult,
)


class PerformOpsAnalysis(ABC):
    @abstractmethod
    async def analyze(
        self,
        project_id: int,
        app_deployment_name: str,
    ) -> PerformOpsAnalysisResult:
        raise NotImplementedError


class SecurityAnalysis(ABC):
    @abstractmethod
    async def analyze(
        self,
        project_id: int,
        app_deployment_name: str,
    ) -> SecurityAnalysisResult:
        raise NotImplementedError
