"""Interactive board: set up pieces, or play legal moves."""
from pathlib import Path

from streamlit.components.v1 import declare_component

_board = declare_component("chess_board", path=str(Path(__file__).parent / "frontend"))


_DIR = Path(__file__).parent / "pieces"
PIECES = {s: (_DIR / f"{'w' if s.isupper() else 'b'}{s.upper()}.svg").read_text(encoding="utf-8")
          for s in "PNBRQKpnbrqk"}


def board(mode, placement, rev, fen="", legal=(), arrows=(), last=None, flipped=False,
          bar=None, dots=True,
          line=(), at=0, key=None):
    """Latest event dict, or None. `bar` is {"white": 0..1, "text": str} for the eval bar.

    setup: {"id", "kind": "placement", "rev", "placement"}
    play:  {"id", "kind": "move", "fen", "move"}
           {"id", "kind": "goto", "game", "at"}  (arrow keys; `game` echoes `line`'s last item)

    `line` is [placement, ...] for every position of the game, then a game id.
    """
    return _board(mode=mode, placement=placement, rev=rev, fen=fen, legal=list(legal),
                  arrows=list(arrows), last=last, flipped=flipped, bar=bar, dots=dots, line=list(line), at=at, pieces=PIECES,
                  key=key, default=None)
