"""
Alembic migrations environment configuration.

Imports all models to ensure they are registered with SQLAlchemy's
metadata before generating migrations.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

# Import all models so Alembic can detect them
from kazikmi.config import get_settings
from kazikmi.models import Base
from kazikmi.models import indices  # noqa: F401
from kazikmi.models.listing import Listing, ListingFeatures  # noqa: F401
from kazikmi.models.operations import (  # noqa: F401
    AnalysisEvent,
    AnalysisFeedback,
    ModelRun,
    PipelineRun,
    PriceAlert,
    RawListing,
    RejectedListing,
)
from kazikmi.models.prediction import Prediction, Recommendation  # noqa: F401
from kazikmi.models.price_history import PriceHistory  # noqa: F401
from kazikmi.models.vehicle import Brand, Model, Package  # noqa: F401

# Alembic Config object
config = context.config

# Alembic's checked-in URL is only a safe local fallback. Runtime configuration
# (including Docker's ``postgres`` hostname) must win during real migrations.
settings = get_settings()
if settings.neon_database_url or "url" in settings.database.model_fields_set:
    config.set_main_option("sqlalchemy.url", settings.application_database_url.replace("%", "%%"))

# Logging configuration
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Target metadata for autogenerate
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        if settings.database.isolated_schema:
            context.execute("CREATE SCHEMA IF NOT EXISTS kazikmi_app")
            context.execute("SET LOCAL search_path TO kazikmi_app")
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.begin() as connection:
        if settings.database.isolated_schema:
            connection.exec_driver_sql("CREATE SCHEMA IF NOT EXISTS kazikmi_app")
            connection.exec_driver_sql("SET LOCAL search_path TO kazikmi_app")
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
