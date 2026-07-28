"""
Price history tracking — append-only time-series table.

Records every observed price for a listing, enabling:
- Price drop detection (motivated seller signal)
- Listing staleness analysis
- Market trend computation
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from kazikmi.models import Base

if TYPE_CHECKING:
    from kazikmi.models.listing import Listing


class PriceHistory(Base):
    """
    A single price observation for a listing at a point in time.

    Append-only: new row inserted each time a listing is re-scraped
    with a different price, or on the initial scrape.
    """

    __tablename__ = "price_history"
    __table_args__ = (
        Index("idx_price_history_listing", "listing_id", "observed_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    listing_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("listings.id", ondelete="CASCADE"), nullable=False
    )
    price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(
        server_default="now()", nullable=False
    )

    # Relationships
    listing: Mapped["Listing"] = relationship(back_populates="price_history")

    def __repr__(self) -> str:
        return (
            f"<PriceHistory(listing_id={self.listing_id}, "
            f"price={self.price}, observed_at={self.observed_at})>"
        )
