import asyncio

from src.core.analyzer.workload_state import WorkLoadStateAnalyzer
from src.core.llm import LLM
from src.core.output_parser import ApplicationAgentOutputParser
from src.core.performops.agents import ApplicationAgent
from src.core.performops.model import ApplicationAgentResult
from src.deps.get_llm import get_llm

APPLICATION_AGENT_PROMPT = """Below is the application status for {app_deployment_name} (project_id: {project_id}).

## Deployment Events
{deployment_status}

## Pod Logs
{pod_log}

파드 재시작, OOMKill, 크래시 루프, 로그 에러 패턴, 배포 이슈를 중점으로 애플리케이션 상태를 분석하세요.
각 메트릭에 대해: state (현재 상태), change (최근 추세), basis (근거 데이터)를 작성하세요.
전반적인 애플리케이션 근본 원인 분석 요약을 작성하세요.

중요: 아래 JSON 형식만 반환하세요. 반드시 한국어로 작성하세요.

{{
  "deployment_status": {{"state": "...", "change": "...", "basis": "..."}},
  "pod_log": {{"state": "...", "change": "...", "basis": "..."}},
  "analysis": "애플리케이션 근본 원인 분석 요약"
}}"""


class ApplicationAgentImpl(ApplicationAgent):
    def __init__(
        self,
        workload_state_analyzer: WorkLoadStateAnalyzer,
        llm: LLM = None,
    ):
        self._workload_state_analyzer = workload_state_analyzer
        self._llm = llm or get_llm(template=APPLICATION_AGENT_PROMPT)
        self._parser = ApplicationAgentOutputParser()

    async def analyze(
        self,
        project_id: int,
        app_deployment_name: str,
    ) -> ApplicationAgentResult:
        deployment_status, pod_log = await asyncio.gather(
            self._workload_state_analyzer.get_app_deployment_events(
                project_id, app_deployment_name
            ),
            self._workload_state_analyzer.get_app_deployment_logs(
                project_id, app_deployment_name
            ),
        )

        response = await self._llm.chat(
            variables=[
                app_deployment_name,
                project_id,
                deployment_status,
                pod_log,
            ],
        )

        return self._parser.parse(response)
