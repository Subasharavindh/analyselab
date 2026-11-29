"""Verifiable positional and tactical facts about a board.

Each detector returns Facts that are true by construction. Weights only rank
facts for display; they are not used in any evaluation.
"""
from dataclasses import dataclass

import chess

VAL = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 100}
CENTER = chess.SquareSet([chess.D4, chess.E4, chess.D5, chess.E5])
NAME = chess.piece_name


@dataclass(frozen=True)
class Fact:
    side: bool      # who benefits
    theme: str
    text: str
    weight: float   # display ranking only


def side_name(c):
    return "White" if c else "Black"


def label(b, sq):
    return f"{chess.piece_symbol(b.piece_type_at(sq)).upper()}{chess.square_name(sq)}".replace("P", "")


def squares(sqs):
    return ", ".join(chess.square_name(s) for s in sorted(sqs))


def rel_rank(sq, c):
    return chess.square_rank(sq) if c else 7 - chess.square_rank(sq)


def material(b, c):
    return sum(VAL[t] * len(b.pieces(t, c)) for t in range(1, 6))


def phase(b):
    npm = sum(VAL[t] * len(b.pieces(t, c)) for t in (2, 3, 4, 5) for c in (True, False))
    return "opening/middlegame" if npm > 40 else "late middlegame" if npm > 20 else "endgame"


def pawn_attacks_span(sq, c):
    """Squares from which enemy pawns could ever attack or block `sq`'s path."""
    f, out = chess.square_file(sq), chess.SquareSet()
    r = chess.square_rank(sq)
    for ff in range(max(0, f - 1), min(7, f + 1) + 1):
        for rr in (range(r + 1, 8) if c else range(0, r)):
            out.add(chess.square(ff, rr))
    return out


def passed_pawns(b, c):
    enemy = b.pieces(chess.PAWN, not c)
    return [s for s in b.pieces(chess.PAWN, c) if not pawn_attacks_span(s, c) & enemy]


def isolated_pawns(b, c):
    files = {chess.square_file(s) for s in b.pieces(chess.PAWN, c)}
    return [s for s in b.pieces(chess.PAWN, c)
            if not {chess.square_file(s) - 1, chess.square_file(s) + 1} & files]


def doubled_files(b, c):
    files = [chess.square_file(s) for s in b.pieces(chess.PAWN, c)]
    return sorted({f for f in files if files.count(f) > 1})


def outposts(b, c):
    """Minor on relative ranks 4-6, pawn-supported, unchallengeable by pawns."""
    out = []
    for t in (chess.KNIGHT, chess.BISHOP):
        for s in b.pieces(t, c):
            if 3 <= rel_rank(s, c) <= 5 and b.attackers(c, s) & b.pieces(chess.PAWN, c):
                f = chess.square_file(s)
                adj = [q for q in pawn_attacks_span(s, c) if chess.square_file(q) != f]
                if not any(b.piece_at(q) == chess.Piece(chess.PAWN, not c) for q in adj):
                    out.append(s)
    return out


def mobility(b, c):
    own = b.occupied_co[c]
    enemy_pawn = chess.SquareSet()
    for s in b.pieces(chess.PAWN, not c):
        enemy_pawn |= b.attacks(s)
    return sum(len(b.attacks(s) - chess.SquareSet(own) - enemy_pawn)
               for t in (2, 3, 4, 5) for s in b.pieces(t, c))


def king_zone(b, c):
    k = b.king(c)
    return chess.SquareSet(chess.BB_KING_ATTACKS[k]) | chess.SquareSet([k])


def king_pressure(b, c):
    """Enemy pieces (not pawns/king) attacking c's king zone."""
    out = chess.SquareSet()
    for s in king_zone(b, c):
        out |= b.attackers(not c, s)
    return [s for s in out if b.piece_type_at(s) in (2, 3, 4, 5)]


def shield_gaps(b, c):
    """Files around c's king with no own pawn (only meaningful with queens on)."""
    kf = chess.square_file(b.king(c))
    files = {chess.square_file(s) for s in b.pieces(chess.PAWN, c)}
    return [f for f in range(max(0, kf - 1), min(7, kf + 1) + 1) if f not in files]


def see(b, move):
    """Static exchange: material (pawns) the mover nets on move.to_square."""
    b = b.copy(stack=False)
    sq = move.to_square
    gain = VAL[chess.PAWN] if b.is_en_passant(move) else VAL.get(b.piece_type_at(sq), 0)
    if move.promotion:
        gain += VAL[move.promotion] - 1
    b.push(move)
    best = 0
    reps = [m for m in b.legal_moves if m.to_square == sq and b.is_capture(m)
            and m.promotion in (None, chess.QUEEN)]
    if reps:
        best = max(0, see(b, min(reps, key=lambda m: VAL[b.piece_type_at(m.from_square)])))
    return gain - best


def loose(b, c):
    """c's pieces the opponent can win by legal captures, were it their move:
    [(square, gain, capture)]."""
    t = b.copy(stack=False)
    if t.turn == c:
        if t.is_check():
            return []
        t.push(chess.Move.null())
    out = {}
    for m in t.legal_moves:
        if t.is_capture(m) and not t.is_en_passant(m):
            g = see(t, m)
            if g > 0 and g > out.get(m.to_square, (0,))[0]:
                out[m.to_square] = (g, m)
    return [(s, g, m) for s, (g, m) in out.items()]


def pins(b, c):
    """c's pieces absolutely pinned to their king (pawns excluded)."""
    return [s for t in (2, 3, 4, 5) for s in b.pieces(t, c) if b.is_pinned(c, s)]


def undeveloped(b, c):
    home = {2: (chess.B1, chess.G1), 3: (chess.C1, chess.F1)}
    out = []
    for t, sqs in home.items():
        for s in sqs:
            s = s if c else s ^ 56
            if b.piece_at(s) == chess.Piece(t, c):
                out.append(s)
    return out


def position_facts(b):
    F = []
    add = lambda *a: F.append(Fact(*a))  # noqa: E731
    for c in (True, False):
        o, me, opp = not c, side_name(c), side_name(not c)
        for s in passed_pawns(b, c):
            r = rel_rank(s, c)
            stop = s + (8 if c else -8)
            blk = b.piece_at(stop)
            how = "connected " if any(chess.square_distance(s, t) == 1 for t in passed_pawns(b, c)) \
                else "protected " if b.attackers(c, s) & b.pieces(chess.PAWN, c) else ""
            tail = f", blockaded by {label(b, stop)}" if blk and blk.color == o else ""
            add(c, "passed pawn", f"{me} has a {how}passed pawn on {chess.square_name(s)}{tail}", 0.4 + 0.35 * r)
        iso = isolated_pawns(b, c)
        if iso:
            add(o, "pawn structure", f"{me} has isolated pawn(s): {squares(iso)}", 0.4 * len(iso))
        dbl = doubled_files(b, c)
        if dbl:
            add(o, "pawn structure", f"{me} has doubled pawns on the {', '.join('abcdefgh'[f] for f in dbl)}-file(s)", 0.3 * len(dbl))
        if len(b.pieces(3, c)) >= 2 and len(b.pieces(3, o)) < 2:
            add(c, "bishop pair", f"{me} has the bishop pair", 0.6)
        for s in outposts(b, c):
            add(c, "outpost", f"{label(b, s)} is a pawn-supported outpost no {opp} pawn can challenge", 0.8)
        for s in b.pieces(chess.ROOK, c):
            f = chess.square_file(s)
            mine = any(chess.square_file(p) == f for p in b.pieces(1, c))
            theirs = any(chess.square_file(p) == f for p in b.pieces(1, o))
            if not mine:
                add(c, "rook activity", f"{label(b, s)} stands on the {'half-' if theirs else ''}open {'abcdefgh'[f]}-file", 0.3 if theirs else 0.5)
            if rel_rank(s, c) == 6:
                add(c, "rook activity", f"{label(b, s)} is on the seventh rank", 0.7)
        if b.pieces(chess.QUEEN, o):
            att = king_pressure(b, c)
            gaps = shield_gaps(b, c)
            if len(att) >= 2:
                add(o, "king safety", f"{len(att)} {opp} pieces bear on the {me} king zone ({', '.join(label(b, s) for s in att)})", 0.6 * len(att))
            if gaps and len(b.pieces(1, c)) >= 4:
                add(o, "king safety", f"the {me} king on {chess.square_name(b.king(c))} has no pawn on adjacent file(s) {', '.join('abcdefgh'[f] for f in gaps)}", 0.4 * len(gaps))
        for s in pins(b, c):
            add(o, "pin", f"{label(b, s)} ({me}) is pinned to its king", 0.7)
        for s, g, m in loose(b, c):
            if b.piece_type_at(s) != chess.KING:
                verb = "can win" if b.turn == o else "threatens to win"
                add(o, "tactics", f"{opp} {verb} material on {chess.square_name(s)} (net {g} by static exchange)", 1.0 + g)
    dm = mobility(b, True) - mobility(b, False)
    if abs(dm) >= 8:
        c = dm > 0
        add(c, "mobility", f"{side_name(c)}'s pieces have {abs(dm)} more safe squares", abs(dm) / 14)
    if phase(b) == "opening/middlegame":
        du = len(undeveloped(b, False)) - len(undeveloped(b, True))
        if abs(du) >= 2:
            c = du > 0
            add(c, "development", f"{side_name(c)} leads in development: {abs(du)} more minor pieces off their home squares", 0.5 * abs(du))
    return sorted(F, key=lambda f: -f.weight)


def material_text(b):
    parts = []
    for t in (5, 4, 3, 2, 1):
        d = len(b.pieces(t, True)) - len(b.pieces(t, False))
        if d:
            parts.append((d > 0, f"{abs(d)} {NAME(t)}{'s' if abs(d) > 1 else ''}"))
    if not parts:
        return "Material is level."
    out = [f"{side_name(c)} is up " + ", ".join(x for w, x in parts if w == c)
           for c in (True, False) if any(w == c for w, _ in parts)]
    d = material(b, True) - material(b, False)
    return "; ".join(out) + f" (net {d:+d} for White in pawn units)."
