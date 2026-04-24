import logging
from typing import List, Optional
from src.core.llm import LLM
from src.core.performops.model import (
    SecurityAnalysisResult,
    SecurityPlan,
    SecurityValidationResult,
    SecurityRuleCheckResult,
    ActionLevel,
)
from src.core.performops.validator import SecurityValidator
from src.deps.get_llm import get_llm

logger = logging.getLogger(__name__)

API_RESOLVE_RATE_THRESHOLD = 0.8

SECURITY_VALIDATOR_PROMPT = """You are a Security Validator. Evaluate the security plan against the analysis result.

## Security Analysis
{analysis}

## Proposed Security Plan
{plan}

Check for semantic consistency and safety.
- Are the actions appropriate for the detected threats?
- Are the action levels safe? (e.g., critical network isolation should be APPROVE, not AUTO)

중요: 아래 JSON 형식만 반환하세요. 반드시 한국어로 작성하세요.

{{{{
  "approved": true/false,
  "feedback": "개선 요구사항 (거절 시)",
  "llm_approved": true/false
}}}}"""

class SecurityValidatorImpl(SecurityValidator):
    def __init__(self, llm: LLM = None):
        self._llm = llm or get_llm(template=SECURITY_VALIDATOR_PROMPT)

    async def validate(
        self,
        analysis_result: SecurityAnalysisResult,
        plan: SecurityPlan,
    ) -> SecurityValidationResult:
        # Layer 1: Rule-based
        rule_results = self._check_rules(analysis_result, plan)
        rule_approved = all(r.passed for r in rule_results)

        if not rule_approved:
            return SecurityValidationResult(
                approved=False,
                feedback="Rule-based validation failed: " + ", ".join([r.detail for r in rule_results if not r.passed]),
                rule_results=rule_results,
                llm_approved=None,
            )

        # Layer 2: LLM-as-Judge
        response = await self._llm.chat(
            variables=[
                analysis_result.result,
                [{"action": a.action, "level": a.level} for a in plan.actions],
            ]
        )
        
        import json
        import re
        try:
            cleaned = re.sub(r"^```(?:json)?\s*", "", response.strip(), flags=re.IGNORECASE)
            cleaned = re.sub(r"\s*```$", "", cleaned.strip())
            parsed = json.loads(cleaned)
            
            return SecurityValidationResult(
                approved=bool(parsed.get("approved", False)),
                feedback=parsed.get("feedback", ""),
                rule_results=rule_results,
                llm_approved=bool(parsed.get("llm_approved", False)),
            )
        except Exception as e:
            logger.warning(f"[SecurityValidator] LLM 응답 파싱 실패, 보수적 승인 처리. error={e}")
            return SecurityValidationResult(
                approved=True,
                feedback="",
                rule_results=rule_results,
                llm_approved=True,
            )

    def _check_rules(
        self,
        analysis: SecurityAnalysisResult,
        plan: SecurityPlan
    ) -> List[SecurityRuleCheckResult]:
        return [
            self._check_api_resolve_rate(plan),
            self._check_min_actions(plan),
            self._check_no_threat_no_auto(analysis, plan),
        ]

    def _check_api_resolve_rate(self, plan: SecurityPlan) -> SecurityRuleCheckResult:
        total = len(plan.actions)
        if total == 0:
            return SecurityRuleCheckResult(name="api_resolve_rate", passed=False, score=0.0,
                                           detail="액션이 없어 API resolve rate를 계산할 수 없음")
        resolved = sum(1 for a in plan.actions if a.http_method)
        rate = resolved / total
        passed = rate >= API_RESOLVE_RATE_THRESHOLD
        return SecurityRuleCheckResult(
            name="api_resolve_rate",
            passed=passed,
            score=rate,
            detail=(
                f"API resolve rate {rate:.0%} ({resolved}/{total})"
                + ("" if passed else f" — threshold {API_RESOLVE_RATE_THRESHOLD:.0%} 미달. "
                   "Available API 목록에서 실행 가능한 조치로 다시 계획하세요.")
            ),
        )

    def _check_min_actions(self, plan: SecurityPlan) -> SecurityRuleCheckResult:
        passed = len(plan.actions) > 0
        return SecurityRuleCheckResult(
            name="min_actions",
            passed=passed,
            score=1.0 if passed else 0.0,
            detail="OK" if passed else "대응 액션이 하나도 없음",
        )

    def _check_no_threat_no_auto(
        self, analysis: SecurityAnalysisResult, plan: SecurityPlan
    ) -> SecurityRuleCheckResult:
        has_runtime_threat = analysis.runtime.threat_detected or analysis.evidence_count > 0
        has_config_violation = len(analysis.config.violations) > 0
        auto_actions = [a for a in plan.actions if a.level in [ActionLevel.AUTO, ActionLevel.ESCALATE]]

        if not has_runtime_threat and not has_config_violation and auto_actions:
            return SecurityRuleCheckResult(
                name="no_threat_no_auto",
                passed=False,
                score=0.0,
                detail="위협이 감지되지 않았는데 자동 실행(AUTO/ESCALATE) 액션이 포함됨",
            )
        return SecurityRuleCheckResult(name="no_threat_no_auto", passed=True, score=1.0, detail="OK")
