"""The forecast is an analysis that runs in the worker too."""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def _allow(*kinds: str) -> None:
    listed = ", ".join(f"'{kind}'" for kind in kinds)
    op.execute("alter table analysis_run drop constraint analysis_run_kind_check")
    op.execute(
        "alter table analysis_run add constraint analysis_run_kind_check"
        f" check (kind in ({listed}))"
    )


def upgrade() -> None:
    _allow("churn_risk", "review_themes", "forecast")


def downgrade() -> None:
    # A forecast can be worked out again, so nothing is lost.
    op.execute("delete from analysis_run where kind = 'forecast'")
    _allow("churn_risk", "review_themes")
