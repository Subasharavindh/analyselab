"""Train the evaluator on data/part_*.npz and export models/net.npz.

Whole games are split 90/5/5 into train/validation/test. Validation picks the
best epoch; the test split is only used for the final reported numbers.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from chesscoach.network import SCALE  # noqa: E402

PAD = 768


def swap_view(x):
    """Own-view features -> opponent-view: swap colour block, flip ranks."""
    f = x.long()
    sw = ((f // 64 + 6) % 12) * 64 + ((f % 64) ^ 56)
    return torch.where(f == PAD, f, sw)


class Net(nn.Module):
    def __init__(self, h=256):
        super().__init__()
        self.emb = nn.EmbeddingBag(PAD + 1, h, mode="sum", padding_idx=PAD)
        nn.init.normal_(self.emb.weight, std=0.05)
        with torch.no_grad():
            self.emb.weight[PAD] = 0
        self.bias = nn.Parameter(torch.full((h,), 0.25))
        self.l1, self.l2 = nn.Linear(2 * h, 32), nn.Linear(32, 1)

    def forward(self, x):
        a = self.emb(x.long()) + self.bias
        b = self.emb(swap_view(x)) + self.bias
        x = torch.cat((a, b), 1).clamp(0, 1)
        return self.l2(self.l1(x).clamp(0, 1)).squeeze(1)  # logit; *SCALE = cp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=25)
    ap.add_argument("--batch", type=int, default=2048)
    a = ap.parse_args()
    torch.manual_seed(0)

    zs = [np.load(p) for p in sorted((ROOT / "data").glob("part_*.npz"))]
    x = torch.from_numpy(np.concatenate([z["x"] for z in zs]).astype(np.int16))
    cp = torch.from_numpy(np.concatenate([z["y"] for z in zs]).astype(np.float32))
    g = np.concatenate([z["g"] for z in zs])
    rng = np.random.default_rng(0)
    games = rng.permutation(np.unique(g))
    n = len(games) // 20
    val = torch.from_numpy(np.flatnonzero(np.isin(g, games[:n])))
    test = torch.from_numpy(np.flatnonzero(np.isin(g, games[n:2 * n])))
    tr = torch.from_numpy(np.flatnonzero(np.isin(g, games[2 * n:])))
    y = torch.sigmoid(cp / SCALE)
    print(f"games {len(games)}; positions train {len(tr)} val {len(val)} test {len(test)}")

    net = Net()
    opt = torch.optim.AdamW(net.parameters(), lr=1.5e-3, weight_decay=1e-4)
    steps = a.epochs * (len(tr) // a.batch)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 3e-3, total_steps=steps)

    def predict(idx):
        net.eval()
        with torch.no_grad():
            return torch.cat([net(x[i]) for i in idx.split(8192)])

    best, state = 9e9, None
    for ep in range(a.epochs):
        net.train()
        t0, tot = time.time(), 0.0
        perm = tr[torch.randperm(len(tr))]
        nb = len(tr) // a.batch
        for k in range(nb):
            i = perm[k * a.batch:(k + 1) * a.batch]
            loss = ((torch.sigmoid(net(x[i])) - y[i]) ** 2).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            sched.step()
            tot += loss.item()
        v = ((torch.sigmoid(predict(val)) - y[val]) ** 2).mean().item()
        print(f"epoch {ep + 1} train {tot / nb:.5f} val {v:.5f} ({time.time() - t0:.0f}s)", flush=True)
        if v < best:
            best, state = v, {k: t.clone() for k, t in net.state_dict().items()}

    net.load_state_dict(state)
    w = {k: t.numpy() for k, t in state.items()}
    (ROOT / "models").mkdir(exist_ok=True)
    np.savez(ROOT / "models" / "net.npz", emb=w["emb.weight"][:PAD], bias=w["bias"],
             w1=w["l1.weight"], b1=w["l1.bias"], w2=w["l2.weight"], b2=w["l2.bias"])

    p, t = predict(test), cp[test]
    # Baseline: material count alone, with its scale fitted on training data.
    val_t = torch.tensor([100, 320, 330, 500, 900, 0, -100, -320, -330, -500, -900, 0, 0.])
    mat = val_t[(x.long() // 64)].sum(1)
    scales = [(((torch.sigmoid(s * mat[tr] / SCALE) - y[tr]) ** 2).mean().item(), s)
              for s in np.arange(0.2, 2.5, 0.1)]
    s = min(scales)[1]

    def stats(logit):
        close = t.abs() <= 300
        return {"mse_win_prob": ((torch.sigmoid(logit) - y[test]) ** 2).mean().item(),
                "mae_cp_when_|sf|<=300": (logit * SCALE - t).abs()[close].mean().item(),
                "corr_win_prob": float(np.corrcoef(torch.sigmoid(logit), y[test])[0, 1])}
    m = {"positions": len(g), "games": len(games), "network": stats(p),
         "material_baseline": stats(s * mat[test] / SCALE)}
    (ROOT / "models" / "metrics.json").write_text(json.dumps(m, indent=2))
    print(json.dumps(m, indent=2))


if __name__ == "__main__":
    main()
