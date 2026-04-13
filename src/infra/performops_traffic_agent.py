import asyncio

from src.core.analyzer.metrics import MetricsAnalyzer
from src.core.llm import LLM
from src.core.output_parser import TrafficAgentOutputParser
from src.core.performops.agents import TrafficAgent
from src.core.performops.model import TrafficAgentResult
from src.deps.get_llm import get_llm

TRAFFIC_AGENT_PROMPT = """Below is the traffic and latency data for {app_deployment_name} (project_id: {project_id}).

## Traffic (Istio metrics — RPS, error rates)
{traffic}

## Latency (P95)
{latency}

요청 속도 이상, 에러율 급증, P95 지연시간 추세, Istio 레벨 이슈를 중점으로 트래픽 패턴을 분석하세요.
각 메트릭에 대해: state (현재 상태), change (최근 추세), basis (근거 데이터)를 작성하세요.
전반적인 트래픽 근본 원인 분석 요약을 작성하세요.

중요: 아래 JSON 형식만 반환하세요. 반드시 한국어로 작성하세요.

{{
  "traffic": {{"state": "...", "change": "...", "basis": "..."}},
  "latency": {{"state": "...", "change": "...", "basis": "..."}},
  "analysis": "트래픽 근본 원인 분석 요약"
}}"""


class TrafficAgentImpl(TrafficAgent):
    def __init__(
        self,
        metrics_analyzer: MetricsAnalyzer,
        llm: LLM = None,
    ):
        self._metrics_analyzer = metrics_analyzer
        self._llm = llm or get_llm(template=TRAFFIC_AGENT_PROMPT)
        self._parser = TrafficAgentOutputParser()

    async def analyze(
        self,
        project_id: int,
        app_deployment_name: str,
    ) -> TrafficAgentResult:
        traffic, latency = await asyncio.gather(
            self._metrics_analyzer.get_app_deployment_traffic(
                project_id, app_deployment_name
            ),
            self._metrics_analyzer.get_app_deployment_latency(
                project_id, app_deployment_name
            ),
        )

        response = await self._llm.chat(
            variables=[
                app_deployment_name,
                project_id,
                traffic,
                latency,
            ],
        )

        return self._parser.parse(response)
