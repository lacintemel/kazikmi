"""
Canonical vehicle definitions — brand, model, and package reference tables.

These tables store the *ground truth* vehicle taxonomy. Scraped listings
are resolved against these tables during normalization. This separation
ensures consistent grouping even when listing titles are inconsistent.
"""

from sqlalchemy import (
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from kazikmi.models import Base, TimestampMixin


class Brand(Base, TimestampMixin):
    """
    Vehicle manufacturer.

    Stores canonical brand names and known aliases for fuzzy matching.
    Example: name="Mercedes-Benz", aliases=["Mercedes", "Merc", "MB"]
    """

    __tablename__ = "brands"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    aliases: Mapped[list[str] | None] = mapped_column(
        ARRAY(Text), server_default="{}", nullable=True
    )
    country: Mapped[str | None] = mapped_column(String(50))

    # Relationships
    models: Mapped[list["Model"]] = relationship(back_populates="brand", lazy="selectin")

    def __repr__(self) -> str:
        return f"<Brand(id={self.id}, name='{self.name}')>"


class Model(Base, TimestampMixin):
    """
    Vehicle model within a brand.

    Includes segment classification for cross-vehicle recommendations.
    Example: brand="BMW", name="3 Serisi", segment="sedan_c"
    """

    __tablename__ = "models"
    __table_args__ = (
        UniqueConstraint("brand_id", "name", name="uq_models_brand_name"),
        Index("idx_models_segment", "segment"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    brand_id: Mapped[int] = mapped_column(ForeignKey("brands.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    generation: Mapped[str | None] = mapped_column(String(50))
    segment: Mapped[str] = mapped_column(String(50), nullable=False)

    # Relationships
    brand: Mapped["Brand"] = relationship(back_populates="models")
    packages: Mapped[list["Package"]] = relationship(back_populates="model", lazy="selectin")

    def __repr__(self) -> str:
        return f"<Model(id={self.id}, name='{self.name}', segment='{self.segment}')>"


class Package(Base, TimestampMixin):
    """
    Specific trim/package variant of a model.

    Captures engine specs and production year range for precise matching.
    Example: model="3 Serisi", name="320i Sport Line", engine_hp=170
    """

    __tablename__ = "packages"
    __table_args__ = (
        UniqueConstraint("model_id", "name", name="uq_packages_model_name"),
        Index("idx_packages_model", "model_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    engine_cc: Mapped[int | None] = mapped_column(SmallInteger)
    engine_hp: Mapped[int | None] = mapped_column(SmallInteger)
    fuel_type: Mapped[str | None] = mapped_column(String(30))
    year_start: Mapped[int | None] = mapped_column(SmallInteger)
    year_end: Mapped[int | None] = mapped_column(SmallInteger)

    # Relationships
    model: Mapped["Model"] = relationship(back_populates="packages")

    def __repr__(self) -> str:
        return f"<Package(id={self.id}, name='{self.name}')>"
