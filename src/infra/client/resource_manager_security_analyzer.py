from src.common.config.resource_manager import ResourceManagerConfig
from src.common.naming import strip_app_prefix
from src.core.requester import Requester
from src.core.performops.model import RUNTIME_EVIDENCE_T


class ResourceManagerSecurityAnalyzer:

    def __init__(self, requester: Requester):
        self._requester = requester
        self._base_url = ResourceManagerConfig.URL

    async def get_security_events(
        self,
        project_id: int,
        app_deployment_name: str,
        since_seconds: int = RUNTIME_EVIDENCE_T,
    ):
        name = strip_app_prefix(app_deployment_name)
        return await self._requester.get(
            url=f"{self._base_url}/apps/{project_id}/{name}/security/events",
            params={"since_seconds": since_seconds},
        )

    async def get_security_config(
        self,
        project_id: int,
        app_deployment_name: str,
    ):
        name = strip_app_prefix(app_deployment_name)
        return await self._requester.get(
            url=f"{self._base_url}/apps/{project_id}/{name}/security/config",
        )

    async def get_security_vulnerabilities(
        self,
        project_id: int,
        app_deployment_name: str,
    ):
        name = strip_app_prefix(app_deployment_name)
        return await self._requester.get(
            url=f"{self._base_url}/apps/{project_id}/{name}/security/vulnerabilities",
        )
