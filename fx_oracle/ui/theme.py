"""Color palette + icon glyphs for the dashboard."""
from __future__ import annotations

from rich.theme import Theme


COLORS = {
    "buy":     "bold green",
    "sell":    "bold red",
    "neutral": "bold yellow",
    "muted":   "grey62",
    "accent":  "cyan",
    "warn":    "yellow",
    "err":     "bold red",
    "ok":      "green",
    "off":     "grey42",
}

ICONS = {
    "up":       "▲",
    "down":     "▼",
    "flat":     "◆",
    "ok":       "●",
    "retry":    "◐",
    "fail":     "✖",
    "off":      "○",
    "check":    "✔",
    "cross":    "✖",
}

RICH_THEME = Theme({
    "buy": COLORS["buy"],
    "sell": COLORS["sell"],
    "neutral": COLORS["neutral"],
    "muted": COLORS["muted"],
    "accent": COLORS["accent"],
    "warn": COLORS["warn"],
    "err": COLORS["err"],
    "ok": COLORS["ok"],
    "off": COLORS["off"],
})


def direction_style(direction: str) -> str:
    d = direction.upper()
    if d == "BUY":
        return "buy"
    if d == "SELL":
        return "sell"
    return "neutral"


def trend_arrow(label: str) -> str:
    return {"up": ICONS["up"], "down": ICONS["down"]}.get(label, ICONS["flat"])
