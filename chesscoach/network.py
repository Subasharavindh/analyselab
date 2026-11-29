"""Numpy inference for the trained network (the app does not need torch)."""
from pathlib import Path

import chess
import numpy as np

from .features import board_features

MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / "net.npz"
SCALE = 400.0  # centipawns per logit; must match training


class Network:
    def __init__(self, path=MODEL_PATH):
        with np.load(path) as z:
            self.w = {k: z[k].astype(np.float32) for k in z.files}

    def evaluate(self, board: chess.Board) -> int:
        """Centipawns from the side to move's point of view."""
        w = self.w
        ours, theirs = board_features(board)
        a = w["emb"][ours].sum(0) + w["bias"]
        b = w["emb"][theirs].sum(0) + w["bias"]
        x = np.clip(np.concatenate((a, b)), 0, 1)
        x = np.clip(w["w1"] @ x + w["b1"], 0, 1)
        return int(round(float((w["w2"] @ x + w["b2"])[0]) * SCALE))
