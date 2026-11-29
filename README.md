<img src="assets/logo.svg" width="84" alt="">

# AnalyseLab

*Every chess move under the microscope.*

Set up a board by hand (or paste a FEN) and get an evaluation, the best moves, and the
reasons behind them. Then play on from there: every move you make is reviewed, with what
it does, what it cost, what was better and the best reply.

- **Stockfish** supplies the evaluation and recommended moves.
- **A small neural network**, trained from scratch and combined with an alpha-beta
  search, gives its own evaluation and moves for comparison. The app says when the
  two disagree.
- **Explanations** are computed from the board and the lines (static exchange,
  forks, pins, passed pawns, outposts, king safety and so on). No LLM is used.

## Run it

Requires Python 3.11 or newer.

    python -m venv .venv
    .venv\Scriptsctivate          # Windows; on Linux/macOS: source .venv/bin/activate
    pip install -r requirements.txt
    streamlit run app.py

Stockfish is not included. Download it from https://stockfishchess.org/download/ and
save it as `engines/stockfish.exe` (Windows) or `engines/stockfish` (Linux/macOS), put
it on your PATH, or set `STOCKFISH_PATH`. Without it the app still runs, but the
suggestions come from the small network alone and are unverified.

While playing through a game, the left and right arrow keys step back and forward, and
Home and End jump to the first and latest positions.

For terminal reports: `python try_positions.py "FEN"`.

## Deploy on Streamlit Community Cloud

Create an app from this repository with `app.py` as the main file and Python 3.11 or
newer. `packages.txt` installs Stockfish; its version may be older than the latest.

## How the network works

Each piece and square is one of 768 inputs, seen from both players' sides through
shared weights: 768 -> 256 (x2) -> 32 -> 1. It was trained on 237,303 quiet positions
from 3,752 Stockfish self-play games, with whole games held out for testing.

| Unseen games | Network | Material count |
|---|---|---|
| Win-probability error (MSE) | 0.0072 | 0.0119 |
| Correlation with Stockfish | 0.958 | 0.931 |
| Average error when Stockfish is within +/-3.00 | 122 cp | 132 cp |

## Limitations

- The network is weak in close positions, where it barely beats counting material.
- The explanations are facts true of the board and lines. They are not a trace of
  Stockfish's reasoning, and some quiet moves get none.
- Labels such as "winning" use fixed score thresholds and are rough near the edges.

## Credits

Pieces: Merida by Armando Hernandez Marroquin, GPL-2.0-or-later, modified; see
`board_component/pieces/NOTICE.md`. Board rules: python-chess. Engine: Stockfish.

## Licence

GPL-3.0-or-later; see `LICENSE`. The chess pieces are GPL-2.0-or-later; see
`board_component/pieces/`.

## Train it yourself

Put Stockfish in `engines/stockfish.exe` (the generator currently expects Windows).
Use a new `--seed` for each generation run.

    pip install -r requirements-dev.txt
    python training/generate.py --minutes 60 --workers 5 --seed 1
    python training/train.py
    python -m pytest tests
