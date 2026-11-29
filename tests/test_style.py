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
