"""streamlit run app.py"""
import threading

import chess
import streamlit as st

import style
from board_component import board as chess_board
from chesscoach.analyze import LEVELS, analyze, engine_reply, find_stockfish
from chesscoach.explain import fmt
from chesscoach.network import Network
from chesscoach.session import (EMPTY, EXAMPLES, Game, build_fen, load_text, possible_castling,
                                possible_ep, review, to_pgn)

st.set_page_config(page_title="AnalyseLab: every move under the microscope", page_icon="assets/logo.svg", layout="wide",
                   initial_sidebar_state="auto")

# name: (network depth, network seconds, Stockfish seconds)
STRENGTH = {"Quick": (3, 1.5, 0.7), "Standard": (4, 4, 2), "Deep": (5, 10, 6)}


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
             "error": None, "setup": {"side": "White", "ep": "none"}, "reports": {}, "revealed": None}.items():
    S.setdefault(k, v)


def set_board(placement):
    S.placement, S.rev, S.error = placement, S.rev + 1, None


def open_game(text):
    try:
        S.game, S.mode, S.error, S.revealed = load_text(text), "play", None, None
    except ValueError as e:
        S.error = str(e)


def import_text():
    open_game(S.import_box)


def open_example():
    if S.example:
        open_game(EXAMPLES[S.example])
        S.example = None


def new_setup():
    set_board(START)
    S.setup, S.mode = {"side": "White", "ep": "none"}, "setup"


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


def reveal():
    S.revealed = S.game.key()


def take(event, *kinds):
    """The event if new and of these kinds (a component repeats its last value)."""
    if event and event["id"] != S.seen and event["kind"] in kinds:
        S.seen = event["id"]
        return event
    return None


def html(text):
    st.markdown(text, unsafe_allow_html=True)


html(style.CSS + style.hero())
with st.sidebar:
    html(style.heading("Position"))
    a, b = st.columns(2)
    a.button("New game", width="stretch", on_click=open_game, args=(chess.STARTING_FEN,))
    b.button("Set up", width="stretch", on_click=new_setup)
    st.selectbox("Example positions", list(EXAMPLES), index=None, key="example", on_change=open_example,
                 placeholder="Choose an example", label_visibility="collapsed")
    with st.expander("Import FEN or PGN"), st.form("import", border=False):
        st.text_area("FEN or PGN", key="import_box", max_chars=20_000, height=110,
                     placeholder="Paste a FEN, or a whole game as PGN")
        st.form_submit_button("Load", width="stretch", on_click=import_text)

    html(style.heading("Practice"))
    opp = st.segmented_control("Stockfish plays", ["Off", "White", "Black"], default="Off", key="opp",
                               disabled=find_stockfish() is None) or "Off"
    opponent = {"White": chess.WHITE, "Black": chess.BLACK}.get(opp)
    level = st.select_slider("Stockfish level", list(LEVELS), value="1700", key="level",
                             help="Stockfish's own Elo scale; it will not match an online rating exactly.") \
        if opponent is not None else "Full"
    hide = st.toggle("Hide answers until I ask", key="hide",
                     help="Hides the evaluation and best moves so you can find the move yourself.")

    html(style.heading("Analysis"))
    strength = st.segmented_control("Strength", list(STRENGTH), default="Standard", key="strength",
                                    help="Quick answers fastest. Deep takes longest and is the most reliable.") or "Standard"
    n = st.slider("Moves to suggest", 1, 5, 3)
    use_net = st.toggle("Include my neural network", True, help="Turn off for faster Stockfish-only analysis.")
    auto = st.toggle("Analyse after every move", True)

    html(style.heading("Board"))
    arrows_on = st.toggle("Arrows for top 3 moves", True)
    bar_on = st.toggle("Evaluation bar", True)
    dots_on = st.toggle("Show legal moves", True)
    last_on = st.toggle("Highlight last move", True)

    if S.mode == "play":
        html(style.heading("Save"))
        st.download_button("Download PGN", to_pgn(S.game), "analyselab-game.pgn", "application/x-chess-pgn", width="stretch")

depth, secs, sf = STRENGTH[strength]
if S.error:
    st.error(S.error)
left, right = st.columns([6, 7], gap="large")


def setup_screen():
    with left, st.container(key="boardcol"):
        ev = take(chess_board("setup", S.placement, S.rev, flipped=S.flip, key="setup_board"), "placement")
        if ev and ev["rev"] == S.rev:
            S.placement, S.error = ev["placement"], None
        a, b, c = st.columns(3)
        a.button("Reset", width="stretch", on_click=set_board, args=(START,))
        b.button("Clear board", width="stretch", on_click=set_board, args=(EMPTY,))
        c.button("Flip", width="stretch", on_click=flip)
    with right, st.container(key="panel_setup"):
        st.subheader("Set up a position")
        st.markdown("**Drag** a piece onto the board, or **click** it to pick it up and click squares to drop it. "
                    "Pieces already on the board move the same way; drag one off the board to remove it. "
                    "**Drop**, right-click or Esc empties your hand.")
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
            st.code(fen, language=None, wrap_lines=True)
        except ValueError as e:
            st.warning(str(e))
        st.button("Analyse from here", type="primary", disabled=fen is None, on_click=open_game, args=(fen,))


def report_key(at=None):
    return S.game.key(at), depth, secs, n, sf, use_net


def report(at):
    """Analysis after `at` moves, cached for this session."""
    key = report_key(at)
    if key not in S.reports:
        fen, moves = S.game.key(at)
        with st.spinner("Analysing (or waiting for another visitor)..."), analysis_lock():
            S.reports[key] = analyze(fen, depth, secs, n, sf, network(), moves, use_net)
        while len(S.reports) > 200:
            S.reports.pop(next(iter(S.reports)))
    return S.reports[key]


def show(c, where, rank=None):
    a, b = st.columns([6, 1], vertical_alignment="center")
    with a:
        html(style.move_card(c.san, fmt(c.score), c.loss_note, c.line, c.reasons, rank))
    b.button("Play", key=f"play_{where}_{S.game.at}_{c.move.uci()}", on_click=S.game.play, args=(c.move.uci(),))


def show_review(at, hidden):
    """Review of the move that led to position `at`."""
    g, after = S.game, report(at)
    v = review(g.board(at - 1), chess.Move.from_uci(g.moves[at - 1]), report(at - 1), after)
    if hidden:
        v["reply"] = None  # it would give away the answer
    html(style.review_card(v, fmt))
    if not v["verified"]:
        st.warning("Stockfish not found: this verdict comes from the small model and is unverified.")


def show_report(r):
    if r.over:
        st.info(f"Game over: {r.over}")
        return
    score, _, text = r.headline.partition(" - ")
    html(style.evaluation(score, text, r.material))
    html(style.notes(r.notes))
    if r.engine:
        html(style.heading(f"Recommended moves ({r.engine_name}, depth {r.engine_depth})"))
        for i, c in enumerate(r.engine):
            show(c, "sf", i)
    if r.pro:
        html(style.heading("Why") + style.facts(r.pro))
    if r.con:
        html(style.heading("Counter-chances for the other side") + style.facts(r.con))
    if r.model:
        with st.expander(f"My network (depth {r.model_depth}, raw {fmt(r.static)})", expanded=not r.engine):
            for i, c in enumerate(r.model):
                show(c, "net", None if r.engine else i)
            st.markdown("**What the network values:** eval change when a piece is removed, largest deviations first")
            st.dataframe(r.contributions, hide_index=True)
    st.caption("Scores are from White's side. Listed factors are facts true of the board and are "
               "associated with the evaluation; they are not a trace of the engine's internal reasoning.")


def play_screen():
    g, arrows, bar = S.game, [], None
    b = g.board()
    cached = S.reports.get(report_key())
    hidden = hide and S.revealed != g.key()
    if cached and not cached.over and not hidden:
        if arrows_on:
            arrows = style.arrows(cached.engine or cached.model)
        if bar_on:
            top = (cached.engine or cached.model)[0].score
            bar = style.bar(top, fmt(top) if abs(top) > 90_000 else f"{abs(top) / 100:.1f}")
    with left, st.container(key="boardcol"):
        # While reviewing earlier moves, you cannot move for Stockfish.
        legal = [] if opponent == b.turn else [m.uci() for m in b.legal_moves]
        game_id = str(abs(hash((g.start, tuple(g.moves)))))
        ev = take(chess_board("play", b.board_fen(), 0, fen=b.fen(), legal=legal,
                              arrows=arrows, last=g.moves[g.at - 1] if g.at and last_on else None,
                              flipped=S.flip, bar=bar, dots=dots_on,
                              line=g.placements() + [game_id], at=g.at, key="play_board"), "move", "goto")
        if ev and ev["kind"] == "goto" and ev["game"] == game_id and ev["at"] != g.at:
            g.goto(ev["at"])
            st.rerun()
        if ev and ev["kind"] == "move" and ev["fen"] == b.fen() and g.play(ev["move"]):
            st.rerun()
        start, end = g.at == 0, g.at == len(g.moves)
        for col, (key, icon, tip, act, off) in zip(st.columns(6, gap="small"), (
                ("first", "first_page", "First position (Home)", g.first, start),
                ("back", "chevron_left", "Back (left arrow)", g.undo, start),
                ("next", "chevron_right", "Forward (right arrow)", g.redo, end),
                ("last", "last_page", "Latest position (End)", g.last, end),
                ("flip", "swap_vert", "Flip the board", flip, False),
                ("edit", "edit", "Edit this position", edit_position, False))):
            col.button(f":material/{icon}:", key=f"nav_{key}", help=tip, width="stretch", on_click=act, disabled=off)
        html(style.turn(b.turn, g.at, len(g.moves)))
        if g.at:
            st.markdown(g.san())
        st.code(b.fen(), language=None)
    # A new key per position remounts the panel, so it starts scrolled to the top.
    with right, st.container(key=f"panel_{g.at}_{abs(hash(g.key()))}"):
        replying = opponent == b.turn and g.at == len(g.moves) and not b.is_game_over()
        if replying:
            fen, moves = g.key()
            with st.spinner("Stockfish is thinking..."), analysis_lock():
                move = engine_reply(fen, moves, level)
            if move and g.play(move):
                st.rerun()
        if not auto and not cached and not st.button("Analyse", type="primary"):
            return
        now = report(g.at)
        if g.at:
            report(g.at - 1)
        if not cached and not now.over:
            st.rerun()  # redraw the board with this position's arrows
        # Against Stockfish, the last move is usually its own: review yours first.
        if opponent is not None and g.at >= 2 and g.board(g.at - 1).turn == opponent:
            html(style.heading("Your move"))
            show_review(g.at - 1, False)
            html(style.heading("Stockfish's reply"))
        if g.at:
            show_review(g.at, hidden)
        if hidden and not now.over:
            html(style.notes(["Your turn: find the best move. The evaluation and suggestions are hidden."]))
            st.button("Show the answer", type="primary", on_click=reveal)
        else:
            show_report(now)


if S.mode == "setup":
    setup_screen()
else:
    play_screen()
