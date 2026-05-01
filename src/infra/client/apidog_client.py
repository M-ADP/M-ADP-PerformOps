import logging

from typing import List, Set

from src.common.config.apidog import ApidogConfig
from src.core.performops.model import UserAction
from src.infra.client.http_requester import HttpRequester

logger = logging.getLogger(__name__)

_APIDOG_BASE_URL = "https://api.apidog.com"
_PAGE_SIZE = 100
_RESOURCE_MANAGER_ROOT_FOLDER_ID = 6985949


class ApidogClient:
    def __init__(self, requester: HttpRequester = None):
        self._requester = requester or HttpRequester()
        self._token = ApidogConfig.TOKEN
        self._project_id = ApidogConfig.PROJECT_ID

    async def fetch_user_actions(self) -> List[UserAction]:
        folder_ids = await self._fetch_resource_manager_folder_ids()
        logger.info(f"[ApidogClient] Resource Manager folder IDs: {folder_ids}")

        actions: List[UserAction] = []
        page = 1
        max_pages = 5

        while page <= max_pages:
            logger.info(f"[ApidogClient] Fetching page {page}...")
            try:
                data = await self._requester.get(
                    url=f"{_APIDOG_BASE_URL}/api/v1/projects/{self._project_id}/http-apis",
                    headers={"X-Apidog-Api-Access-Token": self._token},
                    params={"page": page, "size": _PAGE_SIZE},
                )
                apis = data.get("data", [])
                logger.info(f"[ApidogClient] Page {page}: {len(apis)} APIs found")

                for api in apis:
                    if api.get("folderId") not in folder_ids:
                        continue
                    actions.append(
                        UserAction(
                            method=api["method"].upper(),
                            path=api["path"],
                            summary=api.get("name", ""),
                        )
                    )

                if len(apis) < _PAGE_SIZE:
                    logger.info(f"[ApidogClient] Last page reached")
                    break
                page += 1
            except Exception as e:
                logger.error(f"[ApidogClient] Error fetching page {page}: {e}")
                break

        logger.info(f"[ApidogClient] Loaded {len(actions)} user actions from apidog")
        return actions

    async def _fetch_resource_manager_folder_ids(self) -> Set[int]:
        try:
            data = await self._requester.get(
                url=f"{_APIDOG_BASE_URL}/api/v1/projects/{self._project_id}/api-tree-list",
                headers={"X-Apidog-Api-Access-Token": self._token},
            )
            tree = data.get("data", [])
            root = self._find_folder(tree, _RESOURCE_MANAGER_ROOT_FOLDER_ID)
            if root is None:
                logger.warning(
                    f"[ApidogClient] Folder {_RESOURCE_MANAGER_ROOT_FOLDER_ID} not found in tree"
                )
                return set()
            return self._collect_folder_ids(root)
        except Exception as e:
            logger.error(f"[ApidogClient] Failed to fetch folder tree: {e}")
            return set()

    def _find_folder(self, nodes: list, target_id: int) -> dict | None:
        for node in nodes:
            if node.get("type") == "apiDetailFolder":
                if node.get("folder", {}).get("id") == target_id:
                    return node
                found = self._find_folder(node.get("children", []), target_id)
                if found:
                    return found
        return None

    def _collect_folder_ids(self, node: dict) -> Set[int]:
        ids: Set[int] = set()
        if node.get("type") == "apiDetailFolder":
            ids.add(node["folder"]["id"])
            for child in node.get("children", []):
                ids |= self._collect_folder_ids(child)
        return ids
