# test/reversi/lm/test_multi_ply_strategies.py
Unit tests for the three multi-ply search strategies behind the unified `multi_ply` factory
('es' the default, 'alphabeta', 'minimax'). The search correctness is pinned by the ANCHORING
CHAIN: (1) AGREEMENT — the three strategies are bit-identical at depth 4 (they compute the
same function); (2) CORRECTNESS — at the ec0 horizon (the terminal) each strategy is identical
to the exact endgame integer from the independent exact engine (`alphabeta_solve`), which pins
the shared search contract to the ground truth — the one thing the bit-identity cannot prove
(three strategies sharing a contract bug would stay bit-identical and all be wrong). The
ground truth is certified in `test_endgame_solver` (the C reference logs + the DB goldens); the
EF leaf in `test_multi_ply_ef`.

## Coverage

Two classes. `TestMultiPlyStrategyIdentity` (the AGREEMENT half) over the ec16 fixture model +
positions playouted to ec20 (A − B = 4, the fast depth):

- `test_strategies_are_es_alphabeta_minimax` — the dispatcher exposes exactly the three named
  strategies, 'es' the default.
- `test_all_three_bit_identical` — the core identity: es, alphabeta and minimax return
  bit-identical f32 values on the full batch (`assert_array_equal`).
- `test_default_is_es` — the no-argument factory is 'es', bit-identical to the named 'es'.
- `test_output_contract` — each strategy returns float32 of the batch shape, within the EF
  output range (|v| ≤ R = 64/(1−2c)).
- `test_deterministic` — each strategy is deterministic (two calls, the same f32 bits).
- `test_unknown_strategy_raises` — an unknown strategy name is a `ValueError` (the explicit
  dispatcher contract).

`TestMultiPlyStrategyEndgameAnchor` (the CORRECTNESS half) over the 15 generic ec4 corpus
positions + the ec0 fixture (the horizon the 64-stone board, the search to the terminal):

- `test_exact_engine_recomputes_the_pinned_values` — the pin: the independent exact engine
  (`alphabeta_solve`) gives the pinned ROWS integers.
- `test_all_three_strategies_identical_to_the_exact_integer_at_ec0` — the anchor: es,
  alphabeta AND minimax each identical (as float) to the exact endgame integer, on every lane,
  at the ec0 horizon — es and minimax verified DIRECTLY against the ground truth, not by their
  depth-4 bit-identity.

## Goldens pinned

- The identity class asserts RELATIVE (the three strategies against each other, drift-free).
- The anchor class pins the 15 ROWS exact integers (the regab corpus generic ec4 CMS values,
  the spread -52..+58) AND recomputes them with the independent exact engine (`alphabeta_solve`)
  — a two-way pin (the literal values + the live engine). The ROWS are the same corpus as
  `TestMultiPlyEfVerifyEndGame`, so the two anchors are directly comparable.

## Conventions

- The scale is the fast tier: the identity class is 8 positions at depth 4; the anchor class is
  15 positions over the ec0 horizon (a 4-ply search to the terminal). The one-time numba
  compilation of the three kernels (the es / minimax are `cache=False`) dominates the wall.
- The positions / the playout helper / the seed are reused from `test_multi_ply_ef`
  (`_playout_to_ec`, `SEED`); the anchor ROWS are reused from `TestMultiPlyEfVerifyEndGame`.

## Integration

- The tested module is `reversi/lm/multi_ply.py` (the dispatcher); the three strategy modules
  it dispatches to are `multi_ply_es`, `multi_ply_ef`, `multi_ply_minimax`; the ground-truth
  engine is `reversi/endgame_solver.py` (`alphabeta_solve`).
