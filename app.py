"""streamlit run app.py"""
import threading

import chess
import chess.svg
import streamlit as st

from chesscoach.analyze import analyze, parse
from chesscoach.explain import fmt
from chesscoach.network import Network

st.set_page_config(page_title="Chess position explainer", layout="wide")


@st.cache_resource
def network():
    return Network()


@st.cache_resource
def analysis_lock():
    """One analysis at a time: every visitor shares the same CPU and memory."""
    return threading.Lock()


st.title("Chess position explainer")
fen = st.text_input("FEN", chess.STARTING_FEN, max_chars=120)
with st.sidebar:
    depth = st.slider("Model depth", 1, 6, 4)
    secs = st.slider("Model time (s)", 2, 30, 8)
    sf = st.slider("Stockfish time (s)", 1, 20, 2)
    n = st.slider("Candidate moves", 1, 5, 3)
try:
    board = parse(fen)
except ValueError as e:
    st.error(str(e))
    st.stop()

if st.button("Analyse", type="primary"):
    with st.spinner("Analysing (or waiting for another visitor)..."), analysis_lock():
        st.session_state.report = analyze(fen, depth, secs, n, sf, network())
r = st.session_state.get("report")
if r and r.fen != board.fen():
    r = None  # the FEN changed since the last analysis

left, right = st.columns([2, 3])
arrows = []
if r and not r.over:
    if r.engine:
        m = r.engine[0].move
        arrows.append(chess.svg.Arrow(m.from_square, m.to_square, color="green"))
    if r.model and (not r.engine or r.model[0].move != r.engine[0].move):
        m = r.model[0].move
        arrows.append(chess.svg.Arrow(m.from_square, m.to_square, color="blue"))
with left:
    st.image(chess.svg.board(board, size=440, arrows=arrows, orientation=board.turn))
    st.caption("Green: Stockfish's choice. Blue: the model's choice, if different.")


def show(c):
    loss = f" | {c.loss_note}" if c.loss_note else ""
    st.markdown(f"**{c.san}** ({fmt(c.score)}{loss})")
    st.text(c.line)
    st.markdown("- " + "; ".join(c.reasons) if c.reasons else
                "- No concrete tactical or structural change detected; its merit is in the line above.")


with right:
    if r and r.over:
        st.info(f"Game over: {r.over}")
    elif r:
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
                show(c)
        with st.expander(f"Your model (depth {r.model_depth}, raw network {fmt(r.static)})", expanded=not r.engine):
            for c in r.model:
                show(c)
            st.markdown("**What the network values:** eval change when a piece is removed, largest deviations first")
            st.dataframe(r.contributions, hide_index=True)
        st.caption("Scores are from White's side. Listed factors are facts true of the board and are "
                   "associated with the evaluation; they are not a trace of the engine's internal reasoning.")
    else:
        st.info("Paste a FEN and press Analyse.")
