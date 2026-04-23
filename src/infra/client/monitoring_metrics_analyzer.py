import asyncio
from datetime import datetime, timedelta, timezone

from src.common.config.monitoring import MonitoringConfig
from src.core.analyzer.metrics import MetricsAnalyzer
from src.core.analyzer.workload_state import WorkLoadStateAnalyzer
from src.core.requester import Requester


class MonitoringMetricsAnalyzer(MetricsAnalyzer):

    def __init__(self, requester: Requester, workload_state_analyzer: WorkLoadStateAnalyzer = None):
        self._requester = requester
        self._workload_state_analyzer = workload_state_analyzer
        self._base_url = MonitoringConfig.URL
        self._id_cache = {}

    async def _fetch_traffic(self, project_id: int, app_deployment_name: str):
        url = await self._traffic_url(project_id, app_deployment_name)
        response = await self._requester.get(url=url, params=self._time_params())
        return response["data"]

    async def _fetch_resource(self, project_id: int, app_deployment_name: str):
        url = await self._resource_url(project_id, app_deployment_name)
        response = await self._requester.get(url=url, params=self._time_params())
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
