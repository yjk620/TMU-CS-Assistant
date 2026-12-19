import httpx
import pytest

from app import voyage


class FakeClient:
    """Returns the given status codes in order; 200 responses carry one embedding."""

    def __init__(self, statuses):
        self.statuses = list(statuses)
        self.calls = 0

    def post(self, url, json):
        self.calls += 1
        status = self.statuses.pop(0)
        body = {"data": [{"index": 0, "embedding": [0.5]}]} if status == 200 else {}
        return httpx.Response(status, json=body, request=httpx.Request("POST", url))


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    waits = []
    monkeypatch.setattr(voyage.time, "sleep", waits.append)
    return waits


def test_one_attempt_gives_up_at_once_on_rate_limit(no_sleep):
    client = FakeClient([429])
    with pytest.raises(voyage.VoyageUnavailable):
        voyage.embed_batch(client, ["q"], "query", attempts=1)
    assert client.calls == 1
    assert no_sleep == []


def test_retries_then_succeeds(no_sleep):
    client = FakeClient([429, 503, 200])
    assert voyage.embed_batch(client, ["q"], "query", attempts=5) == [[0.5]]
    assert client.calls == 3
    assert no_sleep == [20, 40]


def test_no_wait_after_the_last_attempt(no_sleep):
    client = FakeClient([429, 429])
    with pytest.raises(voyage.VoyageUnavailable):
        voyage.embed_batch(client, ["q"], "query", attempts=2)
    assert no_sleep == [20]


def test_client_errors_are_not_retried():
    client = FakeClient([400])
    with pytest.raises(httpx.HTTPStatusError):
        voyage.embed_batch(client, ["q"], "query", attempts=5)
    assert client.calls == 1
