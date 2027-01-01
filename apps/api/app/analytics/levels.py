"""How likely somebody is to cancel, in three words. The API uses this too, so it
stands apart from the model and its large libraries."""

from decimal import Decimal
from typing import Literal

Level = Literal["high", "medium", "low"]
LEVELS: dict[Level, Decimal] = {
    "high": Decimal("0.5"),  # more likely to cancel than to stay
    "medium": Decimal("0.2"),
    "low": Decimal(0),
}
"""The lowest chance of each level, the highest level first."""


def level_of(chance: str) -> Level:
    """From the chance as it is shown, so that 50% is never in two levels."""
    return next(level for level, least in LEVELS.items() if Decimal(chance) >= least)
