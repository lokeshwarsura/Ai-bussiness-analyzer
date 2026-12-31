"""Loads minimums.toml, the single list of how much data each analysis needs."""

import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Minimums:
    revenue_orders: int
    segments_customers: int
    churn_full_periods: int
    churn_risk_subscribers: int
    churn_risk_cancellations: int
    lapsing_months: int
    forecast_weeks: int
    forecast_yearly_season_weeks: int
    pairs_multi_item_orders: int
    review_themes_reviews: int


MINIMUMS = Minimums(
    **tomllib.loads(Path(__file__).with_name("minimums.toml").read_text(encoding="utf-8"))
)
