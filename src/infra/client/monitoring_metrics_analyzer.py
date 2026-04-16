import asyncio

from src.common.config.monitoring import MonitoringConfig
from src.core.analyzer.metrics import MetricsAnalyzer
from src.core.requester import Requester


class MonitoringMetricsAnalyzer(MetricsAnalyzer):

    def __init__(self, requester: Requester):
        self._requester = requester
        self._base_url = MonitoringConfig.URL

    def _traffic_url(self, project_id: int, app_deployment_name: str) -> str:
        return f"{self._base_url}/monitoring/app-deployment/{project_id}/{app_deployment_name}/traffic"

    def _resource_url(self, project_id: int, app_deployment_name: str) -> str:
        return f"{self._base_url}/monitoring/app-deployment/{project_id}/{app_deployment_name}/resource"

    async def _fetch_traffic(self, project_id: int, app_deployment_name: str):
        response = await self._requester.get(url=self._traffic_url(project_id, app_deployment_name))
        return response["data"]

    async def _fetch_resource(self, project_id: int, app_deployment_name: str):
        response = await self._requester.get(url=self._resource_url(project_id, app_deployment_name))
        return response["data"]

    async def _fetch_all(self, project_id: int, app_deployment_name: str):
        traffic, resource = await asyncio.gather(
            self._fetch_traffic(project_id, app_deployment_name),
            self._fetch_resource(project_id, app_deployment_name),
        )
        return traffic, resource

    async def get_app_deployment_traffic(self, project_id: int, app_deployment_name: str):
        data = await self._fetch_traffic(project_id, app_deployment_name)
        return {"rps": data["rps"], "by_response_code": data["by_response_code"]}

    async def get_app_deployment_cpu(self, project_id: int, app_deployment_name: str):
        data = await self._fetch_resource(project_id, app_deployment_name)
        return data["cpu"]

    async def get_app_deployment_memory(self, project_id: int, app_deployment_name: str):
        data = await self._fetch_resource(project_id, app_deployment_name)
        return data["memory"]

    async def get_app_deployment_disk(self, project_id: int, app_deployment_name: str):
        data = await self._fetch_resource(project_id, app_deployment_name)
        return data["disk"]

    async def get_app_deployment_latency(self, project_id: int, app_deployment_name: str):
        data = await self._fetch_traffic(project_id, app_deployment_name)
        return data["latency_p95"]
