from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, String, DateTime, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.infra.db.base_entity import Base


class PerformOps(Base):
    __tablename__ = "performops"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)

    project_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    parent_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("performops.id"), nullable=True)

    app_deployment_name: Mapped[str] = mapped_column(String(255), nullable=False)

    summary: Mapped[str] = mapped_column(Text)
    influence: Mapped[str] = mapped_column(Text)
    cause: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(50), nullable=False)

    # 보안 관련 필드
    security_cause: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    security_trigger: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    security_action_level: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    # relationship
    actions: Mapped[list["PerformOpsAction"]] = relationship(
        "PerformOpsAction",
        back_populates="performops",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class PerformOpsAction(Base):
    __tablename__ = "performops_actions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    performops_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("performops.id"), nullable=False
    )

    action: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(50), nullable=False)
    level: Mapped[Optional[str]] = mapped_column(String(50), nullable=True) # auto, escalate, approve

    # 실행에 필요한 Resource Manager API 정보
    http_method: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    http_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    http_body: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    # relationship
    performops: Mapped["PerformOps"] = relationship(
        "PerformOps", back_populates="actions"
    )
