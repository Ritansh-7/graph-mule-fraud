"""Domain exceptions for the fraud platform."""


class FraudPlatformError(Exception):
    """Base exception for all platform errors."""


class DataValidationError(FraudPlatformError):
    """Raised when data fails schema or quality validation."""


class DatasetNotFoundError(FraudPlatformError):
    """Raised when an expected dataset file is absent."""


class ModelNotFoundError(FraudPlatformError):
    """Raised when a required model artifact cannot be loaded."""


class GraphError(FraudPlatformError):
    """Raised on graph construction/query failures."""


class DuplicateEventError(FraudPlatformError):
    """Raised when an idempotent event is reprocessed unexpectedly."""
