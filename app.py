"""streamlit run app.py"""
import threading

import chess
import streamlit as st

from board_component import board as chess_board
from chesscoach.analyze import analyze
from chesscoach.explain import fmt
from chesscoach.network import Network
from chesscoach.session import (EMPTY, Game, build_fen, possible_castling,
                                possible_ep, review)

st.set_page_config(page_title="Chess position explainer", layout="wide")


@st.cache_resource
def network():
    return Network()


@st.cache_resource
def analysis_lock():
    """One analysis at a time: every visitor shares the same CPU and memory."""
    return threading.Lock()


S = st.session_state
START = chess.STARTING_BOARD_FEN
for k, v in {"mode": "setup", "placement": START, "rev": 0, "game": None, "seen": None, "flip": False,
             "error": None, "setup": {"side": "White", "ep": "none"}, "reports": {}}.items():
    S.setdefault(k, v)


def set_board(placement):
    S.placement, S.rev, S.error = placement, S.rev + 1, None


def start_game(fen):
    try:
        S.game, S.mode, S.error = Game(fen), "play", None
    except ValueError as e:
        S.error = str(e)


def load_fen():
    start_game(S.fen_text)


def edit_position():
    b = S.game.board()
    set_board(b.board_fen())
    rights = b.fen().split()[2]
    # The setup widgets are re-created from S.setup when that screen opens.
    S.setup = {"side": "White" if b.turn else "Black",
               "ep": chess.square_name(b.ep_square) if b.has_legal_en_passant() else "none",
               **{c: c in rights for c in "KQkq"}}
    S.mode = "setup"


def flip():
    S.flip = not S.flip


def take(event, kind):
    """The event if new and of this kind (a component repeats its last value)."""
    if event and event["id"] != S.seen and event["kind"] == kind:
        S.seen = event["id"]
        return event
    return None


st.title("Chess position explainer")
with st.sidebar:
    depth = st.slider("Model depth", 1, 6, 4)
    secs = st.slider("Model time (s)", 1, 30, 4)
    sf = st.slider("Stockfish time (s)", 1, 20, 2)
    n = st.slider("Candidate moves", 1, 5, 3)
    auto = st.toggle("Analyse after every move", True)
if S.error:
    st.error(S.error)
left, right = st.columns([2, 3])


def setup_screen():
    with left:
        ev = take(chess_board("setup", S.placement, S.rev, flipped=S.flip, key="setup_board"), "placement")
        if ev and ev["rev"] == S.rev:
            S.placement, S.error = ev["placement"], None
        a, b, c = st.columns(3)
        a.button("Start setup",on_click=set_board, args=(START,))
        b.button("Clear board", on_click=set_board, args=(EMPTY,))
        c.button("Flip", on_click=flip)
    with right:
        st.subheader("Set up a position")
        st.markdown("Pick a piece, then click squares to place it; click again to remove it. "
                    "With **Move**, drag pieces around, or off the board to remove them.")
        sides = ["White", "Black"]
        side = st.radio("Side to move", sides, index=sides.index(S.setup["side"]), key="w_side", horizontal=True)
        can, rights = possible_castling(S.placement), ""
        names = {"K": "White O-O", "Q": "White O-O-O", "k": "Black O-O", "q": "Black O-O-O"}
        if can:
            st.markdown("Castling still allowed")
            for col, c in zip(st.columns(4), can):
                if col.checkbox(names[c], value=S.setup.get(c, True), key=f"w_{c}"):
                    rights += c
        ep, eps = "none", possible_ep(S.placement, side == "White")
        if eps:
            opts = ["none"] + eps
            ep = st.selectbox("En passant capture available on", opts,
                              index=opts.index(S.setup["ep"]) if S.setup["ep"] in opts else 0, key="w_ep")
        fen = None
        try:
            fen = build_fen(S.placement, side == "White", rights, None if ep == "none" else ep)
            st.code(fen, language=None)
        except ValueError as e:
            st.warning(str(e))
        st.button("Analyse from here", type="primary", disabled=fen is None, on_click=start_game, args=(fen,))
        st.divider()
        st.text_input("Or paste a FEN", key="fen_text", max_chars=120)
        st.button("Load FEN", on_click=load_fen)


def report(at):
    """Analysis after `at` moves, cached for this session."""
    key = (S.game.key(at), depth, secs, n, sf)
    if key not in S.reports:
        fen, moves = S.game.key(at)
        with st.spinner("Analysing (or waiting for another visitor)..."), analysis_lock():
            S.reports[key] = analyze(fen, depth, secs, n, sf, network(), moves)
    return S.reports[key]


def show(c, where):
    loss = f" | {c.loss_note}" if c.loss_note else ""
    a, b = st.columns([5, 1])
    a.markdown(f"**{c.san}** ({fmt(c.score)}{loss})")
    b.button("Play", key=f"play_{where}_{S.game.at}_{c.move.uci()}", on_click=S.game.play, args=(c.move.uci(),))
    st.text(c.line)
    st.markdown("- " + "; ".join(c.reasons) if c.reasons else
                "- No concrete tactical or structural change detected; its merit is in the line above.")


def show_review(v):
    st.markdown(f"#### Move played: {v['san']} ({v['score']}): {v['verdict']}")
    if not v["verified"]:
        st.warning("Stockfish not found: this verdict comes from the small model and is unverified.")
    if v["does"]:
        st.markdown("- **What it does:** " + "; ".join(v["does"]))
    if v["better"]:
        b = v["better"]
        st.markdown(f"- **Better was {b.san}** ({fmt(b.score)}): {'; '.join(b.reasons) or 'see the line below'}")
        st.text(b.line)
    if v["reply"]:
        why = "; ".join(v["reply"].reasons)
        st.markdown(f"- **Best reply:** {v['reply'].san} ({fmt(v['reply'].score)})" + (f": {why}" if why else ""))
    st.divider()


def show_report(r):
    if r.over:
        st.info(f"Game over: {r.over}")
        return
    st.subheader(r.headline)
    for note in r.notes:
        st.warning(note)
    st.markdown(f"**Why.** {r.material}")
    for f in r.pro:
        st.markdown(f"- **{f.theme}**: {f.text}")
    if r.con:
        st.markdown("**Counter-chances for the other side**")
        for f in r.con:
            st.markdown(f"- **{f.theme}**: {f.text}")
    if r.engine:
        st.markdown(f"### Recommended moves ({r.engine_name}, depth {r.engine_depth})")
        for c in r.engine:
            show(c, "sf")
    with st.expander(f"Your model (depth {r.model_depth}, raw network {fmt(r.static)})", expanded=not r.engine):
        for c in r.model:
            show(c, "net")
        st.markdown("**What the network values:** eval change when a piece is removed, largest deviations first")
        st.dataframe(r.contributions, hide_index=True)
    st.caption("Scores are from White's side. Listed factors are facts true of the board and are "
               "associated with the evaluation; they are not a trace of the engine's internal reasoning.")


def play_screen():
    g, arrows = S.game, []
    b = g.board()
    cached = S.reports.get((g.key(), depth, secs, n, sf))
    if cached and not cached.over:
        for cs, colour in ((cached.engine, "green"), (cached.model, "blue")):
            u = cs[0].move.uci() if cs else None
            if u and all(u[:4] != x["from"] + x["to"] for x in arrows):
                arrows.append({"from": u[:2], "to": u[2:4], "color": colour})
    with left:
        ev = take(chess_board("play", b.board_fen(), 0, fen=b.fen(), legal=[m.uci() for m in b.legal_moves],
                              arrows=arrows, last=g.moves[g.at - 1] if g.at else None,
                              flipped=S.flip, key="play_board"), "move")
        if ev and ev["fen"] == b.fen() and g.play(ev["move"]):
            st.rerun()
        u, r, f, fl = st.columns(4)
        u.button("Undo", on_click=g.undo, disabled=g.at == 0)
        r.button("Redo", on_click=g.redo, disabled=g.at == len(g.moves))
        f.button("Restart", on_click=g.first, disabled=g.at == 0)
        fl.button("Flip", on_click=flip)
        st.button("Edit this position", on_click=edit_position)
        st.markdown(f"**{'White' if b.turn else 'Black'} to move.** {g.san()}")
        st.code(b.fen(), language=None)
        st.caption("Green: Stockfish's choice. Blue: the model's choice, if different. "
                   "Drag a piece, or click it and then a square, to play a move.")
    with right:
        if not auto and not cached and not st.button("Analyse", type="primary"):
            return
        before = report(g.at - 1) if g.at else None
        now = report(g.at)
        if not cached and not now.over:
            st.rerun()  # redraw the board with this position's arrows
        if before:
            show_review(review(g.board(g.at - 1), chess.Move.from_uci(g.moves[g.at - 1]), before, now))
        show_report(now)


if S.mode == "setup":
    setup_screen()
else:
    play_screen()
