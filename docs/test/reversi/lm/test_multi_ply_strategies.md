# test/reversi/lm/test_multi_ply_strategies.py
Unit tests for the three multi-ply search strategies behind the unified `multi_ply` factory
('es' the default, 'alphabeta', 'minimax'): they are the EXACT same minimax (the wide root
window of the pruned variants contains the EF value range, so the pruning and the move
ordering change only the node counts, never the value) and return bit-identical f32 values —
verified at depth 4 (the fast scale) over a seeded collision-free playout set, plus the
dispatcher contract.

## Coverage

One class, `TestMultiPlyStrategyIdentity`, over the ec16 fixture model + positions playouted
to ec20 (A − B = 4, the fast depth):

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

## Goldens pinned

No literal goldens: the identity is asserted RELATIVE (the three strategies against each
other, `assert_array_equal`), so the test is drift-free — a regression in any one strategy
turns the comparison red. The position set is a seeded playout (SEED 42, collision-free by
construction), so it is replicable without a DB.

## Conventions

- The scale is the fast tier (8 positions, depth 4): the playout generation + the full-width
  minimax are the cost drivers (the pruned variants are fast); the one-time numba compilation
  of the three kernels (the es / minimax are `cache=False`) dominates the wall.
- The positions / the playout helper / the seed are reused from `test_multi_ply_ef`
  (`_playout_to_ec`, `SEED`) — one home for the position-generation idiom.

## Integration

- The tested module is `reversi/lm/multi_ply.py` (the dispatcher); the three strategy modules
  it dispatches to are `multi_ply_es`, `multi_ply_ef`, `multi_ply_minimax`.
