"""Full Rich dashboard renderer."""
from __future__ import annotations

from datetime import datetime
from typing import Sequence

from rich.align import Align
from rich.console import Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from fx_oracle.data.models import MarketSnapshot
from fx_oracle.engine.decision import Decision
from fx_oracle.logging_setup import log_file_path
from fx_oracle.providers.base import AIProvider
from fx_oracle.settings import get_settings
from fx_oracle.ui.components import (confidence_meter, price_delta,
                                     status_badge, vote_text)
from fx_oracle.ui.theme import direction_style, trend_arrow


DISCLAIMER = (
    "⚠ FX-Oracle is an educational research tool. Signals are AI-generated "
    "and NOT financial advice. Trade at your own risk."
)


def _header(snapshot: MarketSnapshot, version: str) -> Panel:
    txt = Text()
    txt.append(f"FX-Oracle v{version}  ", style="bold cyan")
    txt.append(f"{snapshot.pair}   ", style="bold white")
    txt.append("Price: ")
    txt.append_text(price_delta(snapshot.current_price, snapshot.previous_price))
    txt.append(f"   Session: {snapshot.session}", style="grey62")
    ts = snapshot.generated_at.strftime("%Y-%m-%d %H:%M:%S UTC")
    txt.append(f"   {ts}", style="grey62")
    return Panel(txt, style="cyan", padding=(0, 1))


def _providers_table(providers: Sequence[AIProvider], decision: Decision) -> Panel:
    table = Table(expand=True, show_edge=False, pad_edge=False, box=None)
    table.add_column("Provider", style="bold")
    table.add_column("Status")
    table.add_column("Latency", justify="right")
    table.add_column("Vote", justify="center")
    table.add_column("Confidence", justify="left")

    sig_by_name = {s.provider: s for s in decision.signals}
    for p in providers:
        sig = sig_by_name.get(p.name)
        if not p.enabled:
            status = status_badge("offline")
            latency = Text("-", style="grey42")
            vote = Text("-", style="grey42")
            conf = Text("-", style="grey42")
        elif sig is None:
            status = status_badge("offline")
            latency = Text("-", style="grey42")
            vote = Text("-", style="grey42")
            conf = Text("-", style="grey42")
        elif sig.ok:
            status = status_badge("online", sig.latency_ms)
            latency = Text(f"{sig.latency_ms:.0f}ms", style="grey70")
            vote = vote_text(sig.direction)
            conf = confidence_meter(sig.confidence, width=14)
        else:
            status = status_badge("failed", sig.latency_ms)
            latency = Text(f"{sig.latency_ms:.0f}ms", style="grey62")
            vote = Text("-", style="grey42")
            conf = Text(sig.error or "error", style="red")
        table.add_row(p.name, status, latency, vote, conf)
    return Panel(table, title="AI Providers", border_style="cyan", padding=(0, 1))


def _mtf_table(snapshot: MarketSnapshot) -> Panel:
    table = Table(expand=True, box=None, show_edge=False)
    table.add_column("TF", style="bold")
    table.add_column("Trend")
    table.add_column("RSI", justify="right")
    table.add_column("MACD")
    table.add_column("ADX", justify="right")
    table.add_column("ATR", justify="right")
    table.add_column("Vol")
    table.add_column("Pattern")
    for tf, a in snapshot.timeframes.items():
        arrow = trend_arrow(a.trend_label)
        color = "green" if a.trend_label == "up" else ("red" if a.trend_label == "down" else "yellow")
        trend_cell = Text(f"{arrow} {a.trend_label} ({a.trend_strength:.2f})", style=color)
        rsi = f"{a.rsi:.1f}" if a.rsi is not None else "-"
        adx_s = f"{a.adx:.1f}" if a.adx is not None else "-"
        atr_s = f"{a.atr:.5f}" if a.atr is not None else "-"
        macd_style = {"bullish": "green", "bearish": "red"}.get(a.macd_state, "yellow")
        table.add_row(
            tf, trend_cell, rsi, Text(a.macd_state, style=macd_style),
            adx_s, atr_s, a.volatility_regime, a.pattern or "-",
        )
    return Panel(table, title="Multi-Timeframe Analysis", border_style="cyan",
                 padding=(0, 1))


def _final_panel(decision: Decision) -> Panel:
    style = direction_style(decision.direction)
    title = Text(decision.direction, style=f"bold {style}")
    body = Group(
        Align.center(title),
        Align.center(confidence_meter(decision.final_confidence, width=28)),
        Align.center(Text(
            f"{decision.successful_providers}/{decision.total_providers} providers · "
            f"agreement {decision.agreement_ratio*100:.0f}%",
            style="grey70",
        )),
    )
    border = {"buy": "green", "sell": "red", "neutral": "yellow"}[style]
    return Panel(body, title="Final Signal", border_style=border, padding=(1, 2))


def _plan_panel(decision: Decision) -> Panel | None:
    if not decision.is_tradeable or decision.plan is None:
        return None
    plan = decision.plan
    tbl = Table.grid(padding=(0, 2))
    tbl.add_column(style="grey62")
    tbl.add_column(style="bold")

    ez = f"{plan.entry_low:.5f} - {plan.entry_high:.5f}" \
        if plan.entry_low and plan.entry_high else "n/a"
    tbl.add_row("Entry Zone:", ez)
    tbl.add_row("Stop Loss:", f"{plan.stop_loss:.5f}" if plan.stop_loss else "n/a")
    tbl.add_row("Take Profit:", f"{plan.take_profit:.5f}" if plan.take_profit else "n/a")
    tbl.add_row("Risk / Reward:",
                f"{plan.risk_reward:.2f}" if plan.risk_reward else "n/a")
    tbl.add_row(
        "Distances:",
        f"risk {plan.risk_pips:.1f} pips · reward {plan.reward_pips:.1f} pips"
        if plan.risk_pips and plan.reward_pips else "n/a",
    )
    parts = [tbl]
    for note in plan.notes:
        parts.append(Text(f"⚠ {note}", style="yellow"))
    return Panel(Group(*parts), title="Trade Plan", border_style="cyan",
                 padding=(0, 1))


def _reasons_panel(decision: Decision) -> Panel:
    lines: list[Text] = []
    if decision.rejection_reason:
        lines.append(Text(f"REJECTED: {decision.rejection_reason}", style="bold yellow"))
    for i, r in enumerate(decision.reasons[:6], 1):
        lines.append(Text(f"{i}. {r}"))
    if not lines:
        lines.append(Text("No reasoning captured.", style="grey62"))
    return Panel(Group(*lines), title="Why this signal", border_style="cyan",
                 padding=(0, 1))


def _footer(next_refresh_seconds: int | None) -> Panel:
    cfg = get_settings()
    lines: list[Text] = []
    lines.append(Text(f"Log file: {log_file_path()}", style="grey62"))
    if next_refresh_seconds is not None:
        lines.append(Text(f"Next refresh in {next_refresh_seconds}s (Ctrl+C to exit)",
                          style="grey62"))
    if cfg.ui.show_disclaimer_footer:
        lines.append(Text(DISCLAIMER, style="yellow"))
    return Panel(Group(*lines), border_style="grey42", padding=(0, 1))


def render_dashboard(providers: Sequence[AIProvider], snapshot: MarketSnapshot,
                     decision: Decision, version: str,
                     next_refresh_seconds: int | None = None) -> Group:
    """Return a Rich renderable for the full dashboard."""
    parts: list = [
        _header(snapshot, version),
        _providers_table(providers, decision),
        _mtf_table(snapshot),
        _final_panel(decision),
    ]
    plan_panel = _plan_panel(decision)
    if plan_panel is not None:
        parts.append(plan_panel)
    parts.append(_reasons_panel(decision))
    parts.append(_footer(next_refresh_seconds))
    return Group(*parts)
