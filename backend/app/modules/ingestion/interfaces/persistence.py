from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class DocumentStore(ABC):
    @abstractmethod
    async def create(
        self,
        *,
        tenant_id: str,
        kb_id: str,
        source_uri: str,
        filename: str,
        mime_type: str,
        status: str = "PENDING",
        library_id: str | None = None,
    ) -> Any:
        """Persist a document record and return the created entity."""


class IngestionTaskStore(ABC):
    @abstractmethod
    async def create(
        self,
        *,
        tenant_id: str,
        kb_id: str,
        document_id: str,
        payload: dict,
        status: str = "PENDING",
    ) -> Any:
        """Persist an ingestion task and return the created entity."""

