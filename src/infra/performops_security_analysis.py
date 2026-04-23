import asyncio
import logging
from src.core.llm import LLM
from src.core.performops.agents import RuntimeSecurityAgent, ConfigSecurityAgent
from src.core.performops.analysis import SecurityAnalysis
from src.core.performops.model import SecurityAnalysisResult, ActionLevel
from src.core.output_parser import SecuritySynthesisOutputParser
from src.deps.get_llm import get_llm

logger = logging.getLogger(__name__)

SECURITY_SYNTHESIS_PROMPT = """You are a Security Synthesis Agent. Analyze the results from two specialized security agents for {app_deployment_name} (project_id: {project_id}).

## Runtime Security Agent
{runtime_analysis}

## Config Security Agent
{config_analysis}

Correlate the findings and determine the root cause of the security threat.
Decide the appropriate action level:
- AUTO: Low blast radius, safe to execute automatically.
- ESCALATE: Higher risk, but can be automated if evidence count is high.
- APPROVE: High risk, always requires manual approval.

Determine the trigger source (runtime/config/image).

중요: 아래 JSON 형식만 반환하세요. 반드시 한국어로 작성하세요.

{{
  "result": "통합 보안 위협 분석 요약",
  "trigger_source": "runtime/config/image",
  "action_level": "auto/escalate/approve"
}}"""

class SecurityAnalysisImpl(SecurityAnalysis):
    def __init__(
        self,
        runtime_agent: RuntimeSecurityAgent,
        config_agent: ConfigSecurityAgent,
        llm: LLM = None,
    ):
        self._runtime_agent = runtime_agent
        self._config_agent = config_agent
        self._llm = llm or get_llm(template=SECURITY_SYNTHESIS_PROMPT)
        self._parser = SecuritySynthesisOutputParser()

    async def analyze(
        self,
        project_id: int,
        app_deployment_name: str,
    ) -> SecurityAnalysisResult:
        logger.info(f"[SecurityAnalysis] Starting security analysis for {app_deployment_name}")
        
        runtime_result, config_result = await asyncio.gather(
            self._runtime_agent.analyze(project_id, app_deployment_name),
            self._config_agent.analyze(project_id, app_deployment_name),
        )
        
        response = await self._llm.chat(
            variables=[
                app_deployment_name,
                project_id,
                runtime_result.analysis,
                config_result.analysis,
            ],
        )
        
        result_text, trigger_source, action_level = self._parser.parse(response)
        
        return SecurityAnalysisResult(
            result=result_text,
            trigger_source=trigger_source,
            evidence_count=runtime_result.evidence_count,
            action_level=ActionLevel(action_level),
            runtime=runtime_result,
            config=config_result,
        )
