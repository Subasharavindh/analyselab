"""Alpha-beta search (iterative deepening, TT, quiescence) over the network."""
import time
from dataclasses import dataclass, field

import chess
from chess.polyglot import zobrist_hash

MATE = 100_000
MATE_BOUND = MATE - 1000
VAL = {1: 100, 2: 320, 3: 330, 4: 500, 5: 900, 6: 0}
EXACT, LOWER, UPPER = 0, 1, 2
QS_MAX_PLY = 8


@dataclass
class Line:
    move: chess.Move
    score: int  # side-to-move POV centipawns, or +-(MATE - plies)
    pv: list = field(default_factory=list)


@dataclass
class Result:
    lines: list
    depth: int  # last fully completed depth
    nodes: int
    seconds: float


class _Timeout(Exception):
    pass


class Searcher:
    def __init__(self, evaluate):
        self.evaluate = evaluate

    def search(self, board, depth=4, seconds=8.0, multipv=3) -> Result:
        b = board.copy()
        self.tt, self.ev, self.nodes = {}, {}, 0
        start = time.perf_counter()
        self.deadline = float("inf")  # depth 1 always completes
        order, result, done = self._order(b, None), [], 0
        for d in range(1, depth + 1):
            if d > 1:
                self.deadline = start + seconds
            lines = []
            try:
                for m in order:
                    # Exact scores for the top `multipv`; others need only fail low.
                    best = sorted((x.score for x in lines), reverse=True)
                    alpha = best[multipv - 1] if len(best) >= multipv else -MATE
                    b.push(m)
                    try:
                        s, pv = self._ab(b, d - 1, -MATE, -alpha, 1)
                    finally:
                        b.pop()
                    if len(lines) < multipv or -s > alpha:
                        lines.append(Line(m, -s, [m] + pv))
            except _Timeout:
                break
            lines.sort(key=lambda x: -x.score)
            result, done = lines[:multipv], d
            top = [x.move for x in result]
            order = top + [m for m in order if m not in top]
        return Result(result, done, self.nodes, time.perf_counter() - start)

    def _order(self, b, tt_move, tactical=False):
        moves = list(b.legal_moves)
        if tactical:
            moves = [m for m in moves if b.is_capture(m) or m.promotion == chess.QUEEN]

        def key(m):
            if m == tt_move:
                return 10 ** 6
            s = 9_000 if m.promotion == chess.QUEEN else 0
            if b.is_capture(m):
                victim = b.piece_type_at(m.to_square) or chess.PAWN
                s += 10_000 + 10 * VAL[victim] - VAL[b.piece_type_at(m.from_square)]
            return s
        return sorted(moves, key=key, reverse=True)

    def _tick(self):
        self.nodes += 1
        if self.nodes & 127 == 0 and time.perf_counter() > self.deadline:
            raise _Timeout

    def _ab(self, b, depth, alpha, beta, ply):
        self._tick()
        check = b.is_check()
        if not any(b.generate_legal_moves()):
            return (-(MATE - ply), []) if check else (0, [])
        if b.is_repetition(2) or b.halfmove_clock >= 100 or b.is_insufficient_material():
            return 0, []
        if check and ply < 16:
            depth += 1
        if depth <= 0:
            return self._qs(b, alpha, beta, ply, 0)

        key = zobrist_hash(b)
        hit, tt_move = self.tt.get(key), None
        if hit:
            hd, hs, hf, tt_move, hpv = hit
            # Mate scores are stored relative to the node, not the root.
            if hs >= MATE_BOUND:
                hs -= ply
            elif hs <= -MATE_BOUND:
                hs += ply
            if hd >= depth and (hf == EXACT or (hf == LOWER and hs >= beta)
                                or (hf == UPPER and hs <= alpha)):
                return hs, hpv

        a0, best, best_pv = alpha, -MATE, []
        for m in self._order(b, tt_move):
            b.push(m)
            try:
                s, pv = self._ab(b, depth - 1, -beta, -alpha, ply + 1)
            finally:
                b.pop()
            if -s > best or not best_pv:
                best, best_pv = -s, [m] + pv
            alpha = max(alpha, best)
            if alpha >= beta:
                break
        stored = best
        if best >= MATE_BOUND:
            stored += ply
        elif best <= -MATE_BOUND:
            stored -= ply
        flag = LOWER if best >= beta else UPPER if best <= a0 else EXACT
        self.tt[key] = (depth, stored, flag, best_pv[0], best_pv)
        return best, best_pv

    def _qs(self, b, alpha, beta, ply, q):
        if q:
            self._tick()
        check = b.is_check()
        if not any(b.generate_legal_moves()):
            return (-(MATE - ply), []) if check else (0, [])
        key = zobrist_hash(b)
        if key not in self.ev:
            self.ev[key] = max(-5000, min(5000, self.evaluate(b)))
        stand = self.ev[key]
        if q >= QS_MAX_PLY:
            return stand, []
        if check:
            best, moves = -MATE, self._order(b, None)
        else:
            if stand >= beta:
                return stand, []
            best, moves = stand, self._order(b, None, tactical=True)
            alpha = max(alpha, stand)
        pv = []
        for m in moves:
            if not check and not m.promotion:
                victim = b.piece_type_at(m.to_square) or chess.PAWN
                if stand + VAL[victim] + 200 < alpha:  # delta pruning
                    continue
            b.push(m)
            try:
                s, sub = self._qs(b, -beta, -alpha, ply + 1, q + 1)
            finally:
                b.pop()
            if -s > best or (check and not pv):
                best, pv = -s, [m] + sub
            alpha = max(alpha, best)
            if alpha >= beta:
                break
        return best, pv
