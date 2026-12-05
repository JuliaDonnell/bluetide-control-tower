"""Styling and small HTML builders. All dynamic text is HTML-escaped.

Layout approach: card groups (KPIs, summary counts, category panels, exception cards) are rendered as
single HTML blocks using CSS grid with container queries, so columns follow the width actually
available to the content (4 per row on wide screens, 2 on tablets, 1 on phones), independent of the
sidebar state."""
from __future__ import annotations

from html import escape

from .config import CHARCOAL, DATA_CLASS_COLORS, NAVY, OFF_WHITE, STATUS_COLORS, TEAL

CSS = f"""
<style>
:root {{ --navy:{NAVY}; --teal:{TEAL}; --off:{OFF_WHITE}; --char:{CHARCOAL}; --line:#DCE2E0; --muted:#5B6B73; }}
#MainMenu, footer {{ visibility: hidden; }}
header[data-testid="stHeader"] {{ background: transparent; }}
.block-container {{ padding-top: 3.4rem; padding-bottom: 2rem; padding-left: 1.6rem; padding-right: 1.6rem; max-width: 100%; }}
html, body, [class*="css"] {{ font-family: "Inter", "Segoe UI", "Helvetica Neue", Arial, sans-serif; color: var(--char); }}

/* ---------- sidebar: narrower, compact controls */
section[data-testid="stSidebar"] {{ background: var(--navy); }}
section[data-testid="stSidebar"][aria-expanded="true"] {{ min-width: 232px !important; max-width: 232px !important; }}
section[data-testid="stSidebar"] > div {{ padding-top: 1.2rem; }}
section[data-testid="stSidebar"] * {{ color: #E8EEF0 !important; }}
section[data-testid="stSidebar"] .stButton button {{ background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.18);
  width: 100%; justify-content: flex-start; text-align: left; padding: 0.3rem 0.6rem; min-height: 0; font-size: 0.78rem; line-height: 1.25; }}
section[data-testid="stSidebar"] .stButton button p {{ font-size: 0.78rem; }}
section[data-testid="stSidebar"] .stButton button:hover {{ border-color: var(--teal); background: rgba(22,120,138,0.35); }}
section[data-testid="stSidebar"] [data-testid="stRadio"] label p {{ font-size: 0.86rem; }}
section[data-testid="stSidebar"] hr {{ margin: 0.6rem 0; }}

/* ---------- header */
.ct-header {{ background: linear-gradient(90deg, var(--navy) 0%, #15435C 70%, var(--teal) 140%); color: #fff;
  padding: 14px 20px; border-radius: 6px; display: flex; flex-wrap: wrap; gap: 8px 24px; justify-content: space-between;
  align-items: center; margin-bottom: 12px; }}
.ct-header > div:first-child {{ flex: 1 1 420px; min-width: 0; }}
.ct-header h1 {{ font-size: clamp(1.15rem, 1.1vw + 0.8rem, 1.7rem); font-weight: 650; margin: 0; padding: 0; color: #fff; line-height: 1.2; }}
.ct-header .sub {{ font-size: 0.8rem; opacity: 0.85; margin-top: 4px; line-height: 1.4; }}
.ct-header .meta {{ flex: 0 1 300px; text-align: right; font-size: 0.76rem; opacity: 0.92; line-height: 1.45; }}
@container (max-width: 900px) {{ .ct-header .meta {{ text-align: left; flex-basis: 100%; }} }}

/* ---------- responsive grids (container queries) */
.cq {{ container-type: inline-size; width: 100%; }}
.grid4 {{ display: grid; gap: 12px; grid-template-columns: repeat(4, minmax(0, 1fr)); margin-bottom: 12px; }}
.grid6 {{ display: grid; gap: 10px; grid-template-columns: repeat(6, minmax(0, 1fr)); margin-bottom: 12px; }}
@container (max-width: 1080px) {{ .grid4 {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
                                  .grid6 {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }} }}
@container (max-width: 560px)  {{ .grid4 {{ grid-template-columns: 1fr; }}
                                  .grid6 {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}

/* ---------- KPI cards */
.kpi {{ background: #fff; border: 1px solid var(--line); border-left: 4px solid var(--teal); border-radius: 6px; padding: 10px 14px;
  display: flex; flex-direction: column; gap: 3px; min-width: 0; }}
.kpi .lbl {{ font-size: 0.68rem; text-transform: uppercase; letter-spacing: 0.6px; color: var(--muted); line-height: 1.3; }}
.kpi .val {{ font-size: clamp(1.05rem, 0.9vw + 0.75rem, 1.5rem); font-weight: 650; color: var(--navy); line-height: 1.2; }}
.kpi .val .nb {{ white-space: nowrap; }}
.kpi .foot {{ font-size: 0.72rem; color: #6B7A82; line-height: 1.35; margin-top: auto; }}

/* ---------- tags and pills */
.tag {{ display: inline-block; font-size: 0.6rem; font-weight: 700; letter-spacing: 0.4px; padding: 1px 6px; border-radius: 3px;
  color: #fff; white-space: nowrap; line-height: 1.5; }}
.pill {{ display: inline-block; font-size: 0.66rem; font-weight: 700; letter-spacing: 0.5px; padding: 2px 9px; border-radius: 10px;
  color: #fff; white-space: nowrap; line-height: 1.5; }}
.tags {{ display: flex; flex-wrap: wrap; gap: 4px; }}

/* ---------- summary counts */
.sumbox {{ background: #fff; border: 1px solid var(--line); border-radius: 6px; padding: 8px 12px; min-width: 0; }}
.sumbox .n {{ font-size: 1.35rem; font-weight: 700; line-height: 1.2; }}
.sumbox .l {{ font-size: 0.66rem; text-transform: uppercase; letter-spacing: 0.5px; color: var(--muted); line-height: 1.3; }}

/* ---------- category panels */
.panel {{ background: #fff; border: 1px solid var(--line); border-radius: 6px; padding: 10px 12px 8px 12px; border-top: 4px solid #8A949B;
  display: flex; flex-direction: column; min-width: 0; height: 100%; box-sizing: border-box; }}
.panel .ph {{ display: flex; flex-direction: column; align-items: flex-start; gap: 5px; margin-bottom: 6px; }}
.panel .pt {{ font-weight: 650; font-size: 0.9rem; color: var(--navy); line-height: 1.25; }}
.panel .pp {{ font-size: 0.68rem; color: #6B7A82; }}
.panel .pstat {{ display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; }}
.panel .inc {{ font-size: 0.6rem; font-weight: 700; color: #6B7A82; letter-spacing: 0.4px; }}
.panel .row {{ display: grid; grid-template-columns: 10px minmax(0, 1fr); column-gap: 8px; row-gap: 2px; padding: 7px 0;
  border-top: 1px solid #EEF1F0; font-size: 0.78rem; line-height: 1.3; }}
.panel .row .dot {{ width: 9px; height: 9px; border-radius: 50%; margin-top: 4px; }}
.panel .row .nm {{ color: #2B3A42; font-weight: 600; overflow-wrap: anywhere; }}
.panel .row .vl {{ grid-column: 2; color: #44535B; overflow-wrap: anywhere; }}
.panel .row .tags {{ grid-column: 2; }}
.panel .flags {{ font-size: 0.68rem; color: #6B7A82; padding-top: 5px; margin-top: auto; border-top: 1px solid #EEF1F0; }}

/* ---------- map legend */
.legend {{ display: flex; flex-wrap: wrap; gap: 6px 18px; font-size: 0.75rem; color: var(--char); margin: 6px 2px 2px 2px; }}
.legend span.sw {{ display: inline-block; width: 26px; height: 0; vertical-align: middle; margin-right: 6px; border-top-width: 3px; }}

/* ---------- action list */
.actions {{ background: #fff; border: 1px solid var(--line); border-radius: 6px; padding: 10px 14px; max-height: 480px; overflow-y: auto; }}
.actions h4 {{ margin: 0 0 6px 0; padding: 0; font-size: 0.88rem; color: var(--navy); }}
.act {{ border-left: 3px solid #8A949B; padding: 6px 9px; margin: 6px 0; background: #FAFBFA; font-size: 0.76rem; line-height: 1.4; overflow-wrap: anywhere; }}
.act .ah {{ display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; }}
.act b {{ color: var(--navy); }}
.muted {{ color: #6B7A82; font-size: 0.75rem; }}

/* ---------- banners, tables, exception cards */
.banner {{ background: #FFF6E5; border: 1px solid #E8C77A; color: #6A4B00; padding: 8px 12px; border-radius: 5px; font-size: 0.8rem; margin-bottom: 10px; line-height: 1.45; }}
.banner.sim {{ background: #FBEFE6; border-color: #D9A47A; color: #7A3E12; }}
.detail {{ width: 100%; border-collapse: collapse; }}
.detail td {{ padding: 5px 8px; vertical-align: top; font-size: 0.8rem; border-bottom: 1px solid #EEF1F0; overflow-wrap: anywhere; }}
.detail td:first-child {{ color: var(--muted); width: 30%; min-width: 120px; font-weight: 600; }}
.dtable {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid var(--line); border-radius: 6px; font-size: 0.8rem; }}
.dtable th {{ text-align: left; background: #EEF2F1; color: var(--navy); padding: 6px 8px; font-weight: 650; }}
.dtable td {{ padding: 6px 8px; border-top: 1px solid #EEF1F0; vertical-align: top; overflow-wrap: anywhere; }}
.dtable td.num {{ text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }}
.exc {{ background: #fff; border: 1px solid var(--line); border-radius: 6px; padding: 10px 14px; border-top: 5px solid #8A949B;
  font-size: 0.8rem; line-height: 1.45; min-width: 0; height: 100%; box-sizing: border-box; overflow-wrap: anywhere; }}
.exc h5 {{ margin: 0 0 6px 0; padding: 0; color: var(--navy); font-size: 0.9rem; line-height: 1.3; }}
.exc .tags {{ margin-bottom: 8px; }}
.sec-title {{ display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; font-size: 1.05rem; font-weight: 650; color: var(--navy); margin: 12px 0 8px 0; }}
div[data-testid="stExpander"] details {{ background: #fff; border-radius: 6px; }}
div[data-testid="stExpander"] summary p {{ font-size: 0.86rem; line-height: 1.35; }}

/* ---------- small screens and projectors */
@media (max-width: 640px) {{
  .block-container {{ padding-left: 0.8rem; padding-right: 0.8rem; padding-top: 3.2rem; }}
  .ct-header .meta {{ text-align: left; flex-basis: 100%; }}
}}
@media (min-width: 1800px) {{
  html {{ font-size: 18px; }}
  .panel .row, .act, .exc, .detail td, .dtable {{ font-size: 0.82rem; }}
}}
</style>
"""

LEVEL_TEXT_COLOR = {"NORMAL": "green", "WARNING": "orange", "CRITICAL": "red", "UNAVAILABLE": "gray"}
EXC_COLORS = {"CLEAR": "#2E8B57", "WATCH": "#D99A00", "TRIGGERED": "#C0392B"}


def e(x) -> str:
    return escape("" if x is None else str(x))


def tag(label: str) -> str:
    c = DATA_CLASS_COLORS.get(label, "#5B5B5B")
    return f'<span class="tag" style="background:{c}">{e(label)}</span>'


def pill(status: str) -> str:
    return f'<span class="pill" style="background:{STATUS_COLORS.get(status, "#8A949B")}">{e(status)}</span>'


def header(title: str, subtitle: str, meta_lines: list[str]) -> str:
    meta = "<br>".join(e(m) for m in meta_lines)
    return (f'<div class="cq"><div class="ct-header"><div><h1>{e(title)}</h1><div class="sub">{e(subtitle)}</div></div>'
            f'<div class="meta">{meta}</div></div></div>')


def kpi(label: str, value_html: str, foot: str, tag_label: str) -> str:
    """value_html is trusted markup built by the app (used to keep '$70,661.88' etc. from breaking mid-number)."""
    return (f'<div class="kpi"><div class="lbl">{e(label)}</div><div>{tag(tag_label)}</div>'
            f'<div class="val">{value_html}</div><div class="foot">{e(foot)}</div></div>')


def nb(text: str) -> str:
    return f'<span class="nb">{e(text)}</span>'


def grid(items: list[str], cls: str = "grid4") -> str:
    return f'<div class="cq"><div class="{cls}">{"".join(items)}</div></div>'


def category_panel(cat: dict, roll: dict, rows: list[dict]) -> str:
    top = STATUS_COLORS.get(roll["status"], "#8A949B")
    inc = '' if roll["complete"] or roll["status"] == "UNAVAILABLE" else '<span class="inc">INCOMPLETE DATA</span>'
    html = [f'<div class="panel" style="border-top-color:{top}">',
            f'<div class="ph"><div><div class="pt">{e(cat["name"])}</div><div class="pp">{e(cat["presenter"])}</div></div>'
            f'<div class="pstat">{pill(roll["status"])}{inc}</div></div>']
    for r in rows:
        tags = "".join(tag(t) for t in r["tags"] if t)
        html.append(f'<div class="row"><span class="dot" style="background:{STATUS_COLORS.get(r["status"], "#8A949B")}" '
                    f'title="{e(r["status"])}"></span><span class="nm">{e(r["id"])} {e(r["short"])}</span>'
                    f'<span class="vl">{e(r["value"])}</span><span class="tags">{tags}</span></div>')
    flags = []
    if roll["n_unavailable"]:
        flags.append(f'{roll["n_unavailable"]} unavailable')
    if roll["n_stale"]:
        flags.append(f'{roll["n_stale"]} stale')
    html.append(f'<div class="flags">{" | ".join(flags) if flags else "All data current"}</div></div>')
    return "".join(html)


def sumbox(n, label, color) -> str:
    return f'<div class="sumbox"><div class="n" style="color:{color}">{e(n)}</div><div class="l">{e(label)}</div></div>'


def detail_table(rows: list[tuple[str, str]], raw_html_keys: set | None = None) -> str:
    raw_html_keys = raw_html_keys or set()
    out = ['<table class="detail">']
    for k, v in rows:
        val = v if k in raw_html_keys else e(v)
        out.append(f"<tr><td>{e(k)}</td><td>{val}</td></tr>")
    out.append("</table>")
    return "".join(out)


def data_table(headers: list[str], rows: list[list], numeric_cols: set | None = None) -> str:
    numeric_cols = numeric_cols or set()
    out = ['<table class="dtable"><tr>' + "".join(f"<th>{e(h)}</th>" for h in headers) + "</tr>"]
    for r in rows:
        out.append("<tr>" + "".join(f'<td class="{"num" if i in numeric_cols else ""}">{raw(c)}</td>' for i, c in enumerate(r)) + "</tr>")
    out.append("</table>")
    return "".join(out)


class Raw(str):
    """Marks trusted markup built by the app (pills, tags) so data_table does not escape it."""


def raw(c) -> str:
    return str(c) if isinstance(c, Raw) else e(c)


def legend(items: list[tuple[str, str, str]]) -> str:
    """items: (label, color, css border style)"""
    parts = [f'<span><span class="sw" style="border-top:3px {style} {color}"></span>{e(label)}</span>' for label, color, style in items]
    return f'<div class="legend">{"".join(parts)}</div>'


def link(url: str, text: str | None = None) -> str:
    if not url:
        return e(text or "")
    return f'<a href="{e(url)}" target="_blank" rel="noopener">{e(text or url)}</a>'
