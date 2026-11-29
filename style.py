"""Look of the app: CSS plus small HTML builders. All text is escaped."""
import math
from html import escape
from pathlib import Path

CSS = """<style>
.block-container { padding-top: 3.6rem; padding-bottom: 1rem; max-width: 1500px; }
/* Desktop: the board column stays put and only the explanation panel scrolls. */
@media (min-width: 900px) {
  [data-testid="stMain"] { overflow: hidden; }
  .st-key-boardcol, [class*="st-key-panel_"] { flex: none !important; height: calc(100vh - 150px) !important;
    max-height: calc(100vh - 150px) !important; overflow-y: auto !important; flex-wrap: nowrap; }
  .st-key-boardcol > *, [class*="st-key-panel_"] > * { flex-shrink: 0; }
  [class*="st-key-panel_"] { padding-right: 12px; scrollbar-width: thin; scrollbar-color: #6b6257 transparent; }
}
[data-testid="stSidebar"] .h { margin: 8px 0 14px; border-bottom: 1px solid #3d3934; padding-bottom: 3px; }
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: .55rem; }
[data-testid="stBaseButton-primary"]:not(:disabled), [data-testid="stBaseButton-primary"]:not(:disabled) p { color: #2a1a0c; font-weight: 700; }
[data-testid="stSidebar"] { border-right: 1px solid #45413b; }
@media (max-width: 899px) {
  .st-key-boardcol [data-testid="stHorizontalBlock"] { flex-wrap: nowrap; gap: 6px; }
  .st-key-boardcol [data-testid="stColumn"] { min-width: 0 !important; flex: 1 1 0 !important; }
  .st-key-boardcol button { padding-left: 4px; padding-right: 4px; }
  .turn .keys { display: none; }
}
[data-testid="stApp"] { background:
    radial-gradient(900px 480px at 12% -8%, #4a36234d, transparent 70%),
    radial-gradient(800px 520px at 100% 108%, #5b3d2033, transparent 70%),
    conic-gradient(#ffffff05 25%, transparent 0 50%, #ffffff05 0 75%, transparent 0) 0 0 / 92px 92px, #302e2b; }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"] { background: linear-gradient(180deg, #2b2520, #211f1c); }
.hero { display: flex; align-items: center; gap: 14px; margin-bottom: 10px; height: 54px; }
.hero .mark { width: 52px; height: 52px; flex: none; filter: drop-shadow(0 4px 10px #0008); }
.hero .name { font: 700 2rem/1 Georgia, "Palatino Linotype", serif; color: #f6ead8; letter-spacing: -.01em; }
.hero .name span { color: #e0a864; font-style: italic; }
.hero .sub { color: #c2b6a5; font-size: .88rem; margin-top: 5px; letter-spacing: .02em; }
.turn { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; color: #c2b6a5; font-size: .92rem; }
.turn b { color: #f1ece4; } .turn i { width: 14px; height: 14px; border-radius: 50%; border: 2px solid #8d8171; }
.turn i.white { background: #fff; } .turn i.black { background: #111; } .turn .keys { margin-left: auto; }
.turn kbd { background: #211f1c; color: #f1ece4; border: 1px solid #5b5348; border-bottom-width: 2px; border-radius: 5px; padding: 0 6px; }
.eval, .card { box-shadow: 0 6px 18px #0003; }
button:focus-visible { outline: 2px solid #e0a864 !important; outline-offset: 2px; }
.eval { display: flex; align-items: center; gap: 16px; background: #262421; border-left: 4px solid #d8a46d;
  border-radius: 10px; padding: 14px 18px; margin-bottom: 12px; }
.eval .n { font-size: 2rem; font-weight: 800; padding: 2px 14px; border-radius: 8px; white-space: nowrap; }
.n.w { background: #f4efe6; color: #1b1a18; } .n.b { background: #141311; color: #f4efe6; }
.eval .t { font-size: 1.2rem; font-weight: 600; } .eval .m { color: #b9b0a4; font-size: .92rem; }
.card { background: #262421; border: 1px solid #3d3934; border-radius: 10px; padding: 12px 16px; margin-bottom: 12px; overflow-wrap: anywhere; }
.card .top { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
.card .san { font-size: 1.15rem; font-weight: 700; color: #f3dfc3; }
.rank { width: 22px; height: 22px; line-height: 22px; text-align: center; border-radius: 50%; color: #fff; font-weight: 700; font-size: .8rem; }
.pill { font-size: .8rem; font-weight: 600; border-radius: 999px; padding: 2px 10px; background: #3d3934; color: #f1ece4; }
.good { background: #3f6b3a; color: #fff; } .ok { background: #7d6530; color: #fff; } .bad { background: #8f3b34; color: #fff; }
.card .line { font-family: ui-monospace, Consolas, monospace; font-size: .86rem; color: #cfc5b7; margin: 6px 0; }
.card ul { margin: 4px 0 0; padding-left: 18px; } .card li { margin: 2px 0; }
.h { color: #d8a46d; font-weight: 700; letter-spacing: .04em; text-transform: uppercase; font-size: .8rem; margin: 10px 0 4px; }
.tag { color: #d8a46d; font-weight: 600; } .note { color: #e9cf9c; }
</style>"""


def hero():
    return (f'<div class="hero">{_logo()}<div><div class="name">Analyse<span>Lab</span></div>'
            '<div class="sub">Every chess move under the microscope</div></div></div>')


def _logo():
    svg = (Path(__file__).parent / "assets" / "logo.svg").read_text(encoding="utf-8").strip()
    return svg.replace("<svg ", '<svg class="mark" ', 1)


def turn(white, at, total):
    side = "White" if white else "Black"
    where = f"move {at} of {total}" if total else "no moves yet"
    return (f'<div class="turn"><i class="{side.lower()}"></i><b>{side} to move</b><span>{where}</span>'
            "<span class='keys'><kbd>&larr;</kbd> <kbd>&rarr;</kbd> to step</span></div>")


def heading(text):
    return f'<div class="h">{escape(text)}</div>'


def bullets(items):
    return "<ul>" + "".join(f"<li>{escape(x)}</li>" for x in items) + "</ul>" if items else ""


def pill(text):
    """Verdict chip. Colour follows the wording, so it cannot contradict it."""
    if not text:
        return ""
    kind = ("bad" if text.startswith("changes the result") and not text.endswith("to holdable")
            else "ok" if text.startswith("changes the result")
            else "good" if text in ("as good as best", "the top choice", "checkmate") or text.startswith("still winning")
            else "")
    if text.endswith(" worse than best"):
        d = float(text.split()[0])
        kind = "good" if d < 0.3 else "ok" if d < 1 else "bad"
    return f'<span class="pill {kind}">{escape(text)}</span>'


def evaluation(score, verdict, material):
    side = "b" if "-" in score else "w"
    return (f'<div class="eval"><div class="n {side}">{escape(score)}</div><div><div class="t">{escape(verdict)}</div>'
            f'<div class="m">{escape(material)}</div></div></div>')


# Best to third best: green, blue, purple. Also numbered, so colour is not the only cue.
RANKS = ("#2f7d32", "#2456a6", "#7b3fa0")


def arrows(candidates):
    """Arrows for the top three suggested moves, best first."""
    out = []
    for i, c in enumerate(candidates[:3]):
        u = c.move.uci()
        if all((a["from"], a["to"]) != (u[:2], u[2:4]) for a in out):  # two promotions share an arrow
            out.append({"from": u[:2], "to": u[2:4], "color": RANKS[i], "rank": i + 1})
    return out


def move_card(san, score, note, line, reasons, rank=None):
    body = bullets(reasons or ["No concrete tactical or structural change detected; its merit is in the line."])
    badge = f'<span class="rank" style="background:{RANKS[rank]}">{rank + 1}</span>' \
        if rank is not None and rank < len(RANKS) else ""
    return (f'<div class="card"><div class="top">{badge}<span class="san">{escape(san)}</span>'
            f'<span class="pill">{escape(score)}</span>{pill(note)}</div><div class="line">{escape(line)}</div>{body}</div>')


def facts(items):
    return ('<div class="card"><ul>' + "".join(
        f'<li><span class="tag">{escape(f.theme)}</span>: {escape(f.text)}</li>' for f in items) + "</ul></div>")


def notes(items):
    return '<div class="card note">' + bullets(items) + "</div>" if items else ""


def review_card(v, fmt):
    rows = []
    if v["does"]:
        rows.append(f"<li><b>What it does:</b> {escape('; '.join(v['does']))}</li>")
    if v["better"]:
        b = v["better"]
        rows.append(f"<li><b>Better was {escape(b.san)}</b> ({escape(fmt(b.score))}): "
                    f"{escape('; '.join(b.reasons) or 'see the line')}"
                    f'<div class="line">{escape(b.line)}</div></li>')
    if v["reply"]:
        why = "; ".join(v["reply"].reasons)
        rows.append(f"<li><b>Best reply:</b> {escape(v['reply'].san)} ({escape(fmt(v['reply'].score))})"
                    f"{': ' + escape(why) if why else ''}</li>")
    return (f'<div class="card"><div class="top"><span class="san">Move played: {escape(v["san"])}</span>'
            f'<span class="pill">{escape(v["score"])}</span>{pill(v["verdict"])}</div><ul>{"".join(rows)}</ul></div>')


def bar(score, text):
    """Eval bar: a smooth squash of the score (not a calibrated win chance)."""
    share = 1 / (1 + math.exp(-max(-1500, min(1500, score)) / 250))
    return {"white": min(0.98, max(0.02, share)), "text": text}
