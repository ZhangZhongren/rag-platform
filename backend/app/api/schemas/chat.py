from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.modules.chat.llm_config import LlmRuntimeConfig, LlmRuntimePatch


class ConversationCreate(BaseModel):
    """新建对话：优先使用 kb_ids + llm_config；可用 model_preset_id 套用预设；兼容 kb_id + llm_model。"""

    kb_ids: list[str] = Field(default_factory=list)
    kb_id: str | None = Field(default=None, description="兼容旧客户端；与 kb_ids 二选一")
    llm_model: str = Field(default="gpt-4o-mini", min_length=1)
    llm_config: LlmRuntimeConfig | None = None
    """若提供 model_preset_id，服务端从预设复制完整 llm_config（优先于 llm_config / llm_model）。"""
    model_preset_id: str | None = None
    """开启后，若所有知识库均未检索到片段，仍调用大模型基于通用知识回答（默认关闭）。"""
    allow_llm_without_kb: bool = False
    title: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def _normalize_kb(self) -> ConversationCreate:
        if not self.kb_ids and self.kb_id:
            self.kb_ids = [self.kb_id]
        if not self.kb_ids:
            raise ValueError("请至少指定一个知识库（kb_ids 或 kb_id）")
        return self


class ConversationPatch(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    kb_ids: list[str] | None = None
    kb_id: str | None = None
    llm_model: str | None = Field(default=None, min_length=1)
    llm_config: LlmRuntimePatch | None = None
    model_preset_id: str | None = None
    clear_model_preset_link: bool = False
    allow_llm_without_kb: bool | None = None


class LlmConfigResponse(BaseModel):
    """返回给前端的 LLM 配置（不含 api_key，仅 api_key_set）。"""

    provider: Literal["openai_compatible", "ollama"]
    base_url: str | None = None
    model: str
    max_tokens: int
    temperature: float
    top_p: float | None = None
    api_key_set: bool = False


class ConversationOut(BaseModel):
    id: str
    title: str
    tenant_id: str
    kb_ids: list[str]
    kb_id: str
    llm_model: str
    llm_config: LlmConfigResponse
    model_preset_id: str | None = None
    allow_llm_without_kb: bool = False
    created_at: datetime
    updated_at: datetime


class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    sources: list[dict] | None = None
    liked: bool | None = None
    created_at: datetime


class SendMessageBody(BaseModel):
    """含图片 OCR 拼接时可能较长。"""
    content: str = Field(..., min_length=1, max_length=200_000)


class ImageExtractOut(BaseModel):
    """Docling 从图片中提取的文本。"""
    text: str


class SendMessageResponse(BaseModel):
    user_message: MessageOut
    assistant_message: MessageOut


class LikeBody(BaseModel):
    liked: bool | None = None


class FeedbackCreate(BaseModel):
    user_message_id: str
    assistant_message_id: str
    comment: str | None = Field(default=None, max_length=4000)


class FeedbackOut(BaseModel):
    id: str
    user_id: str
    conversation_id: str
    kb_id: str
    kb_name: str
    question: str
    answer: str
    sources: list[dict] | None = None
    comment: str | None = None
    created_at: datetime


class LlmOptionOut(BaseModel):
    id: str
    label: str
