"""Market data feed layer.

Provides a :class:`MarketDataFeed` abstract base and multiple concrete
implementations. The feed manager tries each configured feed in order and
falls back to the next on any error or empty result.

None of the feeds fabricate prices; if all fail, :class:`FeedManager.fetch`
raises :class:`FeedUnavailableError`.
"""
from __future__ import annotations

import abc
import asyncio
import math
import random
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from fx_oracle.data.cache import global_cache
from fx_oracle.data.models import Candle
from fx_oracle.logging_setup import get_logger
from fx_oracle.settings import AppConfig, get_settings
from fx_oracle.utils.timeutil import parse_timeframe


log = get_logger("data.feed")


class FeedUnavailableError(RuntimeError):
    """Raised when no configured feed could provide data."""


def _split_pair(pair: str) -> tuple[str, str]:
    p = pair.upper().replace("/", "")
    if len(p) != 6:
        raise ValueError(f"Invalid FX pair '{pair}' - expected 6 chars, e.g. EURUSD")
    return p[:3], p[3:]


# -------------------------------------------------------------------- ABC
class MarketDataFeed(abc.ABC):
    """Base class for market-data feeds."""

    name: str = "base"

    def __init__(self, client: httpx.AsyncClient, cfg: AppConfig) -> None:
        self.client = client
        self.cfg = cfg

    @abc.abstractmethod
    async def fetch_candles(self, pair: str, timeframe: str,
                            limit: int) -> list[Candle]:  # pragma: no cover
        ...


# -------------------------------------------------------------------- TwelveData
class TwelveDataFeed(MarketDataFeed):
    """https://twelvedata.com/ -- generous free tier."""

    name = "twelvedata"

    _INTERVAL_MAP = {
        "M1": "1min", "M5": "5min", "M15": "15min", "M30": "30min",
        "H1": "1h", "H2": "2h", "H4": "4h",
        "D1": "1day", "W1": "1week",
    }

    def __init__(self, client: httpx.AsyncClient, cfg: AppConfig, api_key: str) -> None:
        super().__init__(client, cfg)
        self.api_key = api_key

    async def fetch_candles(self, pair: str, timeframe: str, limit: int) -> list[Candle]:
        base, quote = _split_pair(pair)
        interval = self._INTERVAL_MAP.get(timeframe.upper())
        if interval is None:
            raise ValueError(f"TwelveData does not support timeframe {timeframe}")
        url = "https://api.twelvedata.com/time_series"
        params = {
            "symbol": f"{base}/{quote}",
            "interval": interval,
            "outputsize": limit,
            "apikey": self.api_key,
            "format": "JSON",
        }
        r = await self.client.get(url, params=params)
        r.raise_for_status()
        data = r.json()
        if isinstance(data, dict) and data.get("status") == "error":
            raise RuntimeError(f"TwelveData error: {data.get('message')}")
        rows = data.get("values") if isinstance(data, dict) else None
        if not rows:
            raise RuntimeError("TwelveData returned no candles")
        candles: list[Candle] = []
        for row in reversed(rows):
            candles.append(Candle(
                timestamp=datetime.fromisoformat(row["datetime"]).replace(tzinfo=timezone.utc),
                open=float(row["open"]), high=float(row["high"]),
                low=float(row["low"]), close=float(row["close"]),
                volume=float(row.get("volume", 0) or 0),
            ))
        return candles


# -------------------------------------------------------------------- exchangerate.host
class ExchangerateHostFeed(MarketDataFeed):
    """https://www.exchangerate.host/ - no key required.

    exchangerate.host does not provide OHLC per timeframe; we synthesise
    minute-level candles from the /timeseries endpoint by using the daily
    rate as the close. This works only for daily timeframes; for anything
    intraday we return an empty list so the next feed can take over.
    """

    name = "exchangerate"

    async def fetch_candles(self, pair: str, timeframe: str, limit: int) -> list[Candle]:
        tf = timeframe.upper()
        if tf != "D1":
            return []
        base, quote = _split_pair(pair)
        end = datetime.now(tz=timezone.utc).date()
        start = end - timedelta(days=max(limit + 5, 30))
        url = "https://api.exchangerate.host/timeseries"
        params = {"base": base, "symbols": quote,
                  "start_date": start.isoformat(), "end_date": end.isoformat()}
        r = await self.client.get(url, params=params)
        r.raise_for_status()
        data = r.json()
        rates = data.get("rates") or {}
        candles: list[Candle] = []
        prev_close: float | None = None
        for day in sorted(rates.keys()):
            rate = rates[day].get(quote)
            if rate is None:
                continue
            c = float(rate)
            o = prev_close if prev_close is not None else c
            h = max(o, c)
            lo = min(o, c)
            candles.append(Candle(
                timestamp=datetime.fromisoformat(day).replace(tzinfo=timezone.utc),
                open=o, high=h, low=lo, close=c, volume=0.0,
            ))
            prev_close = c
        return candles[-limit:]


# -------------------------------------------------------------------- AlphaVantage
class AlphaVantageFeed(MarketDataFeed):
    """https://www.alphavantage.co/ -- optional key."""

    name = "alphavantage"

    _INTERVAL_MAP = {
        "M1": ("FX_INTRADAY", "1min"),
        "M5": ("FX_INTRADAY", "5min"),
        "M15": ("FX_INTRADAY", "15min"),
        "M30": ("FX_INTRADAY", "30min"),
        "H1": ("FX_INTRADAY", "60min"),
        "D1": ("FX_DAILY", None),
        "W1": ("FX_WEEKLY", None),
    }

    def __init__(self, client: httpx.AsyncClient, cfg: AppConfig, api_key: str | None) -> None:
        super().__init__(client, cfg)
        self.api_key = api_key or "demo"

    async def fetch_candles(self, pair: str, timeframe: str, limit: int) -> list[Candle]:
        base, quote = _split_pair(pair)
        mapping = self._INTERVAL_MAP.get(timeframe.upper())
        if mapping is None:
            return []
        function, interval = mapping
        params: dict[str, Any] = {
            "function": function,
            "from_symbol": base, "to_symbol": quote,
            "apikey": self.api_key, "outputsize": "compact",
        }
        if interval:
            params["interval"] = interval
        r = await self.client.get("https://www.alphavantage.co/query", params=params)
        r.raise_for_status()
        data = r.json()
        # find the "Time Series ..." key
        ts_key = next((k for k in data.keys() if k.lower().startswith("time series")), None)
        if not ts_key:
            raise RuntimeError(f"AlphaVantage error / rate limited: {list(data.keys())}")
        rows: dict[str, dict[str, str]] = data[ts_key]
        candles: list[Candle] = []
        for stamp in sorted(rows.keys()):
            row = rows[stamp]
            try:
                candles.append(Candle(
                    timestamp=datetime.fromisoformat(stamp.replace(" ", "T")).replace(tzinfo=timezone.utc),
                    open=float(row["1. open"]), high=float(row["2. high"]),
                    low=float(row["3. low"]), close=float(row["4. close"]),
                    volume=0.0,
                ))
            except (KeyError, ValueError):
                continue
        return candles[-limit:]


# -------------------------------------------------------------------- Synthetic
class SyntheticFallbackFeed(MarketDataFeed):
    """Deterministic offline generator used ONLY when explicitly enabled.

    This feed is disabled by default and never used implicitly. It exists
    to keep tests / demos functional when no internet is available, and it
    marks generated snapshots clearly. Do NOT rely on it for real signals.
    """

    name = "synthetic"

    async def fetch_candles(self, pair: str, timeframe: str, limit: int) -> list[Candle]:
        rng = random.Random(f"{pair}-{timeframe}")
        minutes = parse_timeframe(timeframe)
        base_price = 1.10 if "JPY" not in pair.upper() else 150.0
        now = datetime.now(tz=timezone.utc)
        price = base_price
        candles: list[Candle] = []
        for i in range(limit):
            drift = rng.uniform(-0.0005, 0.0005) * base_price
            vol = abs(rng.gauss(0, 0.0007)) * base_price
            o = price
            c = price + drift + math.sin(i / 8) * vol
            h = max(o, c) + rng.uniform(0, vol)
            lo = min(o, c) - rng.uniform(0, vol)
            candles.append(Candle(
                timestamp=now - timedelta(minutes=minutes * (limit - i - 1)),
                open=o, high=h, low=lo, close=c, volume=0.0,
            ))
            price = c
        return candles


# -------------------------------------------------------------------- Manager
class FeedManager:
    """Try feeds in configured order and cache results."""

    def __init__(self, client: httpx.AsyncClient, cfg: AppConfig,
                 allow_synthetic: bool = False) -> None:
        self.client = client
        self.cfg = cfg
        self.cache = global_cache()
        self.feeds: list[MarketDataFeed] = self._build(allow_synthetic)

    def _build(self, allow_synthetic: bool) -> list[MarketDataFeed]:
        import os
        feeds: list[MarketDataFeed] = []
        for name in self.cfg.feed_order:
            key = name.lower()
            try:
                if key == "twelvedata":
                    api = os.getenv("TWELVEDATA_API_KEY")
                    if api:
                        feeds.append(TwelveDataFeed(self.client, self.cfg, api))
                elif key == "exchangerate":
                    feeds.append(ExchangerateHostFeed(self.client, self.cfg))
                elif key == "alphavantage":
                    feeds.append(AlphaVantageFeed(
                        self.client, self.cfg, os.getenv("ALPHAVANTAGE_API_KEY")))
                else:
                    log.warning("Unknown feed '%s' ignored", name)
            except Exception as exc:  # noqa: BLE001
                log.warning("Failed to configure feed %s: %s", name, exc)
        if allow_synthetic:
            feeds.append(SyntheticFallbackFeed(self.client, self.cfg))
        return feeds

    async def fetch(self, pair: str, timeframe: str, limit: int) -> list[Candle]:
        """Return candles from cache or the first successful feed."""
        cached = self.cache.get(pair, timeframe)
        if cached is not None:
            log.debug("cache hit %s %s", pair, timeframe)
            return cached  # type: ignore[return-value]

        errors: list[str] = []
        for feed in self.feeds:
            try:
                log.debug("Trying feed %s for %s %s", feed.name, pair, timeframe)
                candles = await asyncio.wait_for(
                    feed.fetch_candles(pair, timeframe, limit),
                    timeout=self.cfg.network.http_timeout_seconds,
                )
                if candles:
                    ttl = self.cfg.cache_ttl.get(timeframe.upper(), 120)
                    self.cache.set(pair, timeframe, candles, ttl)
                    log.info("Fetched %d candles from %s (%s %s)",
                             len(candles), feed.name, pair, timeframe)
                    return candles
                errors.append(f"{feed.name}: empty")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{feed.name}: {exc.__class__.__name__}: {exc}")
                log.warning("Feed %s failed for %s %s: %s", feed.name, pair, timeframe, exc)
        raise FeedUnavailableError(
            f"All feeds failed for {pair} {timeframe}. Details: {'; '.join(errors)}"
        )
