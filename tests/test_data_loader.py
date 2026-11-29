from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import Mock

import pytest
from alpaca.data.enums import DataFeed
from alpaca.data.models import BarSet
from alpaca.data.timeframe import TimeFrame

from lockean_lite.data_loader import load_historical_bars
from lockean_lite.market_evidence import MarketBar


START = datetime(2024, 1, 2, 14, 30, tzinfo=timezone.utc)
END = datetime(2024, 1, 2, 14, 31, tzinfo=timezone.utc)
EXPECTED = MarketBar(
    START, Decimal("10.25"), Decimal("11"), Decimal("10"), Decimal("10.50"), 125
)


def test_loads_alpaca_bars_with_iex():
    client = Mock()
    client.get_stock_bars.return_value = BarSet({
        "SPY": [{
            "t": START.isoformat(),
            "o": 10.25,
            "h": 11,
            "l": 10,
            "c": 10.50,
            "v": 125,
            "n": 5,
            "vw": 10.50,
        }],
    })

    bars = load_historical_bars(
        " spy ", start=START, end=END, timeframe=TimeFrame.Minute, client=client
    )

    assert bars == (EXPECTED,)
    request, = client.get_stock_bars.call_args.args
    assert request.symbol_or_symbols == "SPY"
    assert request.feed == DataFeed.IEX
    assert request.timeframe.value == TimeFrame.Minute.value
    # The SDK serializes request times as naive UTC.
    assert request.start == START.replace(tzinfo=None)
    assert request.end == END.replace(tzinfo=None)


def test_loads_local_samples_without_calling_alpaca(tmp_path):
    sample = tmp_path / "sample.csv"
    sample.write_text(
        "symbol,timestamp,open,high,low,close,volume\n"
        "SPY,2024-01-02T14:31:00Z,10,11,10,11,100\n"
        "QQQ,2024-01-02T14:30:00Z,20,21,20,21,100\n"
        "SPY,2024-01-02T09:30:00-05:00,10.25,11,10,10.50,125\n"
        "SPY,2024-01-02T14:29:00Z,10,11,10,11,100\n",
        encoding="utf-8",
    )
    client = Mock()

    bars = load_historical_bars(
        "SPY", start=START, end=END, sample_csv=sample, client=client
    )

    assert bars[0] == EXPECTED
    assert [bar.timestamp for bar in bars] == [START, END]
    client.get_stock_bars.assert_not_called()


def test_rejects_naive_window_before_request():
    client = Mock()
    with pytest.raises(ValueError, match="time zone"):
        load_historical_bars(
            "SPY", start=START.replace(tzinfo=None), end=END, client=client
        )
    client.get_stock_bars.assert_not_called()
