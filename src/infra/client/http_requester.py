from typing import Any

import aiohttp

from src.core.requester import Requester

_session: aiohttp.ClientSession | None = None


def _get_session() -> aiohttp.ClientSession:
    global _session
    if _session is None or _session.closed:
        _session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30))
    return _session


async def close_session() -> None:
    global _session
    if _session and not _session.closed:
        await _session.close()
        _session = None


class HttpRequester(Requester):
    async def get(self, url: str, **kwargs) -> Any:
        async with _get_session().get(url, **kwargs) as response:
            response.raise_for_status()
            return await response.json()

    async def post(self, url: str, body: Any = None, **kwargs) -> Any:
        async with _get_session().post(url, json=body, **kwargs) as response:
            response.raise_for_status()
            return await response.json()

    async def patch(self, url: str, body: Any = None, **kwargs) -> Any:
        async with _get_session().patch(url, json=body, **kwargs) as response:
            response.raise_for_status()
            return await response.json()

    async def put(self, url: str, body: Any = None, **kwargs) -> Any:
        async with _get_session().put(url, json=body, **kwargs) as response:
            response.raise_for_status()
            return await response.json()

    async def delete(self, url: str, **kwargs) -> Any:
        async with _get_session().delete(url, **kwargs) as response:
            response.raise_for_status()
            return await response.json()
