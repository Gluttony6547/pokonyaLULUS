"""The research news corpus, served read-only.

Nothing here scrapes. The service displays what the reference research already
produced and labelled, so every headline and every count traces to a file in the
repository. Coverage therefore ends where the corpus ends, and the API reports
that range so the dashboard can say "no news in this window" instead of showing
a zero that reads like neutral sentiment.
"""

from __future__ import annotations

import ast
from datetime import date
from functools import lru_cache

import pandas as pd

from . import config

# The fused series encodes the notebook's apply_sentiment result as an integer.
SENTIMENT_FOR_CODE = {-1: "negative", 0: None, 1: "mixed", 2: "positive"}

DAILY_COLUMNS = ("datetime", "negative", "positive", "total_news", "sentiment")
ARTICLE_COLUMNS = ("published_date", "title", "url", "publisher", "sentiment")


class NewsUnavailable(RuntimeError):
    """The corpus for a ticker is missing or unreadable."""


@lru_cache(maxsize=8)
def _daily_frame(symbol: str) -> pd.DataFrame:
    try:
        frame = pd.read_csv(config.fusion_file(symbol), usecols=list(DAILY_COLUMNS))
    except (config.ConfigurationError, OSError, ValueError) as error:
        raise NewsUnavailable(f"korpus sentimen {symbol} tidak terbaca: {error}") from error

    frame = frame.copy()
    frame["trade_date"] = pd.to_datetime(frame["datetime"], errors="coerce").dt.date
    frame = frame.dropna(subset=["trade_date"])
    for column in ("negative", "positive", "total_news"):
        frame[column] = frame[column].fillna(0).astype(int)
    # An object Series keeps the None that "no news" maps to. A plain list
    # assignment would let pandas turn it into NaN, which is not a sentiment.
    frame["sentiment"] = pd.Series(
        [
            SENTIMENT_FOR_CODE.get(int(code)) if pd.notna(code) else None
            for code in frame["sentiment"]
        ],
        index=frame.index,
        dtype="object",
    )
    return frame[["trade_date", "negative", "positive", "total_news", "sentiment"]]


def _publisher_name(raw: str) -> str:
    """The outlet name from a publisher cell.

    The corpus stores Google News publishers as the repr of a feedparser dict,
    so the cell reads "{'href': ..., 'title': 'CNBC Indonesia'}". The title is
    the name a reader recognises; anything else is passed through.
    """
    text = raw.strip()
    if not text.startswith("{"):
        return text
    try:
        parsed = ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return text
    if not isinstance(parsed, dict):
        return text
    return str(parsed.get("title") or parsed.get("href") or "").strip()


@lru_cache(maxsize=8)
def _article_frame(symbol: str) -> pd.DataFrame:
    try:
        frame = pd.read_csv(config.headlines_file(symbol), usecols=list(ARTICLE_COLUMNS))
    except (config.ConfigurationError, OSError, ValueError) as error:
        raise NewsUnavailable(f"daftar berita {symbol} tidak terbaca: {error}") from error

    frame = frame.copy()
    frame["published_at"] = pd.to_datetime(frame["published_date"], errors="coerce").dt.date
    frame = frame.dropna(subset=["published_at", "title", "url"])
    frame["sentiment"] = frame["sentiment"].astype(str).str.strip().str.lower()
    frame["publisher"] = frame["publisher"].fillna("").astype(str).map(_publisher_name)
    return frame[["published_at", "title", "url", "publisher", "sentiment"]]


def reset_cache() -> None:
    """Drop cached corpus frames (tests that repoint the research directory)."""
    _daily_frame.cache_clear()
    _article_frame.cache_clear()


def coverage(symbol: str) -> dict | None:
    """First and last date the corpus covers, with how many titled rows it holds."""
    articles = _article_frame(symbol)
    if articles.empty:
        return None
    return {
        "first_date": min(articles["published_at"]),
        "last_date": max(articles["published_at"]),
        "labelled_headlines": int(len(articles)),
    }


def daily_sentiment(
    symbol: str, day: date | None = None, start: date | None = None,
    end: date | None = None, limit: int = 30,
) -> list[dict]:
    """Per-session counts, newest first.

    `day` narrows to one session; `start`/`end` bound a window. Days without
    news are included when they have a fused row, because "no news" is a fact
    the reader can see rather than an absence to hide.
    """
    frame = _daily_frame(symbol)
    if day is not None:
        frame = frame[frame["trade_date"] == day]
    else:
        if start is not None:
            frame = frame[frame["trade_date"] >= start]
        if end is not None:
            frame = frame[frame["trade_date"] <= end]
    frame = frame.sort_values("trade_date", ascending=False).head(limit)
    return [
        {
            "trade_date": row.trade_date,
            "positive": int(row.positive),
            "negative": int(row.negative),
            "total_news": int(row.total_news),
            "sentiment": row.sentiment,
        }
        for row in frame.itertuples(index=False)
    ]


def headlines(
    symbol: str, day: date | None = None, start: date | None = None,
    end: date | None = None, limit: int = 20,
) -> list[dict]:
    """Labelled headlines, newest first."""
    frame = _article_frame(symbol)
    if day is not None:
        frame = frame[frame["published_at"] == day]
    else:
        if start is not None:
            frame = frame[frame["published_at"] >= start]
        if end is not None:
            frame = frame[frame["published_at"] <= end]
    frame = frame.sort_values(["published_at", "title"], ascending=[False, True]).head(limit)
    return [
        {
            "published_at": row.published_at,
            "title": row.title,
            "url": row.url,
            "publisher": row.publisher or None,
            "sentiment": row.sentiment,
        }
        for row in frame.itertuples(index=False)
    ]
