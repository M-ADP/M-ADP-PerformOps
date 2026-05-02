import asyncio
import logging
from typing import List, Optional

from src.core.llm import LLM
from src.core.output_parser import AbstractPlanOutputParser, PlanOutputParser
from src.core.performops.model import (
    AbstractPlan,
    PerformOpsAnalysisResult,
    PerformOpsPlan,
)
from src.core.performops.planner import PerformOpsPlanner
from src.core.user_action_store import UserActionStore
from src.deps.get_llm import get_llm
from src.infra.llm.nova import NovaLLM, build_select_api_schema

_logger = logging.getLogger(__name__)

# ── Reactive: Immediate symptom mitigation ────────────────────────────────────────────
REACTIVE_PLAN_PROMPT = """Below is the performance issue analysis result.

## Analysis Result
{result}

## Resource Status
- Project Resource: {project_resource}
- App Deployment Resource: {app_deployment_resource}
- Deployment Status: {deployment_status}
- Pod Log: {pod_log}
- Traffic: {traffic}
- Latency: {latency}

당신은 Kubernetes 클러스터 관리자입니다. 당신의 역할은 **즉시 장애를 중단시키는 것**입니다.

지금 당장 현재 증상(OOMKill, 트래픽 급증, 높은 지연시간)을 억제하는 데 집중하세요.
- 리소스(CPU/Memory 제한, 레플리카 수)를 넉넉하게 증가시키세요.
- 정밀한 설정보다 빠른 안정화를 우선시하세요.
- 목표는 증상 제거이며, 근본 원인 분석이 아닙니다.

중요: 아래 JSON 형식만 반환하세요. 설명이나 추가 텍스트 없이 반드시 한국어로 작성하세요.

{{
  "plans": [
    {{
      "action": "조치 내용",
      "reason": "이 조치가 필요한 이유"
    }}
  ]
}}"""

REACTIVE_PLAN_REFINEMENT_PROMPT = """Below is the performance issue analysis result.

## Analysis Result
{result}

## Resource Status
- Project Resource: {project_resource}
- App Deployment Resource: {app_deployment_resource}
- Deployment Status: {deployment_status}
- Pod Log: {pod_log}
- Traffic: {traffic}
- Latency: {latency}

당신은 Kubernetes 클러스터 관리자입니다. 당신의 역할은 **즉시 장애를 중단시키는 것**입니다.

지금 당장 현재 증상(OOMKill, 트래픽 급증, 높은 지연시간)을 억제하는 데 집중하세요.
- 리소스(CPU/Memory 제한, 레플리카 수)를 넉넉하게 증가시키세요.
- 정밀한 설정보다 빠른 안정화를 우선시하세요.
- 목표는 증상 제거이며, 근본 원인 분석이 아닙니다.

## 이전 플랜의 문제점 (반드시 반영)
{feedback}

중요: 아래 JSON 형식만 반환하세요. 설명이나 추가 텍스트 없이 반드시 한국어로 작성하세요.

{{
  "plans": [
    {{
      "action": "조치 내용",
      "reason": "이 조치가 필요한 이유"
    }}
  ]
}}"""

# ── Proactive: Root cause elimination ───────────────────────────────────────────
PROACTIVE_PLAN_PROMPT = """Below is the performance issue analysis result.

## Analysis Result
{result}

## Resource Status
- Project Resource: {project_resource}
- App Deployment Resource: {app_deployment_resource}
- Deployment Status: {deployment_status}
- Pod Log: {pod_log}
- Traffic: {traffic}
- Latency: {latency}

당신은 Kubernetes 클러스터 관리자입니다. 당신의 역할은 **재발 방지를 위해 시스템 구조를 개선하는 것**입니다.

근본 원인(잘못된 request/limit 비율, HPA 미설정, 미조정 리소스 쿼터)을 찾아 해결하세요.
- 단순 리소스 증가보다 설정 비율 조정 및 자동화 정책을 우선시하세요.
- 장기적인 시스템 안정성과 효율성을 목표로 하세요.
- 목표는 재발 방지이며, 즉각적인 증상 억제가 아닙니다.

중요: 아래 JSON 형식만 반환하세요. 설명이나 추가 텍스트 없이 반드시 한국어로 작성하세요.

{{
  "plans": [
    {{
      "action": "조치 내용",
      "reason": "이 조치가 필요한 이유"
    }}
  ]
}}"""

PROACTIVE_PLAN_REFINEMENT_PROMPT = """Below is the performance issue analysis result.

## Analysis Result
{result}

## Resource Status
- Project Resource: {project_resource}
- App Deployment Resource: {app_deployment_resource}
- Deployment Status: {deployment_status}
- Pod Log: {pod_log}
- Traffic: {traffic}
- Latency: {latency}

당신은 Kubernetes 클러스터 관리자입니다. 당신의 역할은 **재발 방지를 위해 시스템 구조를 개선하는 것**입니다.

근본 원인(잘못된 request/limit 비율, HPA 미설정, 미조정 리소스 쿼터)을 찾아 해결하세요.
- 단순 리소스 증가보다 설정 비율 조정 및 자동화 정책을 우선시하세요.
- 장기적인 시스템 안정성과 효율성을 목표로 하세요.
- 목표는 재발 방지이며, 즉각적인 증상 억제가 아닙니다.

## 이전 플랜의 문제점 (반드시 반영)
{feedback}

중요: 아래 JSON 형식만 반환하세요. 설명이나 추가 텍스트 없이 반드시 한국어로 작성하세요.

{{
  "plans": [
    {{
      "action": "조치 내용",
      "reason": "이 조치가 필요한 이유"
    }}
  ]
}}"""


class BasePerformOpsPlanner(PerformOpsPlanner):
    """
    두 관점 Planner의 공통 로직.
    서브클래스는 PLAN_PROMPT / REFINEMENT_PROMPT 클래스 변수만 정의한다.
    """

    PLAN_PROMPT: str = ""
    REFINEMENT_PROMPT: str = ""

    def __init__(
        self,
        abstract_llm: Optional[LLM] = None,
        abstract_refinement_llm: Optional[LLM] = None,
        tool_select_nova: Optional[NovaLLM] = None,
    ):
        self._abstract_llm = abstract_llm or get_llm(template=self.PLAN_PROMPT)
        self._abstract_refinement_llm = abstract_refinement_llm or get_llm(
            template=self.REFINEMENT_PROMPT
        )
        self._tool_select_nova = tool_select_nova or NovaLLM()
        self._abstract_parser = AbstractPlanOutputParser()
        self._plan_parser = PlanOutputParser()

    async def plan(
        self,
        analysis_result: PerformOpsAnalysisResult,
        feedback: Optional[str] = None,
    ) -> PerformOpsPlan:
        await self._ensure_user_actions()
        user_actions = [
            a for a in UserActionStore.get()
            if a.method.upper() not in ("GET", "HEAD", "OPTIONS")
        ]
        tool_schema = build_select_api_schema(user_actions)
        api_list = self._build_api_list(user_actions)
        abstract_plans = await self._generate_abstract_plans(analysis_result, feedback)

        tool_results = await asyncio.gather(
            *[
                self._tool_select_nova.call_with_tool(
                    self._build_tool_prompt(p.action, p.reason, api_list), tool_schema
                )
                for p in abstract_plans
            ]
        )

        resolved = [
            self._resolve_tool_result(r, user_actions) for r in tool_results
        ]
        return self._plan_parser.parse_with_tools(abstract_plans, resolved)

    @staticmethod
    def _build_api_list(user_actions) -> str:
        return "\n".join(
            f"{i}. {a.method} {a.path} — {a.summary}"
            for i, a in enumerate(user_actions)
        )

    @staticmethod
    def _build_tool_prompt(action: str, reason: str, api_list: str) -> str:
        return (
            "You are a Kubernetes administrator.\n"
            "Select the best Resource Manager API for the action below "
            "by calling select_api with its index number.\n\n"
            f"Action: {action}\n"
            f"Reason: {reason}\n\n"
            "Available APIs:\n"
            f"{api_list}\n\n"
            "Call select_api with the index (integer) of the best API "
            "and fill in the body with appropriate values."
        )

    @staticmethod
    def _resolve_tool_result(result: dict | None, user_actions) -> dict | None:
        if result is None:
            return None
        idx = result.get("index")
        if idx is None or not isinstance(idx, int) or not (0 <= idx < len(user_actions)):
            _logger.warning("[Planner] 유효하지 않은 index: %s (총 %d개)", idx, len(user_actions))
            return None
        selected = user_actions[idx]
        return {
            "method": selected.method,
            "path": selected.path,
            "body": result.get("body") or {},
        }

    async def _generate_abstract_plans(
        self,
        analysis_result: PerformOpsAnalysisResult,
        feedback: Optional[str],
    ) -> List[AbstractPlan]:
        base_variables = [
            analysis_result.result,
            analysis_result.resource.project_resource,
            analysis_result.resource.app_deployment_resource,
            analysis_result.resource.deployment_status,
            analysis_result.resource.pod_log,
            analysis_result.resource.traffic,
            analysis_result.resource.latency,
        ]

        if feedback:
            response = await self._abstract_refinement_llm.chat(
                variables=[*base_variables, feedback],
            )
        else:
            response = await self._abstract_llm.chat(variables=base_variables)

        return self._abstract_parser.parse(response)

    async def _ensure_user_actions(self) -> None:
        if UserActionStore.get():
            return
        from src.infra.client.apidog_client import ApidogClient
        _logger.warning("[Planner] UserActionStore empty — reloading from Apidog")
        actions = await ApidogClient().fetch_user_actions()
        if not actions:
            raise RuntimeError("[Planner] Apidog reload 실패 — UserAction 없음")
        UserActionStore.set(actions)
        _logger.info(f"[Planner] UserActionStore reloaded: {len(actions)} actions")


class ReactivePlanner(BasePerformOpsPlanner):
    """
    증상 즉시 제거 관점.
    OOMKill, 트래픽 폭증, 높은 지연시간 등 현재 발생 중인 장애 신호를
    빠르게 억제하는 데 집중한다. (스케일아웃, limit 증설 위주)
    """

    PLAN_PROMPT = REACTIVE_PLAN_PROMPT
    REFINEMENT_PROMPT = REACTIVE_PLAN_REFINEMENT_PROMPT


class ProactivePlanner(BasePerformOpsPlanner):
    """
    근본 원인 제거 관점.
    request/limit 비율 재조정, HPA 튜닝 등 구조적 원인을 해결해
    동일 장애가 재발하지 않도록 한다.
    """

    PLAN_PROMPT = PROACTIVE_PLAN_PROMPT
    REFINEMENT_PROMPT = PROACTIVE_PLAN_REFINEMENT_PROMPT
