import logging
from src.core.llm import LLM
from src.core.performops.agents import RuntimeSecurityAgent
from src.core.performops.model import RuntimeSecurityAgentResult
from src.core.output_parser import RuntimeSecurityAgentOutputParser
from src.infra.client.resource_manager_security_analyzer import ResourceManagerSecurityAnalyzer
from src.deps.get_llm import get_llm

logger = logging.getLogger(__name__)

RUNTIME_AGENT_PROMPT = """You are a Runtime Security Expert. Analyze the following K8s Security Events for {app_deployment_name} (project_id: {project_id}).

## Security Events
{events}

Identify if there are any critical threats (e.g., shell in container, suspicious network activity, abnormal crash loops).
Determine the evidence count based on the frequency and severity of events.

중요: 아래 JSON 형식만 반환하세요. 반드시 한국어로 작성하세요.

{{
  "events": [
    {{
      "event_type": "event type",
      "pod_name": "pod name",
      "namespace": "namespace",
      "count": 0
    }}
  ],
  "evidence_count": 0,
  "threat_detected": true/false,
  "analysis": "분석 결과 요약"
}}"""

class RuntimeSecurityAgentImpl(RuntimeSecurityAgent):
    def __init__(
        self,
        security_analyzer: ResourceManagerSecurityAnalyzer,
        llm: LLM = None,
    ):
        self._security_analyzer = security_analyzer
        self._llm = llm or get_llm(template=RUNTIME_AGENT_PROMPT)
        self._parser = RuntimeSecurityAgentOutputParser()

    async def analyze(
        self,
        project_id: int,
        app_deployment_name: str,
    ) -> RuntimeSecurityAgentResult:
        logger.info(f"[RuntimeSecurityAgent] Analyzing events for {app_deployment_name}")
        
        events = await self._security_analyzer.get_security_events(project_id, app_deployment_name)
        
        response = await self._llm.chat(
            variables=[
                app_deployment_name,
                project_id,
                events,
            ],
        )
        
        return self._parser.parse(response)
