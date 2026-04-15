import asyncio
import json
import logging
from typing import Dict, Set

logger = logging.getLogger(__name__)

class SSEManager:
    def __init__(self):
        # project_id별로 구독 중인 Queue들의 집합
        self.project_queues: Dict[int, Set[asyncio.Queue]] = {}

    async def subscribe(self, project_id: int):
        queue = asyncio.Queue()
        if project_id not in self.project_queues:
            self.project_queues[project_id] = set()
        
        self.project_queues[project_id].add(queue)
        logger.info(f"[SSE] Project {project_id} subscribed. Total: {len(self.project_queues[project_id])}")
        
        try:
            while True:
                data = await queue.get()
                yield data
        finally:
            self.project_queues[project_id].remove(queue)
            if not self.project_queues[project_id]:
                del self.project_queues[project_id]
            logger.info(f"[SSE] Project {project_id} unsubscribed.")

    def broadcast(self, project_id: int, message: str, event_type: str = "progress", data: dict = None):
        if project_id not in self.project_queues:
            return

        payload = {
            "message": message,
            "event_type": event_type,
            "data": data or {}
        }
        
        for queue in self.project_queues[project_id]:
            queue.put_nowait(payload)

sse_manager = SSEManager()
