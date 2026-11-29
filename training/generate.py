"""Generate training data by Stockfish self-play from randomised openings.

    python training/generate.py --minutes 60 --workers 6

Each worker writes data/part_<seed>_<n>.npz shards holding features from the
side to move's view (-> 32 uint16, padded with 768), its score in centipawns,
and a game id, so train/validation can be split by whole games.
Only quiet positions are kept (not in check, best move not a capture or
promotion): tactics are the search's job, not the evaluator's.
"""
import argparse
import multiprocessing as mp
import random
import subprocess
import sys
import time
from pathlib import Path

import chess
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from chesscoach.features import board_features  # noqa: E402

SHARD = 5_000


class UCI:
    def __init__(self):
        self.p = subprocess.Popen([str(ROOT / "engines" / "stockfish.exe")],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  text=True, bufsize=1)
        self.send("uci\nsetoption name Threads value 1\nsetoption name Hash value 16\nisready")
        self.until("readyok")

    def send(self, s):
        self.p.stdin.write(s + "\n")
        self.p.stdin.flush()

    def until(self, prefix):
        lines = []
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("Stockfish exited")
            lines.append(line)
            if line.startswith(prefix):
                return lines

    def go(self, fen, nodes):
        """(best move, side-to-move cp); mates map to +-3000."""
        self.send(f"position fen {fen}\ngo nodes {nodes}")
        cp, out = None, self.until("bestmove")
        for line in reversed(out):
            t = line.split()
            if "score" in t:
                i = t.index("score")
                v = int(t[i + 2])
                cp = v if t[i + 1] == "cp" else (3000 if v > 0 else -3000)
                break
        return out[-1].split()[1], cp


def worker(seed, minutes, nodes):
    rng, engine = random.Random(seed), UCI()
    left, tick = minutes * 60, time.time()  # counts active time; sleep is not charged
    X, Y, G, shard, game = [], [], [], 0, 0

    def flush():
        nonlocal X, Y, G, shard
        if X:
            np.savez_compressed(ROOT / "data" / f"part_{seed}_{shard}.npz",
                                x=np.array(X, np.uint16), y=np.array(Y, np.int16),
                                g=np.array(G, np.int64))
            X, Y, G, shard = [], [], [], shard + 1

    while left > 0:
        b = chess.Board()
        for _ in range(rng.randint(4, 12)):
            if b.is_game_over():
                break
            b.push(rng.choice(list(b.legal_moves)))
        game += 1
        gid = seed * 1_000_000 + game
        lost = 0
        while not b.is_game_over(claim_draw=False) and b.ply() < 240 and left > 0:
            now = time.time()
            left, tick = left - min(5, now - tick), now
            mv, cp = engine.go(b.fen(), nodes)
            if cp is None or mv == "(none)":
                break
            m = chess.Move.from_uci(mv)
            if not b.is_check() and not b.is_capture(m) and not m.promotion:
                f = board_features(b)[0]
                X.append(f + [768] * (32 - len(f)))
                Y.append(max(-3000, min(3000, cp)))
                G.append(gid)
            # A few won positions are kept; long one-sided mop-ups are not.
            lost = lost + 1 if abs(cp) > 1500 else 0
            if lost > 4 or b.is_repetition(3) or b.halfmove_clock > 80:
                break
            # Random moves create the unbalanced positions real players reach.
            b.push(rng.choice(list(b.legal_moves)) if rng.random() < 0.08 else m)
        if len(X) >= SHARD:
            flush()
    flush()
    engine.send("quit")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--nodes", type=int, default=2500)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    (ROOT / "data").mkdir(exist_ok=True)
    clash = [i for i in range(a.seed, a.seed + a.workers)
             if list((ROOT / "data").glob(f"part_{i}_*.npz"))]
    if clash:
        sys.exit(f"Seeds {clash} already have data; pick another --seed")
    if sys.platform == "win32":  # ask Windows not to idle-sleep while this runs
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    ps = [mp.Process(target=worker, args=(a.seed + i, a.minutes, a.nodes))
          for i in range(a.workers)]
    [p.start() for p in ps]
    [p.join() for p in ps]
    parts = list((ROOT / "data").glob("part_*.npz"))
    print("positions:", sum(len(np.load(p)["y"]) for p in parts), "in", len(parts), "shards")
    sys.exit(any(p.exitcode for p in ps))
