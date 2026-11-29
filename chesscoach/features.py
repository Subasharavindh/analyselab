"""Board -> sparse features, seen from each side's perspective.

768 features = 12 piece kinds (6 own, 6 enemy) x 64 squares. For Black's
perspective the board is flipped vertically and colours are swapped, so one
set of weights serves both sides.
"""
import chess

N_FEATURES = 768


def feature(piece_type: int, color: bool, square: int, perspective: bool) -> int:
    sq = square if perspective else square ^ 56
    kind = (piece_type - 1) + (0 if color == perspective else 6)
    return kind * 64 + sq


def board_features(board: chess.Board):
    """(features for side to move, features for opponent)."""
    us, them = board.turn, not board.turn
    ours, theirs = [], []
    for sq, p in board.piece_map().items():
        ours.append(feature(p.piece_type, p.color, sq, us))
        theirs.append(feature(p.piece_type, p.color, sq, them))
    return ours, theirs
