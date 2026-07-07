"""Reusable Rich renderables."""
from __future__ import annotations

from rich.text import Text

from fx_oracle.ui.theme import ICONS


def confidence_meter(pct: float, width: int = 20) -> Text:
    """Return a coloured horizontal bar for confidence ``pct`` (0..100)."""
    pct = max(0.0, min(100.0, pct))
    filled = int(round(width * pct / 100.0))
    empty = width - filled
    if pct < 50:
        color = "red"
    elif pct < 70:
        color = "yellow"
    else:
        color = "green"
    bar = Text()
    bar.append("█" * filled, style=color)
    bar.append("░" * empty, style="grey42")
    bar.append(f" {pct:5.1f}%", style="bold " + color)
    return bar


def status_badge(state: str, latency_ms: float | None = None) -> Text:
    """Return a coloured badge like ``● ONLINE 421ms``."""
    state_l = state.lower()
    if state_l == "online":
        icon, color, label = ICONS["ok"], "green", "ONLINE"
    elif state_l == "retrying":
        icon, color, label = ICONS["retry"], "yellow", "RETRY"
    elif state_l == "failed":
        icon, color, label = ICONS["fail"], "red", "FAILED"
    else:
        icon, color, label = ICONS["off"], "grey42", "OFFLINE"
    txt = Text()
    txt.append(f"{icon} {label}", style=color)
    if latency_ms is not None and latency_ms > 0:
        txt.append(f"  {latency_ms:>5.0f}ms", style="grey62")
    return txt


def vote_text(direction: str) -> Text:
    d = (direction or "NEUTRAL").upper()
    if d == "BUY":
        return Text(d, style="bold green")
    if d == "SELL":
        return Text(d, style="bold red")
    return Text(d, style="bold yellow")


def price_delta(current: float, previous: float | None) -> Text:
    if previous is None:
        return Text(f"{current:.5f}")
    diff = current - previous
    arrow = ICONS["up"] if diff >= 0 else ICONS["down"]
    color = "green" if diff >= 0 else "red"
    txt = Text()
    txt.append(f"{current:.5f} ")
    txt.append(f"{arrow} {diff:+.5f}", style=color)
    return txt
