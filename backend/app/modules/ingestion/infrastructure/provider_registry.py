from __future__ import annotations

from typing import Generic, TypeVar

from app.core.exceptions import ConfigurationError


T = TypeVar("T")


class ProviderRegistry(Generic[T]):
    def __init__(self, providers: dict[str, T]) -> None:
        self._providers = {name.lower(): provider for name, provider in providers.items()}

    def get(self, provider_name: str) -> T:
        provider = self._providers.get(provider_name.lower())
        if provider is None:
            supported = ", ".join(sorted(self._providers))
            raise ConfigurationError(
                f"Unsupported provider '{provider_name}'. Supported providers: {supported}"
            )
        return provider

