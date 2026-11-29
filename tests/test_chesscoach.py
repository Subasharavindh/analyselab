import random

import chess
import pytest

from chesscoach import concepts as C
from chesscoach.analyze import _mate_plies, parse
from chesscoach.explain import describe_move, fmt
from chesscoach.features import board_features
from chesscoach.search import MATE, Searcher

V = {1: 100, 2: 320, 3: 330, 4: 500, 5: 900, 6: 0}


def material_eval(b):
    return sum(V[p.piece_type] * (1 if p.color == b.turn else -1) for p in b.piece_map().values())


def random_boards(n, seed=0):
    rng = random.Random(seed)
    while n:
        b = chess.Board()
        for _ in range(rng.randint(1, 80)):
            if b.is_game_over():
                break
            b.push(rng.choice(list(b.legal_moves)))
        if not b.is_game_over():
            n -= 1
            yield b


def test_features_colour_symmetric():
    for b in random_boards(50):
        a, m = board_features(b), board_features(b.mirror())
        assert [sorted(x) for x in a] == [sorted(x) for x in m]


def test_training_view_swap_matches_features():
    torch = pytest.importorskip("torch")
    from training.train import swap_view
    for b in random_boards(50, 4):
        ours, theirs = board_features(b)
        x = torch.tensor([ours + [768] * (32 - len(ours))])
        assert sorted(swap_view(x)[0].tolist()[:len(theirs)]) == sorted(theirs)


def minimax(b, d, ply=0):
    if not any(b.legal_moves):
        return -(MATE - ply) if b.is_check() else 0
    if b.is_insufficient_material() or b.halfmove_clock >= 100:
        return 0
    if d == 0:
        return material_eval(b)
    best = -MATE
    for m in list(b.legal_moves):
        b.push(m)
        best = max(best, -minimax(b, d - 1, ply + 1))
        b.pop()
    return best


@pytest.mark.parametrize("fen,n", [
    ("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", 1),
    ("7k/8/8/8/8/8/R7/1R4K1 w - - 0 1", 2),
    ("6k1/8/8/8/8/8/r7/1r4K1 b - - 0 1", 1),
])
def test_finds_mate(fen, n):
    r = Searcher(material_eval).search(chess.Board(fen), 4, 30, 1)
    assert r.lines[0].score == MATE - (2 * n - 1)


def test_search_agrees_with_minimax_without_quiescence(monkeypatch):
    # Disable quiescence and extensions so the alpha-beta core is comparable.
    s = Searcher(material_eval)
    monkeypatch.setattr(s, "_qs", lambda b, a, be, p, q: (material_eval(b), []))
    monkeypatch.setattr(chess.Board, "is_repetition", lambda self, n=3: False)
    checked = 0
    for b in random_boards(400, 1):
        if b.legal_moves.count() > 30:
            continue
        # Skip trees containing checks, which search extends.
        def has_check(b, d):
            if b.is_check():
                return True
            if d == 0:
                return False
            for m in list(b.legal_moves):
                b.push(m)
                x = has_check(b, d - 1)
                b.pop()
                if x:
                    return True
            return False
        if has_check(b, 2):
            continue
        assert s.search(b, 2, 60, 1).lines[0].score == minimax(b, 2)
        checked += 1
    assert checked >= 5


def test_multipv_scores_sorted_and_pv_legal():
    for b in random_boards(15, 2):
        r = Searcher(material_eval).search(b, 2, 20, 3)
        assert len(r.lines) == min(3, b.legal_moves.count())
        assert [x.score for x in r.lines] == sorted((x.score for x in r.lines), reverse=True)
        for x in r.lines:
            t = b.copy()
            for m in x.pv:
                assert m in t.legal_moves
                t.push(m)


def test_see():
    b = chess.Board("4k3/8/3p4/4p3/8/8/8/4RK2 w - - 0 1")
    assert C.see(b, chess.Move.from_uci("e1e5")) == 1 - 5
    b = chess.Board("4k3/8/8/4p3/8/8/8/4RK2 w - - 0 1")
    assert C.see(b, chess.Move.from_uci("e1e5")) == 1


def test_passed_isolated_doubled():
    b = chess.Board("4k3/8/8/p7/3P4/8/6PP/4K3 w - - 0 1")
    assert chess.D4 in C.passed_pawns(b, True)
    assert C.isolated_pawns(b, True) == [chess.D4]
    assert chess.A5 in C.passed_pawns(b, False)
    b = chess.Board("4k3/8/8/8/3P4/3P4/8/4K3 w - - 0 1")
    assert C.doubled_files(b, True) == [3]


def test_fork_and_pin_reported():
    b = chess.Board("r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1")
    assert any("forks" in x for x in describe_move(b, [chess.Move.from_uci("b5c7")]))
    b = chess.Board("4k3/8/8/4n3/8/8/8/R5K1 w - - 0 1")
    assert any(x.startswith("pins Ne5") for x in describe_move(b, [chess.Move.from_uci("a1e1")]))


def test_facts_colour_symmetric_and_never_crash():
    for b in random_boards(150, 3):
        def counts(x, flip):
            return sorted((f.side != flip, f.theme, round(f.weight, 6)) for f in C.position_facts(x))
        assert counts(b, False) == counts(b.mirror(), True)
        for m in list(b.legal_moves)[:6]:
            describe_move(b, [m])


def test_mate_format():
    assert fmt(_mate_plies(MATE - 3)) == "#3"
    assert fmt(_mate_plies(-(MATE - 3))) == "#-3"
    assert fmt(-45) == "-0.45"


def test_illegal_rejected():
    for bad in ("hello", "8/8/8/8/8/8/8/8 w - - 0 1", "4k3/8/8/8/8/8/8/4K2 w - - 0 1"):
        with pytest.raises(ValueError):
            parse(bad)


@pytest.mark.parametrize("sign", [1, -1])
def test_slower_win_is_not_called_an_error(sign):
    from chesscoach.analyze import gap_note, loss_text
    best = sign * (MATE - 1)
    for other in (687, 764):
        assert "winning" in loss_text(best, sign * other, sign)
        assert "changes" not in loss_text(best, sign * other, sign)
        assert "also wins" in gap_note(best, sign * other, sign, "A", "B")
    assert "Only move" in gap_note(best, sign * -229, sign, "A", "B")
    assert "to losing" in loss_text(sign * 20, sign * -400, sign)
