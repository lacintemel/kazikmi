"""
Core listing model — the central entity of the system.

Stores both raw scraped data and resolved references to canonical
vehicle definitions. Includes data quality tracking, NLP signals,
and derived feature storage for ML inference.
"""

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Date,
    Float,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from kazikmi.models import Base, TimestampMixin

if TYPE_CHECKING:
    from kazikmi.models.price_history import PriceHistory
    from kazikmi.models.vehicle import Brand, Model, Package


class Listing(Base, TimestampMixin):
    """
    A single classified vehicle listing scraped from the marketplace.

    Design decisions:
    - Keeps both raw_ fields (original scraped) and FK references (resolved).
      This allows re-normalization without losing original data.
    - quality_score + validation_flags enable ML training to filter bad data
      without discarding it entirely.
    - JSONB fields (nlp_signals, damage_details) evolve without migrations.
    """

    __tablename__ = "listings"
    __table_args__ = (
        # Performance indexes for common query patterns
        Index("idx_listings_brand_model", "brand_id", "model_id"),
        Index("idx_listings_year", "year"),
        Index("idx_listings_price", "price"),
        Index("idx_listings_status", "status"),
        Index("idx_listings_city", "city"),
        Index("idx_listings_scraped", "scraped_at"),
        # Composite index for ML training queries
        Index(
            "idx_listings_ml_features",
            "brand_id", "model_id", "year", "km", "fuel_type", "transmission",
            postgresql_where="status = 'active' AND quality_score > 0.5",
        ),
        # GIN indexes for JSONB containment queries
        Index("idx_listings_nlp", "nlp_signals", postgresql_using="gin"),
        Index("idx_listings_damage_details", "damage_details", postgresql_using="gin"),
    )

    # Primary key
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    external_id: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)

    # ── Raw scraped fields (preserved for re-normalization) ──
    raw_title: Mapped[str] = mapped_column(Text, nullable=False)
    raw_brand: Mapped[str | None] = mapped_column(String(100))
    raw_model: Mapped[str | None] = mapped_column(String(100))
    raw_package: Mapped[str | None] = mapped_column(String(200))

    # ── Resolved references (after normalization) ──
    brand_id: Mapped[int | None] = mapped_column(ForeignKey("brands.id"))
    model_id: Mapped[int | None] = mapped_column(ForeignKey("models.id"))
    package_id: Mapped[int | None] = mapped_column(ForeignKey("packages.id"))

    # ── Core vehicle attributes ──
    year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    km: Mapped[int | None] = mapped_column(BigInteger)
    fuel_type: Mapped[str | None] = mapped_column(String(30))
    transmission: Mapped[str | None] = mapped_column(String(30))
    traction: Mapped[str | None] = mapped_column(String(50))
    engine_cc: Mapped[int | None] = mapped_column(SmallInteger)
    engine_hp: Mapped[int | None] = mapped_column(SmallInteger)
    body_type: Mapped[str | None] = mapped_column(String(30))
    color: Mapped[str | None] = mapped_column(String(50))

    # ── Price ──
    price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(5), server_default="TRY")

    # ── Location ──
    city: Mapped[str | None] = mapped_column(String(50))
    district: Mapped[str | None] = mapped_column(String(100))

    # ── Damage & condition ──
    damage_level: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    damage_details: Mapped[dict | None] = mapped_column(
        JSONB, server_default="{}", nullable=True
    )

    # ── NLP-extracted signals from description ──
    nlp_signals: Mapped[dict | None] = mapped_column(
        JSONB, server_default="{}", nullable=True
    )
    description_raw: Mapped[str | None] = mapped_column(Text)

    # ── Seller ──
    seller_type: Mapped[str | None] = mapped_column(String(30))
    seller_id: Mapped[str | None] = mapped_column(String(50))

    # ── Status & lifecycle ──
    status: Mapped[str] = mapped_column(String(20), server_default="active")
    first_seen_at: Mapped[datetime] = mapped_column(
        server_default="now()", nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        server_default="now()", nullable=False
    )
    listing_date: Mapped[date | None] = mapped_column(Date)
    scraped_at: Mapped[datetime] = mapped_column(
        server_default="now()", nullable=False
    )
    parse_version: Mapped[int] = mapped_column(SmallInteger, server_default="1")

    # ── Data quality ──
    quality_score: Mapped[float | None] = mapped_column(Float)
    validation_flags: Mapped[list[str] | None] = mapped_column(
        ARRAY(Text), server_default="{}", nullable=True
    )

    # ── Relationships ──
    brand: Mapped["Brand | None"] = relationship(lazy="selectin")
    model: Mapped["Model | None"] = relationship(lazy="selectin")
    package: Mapped["Package | None"] = relationship(lazy="selectin")
    price_history: Mapped[list["PriceHistory"]] = relationship(
        back_populates="listing", lazy="selectin"
    )
    features: Mapped["ListingFeatures | None"] = relationship(
        back_populates="listing", uselist=False, lazy="selectin"
    )

    def __repr__(self) -> str:
        return (
            f"<Listing(id={self.id}, external_id='{self.external_id}', "
            f"price={self.price}, year={self.year})>"
        )


class ListingFeatures(Base):
    """
    Pre-computed derived features for ML inference.

    Materialized separately from the listing to allow batch recomputation
    without touching the core listing table. Refreshed periodically by
    the feature engineering background job.
    """

    __tablename__ = "listing_features"

    listing_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("listings.id", ondelete="CASCADE"), primary_key=True
    )

    # ── Derived numerics ──
    vehicle_age: Mapped[float | None] = mapped_column(Float)
    km_per_year: Mapped[float | None] = mapped_column(Float)
    price_per_km: Mapped[float | None] = mapped_column(Float)

    # ── Market position ──
    segment: Mapped[str | None] = mapped_column(String(50))
    price_zscore: Mapped[float | None] = mapped_column(Float)
    km_zscore: Mapped[float | None] = mapped_column(Float)

    # ── Aggregated market stats (snapshot at computation time) ──
    segment_median_price: Mapped[int | None] = mapped_column(BigInteger)
    segment_mean_price: Mapped[int | None] = mapped_column(BigInteger)
    segment_listing_count: Mapped[int | None] = mapped_column()
    model_median_price: Mapped[int | None] = mapped_column(BigInteger)
    model_listing_count: Mapped[int | None] = mapped_column()

    # ── NLP-derived ──
    positive_signal_count: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    negative_signal_count: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    description_length: Mapped[int | None] = mapped_column()

    # ── Metadata ──
    computed_at: Mapped[datetime] = mapped_column(server_default="now()", nullable=False)

    # ── Relationships ──
    listing: Mapped["Listing"] = relationship(back_populates="features")

    def __repr__(self) -> str:
        return f"<ListingFeatures(listing_id={self.listing_id}, segment='{self.segment}')>"
