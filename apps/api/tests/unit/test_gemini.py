"""Which model of Google gets a request. A free key shares its models with
everybody, so the newest one is often busy, slow or used up for the day."""

import httpx2
import pytest

from app.assistant.gemini import PATIENCE, Gemini
from app.assistant.provider import Busy, KeyRefused, NotAccepted, Problem, Slow, UsedUp
from tests.provider import GeminiStandIn, refused

NEW, OLD, SMALL = "gemini-new", "gemini-old", "gemini-small"
BUSY = refused(503, "UNAVAILABLE")
SLOW = httpx2.ReadTimeout("slow")
GONE = refused(404, "NOT_FOUND")
PER_DAY = refused(
    429,
    "RESOURCE_EXHAUSTED",
    {"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]},
)


class Google:
    """The client, with a clock that the test moves."""

    def __init__(self, monkeypatch, *names: str) -> None:
        self.stand_in, self.now = GeminiStandIn(), 1000.0
        self.client = Gemini("not-a-real-key", names, httpx2.MockTransport(self.stand_in))
        monkeypatch.setattr("app.assistant.gemini.time.monotonic", lambda: self.now)

    def send(self, turn, seconds: float = 90):
        self.stand_in.turns = [turn]
        return self.client.send("Rules", [], ["How are we doing?"], seconds)

    def fails(self, turn, kind: type[Problem]) -> Problem:
        with pytest.raises(kind) as problem:
            self.send(turn)
        return problem.value

    @property
    def asked(self) -> list[str]:
        return [address.rsplit("/", 1)[1].split(":")[0] for address in self.stand_in.addresses]


@pytest.fixture
def google(monkeypatch) -> Google:
    return Google(monkeypatch, NEW, OLD, SMALL)


@pytest.mark.parametrize(
    ("turn", "kind"), [(BUSY, Busy), (SLOW, Slow), (PER_DAY, UsedUp), (GONE, NotAccepted)]
)
def test_the_next_request_goes_to_the_next_model(google, turn, kind):
    assert google.fails(turn, kind).elsewhere is True
    assert google.send("Hello.").text == "Hello."
    assert google.asked == [NEW, OLD]


def test_the_first_model_is_asked_again_when_it_has_rested(google):
    google.fails(BUSY, Busy)
    google.now += 50
    google.send("Hello.")
    google.now += 11
    google.send("Hello.")
    assert google.asked == [NEW, OLD, NEW]


def test_a_model_rests_as_long_as_google_says_but_never_only_a_moment(google):
    """Otherwise two models could send each other the same request again and again."""
    for delay, rest in (("0.5s", 60), ("90s", 90)):
        google.stand_in.addresses.clear()
        google.fails(refused(429, "RESOURCE_EXHAUSTED", {"retryDelay": delay}), Busy)
        google.now += rest - 1
        google.send("Hello.")
        google.now += 2
        google.send("Hello.")
        assert google.asked == [NEW, OLD, NEW]


def test_a_slow_model_rests_for_a_quarter_of_an_hour(google):
    """Somebody waits for it each time that it is tried."""
    google.fails(SLOW, Slow)
    google.now += 14 * 60
    google.send("Hello.")
    google.now += 61
    google.send("Hello.")
    assert google.asked == [NEW, OLD, NEW]


def test_a_model_that_is_used_up_rests_for_longer(google):
    google.fails(PER_DAY, UsedUp)
    google.now += 600
    google.send("Hello.")
    google.now += 3600
    google.send("Hello.")
    assert google.asked == [NEW, OLD, NEW]


def test_when_none_is_left_the_last_one_says_so(google):
    assert google.fails(BUSY, Busy).elsewhere is True
    assert google.fails(BUSY, Busy).elsewhere is True
    assert google.fails(BUSY, Busy).elsewhere is False
    google.send("Hello.")  # after a pause, the one that has rested longest
    assert google.asked == [NEW, OLD, SMALL, NEW]


def test_used_up_is_not_the_reason_while_another_is_only_busy(google):
    """Otherwise a person would wait until tomorrow for nothing."""
    google.fails(BUSY, Busy)
    google.fails(PER_DAY, UsedUp)
    found = google.fails(PER_DAY, Busy)
    assert (found.again, found.elsewhere) == (True, False)


def test_all_of_them_used_up(google):
    for _ in range(2):
        google.fails(PER_DAY, UsedUp)
    found = google.fails(PER_DAY, UsedUp)
    assert (found.again, found.elsewhere) == (False, False)


@pytest.mark.parametrize(
    ("turn", "kind"),
    [
        (refused(403, "PERMISSION_DENIED"), KeyRefused),
        (refused(400, "INVALID_ARGUMENT"), NotAccepted),
    ],
)
def test_what_every_model_would_refuse_is_not_sent_to_another(google, turn, kind):
    assert google.fails(turn, kind).elsewhere is False
    google.send("Hello.")
    assert google.asked == [NEW, NEW]


def test_nobody_waits_long_for_one_model_when_there_are_others(google):
    """Not for the last one either: the first may have rested by then."""
    google.fails(SLOW, Slow)
    google.fails(SLOW, Slow)
    google.send("Hello.")
    assert google.stand_in.patience == [PATIENCE, PATIENCE, PATIENCE]
    google.send("Hello.", seconds=20)
    assert google.stand_in.patience[-1] == 20


def test_a_single_model_behaves_as_before(monkeypatch):
    google = Google(monkeypatch, NEW)
    assert google.fails(BUSY, Busy).elsewhere is False
    google.send("Hello.")
    assert google.asked == [NEW, NEW] and google.stand_in.patience == [90, 90]


def test_the_log_says_which_model_is_resting(google, caplog):
    caplog.set_level("INFO")
    google.fails(BUSY, Busy)
    assert f"{NEW} rests for 60 seconds" in caplog.text
    assert "provider's own words" not in caplog.text
