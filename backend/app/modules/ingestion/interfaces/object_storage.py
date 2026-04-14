from __future__ import annotations

from abc import ABC, abstractmethod

from pydantic import BaseModel


class StorageObject(BaseModel):
    uri: str
    content_type: str
    size_bytes: int | None = None


class ObjectStorageAdapter(ABC):
    @abstractmethod
    async def put(self, local_path: str, target_path: str) -> StorageObject:
        """Upload a local file to object storage."""

    @abstractmethod
    async def get(self, uri: str, target_path: str) -> str:
        """Download an object to a local path and return the local path."""

    @abstractmethod
    async def delete(self, uri: str) -> None:
        """Delete an object from storage."""

