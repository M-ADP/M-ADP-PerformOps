import asyncio
from datetime import datetime, timedelta, timezone

from src.common.config.monitoring import MonitoringConfig
from src.core.analyzer.metrics import MetricsAnalyzer
from src.core.analyzer.workload_state import WorkLoadStateAnalyzer
from src.core.requester import Requester


class MonitoringMetricsAnalyzer(MetricsAnalyzer):

    def __init__(self, requester: Requester, user_id: int, workload_state_analyzer: WorkLoadStateAnalyzer = None):
        self._requester = requester
        self._user_id = user_id
        self._workload_state_analyzer = workload_state_analyzer
        self._base_url = MonitoringConfig.URL
        self._id_cache = {}

    async def _get_app_deployment_id(self, project_id: int, app_deployment_name: str) -> int | str:
        cache_key = f"{project_id}:{app_deployment_name}"
        if cache_key in self._id_cache:
            return self._id_cache[cache_key]

        if self._workload_state_analyzer:
            app_id = await self._workload_state_analyzer.get_app_deployment_id(project_id, app_deployment_name)
            self._id_cache[cache_key] = app_id
            return app_id

        # Fallback if analyzer not provided (should not happen in production)
        try:
            return int(app_deployment_name)
        except ValueError:
            return 0

    async def _traffic_url(self, project_id: int, app_deployment_name: str) -> str:
        app_id = await self._get_app_deployment_id(project_id, app_deployment_name)
        return f"{self._base_url}/monitoring/app-deployment/{project_id}/{app_id}/traffic"

    async def _resource_url(self, project_id: int, app_deployment_name: str) -> str:
        app_id = await self._get_app_deployment_id(project_id, app_deployment_name)
        return f"{self._base_url}/monitoring/app-deployment/{project_id}/{app_id}/resource"

    def _time_params(self) -> dict:
        end = datetime.now(timezone.utc)
        start = end - timedelta(hours=1)
        return {
            "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "end": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }

    def _auth_headers(self) -> dict:
        return {"X-User-Id": str(self._user_id)}

    async def _fetch_traffic(self, project_id: int, app_deployment_name: str):
        url = await self._traffic_url(project_id, app_deployment_name)
        response = await self._requester.get(url=url, headers=self._auth_headers(), params=self._time_params())
        return response["data"]

    async def _fetch_resource(self, project_id: int, app_deployment_name: str):
        url = await self._resource_url(project_id, app_deployment_name)
        response = await self._requester.get(url=url, headers=self._auth_headers(), params=self._time_params())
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
