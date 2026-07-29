"""
Alembic migrations environment configuration.

Imports all models to ensure they are registered with SQLAlchemy's
metadata before generating migrations.
"""

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

# Import all models so Alembic can detect them
from kazikmi.models import Base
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
runtime_database_url = os.getenv("DATABASE_URL")
if runtime_database_url:
    config.set_main_option("sqlalchemy.url", runtime_database_url.replace("%", "%%"))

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
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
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
