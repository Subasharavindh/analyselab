"""Combine network, search, Stockfish and explanations into one report."""
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import chess
import chess.engine

from .explain import (describe_move, explain_position, fmt, piece_contributions,
                      san_line, verdict)
from .network import Network
from .search import MATE, MATE_BOUND, Searcher

ENGINES = Path(__file__).resolve().parent.parent / "engines"


def find_stockfish():
    """STOCKFISH_PATH, then engines/, then PATH, then Debian's games folder."""
    local = ENGINES / ("stockfish.exe" if os.name == "nt" else "stockfish")
    for p in (os.environ.get("STOCKFISH_PATH"), local, shutil.which("stockfish"),
              "/usr/games/stockfish"):
        if p and Path(p).is_file():
            return str(p)
    return None


# Playing levels for practice: Stockfish's UCI_Elo, or None for full strength.
LEVELS = {"1400": 1400, "1700": 1700, "2000": 2000, "2300": 2300, "2600": 2600, "Full": None}


def engine_reply(fen, moves, level, seconds=0.5):
    """Stockfish's move (UCI) at a limited level, or None if unavailable."""
    path = find_stockfish()
    b = chess.Board(fen)
    for u in moves:
        b.push_uci(u)
    if not path or b.is_game_over():
        return None
    with chess.engine.SimpleEngine.popen_uci(path) as e:
        elo = LEVELS[level]
        if elo is not None and "UCI_Elo" in e.options:
            o = e.options["UCI_Elo"]
            e.configure({"UCI_LimitStrength": True, "UCI_Elo": max(o.min, min(o.max, elo))})
        move = e.play(b, chess.engine.Limit(time=seconds)).move
    return move.uci() if move else None


@dataclass
class Candidate:
    move: chess.Move
    san: str
    score: int          # White POV
    line: str
    reasons: list
    loss: int | None = None  # cp worse than Stockfish's best, for the mover
    loss_note: str = ""


@dataclass
class Report:
    fen: str
    over: str | None = None
    static: int = 0               # raw network, White POV
    model: list = field(default_factory=list)
    model_depth: int = 0
    engine: list = field(default_factory=list)
    engine_depth: int = 0
    engine_name: str = ""
    notes: list = field(default_factory=list)
    headline: str = ""
    material: str = ""
    pro: list = field(default_factory=list)
    con: list = field(default_factory=list)
    contributions: list = field(default_factory=list)


def parse(fen):
    """Validated board; raises ValueError with a readable message."""
    fen = fen.strip()
    b = chess.Board(fen if len(fen.split()) > 1 else fen + " w - - 0 1")
    st = b.status()
    if st != chess.STATUS_VALID:
        raise ValueError("Illegal position: " + ", ".join(
            s.name.lower().replace("_", " ") for s in chess.Status if s & st))
    return b


def _cand(board, move, score_white, pv):
    return Candidate(move, board.san(move), score_white, san_line(board, pv),
                     describe_move(board, pv[:10]))


def outcome(score):
    """Practical result for the side whose POV `score` is in: 1, 0 or -1."""
    return 1 if score >= 180 else -1 if score <= -180 else 0


def loss_text(best, score, sign):
    """How much worse `score` is than `best` (White POV) for the mover.
    A slower win is never called an error."""
    b, s = sign * best, sign * score
    if b - s <= 0:
        return "as good as best"
    if outcome(b) == outcome(s) != 0:
        return "still winning, less efficient" if b > 0 and max(b, s) >= MATE_BOUND and s < MATE_BOUND             else "still winning" if b > 0 else "still losing"
    if outcome(b) != outcome(s):
        return "changes the result from " + {1: "winning", 0: "holdable", -1: "losing"}[outcome(b)]             + " to " + {1: "winning", 0: "holdable", -1: "losing"}[outcome(s)]
    return f"{(b - s) / 100:.2f} worse than best"


def gap_note(best, second, sign, san1, san2):
    b, s = sign * best, sign * second
    if outcome(b) != outcome(s):
        return f"Only move among those shown: {san2} ({fmt(second)}) {loss_text(best, second, sign)}."
    if b >= MATE_BOUND > s and outcome(s) == 1:
        return f"{san1} mates; {san2} ({fmt(second)}) also wins, but more slowly."
    if max(abs(b), abs(s)) < MATE_BOUND:
        if outcome(b) == 0 and b - s >= 100:
            return f"Critical moment: {san2} is {(b - s) / 100:.2f} worse ({fmt(second)})."
        if b - s <= 10:
            return f"{san1} and {san2} are practically equivalent."
    return None


def _close(a, b):
    """Scores equal enough; mates compare as decisive, not by distance."""
    clip = lambda v: max(-1000, min(1000, v))  # noqa: E731
    return abs(clip(a) - clip(b)) < 80


def analyze(fen, depth=4, seconds=8.0, multipv=3, sf_seconds=1.5, network=None, moves=(), use_net=True):
    """Analyse `fen` after `moves` (UCI); the history lets repetitions count."""
    b = parse(fen)
    for u in moves:
        b.push_uci(u)
    r = Report(b.fen())
    if b.is_game_over():
        r.over = f"{b.outcome().termination.name.lower().replace('_', ' ')}, result {b.result()}"
        return r
    sign = 1 if b.turn else -1
    net = network or Network()
    r.static = sign * net.evaluate(b)
    stockfish = find_stockfish()
    if use_net or not stockfish:
        res = Searcher(net.evaluate).search(b, depth, seconds, multipv)
        r.model_depth = res.depth
        r.model = [_cand(b, x.move, sign * x.score, x.pv) for x in res.lines]

    if stockfish:
        with chess.engine.SimpleEngine.popen_uci(stockfish) as e:
            r.engine_name = e.id.get("name", "Stockfish")
            e.configure({"Hash": 128, "Threads": min(2, os.cpu_count() or 1)})
            info = e.analyse(b, chess.engine.Limit(time=sf_seconds), multipv=multipv)
            raw = [(i["pv"], i["score"].white().score(mate_score=MATE)) for i in info if i.get("pv")]
            # Mate in n moves -> plies, matching the search's scale.
            raw = [(pv, _mate_plies(s)) for pv, s in raw]
            r.engine = [_cand(b, pv[0], s, pv) for pv, s in raw]
            r.engine_depth = info[0].get("depth", 0)
            known = {c.move: c.score for c in r.engine}
            best = r.engine[0].score
            for c in r.model:
                if c.move not in known:
                    i = e.analyse(b, chess.engine.Limit(time=sf_seconds / 2), root_moves=[c.move])
                    known[c.move] = _mate_plies(i["score"].white().score(mate_score=MATE))
                c.loss = max(0, sign * (best - known[c.move]))
                c.loss_note = loss_text(best, known[c.move], sign)
    else:
        r.notes.append("Stockfish not found: suggestions come from the small model alone and are unverified.")

    main = r.engine or r.model
    top = main[0].score
    r.headline = f"{fmt(top)} - {verdict(top)}"
    r.material, r.pro, r.con = explain_position(b, top)
    r.contributions = piece_contributions(b, net.evaluate) if r.model else []
    if r.engine and r.model:
        if not _close(r.model[0].score, top):
            r.notes.append(f"The model's eval ({fmt(r.model[0].score)}) differs materially from Stockfish ({fmt(top)}); trust Stockfish here.")
        bad = r.model[0]
        if bad.loss and bad.loss >= 80:
            r.notes.append(f"Stockfish on the model's first choice {bad.san}, compared with {r.engine[0].san}: {bad.loss_note}.")
    if len(main) > 1:
        note = gap_note(main[0].score, main[1].score, sign, main[0].san, main[1].san)
        if note:
            r.notes.append(note)
    return r


def _mate_plies(s):
    """python-chess gives MATE - moves; convert to MATE - plies."""
    if abs(s) < MATE_BOUND:
        return s
    n = MATE - abs(s)
    plies = 2 * n - 1 if s > 0 else 2 * n
    # The losing/winning parity does not affect display.
    return (MATE - plies) if s > 0 else -(MATE - plies)
