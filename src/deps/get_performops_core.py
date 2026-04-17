from fastapi import Header

from src.core.performops.agents import ApplicationAgent, InfrastructureAgent, TrafficAgent
from src.core.performops.analysis import PerformOpsAnalysis
from src.core.performops.core import PerformOpsCore
from src.core.performops.judge import PerformOpsJudge
from src.core.performops.planner import PerformOpsPlanner
from src.core.performops.summarizer import PerformOpsSummarizer
from src.core.performops.validator import PerformOpsValidator
from src.infra.client.http_requester import HttpRequester
from src.infra.client.monitoring_metrics_analyzer import MonitoringMetricsAnalyzer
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


async def get_performops_core(x_user_id: int = Header(...)) -> PerformOpsCore:
    analysis = await get_performops_analysis(x_user_id=x_user_id)
    reactive_planner = await get_reactive_planner()
    proactive_planner = await get_proactive_planner()
    judge = await get_performops_judge()
    summarizer = await get_performops_summarizer()
    validator = await get_performops_validator()

    return PerformOpsCore(
        analysis=analysis,
        reactive_planner=reactive_planner,
        proactive_planner=proactive_planner,
        judge=judge,
        summarizer=summarizer,
        validator=validator,
    )


async def get_performops_analysis(x_user_id: int = Header(...)) -> PerformOpsAnalysis:
    requester = HttpRequester()
    workload_state_analyzer = ResourceManagerWorkLoadStateAnalyzer(requester=requester)
    metrics_analyzer = MonitoringMetricsAnalyzer(
        requester=requester, user_id=x_user_id, workload_state_analyzer=workload_state_analyzer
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


async def get_infrastructure_agent(x_user_id: int = Header(...)) -> InfrastructureAgent:
    requester = HttpRequester()
    workload_state_analyzer = ResourceManagerWorkLoadStateAnalyzer(requester=requester)
    return InfrastructureAgentImpl(
        metrics_analyzer=MonitoringMetricsAnalyzer(
            requester=requester, user_id=x_user_id, workload_state_analyzer=workload_state_analyzer
        ),
        workload_state_analyzer=workload_state_analyzer,
    )


async def get_application_agent() -> ApplicationAgent:
    requester = HttpRequester()
    return ApplicationAgentImpl(
        workload_state_analyzer=ResourceManagerWorkLoadStateAnalyzer(requester=requester),
    )


async def get_traffic_agent(x_user_id: int = Header(...)) -> TrafficAgent:
    requester = HttpRequester()
    workload_state_analyzer = ResourceManagerWorkLoadStateAnalyzer(requester=requester)
    return TrafficAgentImpl(
        metrics_analyzer=MonitoringMetricsAnalyzer(
            requester=requester, user_id=x_user_id, workload_state_analyzer=workload_state_analyzer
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
