"""One typed model for an owner Telegram message: the computation fills it, a renderer draws it.

Two renderers read the same model, so the facts never depend on the format:
  to_html   Telegram HTML for sendMessage: the production baseline, paged whole blocks (tg_layout.pack)
  to_rich   rich-message HTML for sendRichMessage (Bot API 10.1+): owner pilot only, one message
Model text is plain text; both renderers escape it, so no value can inject markup. Numbers, tickers
and CALL/PUT are isolated left-to-right inside the Arabic lines by tg_layout/telegram_ar as elsewhere.
"""
from __future__ import annotations

import html
from dataclasses import dataclass, field
from datetime import datetime

from options_radar import tg_layout as ui
from options_radar.telegram_ar import RIYADH, clock_ar, rtl_line

BRAND = ui.BRAND
RICH_MAX_CHARS = 32768  # Bot API rich-message text limit (core.telegram.org/bots/api, Rich Message Limits)


@dataclass(frozen=True)
class Card:
    """One item (a contract, a ticker): its name, up to six short rows of facts, one reason."""
    subject: str
    rows: tuple[tuple[str, ...], ...] = ()
    reason: str = ""


@dataclass(frozen=True)
class Message:
    icon: str
    kind: str                      # after the brand: "رادار العقود"
    at: datetime                   # when the message is rendered for sending
    data_kind: str                 # "بيانات إرشادية"
    status: str                    # the decision, read first: "انتظار — ..." / "مراقبة فقط"
    status_facts: tuple[str, ...] = ()
    cards: tuple[Card, ...] = ()
    sections: tuple[tuple[str, tuple[str, ...]], ...] = ()  # (heading, lines) secondary facts
    actions: tuple[str, ...] = ()  # owner commands for the details, e.g. "/options"
    disclaimer: str = ""
    extra_html: tuple[str, ...] = field(default=())  # blocks another renderer already made safe


def _e(text: str) -> str:
    return html.escape(str(text), quote=False)


def _riyadh(m: Message) -> str:
    return f"الرياض {clock_ar(m.at, RIYADH)}"


def to_html(m: Message) -> list[str]:
    """Telegram HTML (parse_mode HTML), whole blocks, as few messages as fit."""
    head = "\n".join([ui.title(m.icon, _e(m.kind)), ui.line(_riyadh(m), _e(m.data_kind))])
    blocks = [ui.block(ui.subject(_e(m.status)), ui.line(*(_e(x) for x in m.status_facts)))]
    for c in m.cards:
        blocks.append(ui.block(ui.subject(_e(c.subject)), *(ui.line(*(_e(x) for x in row)) for row in c.rows),
                               ui.field("السبب", _e(c.reason)) if c.reason else ""))
    for heading, lines in m.sections:
        blocks.append(ui.block(rtl_line(f"<b>{_e(heading)}</b>"), *(rtl_line(_e(x)) for x in lines)))
    blocks.extend(ui.block(x) for x in m.extra_html)
    if m.actions:
        blocks.append(ui.block(ui.field("التفاصيل", " ".join(_e(a) for a in m.actions))))
    return ui.pack(blocks, head, ui.note(_e(m.disclaimer)) if m.disclaimer else "")


def to_rich(m: Message) -> str:
    """Rich-message HTML (the `html` field of sendRichMessage): a heading, the decision, one small table
    per card, secondary sections folded in <details>. Only tags the Bot API lists for rich HTML."""
    out = [f"<h3>{m.icon} {_e(BRAND)} | {_e(m.kind)}</h3>",
           f"<p>{_e(_riyadh(m))} • {_e(m.data_kind)}</p>",
           f"<p><b>{_e(m.status)}</b>" + (f"<br>{' • '.join(_e(x) for x in m.status_facts)}" if m.status_facts else "")
           + "</p>"]
    for c in m.cards:
        rows = "".join("<tr>" + "".join(f"<td>{_e(x)}</td>" for x in row) + "</tr>" for row in c.rows)
        out.append(f"<h4>{_e(c.subject)}</h4>" + (f"<table>{rows}</table>" if rows else "")
                   + (f"<p>السبب: {_e(c.reason)}</p>" if c.reason else ""))
    for heading, lines in m.sections:
        items = "".join(f"<li>{_e(x)}</li>" for x in lines)
        out.append(f"<details><summary>{_e(heading)}</summary><ul>{items}</ul></details>")
    if m.actions:
        out.append(f"<p>التفاصيل: {' '.join(_e(a) for a in m.actions)}</p>")
    if m.disclaimer:
        out.append(f"<p><i>{_e(m.disclaimer)}</i></p>")
    text = "\n".join(out)
    if len(text) > RICH_MAX_CHARS:
        raise ValueError("rich message exceeds the Bot API limit")
    return text
