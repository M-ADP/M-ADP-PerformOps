from src.common.config.resource_manager import ResourceManagerConfig
from src.core.performops.agents import ApplicationAgent, InfrastructureAgent, TrafficAgent
from src.core.performops.analysis import PerformOpsAnalysis, SecurityAnalysis
from src.core.performops.core import PerformOpsCore
from src.core.performops.judge import PerformOpsJudge
from src.core.performops.planner import PerformOpsPlanner, SecurityPlanner
from src.core.performops.summarizer import PerformOpsSummarizer
from src.core.performops.validator import PerformOpsValidator, SecurityValidator
from src.infra.client.http_requester import HttpRequester
from src.infra.client.monitoring_metrics_analyzer import MonitoringMetricsAnalyzer
from src.infra.client.resource_manager_security_analyzer import ResourceManagerSecurityAnalyzer
from src.infra.client.resource_manager_workload_state_analyzer import (
    ResourceManagerWorkLoadStateAnalyzer,
)
from src.infra.performops_analysis import PerformOpsAnalysisImpl
from src.infra.performops_application_agent import ApplicationAgentImpl
from src.infra.performops_infrastructure_agent import InfrastructureAgentImpl
from src.infra.performops_judge import PerformOpsJudgeImpl
from src.infra.performops_planner import ReactivePlanner, ProactivePlanner
from src.infra.performops_summarizer import PerformOpsSummarizerImpl
from src.infra.performops_traffic_agent import TrafficAgentImpl
from src.infra.performops_validator import PerformOpsValidatorImpl
from src.infra.performops_runtime_agent import RuntimeSecurityAgentImpl
from src.infra.performops_config_agent import ConfigSecurityAgentImpl
from src.infra.performops_security_analysis import SecurityAnalysisImpl
from src.infra.performops_security_planner import SecurityPlannerImpl
from src.infra.performops_security_validator import SecurityValidatorImpl

_performops_core: PerformOpsCore | None = None


async def get_performops_core() -> PerformOpsCore:
    global _performops_core
    if _performops_core is None:
        _performops_core = await _build_performops_core()
    return _performops_core


async def _build_performops_core() -> PerformOpsCore:
    requester = HttpRequester()
    workload_state_analyzer = ResourceManagerWorkLoadStateAnalyzer(requester=requester)
    metrics_analyzer = MonitoringMetricsAnalyzer(
        requester=requester, workload_state_analyzer=workload_state_analyzer
    )
    security_analyzer = ResourceManagerSecurityAnalyzer(requester=requester)

    return PerformOpsCore(
        analysis=PerformOpsAnalysisImpl(
            infrastructure_agent=InfrastructureAgentImpl(
                metrics_analyzer=metrics_analyzer,
                workload_state_analyzer=workload_state_analyzer,
            ),
            application_agent=ApplicationAgentImpl(
                workload_state_analyzer=workload_state_analyzer,
            ),
            traffic_agent=TrafficAgentImpl(
                metrics_analyzer=metrics_analyzer,
            ),
        ),
        reactive_planner=ReactivePlanner(),
        proactive_planner=ProactivePlanner(),
        judge=PerformOpsJudgeImpl(),
        summarizer=PerformOpsSummarizerImpl(),
        validator=PerformOpsValidatorImpl(),
        security_analysis=SecurityAnalysisImpl(
            runtime_agent=RuntimeSecurityAgentImpl(security_analyzer=security_analyzer),
            config_agent=ConfigSecurityAgentImpl(security_analyzer=security_analyzer),
        ),
        security_planner=SecurityPlannerImpl(),
        security_validator=SecurityValidatorImpl(),
        requester=requester,
        resource_manager_base_url=ResourceManagerConfig.URL,
    )


async def get_performops_analysis() -> PerformOpsAnalysis:
    requester = HttpRequester()
    workload_state_analyzer = ResourceManagerWorkLoadStateAnalyzer(requester=requester)
    metrics_analyzer = MonitoringMetricsAnalyzer(
        requester=requester, workload_state_analyzer=workload_state_analyzer
    )

    return PerformOpsAnalysisImpl(
        infrastructure_agent=InfrastructureAgentImpl(
            metrics_analyzer=metrics_analyzer,
            workload_state_analyzer=workload_state_analyzer,
        ),
        application_agent=ApplicationAgentImpl(
            workload_state_analyzer=workload_state_analyzer,
        ),
        traffic_agent=TrafficAgentImpl(
            metrics_analyzer=metrics_analyzer,
        ),
    )


async def get_security_analysis() -> SecurityAnalysis:
    requester = HttpRequester()
    security_analyzer = ResourceManagerSecurityAnalyzer(requester=requester)

    return SecurityAnalysisImpl(
        runtime_agent=RuntimeSecurityAgentImpl(security_analyzer=security_analyzer),
        config_agent=ConfigSecurityAgentImpl(security_analyzer=security_analyzer),
    )


async def get_security_planner() -> SecurityPlanner:
    return SecurityPlannerImpl()


async def get_security_validator() -> SecurityValidator:
    return SecurityValidatorImpl()


async def get_infrastructure_agent() -> InfrastructureAgent:
    requester = HttpRequester()
    workload_state_analyzer = ResourceManagerWorkLoadStateAnalyzer(requester=requester)
    return InfrastructureAgentImpl(
        metrics_analyzer=MonitoringMetricsAnalyzer(
            requester=requester, workload_state_analyzer=workload_state_analyzer
        ),
        workload_state_analyzer=workload_state_analyzer,
    )


async def get_application_agent() -> ApplicationAgent:
    requester = HttpRequester()
    return ApplicationAgentImpl(
        workload_state_analyzer=ResourceManagerWorkLoadStateAnalyzer(requester=requester),
    )


async def get_traffic_agent() -> TrafficAgent:
    requester = HttpRequester()
    workload_state_analyzer = ResourceManagerWorkLoadStateAnalyzer(requester=requester)
    return TrafficAgentImpl(
        metrics_analyzer=MonitoringMetricsAnalyzer(
            requester=requester, workload_state_analyzer=workload_state_analyzer
        ),
    )


async def get_reactive_planner() -> PerformOpsPlanner:
    return ReactivePlanner()


async def get_proactive_planner() -> PerformOpsPlanner:
    return ProactivePlanner()


async def get_performops_judge() -> PerformOpsJudge:
    return PerformOpsJudgeImpl()


async def get_performops_summarizer() -> PerformOpsSummarizer:
    return PerformOpsSummarizerImpl()


async def get_performops_validator() -> PerformOpsValidator:
    return PerformOpsValidatorImpl()
