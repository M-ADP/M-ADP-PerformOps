import asyncio
import logging

from src.core.llm import LLM
from src.core.output_parser import SynthesisOutputParser
from src.core.performops.agents import (
    ApplicationAgent,
    InfrastructureAgent,
    TrafficAgent,
)
from src.core.performops.analysis import PerformOpsAnalysis
from src.core.performops.model import (
    PerformOpsAnalysisResource,
    PerformOpsAnalysisResult,
)
from src.deps.get_llm import get_llm

logger = logging.getLogger(__name__)

SYNTHESIS_PROMPT = """You are a synthesis agent. Below are analysis results from three specialized agents for {app_deployment_name} (project_id: {project_id}).

## Infrastructure Agent
{infrastructure_analysis}

## Application Agent
{application_analysis}

## Traffic Agent
{traffic_analysis}

세 도메인의 분석 결과를 상관 분석하여 통합 근본 원인을 도출하세요.
도메인 간 인과 관계 체인(예: 트래픽 급증 → CPU 포화 → 파드 크래시)을 파악하세요.

중요: 아래 JSON 형식만 반환하세요. 반드시 한국어로 작성하세요.

{{
  "result": "인프라, 애플리케이션, 트래픽 분석을 통합한 근본 원인 분석 요약"
}}"""


class PerformOpsAnalysisImpl(PerformOpsAnalysis):
    def __init__(
        self,
        infrastructure_agent: InfrastructureAgent,
        application_agent: ApplicationAgent,
        traffic_agent: TrafficAgent,
        llm: LLM = None,
    ):
        self._infrastructure_agent = infrastructure_agent
        self._application_agent = application_agent
        self._traffic_agent = traffic_agent
        self._llm = llm or get_llm(template=SYNTHESIS_PROMPT)
        self._parser = SynthesisOutputParser()

    async def analyze(
        self,
        project_id: int,
        app_deployment_name: str,
    ) -> PerformOpsAnalysisResult:
        logger.info(
            f"[PerformOpsAnalysis] Starting multi-agent analysis for "
            f"{app_deployment_name} (project_id={project_id})"
        )

        infra_result, app_result, traffic_result = await asyncio.gather(
            self._infrastructure_agent.analyze(project_id, app_deployment_name),
            self._application_agent.analyze(project_id, app_deployment_name),
            self._traffic_agent.analyze(project_id, app_deployment_name),
        )

        logger.info(
            f"[PerformOpsAnalysis] Agents done — "
            f"infra={infra_result.analysis!r:.80} "
            f"app={app_result.analysis!r:.80} "
            f"traffic={traffic_result.analysis!r:.80}"
        )

        response = await self._llm.chat(
            variables=[
                app_deployment_name,
                project_id,
                infra_result.analysis,
                app_result.analysis,
                traffic_result.analysis,
            ],
        )

        result_text = self._parser.parse(response)

        return PerformOpsAnalysisResult(
            result=result_text,
            resource=PerformOpsAnalysisResource(
                project_resource=infra_result.project_resource,
                app_deployment_resource=infra_result.app_deployment_resource,
                deployment_status=app_result.deployment_status,
                pod_log=app_result.pod_log,
                traffic=traffic_result.traffic,
                latency=traffic_result.latency,
            ),
        )
