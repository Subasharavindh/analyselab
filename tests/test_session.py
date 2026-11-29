import chess
import pytest

from chesscoach.analyze import Candidate, Report
from chesscoach.search import Searcher
from chesscoach.session import EMPTY, Game, build_fen, possible_castling, possible_ep, review

START = chess.STARTING_BOARD_FEN


def test_setup_options():
    assert possible_castling(START) == list("KQkq")
    assert possible_castling(EMPTY) == []
    assert possible_castling("4k2r/8/8/8/8/8/8/R3K3") == ["Q", "k"]
    assert possible_ep("4k3/8/8/3pP3/8/8/8/4K3", True) == ["d6"]
    assert possible_ep("4k3/8/8/3pP3/8/8/8/4K3", False) == []
    assert possible_ep(EMPTY, True) == []
    # exd6 would expose the king along the rank, so it is not offered.
    assert possible_ep("4k3/8/8/K2pP2r/8/8/8/8", True) == []


def test_build_fen():
    assert build_fen(START, True, "KQkq") == chess.STARTING_FEN
    for bad in (EMPTY, "4k3/8/8/8/8/8/8/8", "4k3/8/8/8/8/8/8/P3K3", "4k3/8/8/8/8/8/8/4KK2"):
        with pytest.raises(ValueError):
            build_fen(bad, True)
    with pytest.raises(ValueError):  # the side not to move is in check
        build_fen("4k3/8/8/8/8/8/8/K3R3", True)


def test_game_undo_redo_branch():
    g = Game()
    assert g.play("e2e4") and g.play("e7e5")
    assert not g.play("e1e8") and not g.play("zz")
    g.undo()
    assert g.at == 1 and g.board().turn == chess.BLACK
    g.redo()
    assert g.san() == "1. e4 e5"
    g.undo()
    assert g.play("c7c5") and g.moves == ["e2e4", "c7c5"]
    g.first()
    assert g.board().fen() == chess.STARTING_FEN


def test_history_lets_search_see_repetition():
    g = Game("7k/8/8/8/8/8/p6K/8 w - - 0 1")
    for u in ("h2g2", "h8g8", "g2h2"):
        assert g.play(u)
    r = Searcher(lambda b: 900 if b.turn else -900).search(g.board(), 1, 10, 50)
    assert {x.move.uci(): x.score for x in r.lines}["g8h8"] == 0
    r = Searcher(lambda b: 900 if b.turn else -900).search(chess.Board(g.board().fen()), 1, 10, 50)
    assert {x.move.uci(): x.score for x in r.lines}["g8h8"] != 0


def cand(b, uci, score):
    m = chess.Move.from_uci(uci)
    return Candidate(m, b.san(m), score, "", [])


@pytest.mark.parametrize("mirror", [False, True])
def test_review(mirror):
    b, sign, ms = chess.Board(), 1, ["e2e4", "f2f3", "e7e5"]
    if mirror:
        b, sign, ms = b.mirror(), -1, ["e7e5", "f7f6", "e2e4"]
    before = Report(b.fen(), engine=[cand(b, ms[0], sign * 30)])
    end = b.copy()
    end.push_uci(ms[1])
    after = Report(end.fen(), engine=[cand(end, ms[2], sign * -60)])
    bad = review(b, chess.Move.from_uci(ms[1]), before, after)
    assert bad["verdict"] == "0.90 worse than best"
    assert bad["better"].move.uci() == ms[0] and bad["reply"].move.uci() == ms[2]
    top = review(b, chess.Move.from_uci(ms[0]), before, after)
    assert top["verdict"] == "the top choice" and top["better"] is None


def test_review_game_end():
    b = chess.Board("3r2k1/5ppp/8/8/8/8/5PPP/6K1 b - - 0 1")
    before = Report(b.fen(), engine=[cand(b, "d8d1", -99_999)])
    v = review(b, chess.Move.from_uci("d8d1"), before, Report("", over="checkmate"))
    assert v["verdict"] == "checkmate" and v["reply"] is None
    b = chess.Board("7k/8/6K1/8/8/8/8/5Q2 w - - 0 1")  # Qf7 is stalemate, Qf8 is mate
    before = Report(b.fen(), engine=[cand(b, "f1f8", 99_999)])
    v = review(b, chess.Move.from_uci("f1f7"), before, Report("", over="stalemate"))
    assert "from winning to holdable" in v["verdict"] and v["better"]


def test_load_text_and_pgn_round_trip():
    from chesscoach.session import EXAMPLES, load_text, to_pgn
    for fen in EXAMPLES.values():
        assert load_text(fen).start == chess.Board(fen).fen()
    g = load_text("1. e4 e5 2. Nf3 Nc6 *")
    assert g.at == 0 and len(g.moves) == 4
    again = load_text(to_pgn(g))
    assert (again.start, again.moves) == (g.start, g.moves)
    g = load_text(EXAMPLES["Back-rank mate"])
    g.play("d8d1")
    again = load_text(to_pgn(g))
    assert (again.start, again.moves) == (g.start, g.moves)
    for bad in ("", "nonsense", "1. e4 e5 2. Ke5", "9/8/8/8/8/8/8/8 w - - 0 1"):
        with pytest.raises(ValueError):
            load_text(bad)


def test_engine_reply_and_network_off():
    from chesscoach.analyze import analyze, engine_reply, find_stockfish
    if not find_stockfish():
        pytest.skip("Stockfish not installed")
    for level in ("1400", "Full"):
        assert chess.Move.from_uci(engine_reply(chess.STARTING_FEN, ["e2e4"], level, 0.1)) in \
            chess.Board("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1").legal_moves
    assert engine_reply("R5k1/5ppp/8/8/8/8/8/6K1 b - - 0 1", [], "Full") is None
    r = analyze(chess.STARTING_FEN, 2, 1, 2, 0.2, use_net=False)
    assert r.engine and not r.model and not r.contributions


def test_goto_and_placements():
    g = Game()
    for u in ("e2e4", "e7e5", "g1f3"):
        g.play(u)
    for at, want in ((1, 1), (-5, 0), (99, 3)):
        g.goto(at)
        assert g.at == want
    g.first()
    p = g.placements()
    assert len(p) == 4 and all(p[i] == g.board(i).board_fen() for i in range(4))
    g.last()
    assert g.at == 3
