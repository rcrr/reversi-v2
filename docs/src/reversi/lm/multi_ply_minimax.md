# reversi/lm/multi_ply_minimax.py
The multi-ply evaluation function with the plain full-width minimax strategy: the EXACT
minimax with no pruning and no move ordering — every node visits all of its legal children.
It is the slowest of the three multi-ply strategies (no alpha-beta cutoff) and the reference
the other two are checked bit-identical against. Same search contract as `multi_ply_ef` /
`multi_ply_es`: the search descends from the position's empty count A to the model's horizon
B = `mw.ec` (A < B is a contract `ValueError`; A == B is the pure EF, delegated to the client
EF), a horizon leaf is the compiled EF, the at/above-horizon double-pass terminal the exact
WOF, the no-move node below the horizon a pass.

## API

| name | contract |
|---|---|
| `make_evaluation_function(mw: ModelWeights) -> Callable[[PositionArray], NDArray[f32]]` | the factory — the returned `ef` is STRICT ARRAY (the client array-EF contract); the batch is split: the A == B lanes go to the CLIENT EF in a single batched call (the bit-exact depth-0 anchor), only the A > B lanes run the full-width minimax to the horizon — a SINGLE njit call over the lanes on numba's workqueue (`prange`); returns bit-identical values to the 'es' and 'alphabeta' strategies (the exact minimax) |
| `_minimax_eval(mover, opponent, plan)` | private njit — the full-width float32 minimax (no window, no ordering): the horizon node is the EF leaf, the at/above-horizon double-pass terminal the exact WOF as f32, the no-move node below the horizon a pass (sides swap, value negated); every legal child is visited (no pruning); the value is the exact max over the f64-promoted f32 leaf values, order-independent |
| `_search_prange(movers, opponents, out, plan)` | private njit `parallel=True` — the batch minimax over the above-horizon lanes: the lanes loop on numba's workqueue (`prange`), each lane the compiled `_minimax_eval` |
| `_search_pool(positions, mw, plan, horizon_stones)` | private — the batch wrapper: the above-horizon lanes to `_search_prange` (the empty batch is the empty float32 array) |

## Architecture

- The 3-parameter kernel form (mover, opponent, the bundled per-model plan tuple): the plan is
  the 19-element tuple (the dense weights + the `prepare_multi_ply_plan` 17-tuple + the
  horizon stone count), so the kernel keeps the narrow signature that the numba 0.68
  fresh-cache loader is stable on (D-662) — and it is compiled WITHOUT the numba cache
  (`cache=False`), the cheap, reliable price for a stable run on the wide-signature search
  kernels.
- The move enumeration is `bitboard_bsf`-first (the ascending square order) with the `x &
  (x-1)` lowest-bit clear — the consistent pair (selecting the highest bit `_bsr` with the
  lowest-bit clear would re-emit the top square and drop the lower ones).
- The no-pruning max is the ground truth: it visits every node, so it is the slowest strategy
  and the reference the pruned variants ('es', 'alphabeta') are verified bit-identical
  against (D-700).

## Verified invariants

Pinned by `test_multi_ply_strategies` (depth 4, the fast scale) and the shared leaf/contract
tests of `test_multi_ply_ef`:

- Bit-identical to the 'es' and 'alphabeta' strategies on the full batch (`assert_array_equal`)
  — the three are the exact same minimax.
- The search contract: A < B → `ValueError`; the empty batch → the empty float32 array; the
  output is float32 of the batch shape, within the EF output range, deterministic.

## Conventions

- The Y output range contract (D-670) applies unchanged (no clip; the value is the exact
  minimax of the EF leaves, within ±64/(1−2c)).
- The leaf is the COMPILED EF leaf (the shared `_ef_leaf_value` of `multi_ply_ef`), so the
  minimax and the pruned variants share the exact same horizon-leaf value.

## Integration

- The unified dispatcher `multi_ply` (the 'minimax' entry of `STRATEGIES`); the shared
  compiled leaf + plan from `multi_ply_ef`; the consumer is the strategy-identity test and
  any code that wants the no-pruning reference value.
