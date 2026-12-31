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
    churn_risk_test_cancellations: int
    lapsing_months: int
    lapsing_own_gaps: int
    lapsing_group_gaps: int
    forecast_weeks: int
    forecast_yearly_season_weeks: int
    pairs_multi_item_orders: int
    pairs_min_orders: int
    review_themes_reviews: int
    action_orders: int
    action_marketing_days: int
    action_reviews: int


MINIMUMS = Minimums(
    **tomllib.loads(Path(__file__).with_name("minimums.toml").read_text(encoding="utf-8"))
)
