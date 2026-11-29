"""Turn evaluations and lines into concise, checkable explanations."""
import chess

from . import concepts as C
from .search import MATE, MATE_BOUND


def fmt(cp_white):
    """White-POV score -> '+0.45' or '#5' / '#-5'."""
    if abs(cp_white) >= MATE_BOUND:
        n = (MATE - abs(cp_white) + 1) // 2
        return f"#{n}" if cp_white > 0 else f"#-{n}"
    return f"{cp_white / 100:+.2f}"


def verdict(cp_white):
    a, who = abs(cp_white), C.side_name(cp_white > 0)
    if a >= MATE_BOUND:
        return f"{who} has a forced mate"
    if a < 30:
        return "roughly equal"
    return f"{who} is " + ("slightly better" if a < 80 else "clearly better" if a < 180 else "winning")


def san_line(board, pv, limit=10):
    return board.variation_san(pv[:limit]) if pv else ""


def line_end(board, pv):
    e = board.copy(stack=False)
    for m in pv:
        e.push(m)
    return e


def describe_move(board, pv):
    """Facts about the first move of `pv`, and what the line then achieves."""
    m, us, out = pv[0], board.turn, []
    them = not us
    after = board.copy(stack=False)
    after.push(m)
    if after.is_checkmate():
        return ["checkmate"]
    if after.is_stalemate():
        return ["stalemate"]
    piece = board.piece_type_at(m.from_square)
    before_loose = {s: g for s, g, _ in C.loose(board, us)}
    after_loose = {s: g for s, g, _ in C.loose(after, us)}

    if board.is_castling(m):
        out.append("castles")
    if m.promotion:
        out.append(f"promotes to a {C.NAME(m.promotion)}")
    if board.is_capture(m):
        net = C.see(board, m)
        what = "pawn" if board.is_en_passant(m) else C.NAME(board.piece_type_at(m.to_square))
        out.append(f"captures a {what}: " + (f"nets {net} by static exchange" if net > 0 else
                   "an even exchange" if net == 0 else f"gives up {-net} on the square by static exchange"))
    elif not m.promotion and m.to_square in after_loose:
        out.append(f"offers the {C.NAME(piece)} ({after_loose[m.to_square]} by static exchange)")
    if after.is_check():
        out.append("gives double check" if len(after.checkers()) > 1 else
                   "gives check" if m.to_square in after.checkers() else "gives discovered check")

    if m.from_square in before_loose and m.to_square not in after_loose:
        out.append(f"moves the attacked {C.NAME(piece)} to safety")
    saved = [s for s in before_loose if s != m.from_square and s not in after_loose
             and after.color_at(s) == us]
    if saved and not after.is_check():
        out.append(f"meets the threat to {C.squares(saved)}")

    # A fork counts only if the forking piece cannot simply be captured for gain.
    if m.to_square not in after_loose:
        mine = C.VAL[after.piece_type_at(m.to_square)]
        hit = [s for s in after.attacks(m.to_square) if after.color_at(s) == them
               and after.piece_type_at(s) != chess.PAWN
               and (after.piece_type_at(s) == chess.KING or C.VAL[after.piece_type_at(s)] > mine
                    or not after.attackers(them, s))]
        if len(hit) >= 2:
            out.append("forks " + " and ".join(C.label(after, s) for s in hit))
    new_pins = set(C.pins(after, them)) - set(C.pins(board, them))
    if new_pins:
        out.append("pins " + ", ".join(C.label(after, s) for s in new_pins))
    if not after.is_check():
        was = {s for s, _, _ in C.loose(board, them)}
        new = [(s, g) for s, g, _ in C.loose(after, them) if s not in was]
        if new:
            out.append("threatens " + ", ".join(f"{C.label(after, s)} (+{g})" for s, g in new))

    new_pass = set(C.passed_pawns(after, us)) - set(C.passed_pawns(board, us)) - {m.to_square}
    if new_pass:
        out.append(f"creates a passed pawn on {C.squares(new_pass)}")
    if piece == chess.PAWN and m.to_square in C.passed_pawns(after, us):
        known = m.from_square in C.passed_pawns(board, us)
        out.append(f"{'advances the' if known else 'creates a'} passed pawn"
                   + (f" to {chess.square_name(m.to_square)}" if known else f" on {chess.square_name(m.to_square)}"))
    if m.to_square in C.outposts(after, us):
        out.append(f"occupies an outpost on {chess.square_name(m.to_square)}")
    if piece == chess.ROOK and not any(
            chess.square_file(p) == chess.square_file(m.to_square) for p in after.pieces(1, us)) \
            and chess.square_file(m.from_square) != chess.square_file(m.to_square):
        out.append(f"puts the rook on the {'abcdefgh'[chess.square_file(m.to_square)]}-file, free of own pawns")
    if m.from_square in C.undeveloped(board, us):
        out.append(f"develops the {C.NAME(piece)}")
    if piece == chess.PAWN and m.to_square in C.CENTER:
        out.append("stakes a centre square")
    dm = C.mobility(after, us) - C.mobility(board, us)
    if dm >= 5:
        out.append(f"gains {dm} safe squares of mobility")
    return out + line_outcome(board, pv)


def line_outcome(board, pv):
    """What changes between now and the end of the line, for the mover."""
    us, out = board.turn, []
    if len(pv) < 2:
        return out
    end = line_end(board, pv)
    if end.is_checkmate():
        return [f"the line ends in mate by {C.side_name(not end.turn)}"]

    def bal(b):
        return C.material(b, us) - C.material(b, not us)
    d = bal(end) - bal(board)
    # Do not report material mid-exchange: the side to move may recapture.
    last = line_end(board, pv[:-1])
    if not (last.is_capture(pv[-1]) and any(
            end.is_capture(x) and x.to_square == pv[-1].to_square for x in end.legal_moves)):
        if d:
            out.append(f"over the line {C.side_name(us if d > 0 else not us)} nets {abs(d)} in material")
    for c in (True, False):
        iso = len(C.isolated_pawns(end, c)) - len(C.isolated_pawns(board, c))
        if iso > 0 and C.phase(end) != "endgame":
            out.append(f"leaves {C.side_name(c)} with {iso} more isolated pawn(s)")
    if board.pieces(5, us) and board.pieces(5, not us) and not (end.pieces(5, True) or end.pieces(5, False)):
        out.append("queens come off")
    return out


def piece_contributions(board, evaluate, top=6):
    """What the NETWORK credits each piece with: the eval change if removed,
    in the owner's favour. Evidence about the model, not a chess truth."""
    sign = 1 if board.turn else -1
    base, rows = sign * evaluate(board), []
    for s, p in board.piece_map().items():
        if p.piece_type == chess.KING:
            continue
        t = board.copy(stack=False)
        t.remove_piece_at(s)
        worth = (base - sign * evaluate(t)) * (1 if p.color else -1)
        nominal = {1: 100, 2: 320, 3: 330, 4: 500, 5: 900}[p.piece_type]
        rows.append({"piece": C.label(board, s), "side": C.side_name(p.color),
                     "network worth (cp)": worth, "nominal (cp)": nominal,
                     "difference": worth - nominal})
    return sorted(rows, key=lambda r: -abs(r["difference"]))[:top]


def explain_position(board, cp_white):
    facts = C.position_facts(board)
    better = cp_white > 0
    level = abs(cp_white) < 30
    pro = [f for f in facts if level or f.side == better][:6]
    con = [] if level else [f for f in facts if f.side != better][:4]
    mat = C.material(board, True) - C.material(board, False)
    head = C.material_text(board)
    if not level and abs(cp_white) < MATE_BOUND:
        if mat == 0:
            head += " The edge is therefore not explained by the material count."
        elif (mat > 0) != better:
            head += f" {C.side_name(better)} is better despite being behind on material."
    return head, pro, con
