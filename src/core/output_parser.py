import json
import logging
import re
from abc import ABC, abstractmethod
from typing import Generic, List, TypeVar

logger = logging.getLogger(__name__)

from src.common.exceptions import OutputParseError
from src.core.performops.model import (
    AbstractPlan,
    ActionLevel,
    ApplicationAgentResult,
    ConfigSecurityAgentResult,
    ConfigViolation,
    InfrastructureAgentResult,
    JudgeResult,
    PerformOpsAnalysisResult,
    PerformOpsAnalysisResource,
    PerformOpsPlan,
    PerformOpsSummary,
    PerformOpsSeverity,
    PlanAction,
    PlannerType,
    RuntimeSecurityAgentResult,
    SecurityAction,
    SecurityEvent,
    SecurityPlan,
    SecurityRuleCheckResult,
    SecurityValidationResult,
    TrackingMetric,
    TrafficAgentResult,
    UserAction,
    ValidationResult,
    RuleCheckResult,
)

T = TypeVar("T")


class OutputParser(ABC, Generic[T]):
    @abstractmethod
    def parse(self, response: str) -> T:
        raise NotImplementedError

    def _extract_json(self, response: str):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", response.strip(), flags=re.IGNORECASE)
        cleaned = cleaned.strip()

        cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", cleaned)

        try:
            return json.loads(cleaned, strict=False)
        except json.JSONDecodeError:
            pass

        try:
            obj, _ = json.JSONDecoder().raw_decode(cleaned)
            return obj
        except json.JSONDecodeError:
            pass

        match = re.search(r"\{[\s\S]*\}", cleaned)
        if match:
            try:
                return json.loads(match.group(), strict=False)
            except json.JSONDecodeError:
                pass

        repaired = self._repair_json(cleaned)
        if repaired is not None:
            return repaired

        logger.error(
            "[OutputParser] JSON parse failed. response=%r", response
        )
        raise OutputParseError(response)

    @staticmethod
    def _repair_json(text: str) -> dict | list | None:
        try:
            import re as _re
            fixed = text

            def _fix_unquoted_value(m):
                val = m.group(2).strip()
                if val.startswith('"'):
                    return m.group(0)
                if val.endswith('"'):
                    val = val[:-1]
                return f'"{m.group(1)}": "{val.rstrip()}"{m.group(3)}'

            fixed = _re.sub(
                r'"(action|reason|level|summary|severity|selected|approved|feedback|result|trigger_source|action_level|analysis)"\s*:\s*(.*?)([,\}\]])',
                _fix_unquoted_value,
                fixed,
            )
            fixed = _re.sub(r',(\s*[}\]])', r'\1', fixed)
            return json.loads(fixed, strict=False)
        except (json.JSONDecodeError, Exception):
            return None


class InfrastructureAgentOutputParser(OutputParser[InfrastructureAgentResult]):
    def parse(self, response: str) -> InfrastructureAgentResult:
        parsed = self._extract_json(response)
        return InfrastructureAgentResult(
            project_resource=TrackingMetric(**parsed["project_resource"]),
            app_deployment_resource=TrackingMetric(**parsed["app_deployment_resource"]),
            analysis=parsed["analysis"],
        )


class ApplicationAgentOutputParser(OutputParser[ApplicationAgentResult]):
    def parse(self, response: str) -> ApplicationAgentResult:
        parsed = self._extract_json(response)
        return ApplicationAgentResult(
            deployment_status=TrackingMetric(**parsed["deployment_status"]),
            pod_log=TrackingMetric(**parsed["pod_log"]),
            analysis=parsed["analysis"],
        )


class TrafficAgentOutputParser(OutputParser[TrafficAgentResult]):
    def parse(self, response: str) -> TrafficAgentResult:
        parsed = self._extract_json(response)
        return TrafficAgentResult(
            traffic=TrackingMetric(**parsed["traffic"]),
            latency=TrackingMetric(**parsed["latency"]),
            analysis=parsed["analysis"],
        )


class SynthesisOutputParser(OutputParser[str]):
    def parse(self, response: str) -> str:
        parsed = self._extract_json(response)
        return str(parsed["result"])


class AnalysisResultOutputParser(OutputParser[PerformOpsAnalysisResult]):
    def parse(self, response: str) -> PerformOpsAnalysisResult:
        parsed = self._extract_json(response)
        return PerformOpsAnalysisResult(
            result=parsed["result"],
            resource=PerformOpsAnalysisResource(
                project_resource=TrackingMetric(**parsed["project_resource"]),
                app_deployment_resource=TrackingMetric(
                    **parsed["app_deployment_resource"]
                ),
                deployment_status=TrackingMetric(**parsed["deployment_status"]),
                pod_log=TrackingMetric(**parsed["pod_log"]),
                traffic=TrackingMetric(**parsed["traffic"]),
                latency=TrackingMetric(**parsed["latency"]),
            ),
        )


class AbstractPlanOutputParser(OutputParser[List[AbstractPlan]]):
    """1단계: 자연어 조치 목록 파싱"""

    def parse(self, response: str) -> List[AbstractPlan]:
        parsed = self._extract_json(response)
        return [
            AbstractPlan(action=p["action"], reason=p["reason"])
            for p in parsed["plans"]
        ]


class PlanOutputParser(OutputParser[PerformOpsPlan]):
    """2단계: AbstractPlan 목록 + tool_select 응답들을 합쳐 최종 PerformOpsPlan 생성"""

    def parse(self, response: str) -> PerformOpsPlan:
        # 단독 호출용 (하위 호환)
        parsed = self._extract_json(response)
        actions = []
        for a in parsed["actions"]:
            raw_ua = a.get("user_action")
            user_action = UserAction(**raw_ua) if raw_ua else None
            actions.append(
                PlanAction(
                    action=a["action"],
                    reason=a["reason"],
                    http_method=a.get("http_method", ""),
                    http_path=a.get("http_path", ""),
                    http_body=a.get("http_body", ""),
                    user_action=user_action,
                )
            )
        return PerformOpsPlan(actions=actions)

    def parse_with_tools(
        self,
        abstract_plans: List[AbstractPlan],
        tool_responses: List[str],
    ) -> PerformOpsPlan:
        """1단계 추상 플랜 + 2단계 tool select 응답을 결합"""
        actions = []
        for plan, tool_resp in zip(abstract_plans, tool_responses):
            tool = self._parse_tool_response(tool_resp)
            if tool is None:
                logger.info(
                    f"[PlanOutputParser] Apidog에 대응 API 없음 — action 제외: {plan.action!r}"
                )
                continue
            actions.append(
                PlanAction(
                    action=plan.action,
                    reason=plan.reason,
                    http_method=tool["method"],
                    http_path=tool["path"],
                    http_body=json.dumps(
                        tool.get("body") or {}, ensure_ascii=False
                    ),
                    user_action=UserAction(
                        method=tool["method"],
                        path=tool["path"],
                        summary=plan.action,
                    ),
                )
            )
        return PerformOpsPlan(actions=actions)

    def _parse_tool_response(self, response: str) -> dict | None:
        cleaned = re.sub(r"^```(?:json)?\s*", "", response.strip(), flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned.strip())
        if cleaned.lower() == "null":
            return None
        try:
            parsed = json.loads(cleaned)
            return parsed if parsed else None
        except json.JSONDecodeError:
            logger.warning(
                f"[PlanOutputParser] tool select 파싱 실패, 건너뜀. response={response!r}"
            )
            return None


class SummaryOutputParser(OutputParser[PerformOpsSummary]):
    def parse(self, response: str) -> PerformOpsSummary:
        parsed = self._extract_json(response)
        return PerformOpsSummary(
            summary=parsed["summary"],
            severity=PerformOpsSeverity(parsed["severity"]),
        )


class JudgeOutputParser(OutputParser[JudgeResult]):
    """
    Judge LLM 응답 파서.
    LLM은 아래 형식의 JSON을 반환해야 한다:
      {"selected": "reactive" | "proactive", "reason": "..."}
    """

    def parse(self, response: str) -> JudgeResult:
        parsed = self._extract_json(response)
        return JudgeResult(
            selected=PlannerType(parsed["selected"]),
            reason=str(parsed["reason"]),
        )


class ValidatorOutputParser(OutputParser[tuple[bool, str]]):
    """
    LLM-as-Judge 응답 파서.
    LLM은 아래 형식의 JSON을 반환해야 한다:
      {"approved": true, "feedback": "..."}
    """

    def parse(self, response: str) -> tuple[bool, str]:
        parsed = self._extract_json(response)
        approved: bool = bool(parsed.get("approved", False))
        feedback: str = str(parsed.get("feedback", ""))
        return approved, feedback


# ── Security 도메인 파서 ─────────────────────────────────────────────────────

class RuntimeSecurityAgentOutputParser(OutputParser[RuntimeSecurityAgentResult]):
    def parse(self, response: str) -> RuntimeSecurityAgentResult:
        parsed = self._extract_json(response)
        events = [
            SecurityEvent(
                event_type=e["event_type"],
                pod_name=e["pod_name"],
                namespace=e["namespace"],
                count=int(e["count"] or 0),
            )
            for e in parsed.get("events", [])
        ]
        return RuntimeSecurityAgentResult(
            events=events,
            evidence_count=int(parsed.get("evidence_count", 0)),
            threat_detected=bool(parsed.get("threat_detected", False)),
            analysis=str(parsed.get("analysis", "")),
        )


class ConfigSecurityAgentOutputParser(OutputParser[ConfigSecurityAgentResult]):
    def parse(self, response: str) -> ConfigSecurityAgentResult:
        parsed = self._extract_json(response)
        violations = [
            ConfigViolation(
                pod_name=v["pod_name"],
                violation_type=v["violation_type"],
                severity=v["severity"],
            )
            for v in parsed.get("violations", [])
        ]
        return ConfigSecurityAgentResult(
            violations=violations,
            analysis=str(parsed.get("analysis", "")),
        )


class SecuritySynthesisOutputParser(OutputParser[tuple[str, str, str]]):
    """(result, trigger_source, action_level) 반환"""

    def parse(self, response: str) -> tuple[str, str, str]:
        parsed = self._extract_json(response)
        return (
            str(parsed["result"]),
            str(parsed["trigger_source"]),
            str(parsed["action_level"]),
        )


class SecurityPlanOutputParser(OutputParser[SecurityPlan]):
    def parse(self, response: str) -> SecurityPlan:
        parsed = self._extract_json(response)
        actions = [
            SecurityAction(
                action=a["action"],
                reason=a["reason"],
                level=ActionLevel(a["level"].lower()),
                http_method=a.get("http_method") or None,
                http_path=a.get("http_path") or None,
                http_body=a.get("http_body") or None,
            )
            for a in parsed.get("actions", [])
        ]
        return SecurityPlan(actions=actions)
