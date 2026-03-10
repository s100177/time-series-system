from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all ORM models."""


# Import ORM modules for Alembic/metadata discovery without re-entering
# the package-level symbol exports during model initialization.
import app.models.audit_log  # noqa: E402,F401
import app.models.dataset  # noqa: E402,F401
import app.models.dataset_version  # noqa: E402,F401
import app.models.model_version  # noqa: E402,F401
import app.models.prediction_job  # noqa: E402,F401
import app.models.preprocess_job  # noqa: E402,F401
import app.models.task_log  # noqa: E402,F401
import app.models.task_run  # noqa: E402,F401
import app.models.time_series  # noqa: E402,F401
import app.models.training_job  # noqa: E402,F401
import app.models.users  # noqa: E402,F401
