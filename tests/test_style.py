import pytest

import style
from board_component import PIECES


def test_all_pieces_present_and_flat():
    assert set(PIECES) == set("PNBRQKpnbrqk")
    assert all("url(" not in p and "viewBox" in p for p in PIECES.values())


@pytest.mark.parametrize("text,kind", [
    ("the top choice", "good"), ("still winning, less efficient", "good"), ("0.05 worse than best", "good"),
    ("0.60 worse than best", "ok"), ("1.40 worse than best", "bad"), ("still losing", ""),
    ("changes the result from winning to holdable", "ok"), ("changes the result from holdable to losing", "bad")])
def test_pill_colour(text, kind):
    assert f'class="pill {kind}"' in style.pill(text)


def test_text_is_escaped():
    assert "<script>" not in style.move_card("<script>", "<script>", "<script>", "<script>", ["<script>"])


def test_bar_symmetric():
    assert style.bar(0, "")["white"] == 0.5
    assert abs(style.bar(200, "")["white"] + style.bar(-200, "")["white"] - 1) < 1e-9


def test_arrows_are_the_top_three_suggestions():
    import chess
    from types import SimpleNamespace as N
    c = [N(move=chess.Move.from_uci(u)) for u in ("e2e4", "d2d4", "g1f3", "c2c4", "b2b3")]
    a = style.arrows(c)
    assert [(x["from"] + x["to"], x["rank"]) for x in a] == [("e2e4", 1), ("d2d4", 2), ("g1f3", 3)]
    assert [x["color"] for x in a] == list(style.RANKS)
    assert len(style.arrows(c[:1])) == 1 and style.arrows([]) == []
    p = [N(move=chess.Move.from_uci(u)) for u in ("a7a8q", "a7a8r", "a1b1")]
    assert [x["rank"] for x in style.arrows(p)] == [1, 3]


def test_rank_badge_only_for_top_three():
    card = lambda r: style.move_card("e4", "+0.30", "", "", [], r)  # noqa: E731
    assert all(f">{i + 1}</span>" in card(i) and style.RANKS[i] in card(i) for i in range(3))
    assert 'class="rank"' not in card(3) and 'class="rank"' not in card(None)
