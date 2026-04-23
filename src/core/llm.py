import logging
import string
from abc import ABC, abstractmethod
from typing import Any, List, Optional

logger = logging.getLogger(__name__)


class LLM(ABC):
    def __init__(
        self,
        template: Optional[str] = None,
        temperature: float = 1.0,
        max_tokens: Optional[int] = None,
    ) -> None:
        self.template = template
        self.temperature = temperature
        self.max_tokens = max_tokens

    @staticmethod
    def _extract_variable_names(template: str) -> List[str]:
        formatter = string.Formatter()
        return [
            field_name
            for _, field_name, _, _ in formatter.parse(template)
            if field_name is not None
        ]

    def _inject(self, query: str, variables: List) -> str:
        names = self._extract_variable_names(query)
        return query.format(**dict(zip(names, variables)))

    async def chat(
        self,
        variables: Optional[List] = None,
        query: Optional[str] = None,
    ) -> Any:
        template = query or self.template
        try:
            prompt = self._inject(template, variables) if variables else template
        except Exception as e:
            logger.error(f"[LLM] _inject failed: {e}\nvariables={variables}")
            raise
        return await self._call(prompt)

    @abstractmethod
    async def _call(self, prompt: str | List[str]) -> Any:
        raise NotImplementedError

    @abstractmethod
    async def _batch(self, prompts: List[str]) -> List[Any]:
        raise NotImplementedError


class FakeLLM(LLM):
    async def _batch(self, prompts: List[str]) -> List[Any]:
        return prompts

    async def _call(self, prompt: str) -> str:
        return prompt


class BatchLLM(LLM):
    async def _call(self, prompt: str) -> str: ...
