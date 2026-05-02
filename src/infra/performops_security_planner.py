import asyncio
import json
import logging
from typing import List, Optional

from src.core.llm import LLM
from src.core.output_parser import SecurityPlanOutputParser
from src.core.performops.model import (
    SecurityAnalysisResult,
    SecurityPlan,
    SecurityAction,
    ActionLevel,
)
from src.core.performops.planner import SecurityPlanner
from src.core.user_action_store import UserActionStore
from src.deps.get_llm import get_llm
from src.infra.llm.nova import NovaLLM, build_select_api_schema

logger = logging.getLogger(__name__)

SECURITY_PLAN_PROMPT = """Analyze the security analysis result for {app_deployment_name} (project_id: {project_id}).

## Security Analysis Result
{result}

## Runtime Security Result
{runtime_analysis}

## Config Security Result
{config_analysis}

## Available Resource Manager APIs (실행 가능한 조치만 계획하세요)
{user_actions}

Plan security actions to mitigate the threats.
- Available APIs 목록에 대응되는 조치만 포함하세요. API로 실행할 수 없는 조치는 제외하세요.
- Assign an appropriate action level:
  - AUTO: Safe to execute immediately (e.g., read-only operations, low impact).
  - ESCALATE: Automated if evidence count >= 3 (e.g., restart, temporary block).
  - APPROVE: Requires manual approval (e.g., permanent block, network isolation).

중요: 아래 JSON 형식만 반환하세요. 반드시 한국어로 작성하세요.

{{
  "actions": [
    {{
      "action": "조치 내용",
      "reason": "조치 이유",
      "level": "auto/escalate/approve"
    }}
  ]
}}"""

SECURITY_REFINEMENT_PROMPT = """Analyze the security analysis result for {app_deployment_name} (project_id: {project_id}).

## Security Analysis Result
{result}

## Runtime Security Result
{runtime_analysis}

## Config Security Result
{config_analysis}

## Available Resource Manager APIs (실행 가능한 조치만 계획하세요)
{user_actions}

Plan security actions to mitigate the threats.
- Available APIs 목록에 대응되는 조치만 포함하세요. API로 실행할 수 없는 조치는 제외하세요.
- Assign an appropriate action level:
  - AUTO: Safe to execute immediately (e.g., read-only operations, low impact).
  - ESCALATE: Automated if evidence count >= 3 (e.g., restart, temporary block).
  - APPROVE: Requires manual approval (e.g., permanent block, network isolation).

## 이전 플랜의 문제점 (반드시 반영)
{feedback}

중요: 아래 JSON 형식만 반환하세요. 반드시 한국어로 작성하세요.

{{
  "actions": [
    {{
      "action": "조치 내용",
      "reason": "조치 이유",
      "level": "auto/escalate/approve"
    }}
  ]
}}"""

class SecurityPlannerImpl(SecurityPlanner):
    def __init__(
        self,
        abstract_llm: Optional[LLM] = None,
        abstract_refinement_llm: Optional[LLM] = None,
        tool_select_nova: Optional[NovaLLM] = None,
    ):
        self._abstract_llm = abstract_llm or get_llm(template=SECURITY_PLAN_PROMPT)
        self._abstract_refinement_llm = abstract_refinement_llm or get_llm(
            template=SECURITY_REFINEMENT_PROMPT
        )
        self._tool_select_nova = tool_select_nova or NovaLLM()
        self._parser = SecurityPlanOutputParser()

    async def plan(
        self,
        project_id: int,
        app_deployment_name: str,
        security_analysis_result: SecurityAnalysisResult,
        feedback: Optional[str] = None,
    ) -> SecurityPlan:
        await self._ensure_user_actions()
        user_actions_json = self._build_user_actions_json()
        
        base_variables = [
            app_deployment_name,
            project_id,
            security_analysis_result.result,
            security_analysis_result.runtime.analysis,
            security_analysis_result.config.analysis,
            user_actions_json,
        ]

        if feedback:
            response = await self._abstract_refinement_llm.chat(
                variables=[*base_variables, feedback],
            )
        else:
            response = await self._abstract_llm.chat(variables=base_variables)
            
        initial_plan = self._parser.parse(response)

        user_actions = UserActionStore.get()
        tool_schema = build_select_api_schema(user_actions)
        api_list = "\n".join(
            f"{i}. {a.method} {a.path} — {a.summary}"
            for i, a in enumerate(user_actions)
        )

        tool_results = await asyncio.gather(
            *[
                self._tool_select_nova.call_with_tool(
                    (
                        "You are a Security administrator.\n"
                        "Select the best Resource Manager API for the security action below "
                        "by calling select_api with its index number.\n\n"
                        f"Action: {action.action}\n"
                        f"Reason: {action.reason}\n\n"
                        "Available APIs:\n"
                        f"{api_list}\n\n"
                        "Call select_api with the index (integer) of the best API "
                        "and fill in the body with appropriate values."
                    ),
                    tool_schema,
                )
                for action in initial_plan.actions
            ]
        )

        for action, tool_result in zip(initial_plan.actions, tool_results):
            resolved = self._resolve_tool_result(tool_result, user_actions)
            if resolved:
                action.http_method = resolved["method"]
                action.http_path = resolved["path"]
                action.http_body = json.dumps(resolved.get("body") or {}, ensure_ascii=False)

        return initial_plan

    @staticmethod
    def _resolve_tool_result(result: dict | None, user_actions) -> dict | None:
        if result is None:
            return None
        idx = result.get("index")
        if idx is None or not isinstance(idx, int) or not (0 <= idx < len(user_actions)):
            logger.warning("[SecurityPlanner] 유효하지 않은 index: %s (총 %d개)", idx, len(user_actions))
            return None
        selected = user_actions[idx]
        return {
            "method": selected.method,
            "path": selected.path,
            "body": result.get("body") or {},
        }

    async def _ensure_user_actions(self) -> None:
        if UserActionStore.get():
            return
        from src.infra.client.apidog_client import ApidogClient
        actions = await ApidogClient().fetch_user_actions()
        UserActionStore.set(actions)

    @staticmethod
    def _build_user_actions_json() -> str:
        return json.dumps(
            [
                {"method": a.method, "path": a.path, "summary": a.summary}
                for a in UserActionStore.get()
                if a.method.upper() not in ("GET", "HEAD", "OPTIONS")
            ],
            ensure_ascii=False,
            indent=2,
        )


class ImmediatePlanner(SecurityPlannerImpl):
    """즉시 위협 완화 중심"""
    pass

class StructuralPlanner(SecurityPlannerImpl):
    """보안 구조 개선 중심"""
    pass
