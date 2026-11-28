# reversi/lm/multi_ply.py
The unified multi-ply evaluation-function factory: the three search strategies over a
`ModelWeights`, selectable by name. `make_evaluation_function(mw)` defaults to the 'es'
strategy (the exact-solver navigation, the fastest); `make_evaluation_function(mw, strategy)`
selects 'alphabeta' (the fixed group-order alpha-beta) or 'minimax' (the full-width
reference). All three are the exact same minimax and return bit-identical f32 values.
The es strategy's evaluation function is the with-move form: `make_evaluation_function_with_move(mw,
strategy)` yields `(values, best_moves)` — the values bit-identical to the exact minimax, plus the
root's best move (the argmax child) at zero extra node cost (D-705 dropped the redundant value-only
twin). The module is also a command-line tool (`python -m reversi.lm.multi_ply`).

## API

| name | contract |
|---|---|
| `make_evaluation_function(mw: ModelWeights, strategy: str = 'es') -> Callable[[PositionArray], NDArray[f32]]` | the unified factory — dispatches to the per-strategy factory (`multi_ply_es` / `multi_ply_ef` / `multi_ply_minimax`); the default strategy is 'es'; an unknown strategy name raises a `ValueError` naming the valid choices; the returned `ef` is strict-array (the client array-EF contract) and inherits the strategy's search contract (the A < B horizon `ValueError`, the A == B client-EF delegation) |
| `make_evaluation_function_with_move(mw: ModelWeights, strategy: str = 'es') -> Callable[[PositionArray], tuple]` | the es with-move factory — the es strategy's single evaluation function, yielding `(values, best_moves)`: the values bit-identical to the exact minimax, plus the root's argmax child (the best move) captured at zero extra node cost; only `'es'` supports it (the pruned twins' root is not fully visited), so `'alphabeta'` / `'minimax'` raise a `ValueError` naming the available strategies |
| `STRATEGIES` | the strategy name -> per-strategy factory map: `'es'`, `'alphabeta'`, `'minimax'` |
| `STRATEGIES_WITH_MOVE` | the strategy name -> per-strategy WITH-MOVE factory map: `'es'` only |
| `DEFAULT_STRATEGY` | the default strategy name: `'es'` |

## Architecture

- A pure dispatcher: it holds no search logic of its own. The three strategies are the
  separate modules `multi_ply_es` (the exact-solver navigation), `multi_ply_ef` (the fixed
  group-order alpha-beta), `multi_ply_minimax` (the full-width minimax); each carries its own
  compiled kernel and `make_evaluation_function`. The dispatcher binds the chosen factory to
  the model and returns its `ef`.
- The three strategies are the EXACT same minimax: the wide root window of the two pruned
  variants ('es', 'alphabeta') strictly contains the EF value range, so the alpha-beta
  pruning and the move ordering change only the node counts, never the value — all three
  return bit-identical f32 values (the 'minimax' is the no-pruning reference they are checked
  against, D-700).

## Verified invariants

Pinned by `test_multi_ply_strategies` (at depth 4 — the fast scale — over a seeded
collision-free playout set):

- All three strategies return BIT-IDENTICAL f32 values (`assert_array_equal` on the full
  batch: es vs alphabeta, es vs minimax).
- The dispatcher exposes exactly the three named strategies; the default (no argument) is
  'es', bit-identical to the named 'es'.
- Each strategy's output is float32 of the batch shape, within the EF output range, and
  deterministic (two calls, the same f32 bits).
- An unknown strategy name raises a `ValueError`.
- The es evaluation function (D-705: the value-only twin removed) yields `(values, best_moves)`,
  the values bit-identical to the exact minimax and the best move a zero-cost by-product; at the
  ec0 horizon (the terminal depth) its value is the exact endgame integer and its best move is
  identical to the independent `es_solve`.

## Conventions

- The strategy name is a plain `str` (not a `Literal`): the dispatcher does its own
  membership check and raises the explicit `ValueError` (a `Literal` would surface a Pydantic
  `ValidationError` instead).
- Adding a strategy is a one-line addition to `STRATEGIES` (the name -> factory map): the new
  strategy module carries its own compiled kernel and factory.

## Integration

- Producers/consumers: the three strategy modules (`multi_ply_es`, `multi_ply_ef`,
  `multi_ply_minimax`); the consumer is any code that wants the multi-ply EF with a selectable
  search strategy (the LM pipeline, the probes).

## Command line

`python -m reversi.lm.multi_ply` runs a multi-ply evaluation (or inspects a model) from the
command line:

    python -m reversi.lm.multi_ply -d <model.dat> -g <64-char position> [-s es|alphabeta|minimax]
    python -m reversi.lm.multi_ply -d <model.dat> -i

- `-d <.dat>` — the model file (required); the horizon B is the model's `ec`, so choosing the
  model sets the search depth (A − B, where A is the position's empty count).
- `-g <position>` — the 65-character position string (64 board chars + the player-to-move char);
  required for a run.
- `-s {es,alphabeta,minimax}` — the strategy (default `es`; the best move is the `es` one).
- `-i` — print the model's registration plate (the targa: name, `ec`, weight count, feature set,
  optimisation + validation summary, config fingerprint) straight from the self-describing `.dat`.

With `-i` and no `-g` the targa is printed and the program exits cleanly (inspect a model without
a run). A run prints the position, the context (model, A, B, depth), the value, and the best
move.
