class AppError(Exception):
    """Base application exception."""


class ConfigurationError(AppError):
    """Raised when runtime configuration is invalid."""


class NotFoundError(AppError):
    """Raised when an entity cannot be found."""


class AdapterExecutionError(AppError):
    """Raised when an adapter fails to execute a provider call."""

