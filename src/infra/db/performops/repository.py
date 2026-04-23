from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.common.id_generator import IdGenerator
from src.common.schema import CursorPage, CursorRequest
from src.core.performops.model import (
    ActionState,
    Performops,
    PerformOpsAction,
    PerformOpsResult,
)
from src.core.performops.repository import PerformopsRepository
from src.infra.db.performops.model import (
    PerformOps,
    PerformOpsAction as PerformOpsActionORM,
)


class PerformopsRepositoryImpl(PerformopsRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_project_id(
        self, project_id: int, cursor_request: CursorRequest
    ) -> CursorPage[Performops]:
        # 1. 루트(parent_id IS NULL) 항목들만 먼저 조회 (페이지네이션 적용)
        query = select(PerformOps).where(
            PerformOps.project_id == project_id,
            PerformOps.parent_id.is_(None)
        )

        cursor = cursor_request.cursor if cursor_request.cursor is not None else 9223372036854775807
        query = query.where(PerformOps.id < cursor)

        query = query.order_by(PerformOps.id.desc()).limit(cursor_request.size + 1)

        result = await self.session.execute(query)
        root_rows = result.scalars().all()

        has_next = len(root_rows) > cursor_request.size
        roots = root_rows[: cursor_request.size]

        if not roots:
            return CursorPage(items=[], has_next=False)

        # 2. 조회된 루트들의 모든 자손(descendants)을 한꺼번에 가져오기
        # (간단하게 현재 프로젝트의 모든 parent_id가 있는 항목을 가져와서 메모리에서 조립)
        all_descendants_query = select(PerformOps).where(
            PerformOps.project_id == project_id,
            PerformOps.parent_id != None
        )
        desc_result = await self.session.execute(all_descendants_query)
        all_descendants = desc_result.scalars().all()

        # 3. 메모리 내 조립 (Tree 구성)
        all_items_map = {row.id: self._to_domain(row) for row in roots + list(all_descendants)}
        
        # 관계 맺기
        final_roots = []
        for row in roots:
            final_roots.append(all_items_map[row.id])

        for row in all_descendants:
            if row.parent_id in all_items_map:
                parent = all_items_map[row.parent_id]
                child = all_items_map[row.id]
                parent.children.append(child)
        
        # 자식들도 시간순 정렬
        for item in all_items_map.values():
            item.children.sort(key=lambda x: x.created_at)

        return CursorPage(items=final_roots, has_next=has_next)

    async def save(self, performops_result: PerformOpsResult) -> Performops:
        model = self._to_model(performops_result)
        self.session.add(model)
        await self.session.flush()
        return self._to_domain(model)

    async def get_actions_by_ids(self, action_ids: List[int]) -> List[PerformOpsAction]:
        """요청된 action_ids 순서를 유지하여 반환"""
        query = select(PerformOpsActionORM).where(
            PerformOpsActionORM.id.in_(action_ids)
        )
        result = await self.session.execute(query)
        rows = {row.id: row for row in result.scalars().all()}

        # 요청한 ids 순서(생성 계획 순서) 유지
        return [
            self._action_to_domain(rows[action_id])
            for action_id in action_ids
            if action_id in rows
        ]

    async def get_by_id(self, performops_id: int) -> Performops:
        query = select(PerformOps).where(PerformOps.id == performops_id)
        result = await self.session.execute(query)
        orm = result.scalar_one()
        return self._to_domain(orm)

    async def update_action_state(self, action_id: int, state: ActionState) -> None:
        query = select(PerformOpsActionORM).where(PerformOpsActionORM.id == action_id)
        result = await self.session.execute(query)
        action = result.scalar_one_or_none()
        if action:
            action.state = state.value

    def _action_to_domain(self, a: PerformOpsActionORM) -> PerformOpsAction:
        return PerformOpsAction(
            id=a.id,
            performops_id=a.performops_id,
            action=a.action,
            state=a.state,
            http_method=a.http_method,
            http_path=a.http_path,
            http_body=a.http_body,
            created_at=a.created_at,
        )

    def _to_domain(self, model: PerformOps) -> Performops:
        return Performops(
            id=model.id,
            project_id=model.project_id,
            parent_id=model.parent_id,
            app_deployment_name=model.app_deployment_name,
            summary=model.summary,
            influence=model.influence,
            cause=model.cause,
            severity=model.severity,
            created_at=model.created_at,
            actions=[self._action_to_domain(a) for a in model.actions],
        )

    def _to_model(self, performops_result: PerformOpsResult) -> PerformOps:
        # 1. 리소스 조치 액션들
        actions = [
            PerformOpsActionORM(
                id=IdGenerator.generate_sonyflake_id(),
                action=plan_action.action,
                state=ActionState.PENDING.value,
                http_method=plan_action.http_method or None,
                http_path=plan_action.http_path or None,
                http_body=plan_action.http_body or None,
            )
            for plan_action in performops_result.plan.actions
        ]

        # 2. 보안 조치 액션들 추가
        if performops_result.security_plan:
            for security_action in performops_result.security_plan.actions:
                # 이미 실행된 액션인지 확인
                is_executed = any(
                    ea.action == security_action.action 
                    for ea in performops_result.security_executed_actions
                )
                state = ActionState.EXECUTED if is_executed else ActionState.PENDING

                actions.append(
                    PerformOpsActionORM(
                        id=IdGenerator.generate_sonyflake_id(),
                        action=security_action.action,
                        state=state.value,
                        level=security_action.level.value if security_action.level else None,
                        http_method=security_action.http_method or None,
                        http_path=security_action.http_path or None,
                        http_body=security_action.http_body or None,
                    )
                )

        return PerformOps(
            id=IdGenerator.generate_sonyflake_id(),
            project_id=performops_result.project_id,
            parent_id=performops_result.parent_id,
            app_deployment_name=performops_result.app_deployment_name,
            summary=performops_result.summary_text,
            severity=performops_result.severity,
            influence=performops_result.analysis_result.resource.traffic.basis,
            cause=performops_result.analysis_result.result,
            # 보안 필드 저장
            security_cause=performops_result.security_analysis_result.result if performops_result.security_analysis_result else None,
            security_trigger=performops_result.security_analysis_result.trigger_source if performops_result.security_analysis_result else None,
            security_action_level=performops_result.security_analysis_result.action_level.value if performops_result.security_analysis_result else None,
            actions=actions,
        )
