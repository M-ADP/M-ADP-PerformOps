import asyncio
import json
import logging
from typing import Optional, Callable, Awaitable, List

from src.core.performops.analysis import PerformOpsAnalysis, SecurityAnalysis
from src.core.performops.judge import PerformOpsJudge
from src.core.performops.model import (
    PerformOpsPlan,
    PerformOpsResult,
    PlannerType,
    ValidationResult,
    SecurityAnalysisResult,
    SecurityPlan,
    ActionLevel,
    SecurityAction,
    SecurityValidationResult,
    RUNTIME_EVIDENCE_N,
)
from src.core.performops.planner import PerformOpsPlanner, SecurityPlanner
from src.core.performops.summarizer import PerformOpsSummarizer
from src.core.performops.validator import PerformOpsValidator, SecurityValidator
from src.core.requester import Requester

logger = logging.getLogger(__name__)

# Self-Refinement 최대 반복 횟수 (초과 시 마지막 plan으로 진행)
MAX_REFINEMENT_ITERATIONS = 3


class PerformOpsCore:
    def __init__(
        self,
        analysis: PerformOpsAnalysis,
        reactive_planner: PerformOpsPlanner,
        proactive_planner: PerformOpsPlanner,
        judge: PerformOpsJudge,
        summarizer: PerformOpsSummarizer,
        validator: Optional[PerformOpsValidator] = None,
        security_analysis: Optional[SecurityAnalysis] = None,
        security_planner: Optional[SecurityPlanner] = None,
        security_validator: Optional[SecurityValidator] = None,
        requester: Optional[Requester] = None,
        resource_manager_base_url: str = "",
    ):
        self._analysis = analysis
        self._reactive_planner = reactive_planner
        self._proactive_planner = proactive_planner
        self._judge = judge
        self._summarizer = summarizer
        self._validator = validator
        self._security_analysis = security_analysis
        self._security_planner = security_planner
        self._security_validator = security_validator
        self._requester = requester
        self._resource_manager_base_url = resource_manager_base_url

    async def start(
        self,
        project_id: int,
        app_deployment_name: str,
        parent_id: Optional[int] = None,
        is_safe_mode: bool = True,
        on_progress: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> PerformOpsResult:
        if on_progress: await on_progress("데이터 수집 및 에이전트 분석 시작...")

        # Resource 도메인과 Security 도메인을 병렬로 실행
        resource_task = self._run_resource_domain(
            project_id=project_id,
            app_deployment_name=app_deployment_name,
            on_progress=on_progress
        )
        
        security_task = self._run_security_domain(
            project_id=project_id,
            app_deployment_name=app_deployment_name,
            is_safe_mode=is_safe_mode,
            on_progress=on_progress
        )

        (resource_analysis, resource_plan, summary), security_data = await asyncio.gather(
            resource_task, security_task
        )

        security_analysis, security_plan, executed_actions, pending_actions = security_data

        return PerformOpsResult(
            project_id=project_id,
            app_deployment_name=app_deployment_name,
            analysis_result=resource_analysis,
            plan=resource_plan,
            summary=summary,
            parent_id=parent_id,
            security_analysis_result=security_analysis,
            security_plan=security_plan,
            security_executed_actions=executed_actions,
            security_pending_actions=pending_actions,
        )

    async def _run_resource_domain(
        self,
        project_id: int,
        app_deployment_name: str,
        on_progress: Optional[Callable[[str], Awaitable[None]]] = None,
    ):
        # 원인 분석 (데이터 기반 — refinement 대상 아님)
        analysis_result = await self._analysis.analyze(
            project_id=project_id,
            app_deployment_name=app_deployment_name,
        )

        if on_progress: await on_progress("장애 복구 플랜 수립 및 검증 중...")
        # Self-Refinement 루프: Validator 동의 시까지 반복
        plan, validation_result = await self._refine_plan(
            analysis_result=analysis_result
        )

        if validation_result and not validation_result.approved:
            logger.warning(
                f"[PerformOpsCore] MAX_REFINEMENT_ITERATIONS({MAX_REFINEMENT_ITERATIONS}) "
                f"도달 — 마지막 plan으로 진행."
            )

        if on_progress: await on_progress("최종 요약 및 심각도 판정 중...")
        # 요약 + 심각성 도출
        summary = await self._summarizer.summarize(
            analysis_result=analysis_result,
            plan=plan,
        )
        return analysis_result, plan, summary

    async def _run_security_domain(
        self,
        project_id: int,
        app_deployment_name: str,
        is_safe_mode: bool = True,
        on_progress: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> tuple[Optional[SecurityAnalysisResult], Optional[SecurityPlan], List[SecurityAction], List[SecurityAction]]:
        if not self._security_analysis or not self._security_planner:
            return None, None, [], []

        if on_progress: await on_progress("보안 위협 분석 중...")
        security_analysis = await self._security_analysis.analyze(project_id, app_deployment_name)

        if on_progress: await on_progress("보안 대응 플랜 수립 중...")
        security_plan, _ = await self._refine_security_plan(
            project_id=project_id,
            app_deployment_name=app_deployment_name,
            analysis_result=security_analysis
        )

        executed, pending = await self._execute_by_safety(
            is_safe_mode=is_safe_mode,
            plan=security_plan,
            project_id=project_id,
            app_deployment_name=app_deployment_name,
            evidence_count=security_analysis.evidence_count,
        )

        return security_analysis, security_plan, executed, pending

    async def _execute_by_safety(
        self,
        is_safe_mode: bool,
        plan: SecurityPlan,
        project_id: int,
        app_deployment_name: str,
        evidence_count: int,
    ) -> tuple[List[SecurityAction], List[SecurityAction]]:
        if is_safe_mode:
            logger.info("[Security] Safe Mode is ON. All actions are PENDING.")
            return [], plan.actions

        executed, pending = [], []
        for action in plan.actions:
            if self._should_auto_execute(action, evidence_count):
                success = await self._call_action_api(action, project_id, app_deployment_name)
                if success:
                    logger.info(f"[Security] AUTO-EXECUTED: {action.action}")
                    executed.append(action)
                    continue
            logger.info(f"[Security] PENDING (level={action.level}): {action.action}")
            pending.append(action)

        return executed, pending

    @staticmethod
    def _should_auto_execute(action: SecurityAction, evidence_count: int) -> bool:
        if action.level == ActionLevel.AUTO:
            return True
        if action.level == ActionLevel.ESCALATE:
            return evidence_count >= RUNTIME_EVIDENCE_N
        return False  # APPROVE → 항상 수동 승인

    async def _call_action_api(
        self, action: SecurityAction, project_id: int, app_deployment_name: str
    ) -> bool:
        if not self._requester or not self._resource_manager_base_url:
            logger.warning(f"[Security] Requester 미설정 — 자동 실행 불가: {action.action}")
            return False
        if not action.http_method or not action.http_path:
            logger.warning(f"[Security] API 정보 없음 — 자동 실행 불가: {action.action}")
            return False

        path = self._substitute_path(action.http_path, project_id, app_deployment_name)
        if not path:
            return False

        url = self._resource_manager_base_url.rstrip("/") + path
        body = json.loads(action.http_body) if action.http_body else None
        method = action.http_method.upper()

        try:
            if method == "PATCH":
                await self._requester.patch(url=url, body=body)
            elif method == "POST":
                await self._requester.post(url=url, body=body)
            elif method == "PUT":
                await self._requester.put(url=url, body=body)
            elif method == "DELETE":
                await self._requester.delete(url=url)
            else:
                logger.warning(f"[Security] 지원하지 않는 HTTP 메서드: {method}")
                return False
            logger.info(f"[Security] {method} {url} 성공")
            return True
        except Exception as e:
            logger.error(f"[Security] API 호출 실패: {action.action}. error={e}")
            return False

    @staticmethod
    def _substitute_path(path: str, project_id: int, app_deployment_name: str) -> str:
        short_name = app_deployment_name.removeprefix("app-")
        replacements = {
            "{project-id}": str(project_id),
            "{project_id}": str(project_id),
            "{name}": short_name,
            "{app_deployment_name}": short_name,
            "{app-name}": short_name,
        }
        for placeholder, value in replacements.items():
            path = path.replace(placeholder, value)
        if "{" in path:
            logger.warning(f"[Security] path 변수 치환 실패: {path}")
            return ""
        return path

    async def _refine_security_plan(
        self,
        project_id: int,
        app_deployment_name: str,
        analysis_result: SecurityAnalysisResult,
    ) -> tuple[SecurityPlan, Optional[SecurityValidationResult]]:
        feedback: Optional[str] = None
        last_validation: Optional[SecurityValidationResult] = None
        plan: Optional[SecurityPlan] = None

        for iteration in range(1, MAX_REFINEMENT_ITERATIONS + 1):
            plan = await self._security_planner.plan(
                project_id=project_id,
                app_deployment_name=app_deployment_name,
                security_analysis_result=analysis_result,
                feedback=feedback,
            )

            if not self._security_validator:
                return plan, None

            validation_result = await self._security_validator.validate(
                analysis_result=analysis_result,
                plan=plan,
            )
            last_validation = validation_result

            if validation_result.approved:
                return plan, validation_result
            
            feedback = validation_result.feedback

        return plan, last_validation

    async def _refine_plan(
        self,
        analysis_result,
    ) -> tuple[PerformOpsPlan, Optional[ValidationResult]]:
        """
        매 iteration:
          1. Reactive / Proactive 두 plan을 병렬 생성
          2. Judge가 현재 상황에 더 적합한 plan 선택
          3. Validator가 선택된 plan 검증
             - 통과 → 반환
             - 실패 → 선택된 관점에만 feedback 주입 후 재시도
        """
        reactive_feedback: Optional[str] = None
        proactive_feedback: Optional[str] = None
        last_validation: Optional[ValidationResult] = None
        plan: Optional[PerformOpsPlan] = None

        for iteration in range(1, MAX_REFINEMENT_ITERATIONS + 1):
            logger.info(
                f"[PerformOpsCore] Self-Refinement iteration {iteration}/{MAX_REFINEMENT_ITERATIONS}"
            )

            # ── 1. 두 관점 plan 병렬 생성 ──
            reactive_plan, proactive_plan = await asyncio.gather(
                self._reactive_planner.plan(
                    analysis_result=analysis_result,
                    feedback=reactive_feedback,
                ),
                self._proactive_planner.plan(
                    analysis_result=analysis_result,
                    feedback=proactive_feedback,
                ),
            )

            # ── 2. Judge: 더 적합한 plan 선택 ──
            judge_result = await self._judge.judge(
                analysis_result=analysis_result,
                reactive_plan=reactive_plan,
                proactive_plan=proactive_plan,
            )

            plan = (
                reactive_plan
                if judge_result.selected == PlannerType.REACTIVE
                else proactive_plan
            )

            logger.info(
                f"[PerformOpsCore] Judge selected={judge_result.selected} "
                f"reason={judge_result.reason!r}"
            )

            # ── 3. Validator 없으면 즉시 반환 ──
            if self._validator is None:
                return plan, None

            # ── 4. Validator: 선택된 plan 검증 ──
            validation_result = await self._validator.validate(
                analysis_result=analysis_result,
                plan=plan,
            )
            last_validation = validation_result

            self._log_validation(iteration, judge_result.selected, validation_result)

            if validation_result.approved:
                logger.info(
                    f"[PerformOpsCore] Validator APPROVED at iteration {iteration}."
                )
                return plan, validation_result

            # ── 5. 거절 시 선택된 관점에만 feedback 주입 ──
            if judge_result.selected == PlannerType.REACTIVE:
                reactive_feedback = validation_result.feedback
            else:
                proactive_feedback = validation_result.feedback

        assert plan is not None
        return plan, last_validation

    @staticmethod
    def _log_validation(
        iteration: int,
        selected: PlannerType,
        result: ValidationResult,
    ) -> None:
        rule_summary = ", ".join(
            f"{r.name}={'OK' if r.passed else 'FAIL'}({r.score:.2f})"
            for r in result.rule_results
        )
        logger.info(
            f"[Validator] iter={iteration} selected={selected} "
            f"approved={result.approved} llm_approved={result.llm_approved} "
            f"rules=[{rule_summary}] feedback={result.feedback!r}"
        )
