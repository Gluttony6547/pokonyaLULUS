"""API response models."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict


class StockOut(BaseModel):
    symbol: str
    name: str
    sector: str | None = None
    is_active: bool
    first_price_date: date | None = None
    last_price_date: date | None = None
    last_close: float | None = None
    # Oldest reference date the historical lookup accepts for this ticker.
    earliest_reference_date: date | None = None
    # First session with enough closes for every horizon; the picker's minimum.
    first_usable_reference_date: date | None = None
    price_session_count: int = 0


class IntradayQuoteOut(BaseModel):
    symbol: str
    price: float
    observed_at: datetime
    source: str = "Yahoo Finance"


class UpdateLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_at: datetime
    trigger_type: str
    status: str
    rows_inserted: int
    message: str | None = None


class ModelVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    symbol: str
    horizon_days: int
    trained_at: datetime
    data_until: date
    metrics: dict
    config: dict
    artifact_path: str
    artifact_sha256: str
    is_active: bool


class SignalOut(BaseModel):
    symbol: str
    horizon_days: int
    data_as_of: date
    target_date: date | None = None
    signal: str
    last_close: float
    predicted_price: float | None = None
    return_pct: float
    threshold_pct: float
    ood_z: float
    ood_flag: bool
    warnings: str | None = None
    created_at: datetime
    model_version_id: int
    model_artifact: str | None = None
    model_metrics: dict | None = None


class SignalsResponse(BaseModel):
    symbol: str
    name: str
    last_price_date: date | None = None
    last_close: float | None = None
    signals: list[SignalOut]


class HistoricalSignalOut(BaseModel):
    """One horizon recomputed at a reference date; no stored prediction behind it."""

    model_config = ConfigDict(from_attributes=True)

    symbol: str
    horizon_days: int
    data_as_of: date
    target_date: date
    reference_close: float
    predicted_price: float
    return_pct: float
    threshold_pct: float
    signal: str
    ood_z: float
    ood_flag: bool
    warnings: str | None = None
    model_artifact: str | None = None
    model_version_id: int | None = None
    actual_close: float | None = None
    actual_date: date | None = None
    actual_return_pct: float | None = None
    actual_signal: str | None = None
    prediction_error_pct: float | None = None
    direction_correct: bool | None = None
    outcome_status: str = "pending"
    outcome_approximate: bool = False


class ScorecardOut(BaseModel):
    realized: int
    pending: int
    no_price: int
    corporate_action: int
    direction_correct: int
    direction_total: int
    mean_abs_error_pct: float | None = None


class HistoricalSignalsOut(BaseModel):
    symbol: str
    name: str
    reference_date: date
    reference_close: float
    first_price_date: date
    last_price_date: date
    earliest_reference_date: date
    first_usable_reference_date: date | None = None
    signals: list[HistoricalSignalOut]
    scorecard: ScorecardOut
    warnings: list[str]


class PriceRow(BaseModel):
    trade_date: date
    open: float
    high: float
    low: float
    close: float
    volume: int


class PriceResponse(BaseModel):
    symbol: str
    rows: list[PriceRow]
    context: dict[str, float | None]


class TrainingJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    symbol: str
    horizon_days: int
    status: str
    requested_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error_message: str | None = None
    model_version_id: int | None = None


class TrainingRequest(BaseModel):
    symbol: str
    horizon_days: int
    force: bool = False


class TrainingAccepted(BaseModel):
    reused: bool
    message: str
    job: TrainingJobOut | None = None
    model_version: ModelVersionOut | None = None


class DailySentimentOut(BaseModel):
    """One session's fused news counts from the research corpus."""

    trade_date: date
    positive: int
    negative: int
    total_news: int
    sentiment: str | None = None


class NewsArticleOut(BaseModel):
    """A headline the research labelled, with its source for the reader."""

    title: str
    url: str
    publisher: str | None = None
    published_at: date
    sentiment: str


class NewsCoverageOut(BaseModel):
    """The span the corpus actually covers, so an empty window reads honestly."""

    first_date: date
    last_date: date
    labelled_headlines: int


class NewsResponse(BaseModel):
    symbol: str
    name: str
    coverage: NewsCoverageOut | None = None
    daily: list[DailySentimentOut]
    articles: list[NewsArticleOut]


class HealthOut(BaseModel):
    status: str
    version: str
    storage_backend: str
    stocks: int
    price_rows: int
    prediction_rows: int
    artifacts: dict[str, int]
    last_update: UpdateLogOut | None = None
    # The scheduled slot that is currently waiting to run, if one is overdue.
    pending_slot: datetime | None = None
