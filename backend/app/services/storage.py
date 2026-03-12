"""Unified storage path management service.

Provides consistent path generation and directory management for all file artifacts
in the time-series forecasting system.

Storage structure (from docs/architecture.md §9.3):
    storage/raw/{dataset_id}/{version}/
    storage/processed/{dataset_id}/{version}/
    storage/models/{model_name}/{version}/
    storage/predictions/{prediction_job_id}/
    storage/logs/{task_type}/{task_id}/
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from app.config import get_settings

StorageType = Literal["raw", "processed", "models", "predictions", "logs"]


class StorageService:
    """Unified storage path management service.

    Provides methods to generate consistent paths for all file artifacts
    and utilities for directory creation.
    """

    def __init__(self) -> None:
        settings = get_settings()
        self.storage_root = Path(settings.storage_root) if hasattr(settings, "storage_root") else Path("storage")

    def get_base_path(self, storage_type: StorageType) -> Path:
        """Get the base path for a storage type.

        Args:
            storage_type: Type of storage (raw, processed, models, predictions, logs)

        Returns:
            Base path for the storage type
        """
        return self.storage_root / storage_type

    def get_raw_data_path(self, dataset_id: int, version: int) -> Path:
        """Get path for raw dataset files.

        Args:
            dataset_id: Dataset ID
            version: Dataset version number

        Returns:
            Path: storage/raw/{dataset_id}/{version}/
        """
        path = self.storage_root / "raw" / str(dataset_id) / str(version)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_processed_data_path(self, dataset_id: int, version: int) -> Path:
        """Get path for processed dataset files.

        Args:
            dataset_id: Dataset ID
            version: Dataset version number

        Returns:
            Path: storage/processed/{dataset_id}/{version}/
        """
        path = self.storage_root / "processed" / str(dataset_id) / str(version)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_model_path(self, model_name: str, version: str) -> Path:
        """Get path for model artifacts.

        Args:
            model_name: Model name (e.g., "informer", "autoformer")
            version: Model version string

        Returns:
            Path: storage/models/{model_name}/{version}/
        """
        path = self.storage_root / "models" / model_name / str(version)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_prediction_path(self, prediction_job_id: int) -> Path:
        """Get path for prediction outputs.

        Args:
            prediction_job_id: Prediction job ID

        Returns:
            Path: storage/predictions/{prediction_job_id}/
        """
        path = self.storage_root / "predictions" / str(prediction_job_id)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_log_path(self, task_type: str, task_id: int) -> Path:
        """Get path for task logs.

        Args:
            task_type: Task type (e.g., "training", "preprocessing", "prediction")
            task_id: Task run ID

        Returns:
            Path: storage/logs/{task_type}/{task_id}/
        """
        path = self.storage_root / "logs" / task_type / str(task_id)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def ensure_directory(self, path: Path) -> Path:
        """Ensure a directory exists.

        Args:
            path: Path to create

        Returns:
            The same path (for chaining)
        """
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_file_uri(self, path: Path) -> str:
        """Convert a path to a URI string for storage in database.

        Args:
            path: File path

        Returns:
            String representation of the path
        """
        return str(path)

    def resolve_path(self, uri: str) -> Path:
        """Resolve a URI string back to a Path.

        Args:
            uri: URI string stored in database

        Returns:
            Path object
        """
        return Path(uri)


# Global instance for convenience
_storage_service: StorageService | None = None


def get_storage_service() -> StorageService:
    """Get or create the global storage service instance.

    Returns:
        StorageService instance
    """
    global _storage_service
    if _storage_service is None:
        _storage_service = StorageService()
    return _storage_service
