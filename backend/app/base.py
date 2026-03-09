from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all ORM models."""


# Import ORM models for Alembic/metadata discovery.
from app.models.dataset import Dataset  # noqa: E402,F401
from app.models.model_version import ModelVersion  # noqa: E402,F401
from app.models.prediction_job import PredictionJob  # noqa: E402,F401
