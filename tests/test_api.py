"""API layer, billing disabled (no WALLET_ADDR). Live YouTube for /transcript."""
import os
import tempfile

os.environ["USAGE_PATH"] = os.path.join(tempfile.mkdtemp(), "usage.csv")

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_index_and_health():
    assert "pays only on delivered" in client.get("/").json()["description"].lower()
    assert client.get("/healthz").json()["ok"]


def test_transcript_json_and_text():
    r = client.get("/transcript", params={"video": "jNQXAC9IVRw"})
    assert r.status_code == 200
    body = r.json()
    assert body["segments"] and "elephants" in body["text"]
    r = client.get("/transcript", params={"video": "jNQXAC9IVRw", "format": "srt"})
    assert r.status_code == 200 and "-->" in r.text


def test_bad_format_400():
    assert client.get("/transcript", params={"video": "x", "format": "xml"}).status_code == 400


def test_no_captions_404_says_not_charged():
    r = client.get("/transcript", params={"video": "jNQXAC9IVRw", "lang": "xx"})
    assert r.status_code == 404 and "not charged" in r.json()["detail"]


def test_usage_rows_written():
    with open(os.environ["USAGE_PATH"]) as f:
        lines = f.read().strip().splitlines()
    assert lines[0].startswith("ts,endpoint,")
    assert len(lines) >= 4  # header + the billable calls above
