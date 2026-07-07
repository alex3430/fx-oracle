# FX-Oracle

Multi-provider AI-ensemble Forex signal analyzer. Runs on Python 3.13 in
Termux on Android (also works on any Linux/macOS/Windows terminal).

FX-Oracle fetches live OHLCV data, computes a full local technical-analysis
snapshot (indicators, structure, patterns, volatility), asks **multiple AI
providers in parallel** for a directional signal, and merges the responses
through a weighted-ensemble voting engine into a single, high-confidence
recommendation displayed in a beautiful Rich terminal dashboard.

> Educational research tool. Signals are AI-generated and **NOT financial
> advice**. Trade at your own risk.

---

## Features

* Async, non-blocking Python 3.13 core (httpx + asyncio).
* Pure-Python indicators — no pandas, numpy, TA-Lib, or scipy.
* Multi-timeframe consensus: M5 / M15 / H1 / H4 / D1 by default.
* Six AI providers out of the box: OpenRouter, Google Gemini, Groq,
  Hugging Face, Cloudflare Workers AI, AIMLAPI. Adding another provider is
  a matter of subclassing `AIProvider` and adding one YAML entry.
* Weighted ensemble voting with configurable rejection rules
  (min providers, min agreement ratio, min final confidence).
* Trade plan: entry zone, ATR-based stop-loss, structure-based
  take-profit, R:R validation (JPY pair aware).
* Circuit breaker per provider (auto-disable after N failures, auto-recover).
* Beautiful Rich dashboard with confidence meters, MTF table, and
  reasoning panels.
* Robust JSON parsing: raw, fenced, embedded, malformed — always safe.
* Structured rotating logs at `logs/fx_oracle.log`.

---

## Install (Termux)

```
pkg install git
git clone <this-repo> fx-oracle && cd fx-oracle
bash install.sh
cp .env.example .env   # (created automatically the first time)
nano .env              # paste any AI keys you have
```

See `INSTALL.md` for step-by-step Termux instructions.

---

## Usage

```
python -m fx_oracle EURUSD                     # single analysis, default TFs
python -m fx_oracle GBPJPY -t M15 H1 H4        # custom timeframes
python -m fx_oracle EURUSD --loop --interval 300
python -m fx_oracle EURUSD --no-ai             # local TA only
python -m fx_oracle EURUSD --json              # machine-readable output
python -m fx_oracle --list-providers           # provider config
python -m fx_oracle --check                    # validate config + ping
```

CLI flags:

| Flag                   | Meaning                                     |
|------------------------|---------------------------------------------|
| `pair`                 | Currency pair, e.g. `EURUSD` (default from config)|
| `-t`, `--timeframes`   | Space-separated list, e.g. `-t M15 H1 H4`   |
| `--once`               | Single run (default)                        |
| `--loop`               | Repeat every `--interval` seconds           |
| `--interval N`         | Seconds between loop refreshes (default 300)|
| `--verbose`            | Debug logs to console                       |
| `--json`               | Emit the Decision object as JSON            |
| `--no-ai`              | Local technical analysis only               |
| `--list-providers`     | Show configured providers                   |
| `--check`              | Validate config + provider readiness        |

---

## Configuration

Two YAML files under `config/`:

* `config.yaml` — pairs, timeframes, feed order, cache TTLs, ensemble
  thresholds, risk parameters, network options, UI toggles.
* `providers.yaml` — one entry per AI provider with `weight`, `model`,
  `base_url`, `api_key_env`, `timeout_seconds`, `max_retries`.

Enabling/disabling/re-weighting a provider requires **no code changes**.

Environment variables are loaded from `.env` (never committed).

---

## Architecture (ASCII)

```
                       ┌──────────────────────────┐
                       │       CLI (cli.py)       │
                       └────────────┬─────────────┘
                                    │
                       ┌────────────▼─────────────┐
                       │  FeedManager (data/feed) │
                       │  TwelveData ▸ ER.host    │
                       │  ▸ AlphaVantage ▸ ...    │
                       └────────────┬─────────────┘
                                    │
                       ┌────────────▼─────────────┐
                       │ Composer + Indicators    │
                       │ Trend / Structure /      │
                       │ Candles / Vol / Momentum │
                       └────────────┬─────────────┘
                                    │
                    ┌───────────────▼───────────────┐
                    │  AIProvider fan-out (asyncio) │
                    │  OpenRouter | Gemini | Groq   │
                    │  HuggingFace | CF | AIMLAPI   │
                    └───────────────┬───────────────┘
                                    │
                       ┌────────────▼─────────────┐
                       │  Ensemble voting engine  │
                       │  weights * confidence    │
                       │  + rejection rules       │
                       └────────────┬─────────────┘
                                    │
                       ┌────────────▼─────────────┐
                       │   Rich dashboard UI       │
                       └──────────────────────────┘
```

---

## Screenshots (ASCII sketch)

```
┌───────────────────────────── FX-Oracle v1.0.0 ─────────────────────────────┐
│ EURUSD   Price: 1.10245 ▲ +0.00023   Session: London+NY   2026-07-07 UTC   │
└────────────────────────────────────────────────────────────────────────────┘
┌─ AI Providers ─────────────────────────────────────────────────────────────┐
│ Provider     Status        Latency  Vote   Confidence                       │
│ openrouter   ● ONLINE  421ms   421ms    BUY    ██████████████░░  71.0%     │
│ gemini       ● ONLINE  510ms   510ms    BUY    ████████████░░░░  62.0%     │
│ groq         ● ONLINE  180ms   180ms    BUY    ████████████████  80.0%     │
│ huggingface  ✖ FAILED  8000ms  8000ms   -      parse error                  │
│ cloudflare   ○ OFFLINE                                                      │
│ aimlapi      ● ONLINE  650ms   650ms    NEUTRAL ████████░░░░░░░  50.0%     │
└────────────────────────────────────────────────────────────────────────────┘
┌─ Multi-Timeframe Analysis ─────────────────────────────────────────────────┐
│ TF   Trend           RSI    MACD     ADX   ATR      Vol    Pattern         │
│ M5   ▲ up (0.65)     58.4   bullish  22.1  0.00013  normal bullish_engulf  │
│ M15  ▲ up (0.72)     61.1   bullish  25.4  0.00021  normal -               │
│ H1   ▲ up (0.55)     55.7   flat     19.8  0.00042  normal inside_bar      │
│ H4   ◆ sideways      50.0   flat     15.2  0.00110  low    doji            │
│ D1   ▼ down (0.40)   45.2   bearish  22.0  0.00320  normal -               │
└────────────────────────────────────────────────────────────────────────────┘
┌─ Final Signal ─────────────────────────────────────────────────────────────┐
│                                    BUY                                     │
│                    ██████████████████████░░░░░░  73.4%                     │
│                    4/5 providers · agreement 80%                           │
└────────────────────────────────────────────────────────────────────────────┘
┌─ Trade Plan ───────────────────────────────────────────────────────────────┐
│ Entry Zone:  1.10240 - 1.10250                                             │
│ Stop Loss:   1.10120                                                        │
│ Take Profit: 1.10490                                                        │
│ Risk / Reward: 2.10                                                         │
│ Distances: risk 12.3 pips · reward 25.8 pips                               │
└────────────────────────────────────────────────────────────────────────────┘
```

---

## FAQ

**Does it need every API key?** No. Any missing key just marks that
provider OFFLINE. The ensemble runs on whatever succeeds.

**Do I need paid market data?** No — `exchangerate.host` is free and
key-less. TwelveData and AlphaVantage have generous free tiers.

**Can I add my own AI provider?** Yes. Create a class in
`fx_oracle/providers/` extending `AIProvider`, register it in
`fx_oracle/providers/__init__._PROVIDER_CLASSES`, and add an entry to
`config/providers.yaml`.

**Does it work offline?** Not for real signals. A `SyntheticFallbackFeed`
exists for demos/tests but is **never** enabled implicitly.

---

## Disclaimer

FX-Oracle is provided for research and educational purposes. It does not
constitute financial, investment, or trading advice. Trading foreign
exchange carries substantial risk of loss and is not suitable for every
investor.

## License

MIT — see `LICENSE`.
