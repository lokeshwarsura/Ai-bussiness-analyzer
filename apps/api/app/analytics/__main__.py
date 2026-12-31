"""Runs the analyses that wait, then ends: `python -m app.analytics`.

The worker starts this. The libraries of the analyses take more memory than the
whole worker, and only a process that ends gives it back. Import nothing here
that the analyses do not need, because this runs beside the worker.
"""

from app.analytics import runs
from app.core import process
from app.core.jobs import run_next


def main() -> None:
    process.set_up()
    process.first_to_go()
    while run_next(runs.LANE):
        pass


if __name__ == "__main__":
    main()
