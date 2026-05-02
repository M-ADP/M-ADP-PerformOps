import logging
from typing import Any, List, Optional, TYPE_CHECKING

from langchain_aws import ChatBedrockConverse

from src.common.config.bedrock import BedrockConfig
from src.core.llm import LLM

if TYPE_CHECKING:
    from src.core.performops.model import UserAction

logger = logging.getLogger(__name__)

BEDROCK_MODEL_ID = "global.amazon.nova-2-lite-v1:0"


def build_select_api_schema(user_actions: List["UserAction"]) -> dict:
    """API 목록을 정수 인덱스 선택 tool schema로 변환.
    path enum은 Nova가 무시하므로 인덱스 방식을 사용한다."""
    return {
        "name": "select_api",
        "description": (
            "Select the most appropriate Resource Manager API by its index number "
            "and provide the request body. You MUST call this tool."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "index": {
                    "type": "integer",
                    "description": (
                        f"0-based index of the selected API (0 to {max(0, len(user_actions) - 1)}). "
                        "Must be a valid index from the numbered list."
                    ),
                },
                "body": {
                    "type": "object",
                    "description": "Request body as JSON with appropriate field values for the action.",
                },
            },
            "required": ["index"],
        },
    }


class NovaLLM(LLM):
    def __init__(
        self,
        model: str = BEDROCK_MODEL_ID,
        template: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
    ):
        super().__init__(
            template=template,
            temperature=temperature,
            max_tokens=max_tokens,
        )

        self.client = ChatBedrockConverse(
            model=model,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            region_name=BedrockConfig.AWS_DEFAULT_REGION,
            aws_access_key_id=BedrockConfig.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=BedrockConfig.AWS_SECRET_ACCESS_KEY,
        )

    async def _call(self, prompt: str) -> Any:
        try:
            response = await self.client.ainvoke(prompt)
            content = response.content
            if not content:
                logger.error(f"[NovaLLM] empty response. prompt={prompt[:200]}")
                raise ValueError("LLM returned empty response")
            return content
        except Exception as e:
            logger.error(f"[NovaLLM] failed. prompt length={len(prompt)}, error={e}")
            raise

    async def _batch(self, prompts: List[str]) -> List[Any]:
        responses = await self.client.abatch(prompts)
        return [r.content for r in responses]

    async def call_with_tool(self, prompt: str, tool_schema: dict) -> dict | None:
        """tool_schema의 enum으로 선택을 제약한 뒤 tool_calls[0]['args']를 반환.
        Nova는 tool_choice='auto'만 지원하므로 미호출 시 None을 반환한다."""
        bound = self.client.bind_tools([tool_schema], tool_choice="auto")
        try:
            response = await bound.ainvoke(prompt)
            if response.tool_calls:
                return response.tool_calls[0]["args"]
            logger.warning("[NovaLLM] tool not called. prompt=%s", prompt[:120])
            return None
        except Exception as e:
            logger.error("[NovaLLM] call_with_tool failed: %s", e)
            raise
