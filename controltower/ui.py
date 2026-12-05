"""Styling and small HTML builders. All dynamic text is HTML-escaped."""
from __future__ import annotations

from html import escape

from .config import CHARCOAL, DATA_CLASS_COLORS, NAVY, OFF_WHITE, STATUS_COLORS, TEAL

CSS = f"""
<style>
:root {{ --navy:{NAVY}; --teal:{TEAL}; --off:{OFF_WHITE}; --char:{CHARCOAL}; }}
#MainMenu, footer {{ visibility: hidden; }}
header[data-testid="stHeader"] {{ background: transparent; height: 0; }}
.block-container {{ padding-top: 0.8rem; padding-bottom: 1.5rem; max-width: 100%; }}
html, body, [class*="css"] {{ font-family: "Inter", "Segoe UI", "Helvetica Neue", Arial, sans-serif; color: var(--char); }}
section[data-testid="stSidebar"] {{ background: var(--navy); }}
section[data-testid="stSidebar"] * {{ color: #E8EEF0 !important; }}
section[data-testid="stSidebar"] .stButton button {{ background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.18);
  color: #fff !important; width: 100%; text-align: left; padding: 0.35rem 0.7rem; font-size: 0.82rem; }}
section[data-testid="stSidebar"] .stButton button:hover {{ border-color: var(--teal); background: rgba(22,120,138,0.35); }}
.ct-header {{ background: linear-gradient(90deg, var(--navy) 0%, #15435C 70%, var(--teal) 140%); color: #fff;
  padding: 14px 22px; border-radius: 6px; display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }}
.ct-header h1 {{ font-size: 1.55rem; font-weight: 650; margin: 0; letter-spacing: 0.2px; color: #fff; }}
.ct-header .sub {{ font-size: 0.82rem; opacity: 0.82; margin-top: 3px; }}
.ct-header .meta {{ text-align: right; font-size: 0.78rem; opacity: 0.9; line-height: 1.45; }}
.kpi {{ background: #fff; border: 1px solid #DCE2E0; border-left: 4px solid var(--teal); border-radius: 6px; padding: 10px 14px; height: 100%; }}
.kpi .lbl {{ font-size: 0.70rem; text-transform: uppercase; letter-spacing: 0.7px; color: #5B6B73; }}
.kpi .val {{ font-size: 1.45rem; font-weight: 650; color: var(--navy); line-height: 1.25; }}
.kpi .foot {{ font-size: 0.72rem; color: #6B7A82; margin-top: 2px; }}
.tag {{ display: inline-block; font-size: 0.62rem; font-weight: 700; letter-spacing: 0.5px; padding: 1px 6px; border-radius: 3px;
  color: #fff; margin-right: 4px; vertical-align: middle; }}
.pill {{ display: inline-block; font-size: 0.68rem; font-weight: 700; letter-spacing: 0.6px; padding: 2px 9px; border-radius: 10px; color: #fff; }}
.panel {{ background: #fff; border: 1px solid #DCE2E0; border-radius: 6px; padding: 9px 12px 6px 12px; margin-bottom: 12px; border-top: 4px solid #8A949B; }}
.panel .ph {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px; }}
.panel .pt {{ font-weight: 650; font-size: 0.88rem; color: var(--navy); }}
.panel .pp {{ font-size: 0.66rem; color: #6B7A82; }}
.panel .row {{ display: flex; align-items: center; gap: 8px; padding: 5px 0; border-top: 1px solid #EEF1F0; font-size: 0.78rem; }}
.panel .row .dot {{ width: 9px; height: 9px; border-radius: 50%; flex: 0 0 9px; }}
.panel .row .nm {{ flex: 1 1 auto; color: #2B3A42; }}
.panel .row .vl {{ flex: 0 0 auto; color: #2B3A42; font-weight: 600; text-align: right; max-width: 42%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.panel .flags {{ font-size: 0.68rem; color: #6B7A82; padding-top: 3px; }}
.sumbar {{ display: flex; gap: 10px; margin: 6px 0 12px 0; }}
.sumbox {{ flex: 1; background: #fff; border: 1px solid #DCE2E0; border-radius: 6px; padding: 8px 12px; }}
.sumbox .n {{ font-size: 1.35rem; font-weight: 700; }}
.sumbox .l {{ font-size: 0.70rem; text-transform: uppercase; letter-spacing: 0.6px; color: #5B6B73; }}
.actions {{ background: #fff; border: 1px solid #DCE2E0; border-radius: 6px; padding: 10px 14px; max-height: 470px; overflow-y: auto; }}
.actions h4 {{ margin: 0 0 6px 0; font-size: 0.86rem; color: var(--navy); }}
.act {{ border-left: 3px solid #8A949B; padding: 5px 9px; margin: 6px 0; background: #FAFBFA; font-size: 0.76rem; }}
.act b {{ color: var(--navy); }}
.muted {{ color: #6B7A82; font-size: 0.75rem; }}
.banner {{ background: #FFF6E5; border: 1px solid #E8C77A; color: #6A4B00; padding: 8px 12px; border-radius: 5px; font-size: 0.8rem; margin-bottom: 10px; }}
.banner.sim {{ background: #FBEFE6; border-color: #D9A47A; color: #7A3E12; }}
.detail td {{ padding: 4px 8px; vertical-align: top; font-size: 0.8rem; border-bottom: 1px solid #EEF1F0; }}
.detail td:first-child {{ color: #5B6B73; width: 210px; font-weight: 600; }}
.exc {{ background: #fff; border: 1px solid #DCE2E0; border-radius: 6px; padding: 10px 14px; border-top: 5px solid #8A949B; height: 100%; font-size: 0.8rem; }}
.exc h5 {{ margin: 0 0 4px 0; color: var(--navy); font-size: 0.9rem; }}
.sec-title {{ font-size: 1.05rem; font-weight: 650; color: var(--navy); margin: 10px 0 6px 0; }}
div[data-testid="stExpander"] details {{ background: #fff; border-radius: 6px; }}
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
    return f'<div class="ct-header"><div><h1>{e(title)}</h1><div class="sub">{e(subtitle)}</div></div><div class="meta">{meta}</div></div>'


def kpi(label: str, value: str, foot: str, tag_label: str) -> str:
    return f'<div class="kpi"><div class="lbl">{e(label)} {tag(tag_label)}</div><div class="val">{e(value)}</div><div class="foot">{e(foot)}</div></div>'


def category_panel(cat: dict, roll: dict, rows: list[dict]) -> str:
    top = STATUS_COLORS.get(roll["status"], "#8A949B")
    label = roll["status"] if roll["complete"] or roll["status"] == "UNAVAILABLE" else f'{roll["status"]} (INCOMPLETE)'
    html = [f'<div class="panel" style="border-top-color:{top}">',
            f'<div class="ph"><div><div class="pt">{e(cat["name"])}</div><div class="pp">{e(cat["presenter"])}</div></div>{pill(label)}</div>']
    for r in rows:
        tags = "".join(tag(t) for t in r["tags"] if t)
        html.append(f'<div class="row"><span class="dot" style="background:{STATUS_COLORS.get(r["status"], "#8A949B")}"></span>'
                    f'<span class="nm">{e(r["id"])} {e(r["short"])}</span>{tags}<span class="vl" title="{e(r["value"])}">{e(r["value"])}</span></div>')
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
    out = ['<table class="detail" style="width:100%;border-collapse:collapse">']
    for k, v in rows:
        val = v if k in raw_html_keys else e(v)
        out.append(f"<tr><td>{e(k)}</td><td>{val}</td></tr>")
    out.append("</table>")
    return "".join(out)


def link(url: str, text: str | None = None) -> str:
    if not url:
        return e(text or "")
    return f'<a href="{e(url)}" target="_blank" rel="noopener">{e(text or url)}</a>'
