"""Interactive board: set up pieces, or play legal moves."""
from pathlib import Path

import chess
import chess.svg
from streamlit.components.v1 import declare_component

_board = declare_component("chess_board", path=str(Path(__file__).parent / "frontend"))


def _svg(symbol):
    # Add a viewBox so the piece scales with its square.
    s = str(chess.svg.piece(chess.Piece.from_symbol(symbol)))
    return s if "viewBox" in s else s.replace("<svg ", '<svg viewBox="0 0 45 45" ', 1)


PIECES = {s: _svg(s) for s in "PNBRQKpnbrqk"}


def board(mode, placement, rev, fen="", legal=(), arrows=(), last=None, flipped=False, key=None):
    """Latest event dict, or None.

    setup: {"id", "kind": "placement", "rev", "placement"}
    play:  {"id", "kind": "move", "fen", "move"}
    """
    return _board(mode=mode, placement=placement, rev=rev, fen=fen, legal=list(legal),
                  arrows=list(arrows), last=last, flipped=flipped, pieces=PIECES,
                  key=key, default=None)
