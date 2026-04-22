from __future__ import annotations

from dataclasses import field
from datetime import datetime

from pydantic.dataclasses import dataclass


@dataclass
class SafeMode:
    id: int
    project_id: int
    app_deployment_name: str
    created_at: datetime = field(default_factory=datetime.utcnow)
