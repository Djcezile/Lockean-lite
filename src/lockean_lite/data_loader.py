"""Load stock OHLCV bars from Alpaca IEX or an explicit local sample."""

from collections.abc import Iterator
import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from alpaca.common.enums import Sort
from alpaca.data.enums import DataFeed
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame

from lockean_lite.alpaca_credentials import load_alpaca_credentials_from_environment
from lockean_lite.market_evidence import MarketBar


def _utc(timestamp: datetime) -> datetime:
    if timestamp.utcoffset() is None:
        raise ValueError("Bar timestamps and request bounds must include a time zone")
    return timestamp.astimezone(timezone.utc)


def _market_bar(timestamp, open_price, high, low, close, volume) -> MarketBar:
    try:
        prices = tuple(Decimal(str(value)) for value in (open_price, high, low, close))
        shares = Decimal(str(volume))
    except InvalidOperation as error:
        raise ValueError("Bar prices and volume must be numeric") from error
    if any(not price.is_finite() or price < 0 for price in prices):
        raise ValueError("Bar prices must be finite and nonnegative")
    open_price, high, low, close = prices
    if high < max(open_price, low, close) or low > min(open_price, close):
        raise ValueError("Bar prices fall outside the low-to-high range")
    if not shares.is_finite() or shares < 0 or shares != shares.to_integral_value():
        raise ValueError("Bar volume must be a nonnegative whole number")
    return MarketBar(_utc(timestamp), open_price, high, low, close, int(shares))


def _read_sample(
    path: str | Path, symbol: str, start: datetime, end: datetime
) -> Iterator[MarketBar]:
    required = {"symbol", "timestamp", "open", "high", "low", "close", "volume"}
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        if not required.issubset(rows.fieldnames or ()):
            raise ValueError(
                "Sample CSV requires symbol, timestamp, open, high, low, close, volume"
            )
        for row in rows:
            if (row["symbol"] or "").strip().upper() != symbol:
                continue
            timestamp = _utc(datetime.fromisoformat(row["timestamp"] or ""))
            if start <= timestamp <= end:
                yield _market_bar(
                    timestamp,
                    row["open"], row["high"], row["low"], row["close"], row["volume"],
                )


def load_historical_bars(
    symbol: str,
    *,
    start: datetime,
    end: datetime,
    timeframe: TimeFrame = TimeFrame.Day,
    sample_csv: str | Path | None = None,
    client: StockHistoricalDataClient | None = None,
) -> tuple[MarketBar, ...]:
    """Return bars ordered by UTC timestamp within the inclusive request bounds.

    A sample CSV supplies bars at their recorded resolution and bypasses Alpaca.
    For IEX, supply an SDK client or set ALPACA_API_KEY and ALPACA_SECRET_KEY.
    Timestamps label bars as provided by the source.
    """
    symbol = symbol.strip().upper()
    if not symbol:
        raise ValueError("A stock symbol is required")
    start, end = _utc(start), _utc(end)
    if start > end:
        raise ValueError("Start must be at or before end")

    if sample_csv is not None:
        bars = _read_sample(sample_csv, symbol, start, end)
        return tuple(sorted(bars, key=lambda bar: bar.timestamp))

    if client is None:
        credentials = load_alpaca_credentials_from_environment()
        client = StockHistoricalDataClient(credentials.api_key, credentials.secret_key)
    request = StockBarsRequest(
        symbol_or_symbols=symbol,
        timeframe=timeframe,
        start=start,
        end=end,
        sort=Sort.ASC,
        feed=DataFeed.IEX,
    )
    response = client.get_stock_bars(request)
    bars = (
        _market_bar(bar.timestamp, bar.open, bar.high, bar.low, bar.close, bar.volume)
        for bar in response.data.get(symbol, ())
        if start <= _utc(bar.timestamp) <= end
    )
    return tuple(sorted(bars, key=lambda bar: bar.timestamp))
