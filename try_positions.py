"""Print full reports: python try_positions.py ["FEN" ...]"""
import sys

from chesscoach.analyze import analyze
from chesscoach.explain import fmt
from chesscoach.network import Network

DEFAULT = {
    "Start position": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    "Italian, Ng5 idea": "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4",
    "Scholar's mate": "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4",
    "Back-rank, Black to move": "3r2k1/5ppp/8/8/8/8/5PPP/6K1 b - - 0 1",
    "Isolated queen pawn": "r1bq1rk1/pp2bppp/2n1pn2/8/2BP4/2N2N2/PP3PPP/R1BQ1RK1 w - - 0 10",
    "Lucena (won)": "1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1",
    "Win at Chess 1": "2rr3k/pp3pp1/1nnqbN1p/3pN3/2pP4/2P3Q1/PPB4P/R4RK1 w - - 0 1",
    "K+P, White has the opposition": "8/8/8/4k3/8/4K3/4P3/8 b - - 0 1",
}


def show(name, fen, net):
    r = analyze(fen, network=net)
    print(f"\n{'=' * 78}\n{name}: {fen}")
    if r.over:
        print("Game over:", r.over)
        return
    print("EVAL", r.headline, f"| raw network {fmt(r.static)}")
    for n in r.notes:
        print("  !", n)
    print("  ", r.material)
    for tag, fs in (("+", r.pro), ("-", r.con)):
        for f in fs:
            print(f"   {tag} [{f.theme}] {f.text}")
    for who, d, cs in (("STOCKFISH", r.engine_depth, r.engine), ("MODEL", r.model_depth, r.model)):
        print(f" {who} depth {d}")
        for c in cs:
            print(f"   {c.san} {fmt(c.score)}" + (f" ({c.loss_note})" if c.loss_note else ""), "|", c.line)
            print("       ", "; ".join(c.reasons) or "(nothing concrete detected)")


if __name__ == "__main__":
    net = Network()
    for name, fen in ([("Position", f) for f in sys.argv[1:]] or DEFAULT.items()):
        show(name, fen, net)
