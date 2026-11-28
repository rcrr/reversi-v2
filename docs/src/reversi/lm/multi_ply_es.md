# reversi/lm/multi_ply_es.py
The multi-ply evaluation function with the exact-solver (es) search strategy: the same
search-based evaluation over a `ModelWeights` as `multi_ply_ef`, but the move navigation is
the es strategy of the endgame solver instead of the fixed best-first group order. The search
descends from the position's empty count A to the model's horizon B = `mw.ec` (A < B is a
contract `ValueError`; A == B is the pure EF, delegated to the client EF); a horizon leaf is
the compiled EF, the at/above-horizon double-pass terminal the exact WOF, the no-move node
below the horizon a pass.

## API

| name | contract |
|---|---|
| `make_evaluation_function(mw: ModelWeights) -> Callable[[PositionArray], NDArray[f32]]` | the factory — the returned `ef` is STRICT ARRAY (the client array-EF contract); the batch is split: the A == B lanes go to the CLIENT EF in a single batched call (the bit-exact depth-0 anchor), only the A > B lanes run the es search to the horizon — a SINGLE njit call over the lanes on numba's workqueue (`prange`); returns bit-identical values to the 'alphabeta' and 'minimax' strategies (the exact minimax) |
| `_es_eval(mover, opponent, level, wstate, state, plan)` | private njit — the float32 es alpha-beta (the exact-solver navigation, value-only): the node's own legal-move set is threaded through `state[0]` (precomputed by the parent's ordering look-ahead — no recompute at entry); the candidates are generated in the 10 D8 priority clusters (`_ES_PRIORITY_MASKS`: centre, corners, rings outwards; the ascending square order within a cluster — `bitboard_bsf` + the `x & (x-1)` lowest-bit clear, the consistent pair), each look-aheads the child's legal-move set (the opponent's resulting mobility), a stable ascending insertion sort on that count; the zero-window propagation (the child window is the negated parent window), the cutoff at value >= beta, the strict > alpha rise; `wstate` is the 2-element F64 (alpha, beta), `state` the int64 (the threaded move set header + the per-level ordering scratch) |
| `_search_prange(movers, opponents, out, window, plan)` | private njit `parallel=True` — the batch es search over the above-horizon lanes: the lanes loop on numba's workqueue (`prange`), each lane the compiled `_es_eval` with the root window [−R, +R] and the root move set threaded; the per-lane state is allocated in the parallel region |
| `_search_pool(positions, mw, plan, window, horizon_stones)` | private — the batch wrapper: the above-horizon lanes to `_search_prange` (the empty batch is the empty float32 array) |

## Architecture

- The es navigation is the endgame solver's `_es_search` strategy (D-695) transposed to the
  value-only EF search: the dynamic mobility ordering (the move leaving the opponent the
  fewest moves first) + the threaded move set (a node never recomputes its legal moves at
  entry — the parent's look-ahead provides them) are what cut the search tree versus the
  fixed group order.
- The kernel form (mover, opponent, level, the f64 `wstate`, the int64 `state`, then the 19
  per-model plan components as INDIVIDUAL parameters): the plan is passed UNPACKED (the dense
  weights + the `prepare_multi_ply_plan` 17-tuple + the horizon stone count), not as a bundled
  tuple — the D-662 workaround, since the numba 0.68 fresh-cache loader aborts on a wide
  heterogeneous tuple parameter. The kernels are compiled WITH the numba cache (`cache=True`);
  the es kernel additionally passes its root level as a runtime int64 (not a literal) so
  `_es_eval` stays a single cached part that reloads cleanly.
- The int64 `state` layout: the 1-element header (the threaded own move set) + the per-level
  ordering scratch (5 x 64 int64 slots: candidate squares, child mover / opponent bitboards,
  child move sets, look-ahead counts; the per-depth move lists, a node's slice survives its
  children's recursion). The uint64 bitboards round-trip through the int64 slots via the
  bit-preserving `int()` / `np.uint64()` casts.
- The values are seen from the mover's point of view at each node (the child values are
  negated at each ply — the negamax convention; the f32 leaf values are promoted to f64, the
  exact same convention as `multi_ply_ef._ab_eval`).

## Verified invariants

Pinned by `test_multi_ply_strategies` (depth 4, the fast scale) and the shared leaf/contract
tests of `test_multi_ply_ef`:

- Bit-identical to the 'alphabeta' and 'minimax' strategies on the full batch
  (`assert_array_equal`) — the three are the exact same minimax (the wide root window
  contains the EF range, so the es ordering is a pruning-only change).
- The search contract: A < B → `ValueError`; the empty batch → the empty float32 array; the
  output is float32 of the batch shape, within the EF output range, deterministic.

## Conventions

- The Y output range contract (D-670) applies unchanged: NO clip anywhere; the root window is
  R = ceil(64/(1−2c)) + 1 (67 for c = 0.01) — it strictly contains the EF range ±64/(1−2c),
  so the es search is the exact minimax whatever the ordering.
- The leaf is the COMPILED EF leaf (the shared `_ef_leaf_value` of `multi_ply_ef`), so the es
  and the other strategies share the exact same horizon-leaf value.

## Integration

- The unified dispatcher `multi_ply` (the 'es' entry of `STRATEGIES`, the default); the
  shared compiled leaf + plan from `multi_ply_ef`; the es navigation is the endgame solver's
  `_ES_PRIORITY_MASKS` + `_es_search` (endgame_solver.py); the consumer is the
  strategy-identity test and any code that wants the fastest multi-ply EF.
