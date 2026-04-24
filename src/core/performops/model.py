from __future__ import annotations
from dataclasses import field
from pydantic.dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import List, Optional

# ── Security 도메인 상수 ─────────────────────────────────────────────────────
RUNTIME_EVIDENCE_N = 3   # 동일 배포, T초 내 N회 이상 → ESCALATE 자동 실행
RUNTIME_EVIDENCE_T = 60  # 초


@dataclass
class PerformOpsAction:
    action: str
    state: str
    performops_id: int | None = None
    id: int | None = None
    level: str | None = None
    http_method: str | None = None
    http_path: str | None = None
    http_body: str | None = None
    created_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class Performops:
    project_id: int
    app_deployment_name: str
    summary: str
    influence: str
    cause: str
    severity: str
    id: int | None = None
    parent_id: int | None = None
    security_cause: str | None = None
    security_trigger: str | None = None
    security_action_level: str | None = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    actions: List[PerformOpsAction] = field(default_factory=list)
    children: List[Performops] = field(default_factory=list)


@dataclass
class TrackingMetric:
    state: str  # 현재 상태
    change: str  # n분간 변화
    basis: str  # 판단 근거


@dataclass
class PerformOpsAnalysisResource:
    project_resource: TrackingMetric
    app_deployment_resource: TrackingMetric
    deployment_status: TrackingMetric
    pod_log: TrackingMetric
    traffic: TrackingMetric
    latency: TrackingMetric


@dataclass
class InfrastructureAgentResult:
    project_resource: TrackingMetric
    app_deployment_resource: TrackingMetric
    analysis: str


@dataclass
class ApplicationAgentResult:
    deployment_status: TrackingMetric
    pod_log: TrackingMetric
    analysis: str


@dataclass
class TrafficAgentResult:
    traffic: TrackingMetric
    latency: TrackingMetric
    analysis: str


@dataclass
class PerformOpsAnalysisResult:
    result: str
    resource: PerformOpsAnalysisResource


@dataclass
class UserAction:
    method: str
    path: str
    summary: str


@dataclass
class AbstractPlan:
    """1단계: 자연어 조치 목록"""

    action: str  # 조치 내용
    reason: str  # 조치가 필요한 이유


@dataclass
class PlanAction:
    """2단계: 실행 가능한 API 정보까지 포함된 최종 액션"""

    action: str
    reason: str
    http_method: str
    http_path: str
    http_body: str
    user_action: Optional[UserAction] = None


@dataclass
class PerformOpsPlan:
    actions: List[PlanAction]


class ActionState(str, Enum):
    PENDING = "pending"  # 실행 안됨
    FAILED = "failed"  # 실패함
    EXECUTED = "executed"  # 실행됨


class PerformOpsSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


# ── Security 도메인 모델 ─────────────────────────────────────────────────────

class ActionLevel(str, Enum):
    AUTO     = "auto"     # Level 1: 즉시 자동 실행 (low blast radius)
    ESCALATE = "escalate" # Level 2: evidence_count >= N 이면 자동
    APPROVE  = "approve"  # Level 3: 반드시 사람 승인


@dataclass
class SecurityEvent:
    event_type: str   # "crash_loop" | "oom_kill" | "exec_in_container" 등
    pod_name: str
    namespace: str
    count: int


@dataclass
class ConfigViolation:
    pod_name: str
    violation_type: str  # "privileged" | "run_as_root" | "no_resource_limit" 등
    severity: str        # "critical" | "high" | "medium"


@dataclass
class RuntimeSecurityAgentResult:
    events: List[SecurityEvent]
    evidence_count: int
    threat_detected: bool
    analysis: str


@dataclass
class ConfigSecurityAgentResult:
    violations: List[ConfigViolation]
    analysis: str


@dataclass
class SecurityAnalysisResult:
    result: str
    trigger_source: str  # "runtime" | "config" | "image"
    evidence_count: int  # RuntimeAgent 원시 값 그대로 전달
    action_level: ActionLevel
    runtime: RuntimeSecurityAgentResult
    config: ConfigSecurityAgentResult


@dataclass
class SecurityAction:
    action: str
    reason: str
    level: ActionLevel
    http_method: Optional[str] = None
    http_path: Optional[str] = None
    http_body: Optional[str] = None


@dataclass
class SecurityPlan:
    actions: List[SecurityAction]


@dataclass
class SecurityRuleCheckResult:
    name: str
    passed: bool
    score: float
    detail: str


@dataclass
class SecurityValidationResult:
    approved: bool
    feedback: str
    rule_results: List[SecurityRuleCheckResult]
    llm_approved: Optional[bool] = None


class PlannerType(str, Enum):
    REACTIVE = "reactive"
    PROACTIVE = "proactive"


@dataclass
class JudgeResult:
    """Judge가 두 plan 중 하나를 선택한 결과"""

    selected: PlannerType  # 선택된 planner 관점
    reason: str  # 선택 이유


@dataclass
class RuleCheckResult:
    """Rule-based 검증 개별 항목 결과"""

    name: str  # 검증 항목명
    passed: bool  # 통과 여부
    score: float  # 0.0 ~ 1.0
    detail: str  # 상세 설명


@dataclass
class ValidationResult:
    """Validator 최종 판정"""

    approved: bool  # 최종 통과 여부
    feedback: str  # 재계획 시 프롬프트에 주입할 피드백
    rule_results: List[RuleCheckResult]  # Rule-based 개별 결과
    llm_approved: Optional[bool] = None  # LLM-as-Judge 판정 (None = rule 단계에서 차단)


@dataclass
class PerformOpsSummary:
    summary: str
    severity: PerformOpsSeverity


@dataclass
class PerformOpsResult:
    project_id: int
    app_deployment_name: str
    analysis_result: PerformOpsAnalysisResult
    plan: PerformOpsPlan
    summary: PerformOpsSummary
    parent_id: int | None = None
    security_analysis_result: Optional[SecurityAnalysisResult] = None
    security_plan: Optional[SecurityPlan] = None
    security_executed_actions: List[SecurityAction] = field(default_factory=list)
    security_pending_actions: List[SecurityAction] = field(default_factory=list)

    @property
    def summary_text(self) -> str:
        return self.summary.summary

    @property
    def severity(self) -> PerformOpsSeverity:
        return self.summary.severity
