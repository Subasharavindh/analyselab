"""Board setup and game state, independent of the interface."""
import chess

from .analyze import loss_text, parse
from .explain import describe_move, fmt
from .search import MATE

EMPTY = "8/8/8/8/8/8/8/8"


def possible_castling(placement):
    """Castling letters the king and rook squares still permit."""
    b = chess.BaseBoard(placement)
    need = {"K": (chess.E1, chess.H1), "Q": (chess.E1, chess.A1),
            "k": (chess.E8, chess.H8), "q": (chess.E8, chess.A8)}
    return [letter for letter, (k, r) in need.items()
            if b.piece_at(k) == chess.Piece(chess.KING, letter.isupper())
            and b.piece_at(r) == chess.Piece(chess.ROOK, letter.isupper())]


def possible_ep(placement, white_to_move):
    """En-passant target squares where the capture would be legal."""
    out = []
    for f in range(8):
        target = chess.square_name(chess.square(f, 5 if white_to_move else 2))
        b = chess.Board(f"{placement} {'w' if white_to_move else 'b'} - {target} 0 1")
        if b.status() == chess.STATUS_VALID and b.has_legal_en_passant():
            out.append(target)
    return out


def build_fen(placement, white_to_move, castling="", ep=None):
    """Validated FEN; raises ValueError with a readable message."""
    return parse(f"{placement} {'w' if white_to_move else 'b'} {castling or '-'} {ep or '-'} 0 1").fen()


class Game:
    """A start position plus moves, with undo and redo."""

    def __init__(self, fen=chess.STARTING_FEN):
        self.start = parse(fen).fen()
        self.moves, self.at = [], 0

    def board(self, at=None):
        b = chess.Board(self.start)
        for u in self.moves[:self.at if at is None else at]:
            b.push_uci(u)
        return b

    def key(self, at=None):
        return self.start, tuple(self.moves[:self.at if at is None else at])

    def play(self, uci):
        """Play a legal move, dropping any undone moves. False if illegal."""
        try:
            m = chess.Move.from_uci(uci)
        except ValueError:
            return False
        if m not in self.board().legal_moves:
            return False
        if self.moves[self.at:self.at + 1] != [uci]:  # replaying the same move keeps redo
            self.moves = self.moves[:self.at] + [uci]
        self.at += 1
        return True

    def undo(self):
        self.at = max(0, self.at - 1)

    def redo(self):
        self.at = min(len(self.moves), self.at + 1)

    def first(self):
        self.at = 0

    def san(self):
        b = chess.Board(self.start)
        return b.variation_san([chess.Move.from_uci(u) for u in self.moves[:self.at]]) if self.at else ""


def review(board, move, before, after):
    """How good was `move` on `board`? `before` and `after` are Reports."""
    sign, best = (1 if board.turn else -1), (before.engine or before.model)[0]
    end = board.copy()
    end.push(move)
    listed = {c.move: c.score for c in before.engine or before.model}
    if end.is_checkmate():
        score = sign * (MATE - 1)
    elif after.over:
        score = 0
    elif move in listed:
        score = listed[move]
    else:
        score = (after.engine or after.model)[0].score
    is_best = move == best.move
    verdict = ("checkmate" if end.is_checkmate() else "the top choice" if is_best
               else loss_text(best.score, score, sign))
    return {"san": board.san(move), "score": fmt(score), "verdict": verdict,
            "does": describe_move(board, [move]),
            "better": None if is_best or verdict in ("as good as best", "checkmate") else best,
            "reply": None if after.over else (after.engine or after.model)[0],
            "verified": bool(before.engine)}
