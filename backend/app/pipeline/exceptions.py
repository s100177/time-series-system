class PipelineError(Exception):
    """Base exception for the data pipeline."""


class DataLoadError(PipelineError):
    """Raised when a data source cannot be loaded."""


class DataValidationError(PipelineError):
    """Raised when pipeline input is invalid."""


class CacheError(PipelineError):
    """Raised when cache operations fail."""
