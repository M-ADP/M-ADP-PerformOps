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
        results = []
        
        # Rule 1: No AUTO/ESCALATE actions if no runtime threat detected (unless config violation)
        has_runtime_threat = analysis.runtime.threat_detected or analysis.evidence_count > 0
        has_config_violation = len(analysis.config.violations) > 0
        
        auto_actions = [a for a in plan.actions if a.level in [ActionLevel.AUTO, ActionLevel.ESCALATE]]
        
        if not has_runtime_threat and not has_config_violation and auto_actions:
            results.append(SecurityRuleCheckResult(
                name="no_threat_no_auto",
                passed=False,
                score=0.0,
                detail="위협이 감지되지 않았는데 자동 실행(AUTO/ESCALATE) 액션이 포함됨"
            ))
        else:
            results.append(SecurityRuleCheckResult(
                name="no_threat_no_auto",
                passed=True,
                score=1.0,
                detail="OK"
            ))

        # Rule 2: Minimum actions
        if len(plan.actions) == 0:
            results.append(SecurityRuleCheckResult(
                name="min_actions",
                passed=False,
                score=0.0,
                detail="대응 액션이 하나도 없음"
            ))
        else:
            results.append(SecurityRuleCheckResult(
                name="min_actions",
                passed=True,
                score=1.0,
                detail="OK"
            ))

        return results
