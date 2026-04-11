from typing import Generic, Optional, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class SuccessResponse(BaseModel, Generic[T]):
    message: str
    data: T


class ErrorResponse(BaseModel):
    message: str


class CursorPage(BaseModel, Generic[T]):
    items: list[T]
    has_next: bool


class CursorRequest(BaseModel):
    cursor: Optional[int] = Field(default=None)
    size: int = Field(default=10)
