import logging
from src.core.llm import LLM
from src.core.performops.agents import ConfigSecurityAgent
from src.core.performops.model import ConfigSecurityAgentResult
from src.core.output_parser import ConfigSecurityAgentOutputParser
from src.infra.client.resource_manager_security_analyzer import ResourceManagerSecurityAnalyzer
from src.deps.get_llm import get_llm

logger = logging.getLogger(__name__)

CONFIG_AGENT_PROMPT = """You are a Configuration Security Expert. Analyze the following K8s Security Configuration for {app_deployment_name} (project_id: {project_id}).

## Security Configuration
{config}

Identify if there are any misconfigurations or violations (e.g., privileged container, running as root, missing resource limits).

중요: 아래 JSON 형식만 반환하세요. 반드시 한국어로 작성하세요.

{{
  "violations": [
    {{
      "pod_name": "pod name",
      "violation_type": "violation type",
      "severity": "critical/high/medium"
    }}
  ],
  "analysis": "분석 결과 요약"
}}"""

class ConfigSecurityAgentImpl(ConfigSecurityAgent):
    def __init__(
        self,
        security_analyzer: ResourceManagerSecurityAnalyzer,
        llm: LLM = None,
    ):
        self._security_analyzer = security_analyzer
        self._llm = llm or get_llm(template=CONFIG_AGENT_PROMPT)
        self._parser = ConfigSecurityAgentOutputParser()

    async def analyze(
        self,
        project_id: int,
        app_deployment_name: str,
    ) -> ConfigSecurityAgentResult:
        logger.info(f"[ConfigSecurityAgent] Analyzing config for {app_deployment_name}")
        
        config = await self._security_analyzer.get_security_config(project_id, app_deployment_name)
        
        response = await self._llm.chat(
            variables=[
                app_deployment_name,
                project_id,
                config,
            ],
        )
        
        return self._parser.parse(response)
