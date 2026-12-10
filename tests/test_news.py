"""The research news corpus: what it serves, and what it refuses to invent."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from idx_signal import config, news
from idx_signal.api import app


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    """A three-session, three-headline corpus, so the tests read their own data."""
    fusion = tmp_path / "fusion.csv"
    pd.DataFrame(
        {
            "datetime": ["2023-09-21", "2023-09-22", "2023-09-25", "2023-09-26"],
            "negative": [7, 4, 5, 0],
            "positive": [10, 11, 24, 0],
            "total_news": [17, 15, 29, 0],
            "sentiment": [2, -1, 2, 0],
        }
    ).to_csv(fusion, index=False)

    headlines = tmp_path / "headlines.csv"
    pd.DataFrame(
        {
            "published_date": ["2023-09-25", "2023-09-25", "2023-09-22"],
            "title": ["Laba ADRO naik", "Rugi ANTM melebar", "Dividen dibagikan"],
            "url": ["https://a/1", "https://a/2", "https://a/3"],
            "publisher": ["Bisnis", "Kontan", "CNBC"],
            "sentiment": ["positive", "negative", "positive"],
        }
    ).to_csv(headlines, index=False)

    monkeypatch.setattr(config, "fusion_file", lambda symbol: fusion)
    monkeypatch.setattr(config, "headlines_file", lambda symbol: headlines)
    news.reset_cache()
    yield tmp_path
    news.reset_cache()


def test_coverage_reports_the_span_and_the_row_count(corpus):
    span = news.coverage("ADRO")

    assert span == {
        "first_date": date(2023, 9, 22),
        "last_date": date(2023, 9, 25),
        "labelled_headlines": 3,
    }


def test_daily_sentiment_decodes_the_fused_codes(corpus):
    rows = news.daily_sentiment("ADRO", limit=5)

    assert [row["trade_date"] for row in rows] == [
        date(2023, 9, 26),
        date(2023, 9, 25),
        date(2023, 9, 22),
        date(2023, 9, 21),
    ]
    assert rows[1]["sentiment"] == "positive"
    assert rows[2]["sentiment"] == "negative"
    assert rows[0]["sentiment"] is None, "a day without news is not neutral sentiment"


def test_daily_sentiment_for_one_session_returns_only_that_session(corpus):
    rows = news.daily_sentiment("ADRO", day=date(2023, 9, 25))

    assert len(rows) == 1
    assert rows[0]["total_news"] == 29


def test_headlines_for_one_session_are_newest_first_and_bounded(corpus):
    rows = news.headlines("ADRO", day=date(2023, 9, 25), limit=1)

    assert len(rows) == 1
    assert rows[0]["title"] == "Laba ADRO naik"
    assert rows[0]["url"] == "https://a/1"


def test_a_publisher_saved_as_a_dict_string_is_read_as_its_title(tmp_path, monkeypatch):
    headlines = tmp_path / "headlines.csv"
    pd.DataFrame(
        {
            "published_date": ["2023-09-25"],
            "title": ["Laba ADRO naik"],
            "url": ["https://a/1"],
            "publisher": [
                "{'href': 'https://www.cnbcindonesia.com', 'title': 'CNBC Indonesia'}"
            ],
            "sentiment": ["positive"],
        }
    ).to_csv(headlines, index=False)
    monkeypatch.setattr(config, "headlines_file", lambda symbol: headlines)
    news.reset_cache()

    try:
        rows = news.headlines("ADRO")
    finally:
        news.reset_cache()

    assert rows[0]["publisher"] == "CNBC Indonesia"


def test_a_window_outside_the_corpus_returns_empty_lists_not_an_error(corpus):
    assert news.headlines("ADRO", day=date(2026, 12, 1)) == []
    assert news.daily_sentiment("ADRO", day=date(2026, 12, 1)) == []


def test_the_endpoint_returns_headlines_with_their_source(client, corpus):
    response = client.get("/api/v1/news/ADRO?date=2023-09-25")

    assert response.status_code == 200
    body = response.json()
    assert body["symbol"] == "ADRO"
    assert body["coverage"]["labelled_headlines"] == 3
    assert len(body["articles"]) == 2
    assert {article["sentiment"] for article in body["articles"]} == {"positive", "negative"}
    assert all(article["url"].startswith("https://") for article in body["articles"])
    assert body["daily"][0]["total_news"] == 29


def test_the_endpoint_without_a_date_returns_the_newest_corpus_rows(client, corpus):
    response = client.get("/api/v1/news/ADRO?limit=2")

    assert response.status_code == 200
    body = response.json()
    assert len(body["articles"]) == 2
    assert body["articles"][0]["published_at"] == "2023-09-25"
    assert len(body["daily"]) == 4


def test_the_endpoint_rejects_an_unknown_ticker(client, corpus):
    assert client.get("/api/v1/news/XXXX").status_code == 404


def test_the_endpoint_rejects_a_malformed_date(client, corpus):
    response = client.get("/api/v1/news/ADRO?date=25-09-2023")

    assert response.status_code == 422
    assert "YYYY-MM-DD" in response.json()["detail"]


def test_a_missing_corpus_degrades_with_503_rather_than_a_wrong_answer(client, monkeypatch):
    def missing(symbol):
        raise config.ConfigurationError("not shipped")

    monkeypatch.setattr(config, "headlines_file", missing)
    news.reset_cache()

    response = client.get("/api/v1/news/ADRO")

    assert response.status_code == 503
    assert "tidak terbaca" in response.json()["detail"]
