"""FX-Oracle command-line interface."""
from __future__ import annotations

import argparse
import asyncio
import json
import signal
import sys
from typing import Sequence

import httpx
from rich.console import Console
from rich.panel import Panel
from rich.progress import (BarColumn, Progress, SpinnerColumn, TextColumn,
                            TimeElapsedColumn)
from rich.text import Text

from fx_oracle import __version__
from fx_oracle.analysis.composer import build_snapshot
from fx_oracle.data.feed import FeedManager, FeedUnavailableError
from fx_oracle.data.models import Candle, MarketSnapshot
from fx_oracle.engine.decision import Decision
from fx_oracle.engine.ensemble import combine
from fx_oracle.logging_setup import get_logger, setup_logging
from fx_oracle.providers import build_providers
from fx_oracle.providers.base import AIProvider
from fx_oracle.providers.schema import ProviderSignal
from fx_oracle.settings import get_settings
from fx_oracle.ui.dashboard import render_dashboard
from fx_oracle.ui.theme import RICH_THEME
from fx_oracle.utils.timeutil import is_valid_timeframe, utc_now


log = get_logger("cli")
console = Console(theme=RICH_THEME)


# --------------------------------------------------------------------- args
def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="fx-oracle",
        description="Multi-provider AI ensemble Forex signal analyzer.",
    )
    p.add_argument("pair", nargs="?", help="Currency pair, e.g. EURUSD")
    p.add_argument("-t", "--timeframes", nargs="+",
                   help="Timeframes to analyze (default from config).")
    p.add_argument("--once", action="store_true", help="Run one analysis and exit (default).")
    p.add_argument("--loop", action="store_true", help="Run continuously.")
    p.add_argument("--interval", type=int, default=300,
                   help="Refresh interval in seconds for --loop (default: 300).")
    p.add_argument("--verbose", action="store_true", help="Debug logging to console.")
    p.add_argument("--json", action="store_true",
                   help="Print the final decision as JSON and exit.")
    p.add_argument("--no-ai", action="store_true",
                   help="Skip AI providers, use local TA only.")
    p.add_argument("--list-providers", action="store_true",
                   help="Show provider config and exit.")
    p.add_argument("--check", action="store_true",
                   help="Validate config and ping each provider.")
    p.add_argument("--version", action="version", version=f"fx-oracle {__version__}")
    return p.parse_args(argv)


# --------------------------------------------------------------------- helpers
async def _fetch_all(feed: FeedManager, pair: str, timeframes: Sequence[str],
                     progress: Progress | None = None
                     ) -> dict[str, list[Candle]]:
    settings = get_settings()
    limit = settings.candles_per_timeframe
    out: dict[str, list[Candle]] = {}

    async def _one(tf: str) -> tuple[str, list[Candle]]:
        task_id = None
        if progress is not None:
            task_id = progress.add_task(f"Fetching {tf} candles…", total=None)
        try:
            candles = await feed.fetch(pair, tf, limit)
            return tf, candles
        finally:
            if progress is not None and task_id is not None:
                progress.remove_task(task_id)

    results = await asyncio.gather(*[_one(tf) for tf in timeframes],
                                    return_exceptions=True)
    for res in results:
        if isinstance(res, Exception):
            log.warning("Feed error: %s", res)
            continue
        tf, candles = res
        if candles:
            out[tf] = candles
    return out


async def _ai_query_all(providers: Sequence[AIProvider], snapshot: MarketSnapshot,
                         progress: Progress | None = None
                         ) -> list[ProviderSignal]:
    """Query every enabled provider in parallel."""

    async def _one(p: AIProvider) -> ProviderSignal:
        task_id = None
        if progress is not None:
            task_id = progress.add_task(f"Querying {p.name}…", total=None)
        try:
            return await asyncio.wait_for(
                p.analyze(snapshot),
                timeout=p.config.timeout_seconds + 5,
            )
        except asyncio.TimeoutError:
            return ProviderSignal(provider=p.name, ok=False,
                                  error="timeout")
        except Exception as exc:  # noqa: BLE001
            return ProviderSignal(provider=p.name, ok=False,
                                  error=f"{exc.__class__.__name__}: {exc}")
        finally:
            if progress is not None and task_id is not None:
                progress.remove_task(task_id)

    return await asyncio.gather(*[_one(p) for p in providers])


def _pick_timeframes(user_tfs: list[str] | None) -> list[str]:
    settings = get_settings()
    tfs = user_tfs if user_tfs else list(settings.default_timeframes)
    invalid = [t for t in tfs if not is_valid_timeframe(t)]
    if invalid:
        raise SystemExit(f"Invalid timeframe(s): {', '.join(invalid)}")
    return [t.upper() for t in tfs]


# --------------------------------------------------------------------- actions
async def action_list_providers() -> int:
    settings = get_settings()
    from rich.table import Table
    table = Table(title="Configured providers", box=None, show_edge=False)
    table.add_column("Name", style="bold")
    table.add_column("Enabled")
    table.add_column("Weight", justify="right")
    table.add_column("Model")
    table.add_column("Key")
    for name, cfg in settings.providers.items():
        key = "set" if cfg.get_api_key() else f"missing ({cfg.api_key_env})"
        table.add_row(name, str(cfg.enabled), f"{cfg.weight:.2f}",
                      cfg.model, key)
    console.print(table)
    return 0


async def action_check() -> int:
    settings = get_settings()
    console.print("[cyan]Validating settings…[/cyan]")
    console.print(f"  default_pairs      = {settings.default_pairs}")
    console.print(f"  default_timeframes = {settings.default_timeframes}")
    console.print(f"  ensemble           = {settings.ensemble.model_dump()}")

    async with httpx.AsyncClient(timeout=10.0) as client:
        providers = build_providers(client)
        if not providers:
            console.print("[yellow]No providers configured.[/yellow]")
            return 1
        for p in providers:
            status = "[green]ready[/green]" if p.enabled else "[red]disabled[/red]"
            reason = f" ({p.health.disabled_reason})" if not p.enabled else ""
            console.print(f"  - {p.name}: {status}{reason}")
    console.print("[green]Config OK.[/green]")
    return 0


async def _run_one(pair: str, timeframes: list[str], no_ai: bool
                    ) -> tuple[MarketSnapshot, Decision, list[AIProvider]]:
    settings = get_settings()

    timeout = httpx.Timeout(
        settings.network.http_timeout_seconds,
        connect=settings.network.http_connect_timeout_seconds,
    )
    limits = httpx.Limits(max_keepalive_connections=settings.network.max_keepalive_connections)

    async with httpx.AsyncClient(timeout=timeout, limits=limits, http2=False) as client:
        feed = FeedManager(client, settings)
        providers = [] if no_ai else build_providers(client)

        with Progress(
            SpinnerColumn(),
            TextColumn("[bold cyan]{task.description}"),
            BarColumn(),
            TimeElapsedColumn(),
            console=console, transient=True,
        ) as progress:
            candles_by_tf = await _fetch_all(feed, pair, timeframes, progress)
            if not candles_by_tf:
                raise FeedUnavailableError(
                    f"No data available for {pair} on {timeframes}"
                )
            task_id = progress.add_task("Computing indicators…", total=None)
            snapshot = build_snapshot(pair, candles_by_tf)
            progress.remove_task(task_id)

            if providers:
                signals = await _ai_query_all(providers, snapshot, progress)
            else:
                signals = []

        weights = {p.name: p.weight for p in providers}
        decision = combine(snapshot, signals, weights)
        return snapshot, decision, providers


def _install_signal_handlers(loop_flag: dict[str, bool]) -> None:
    def _stop(*_a: object) -> None:  # noqa: ANN001
        loop_flag["run"] = False
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _stop)
        except (ValueError, OSError):
            pass  # not main thread on some platforms


async def action_analyze(args: argparse.Namespace) -> int:
    settings = get_settings()
    pair = (args.pair or (settings.default_pairs[0] if settings.default_pairs else "EURUSD")).upper()
    tfs = _pick_timeframes(args.timeframes)

    if args.loop:
        loop_flag = {"run": True}
        _install_signal_handlers(loop_flag)
        while loop_flag["run"]:
            try:
                snapshot, decision, providers = await _run_one(pair, tfs, args.no_ai)
                if args.json:
                    console.print_json(json.dumps(decision.to_public_dict()))
                else:
                    console.print(render_dashboard(
                        providers, snapshot, decision, __version__,
                        next_refresh_seconds=args.interval,
                    ))
            except FeedUnavailableError as exc:
                console.print(Panel(Text(str(exc), style="red"),
                                    title="Data feed unavailable",
                                    border_style="red"))
            for _ in range(args.interval):
                if not loop_flag["run"]:
                    break
                await asyncio.sleep(1)
        console.print("[cyan]Shutting down cleanly. Goodbye.[/cyan]")
        return 0

    try:
        snapshot, decision, providers = await _run_one(pair, tfs, args.no_ai)
    except FeedUnavailableError as exc:
        console.print(Panel(Text(str(exc), style="red"),
                            title="Data feed unavailable",
                            border_style="red"))
        return 2

    if args.json:
        print(json.dumps(decision.to_public_dict(), indent=2))
    else:
        console.print(render_dashboard(providers, snapshot, decision, __version__))
    return 0


# --------------------------------------------------------------------- main
def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    setup_logging(verbose=args.verbose)
    log.debug("Args: %s", args)
    try:
        if args.list_providers:
            return asyncio.run(action_list_providers())
        if args.check:
            return asyncio.run(action_check())
        return asyncio.run(action_analyze(args))
    except KeyboardInterrupt:
        console.print("\n[cyan]Interrupted.[/cyan]")
        return 130
    except Exception as exc:  # noqa: BLE001
        log.exception("Fatal error: %s", exc)
        console.print(Panel(Text(f"Fatal: {exc}", style="red"),
                            border_style="red"))
        return 1


if __name__ == "__main__":
    sys.exit(main())
