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

logger = logging.getLogger(__name__)

SECURITY_TOOL_SELECT_PROMPT = """You are a Security Administrator.
Select the appropriate Resource Manager API to execute the following security action.

## Action
- Content: {action}
- Reason: {reason}

## Available Resource Manager APIs
{user_actions}

Select ONE most appropriate API from the list above and create the request body in JSON format.
Keep path variables like {{project-id}}, {{name}} as is.
If no appropriate API exists, return null.

IMPORTANT: Return ONLY the JSON format below. No explanations, no additional text.

{{
  "method": "PATCH",
  "path": "/apps/{{project-id}}/{{name}}/security",
  "body": {{"runAsNonRoot": true, "allowPrivilegeEscalation": false}}
}}

Or if no matching API:

null"""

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
        tool_select_llm: Optional[LLM] = None,
    ):
        self._abstract_llm = abstract_llm or get_llm(template=SECURITY_PLAN_PROMPT)
        self._abstract_refinement_llm = abstract_refinement_llm or get_llm(
            template=SECURITY_REFINEMENT_PROMPT
        )
        self._tool_select_llm = tool_select_llm or get_llm(template=SECURITY_TOOL_SELECT_PROMPT)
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

        tool_responses = await asyncio.gather(
            *[
                self._tool_select_llm.chat(
                    variables=[action.action, action.reason, user_actions_json]
                )
                for action in initial_plan.actions
            ]
        )

        for action, tool_resp in zip(initial_plan.actions, tool_responses):
            tool = self._parse_tool_response(tool_resp)
            if tool:
                action.http_method = tool["method"]
                action.http_path = tool["path"]
                action.http_body = json.dumps(tool.get("body") or {}, ensure_ascii=False)

        return initial_plan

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
            ],
            ensure_ascii=False,
            indent=2,
        )

    def _parse_tool_response(self, response: str) -> dict | None:
        import re
        cleaned = re.sub(r"^```(?:json)?\s*", "", response.strip(), flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned.strip())
        if cleaned.lower() == "null":
            return None
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            return None

class ImmediatePlanner(SecurityPlannerImpl):
    """즉시 위협 완화 중심"""
    pass

class StructuralPlanner(SecurityPlannerImpl):
    """보안 구조 개선 중심"""
    pass
