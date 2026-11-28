# overview.md — entry point

## Format rules

The rigid format rules for this file live in notes/overview\_rules.md. Consult it before editing.

## Project

This workspace is dedicated to the research and development of evaluation functions for Reversi positions. The methods
employed focus on machine learning techniques that leverage solved positions generated from random gameplay paths.

The Machine Learning pipeline is developed by defining a set of observable features within the game positions and a
training set, from which the observed values are extracted as categorical indices. These data are then utilized in a
logistic regression model, minimizing the sum of squared residuals between the actual game values in the training set
and those computed by the evaluation function. The resulting weights, combined with the selected feature set, ultimately
define the evaluation function.

## Environment

- Venv: `.venv/` (gitignored), Python 3.14.4.
- Packaging: `pyproject.toml` (setuptools, src layout) with the `reversi` package installed editable in .venv —
  `import reversi` works without PYTHONPATH, resolving to src/.
- Dependencies (pyproject.toml): numpy ≥ 2.0 (bitboards / structured dtypes), pydantic ≥ 2 (@validate\_call), numba
  ≥ 0.60 (njit / prange / overload; pulls llvmlite), lz4 (binio), psycopg2 / pandas / python-dotenv (regab), json5 (the
  LM configs), scipy (gradient / ANOVA / plot), matplotlib (the PLOT step).
- Test command: `./run_utests.sh` (the canonical runner; tiers: default fast ~17 s, LONG=1, VLONG=1, VVLONG=1 ~3.5 min
  incl. the A2050 chain and implies LONG, VLONG; PERF=1 adds the print-only perf tests). The standard pre-commit run is
  the DEFAULT tier (`./run_utests.sh` — it is complete); LONG=1 (or higher) only when the change touches what the long
  tiers cover (the full-chain e2e, the DB-gated and the scale tests), and a closing LONG=1 at each wave's end milestone.
  A single module: `.venv/bin/python -m unittest test.reversi[.zone].<module>` (the zones: lm, tools). The DB-gated
  suites (test\_regab + the worker suites) need a live PostgreSQL + .env, or `SKIP_REGAB_DB=1` to skip the DB tests. The
  runner is unittest by design (pytest is not a dependency).
- Probes: tracked under probes/ (hub: verify\_logistic\_model.py owns the pipeline-wide state; rules:
  notes/probe\_rules.md).
- Workspace utils: wsutils/ — the workspace utilities (the notes/docs format re-wrapper, the source prose re-wrapper,
  the mirror-doc auditor, the suite counter; rules: notes/wsutils.md).
- Mirror docs: docs/ mirrors the tracked sources one-to-one — every module file has its doc (the package `__init__.py`
  files are exempt, D-633), and the Doc column of the two tables is the index (format: notes/docs\_rules.md). The
  user-facing, non-mirror docs live in the `docs/user/` zone (docs\_rules.md §8).
- Models: `models/` — the tracked model-config registry (R-360): `models/<family>/<ec-level>/NNNN/` with a rigid
  `index.md` per ec-level; the runs' outputs mirror 1:1 under the gitignored `build/` (the relative `base_dir`, the
  pipeline launched from the workspace root).
- Scratch: scratch/ is the disposable session area — gitignored, never tracked, nothing permanent goes there.
- Governance: all the governance files (the active rules, the decisions log, the session journal, the ideas, the format
  rules, the domain vocabulary, the design principles) live in notes/ — the Index below is their registry.

## Current state

- The 19-level pipeline is live and green (all tests are ok): the ML chain from CONFIG up to FINAL\_LOG\_PRINT.
- The LM facade is the pipeline's script entry:
  `python -m reversi.lm.logistic_model <config.json> [--verbosity {high,moderate,standard,low,very_low,none}]` (default
  `standard`), from the workspace root; the stop is target-driven — `run(target_level=…)` runs CONFIG first, then stops
  at the argument / `cfg.target_level` / the last step.
- A LaTeX book describing the work exists as an acceptable draft in the `latex/` zone; the PDF is generated with
  `make -C latex latex`.
- The ENDGAME solver is ported and compiled (the scalar / array minimax + alpha-beta over the board.py per-lane kernels,
  cross-validated against the C references and the DB goldens); the MULTI-PLY evaluation function extends the LM
  pipeline: the search descends to the model's ec horizon, the EF as the horizon leaf, over three selectable strategies
  (`reversi/lm/multi_ply.py`, the dispatcher — 'es' the default, 'alphabeta', 'minimax' — all three the exact same
  minimax, bit-identical; the es is the endgame solver's exact-solver navigation, ~5x faster than the group-order
  alpha-beta at depth 8). Since D-704 the es form also returns the root best move (the argmax over the root children,
  captured in the existing search at zero extra node cost); D-705 removed the redundant value-only form, so the es
  evaluation function now yields both the value and the best move, and the dispatcher is a command-line tool (-d
  <.dat>, -g <position>, -i prints the model plate).

## Next steps

- The MOVE-PROB campaign: develop an algorithm that assigns each legal move a probability of being the best move (a
  distribution over the legal-move set); develop a statistical validation method for the assignment of these
  probabilities.
- The REGAB campaign: port the REGAB database management (the PL/pgSQL of the legacy Reversi repository) into
  reversi-v2, component by component: position generation (ANSI C) becomes Python (the v2 random\_game code already
  exists, only the DB insert is added); classification generation leaves the v2 DDL (superseded by the dynamic Python
  pipeline — nothing is deleted, it simply disappears); the game position resolver (the ANSI C program regab\_solve —
  the batching + REGAB DB-interaction front end, calling the same solve primitive as endgame\_solver) stays in C and is
  ported as C to the v2 format (too performance-critical for Python). An inventory and a migration strategy precede the
  port, and a simple migration tool moves the data from the original format to the v2 format.
- The TEST-BATCH campaign: the v2 database format decouples the tests from the years-long generated data (EC=20); plan
  generation scripts for the test sets (EC < 20, perhaps 16 or fewer — runs in days, replicable in days), and build all
  the suite's tests on documented, replicable batches; port the REGAB solved-position generation to Python (drop the
  full-random-game constraint — the seed, the EC, and the batch game count are specified at generation time).
- The LaTeX book — planned improvements: rewrite the Introduction (purpose, usage, results); insert an extensive
  bibliography; fine-tune the wording and apply corrections.

## Source files

| File | State | Doc |
| --- | --- | --- |
| src/reversi/base\_model.py | complete | [docs/src/reversi/base\_model.md](docs/src/reversi/base\_model.md) |
| src/reversi/board.py | complete | [docs/src/reversi/board.md](docs/src/reversi/board.md) |
| src/reversi/endgame\_solver.py | complete | [docs/src/reversi/endgame\_solver.md](docs/src/reversi/endgame\_solver.md) |
| src/reversi/feature.py | complete | [docs/src/reversi/feature.md](docs/src/reversi/feature.md) |
| src/reversi/game\_position\_database.py | complete | [docs/src/reversi/game\_position\_database.md](docs/src/reversi/game\_position\_database.md) |
| src/reversi/index.py | complete | [docs/src/reversi/index.md](docs/src/reversi/index.md) |
| src/reversi/lm/client.py | complete | [docs/src/reversi/lm/client.md](docs/src/reversi/lm/client.md) |
| src/reversi/lm/hlp\_analytics.py | complete | [docs/src/reversi/lm/hlp\_analytics.md](docs/src/reversi/lm/hlp\_analytics.md) |
| src/reversi/lm/hlp\_anova.py | complete | [docs/src/reversi/lm/hlp\_anova.md](docs/src/reversi/lm/hlp\_anova.md) |
| src/reversi/lm/hlp\_config\_schemas.py | complete | [docs/src/reversi/lm/hlp\_config\_schemas.md](docs/src/reversi/lm/hlp\_config\_schemas.md) |
| src/reversi/lm/hlp\_design\_matrix.py | complete | [docs/src/reversi/lm/hlp\_design\_matrix.md](docs/src/reversi/lm/hlp\_design\_matrix.md) |
| src/reversi/lm/hlp\_final\_log\_print.py | complete | [docs/src/reversi/lm/hlp\_final\_log\_print.md](docs/src/reversi/lm/hlp\_final\_log\_print.md) |
| src/reversi/lm/hlp\_generate.py | complete | [docs/src/reversi/lm/hlp\_generate.md](docs/src/reversi/lm/hlp\_generate.md) |
| src/reversi/lm/hlp\_gradient.py | complete | [docs/src/reversi/lm/hlp\_gradient.md](docs/src/reversi/lm/hlp\_gradient.md) |
| src/reversi/lm/hlp\_indexes.py | complete | [docs/src/reversi/lm/hlp\_indexes.md](docs/src/reversi/lm/hlp\_indexes.md) |
| src/reversi/lm/hlp\_optimize.py | complete | [docs/src/reversi/lm/hlp\_optimize.md](docs/src/reversi/lm/hlp\_optimize.md) |
| src/reversi/lm/hlp\_plot.py | complete | [docs/src/reversi/lm/hlp\_plot.md](docs/src/reversi/lm/hlp\_plot.md) |
| src/reversi/lm/hlp\_su\_analysis.py | complete | [docs/src/reversi/lm/hlp\_su\_analysis.md](docs/src/reversi/lm/hlp\_su\_analysis.md) |
| src/reversi/lm/hlp\_validate.py | complete | [docs/src/reversi/lm/hlp\_validate.md](docs/src/reversi/lm/hlp\_validate.md) |
| src/reversi/lm/hlp\_wmaps.py | complete | [docs/src/reversi/lm/hlp\_wmaps.md](docs/src/reversi/lm/hlp\_wmaps.md) |
| src/reversi/lm/hlp\_zed.py | complete | [docs/src/reversi/lm/hlp\_zed.md](docs/src/reversi/lm/hlp\_zed.md) |
| src/reversi/lm/logistic\_model.py | complete | [docs/src/reversi/lm/logistic\_model.md](docs/src/reversi/lm/logistic\_model.md) |
| src/reversi/lm/model\_weights.py | complete | [docs/src/reversi/lm/model\_weights.md](docs/src/reversi/lm/model\_weights.md) |
| src/reversi/lm/multi\_ply.py | complete | [docs/src/reversi/lm/multi\_ply.md](docs/src/reversi/lm/multi\_ply.md) |
| src/reversi/lm/multi\_ply\_ef.py | complete | [docs/src/reversi/lm/multi\_ply\_ef.md](docs/src/reversi/lm/multi\_ply\_ef.md) |
| src/reversi/lm/multi\_ply\_es.py | complete | [docs/src/reversi/lm/multi\_ply\_es.md](docs/src/reversi/lm/multi\_ply\_es.md) |
| src/reversi/lm/multi\_ply\_minimax.py | complete | [docs/src/reversi/lm/multi\_ply\_minimax.md](docs/src/reversi/lm/multi\_ply\_minimax.md) |
| src/reversi/lm/wrk\_analytics.py | complete | [docs/src/reversi/lm/wrk\_analytics.md](docs/src/reversi/lm/wrk\_analytics.md) |
| src/reversi/lm/wrk\_anova.py | complete | [docs/src/reversi/lm/wrk\_anova.md](docs/src/reversi/lm/wrk\_anova.md) |
| src/reversi/lm/wrk\_client\_check.py | complete | [docs/src/reversi/lm/wrk\_client\_check.md](docs/src/reversi/lm/wrk\_client\_check.md) |
| src/reversi/lm/wrk\_config.py | complete | [docs/src/reversi/lm/wrk\_config.md](docs/src/reversi/lm/wrk\_config.md) |
| src/reversi/lm/wrk\_design\_matrix.py | complete | [docs/src/reversi/lm/wrk\_design\_matrix.md](docs/src/reversi/lm/wrk\_design\_matrix.md) |
| src/reversi/lm/wrk\_features.py | complete | [docs/src/reversi/lm/wrk\_features.md](docs/src/reversi/lm/wrk\_features.md) |
| src/reversi/lm/wrk\_final\_log\_print.py | complete | [docs/src/reversi/lm/wrk\_final\_log\_print.md](docs/src/reversi/lm/wrk\_final\_log\_print.md) |
| src/reversi/lm/wrk\_generate.py | complete | [docs/src/reversi/lm/wrk\_generate.md](docs/src/reversi/lm/wrk\_generate.md) |
| src/reversi/lm/wrk\_gradient.py | complete | [docs/src/reversi/lm/wrk\_gradient.md](docs/src/reversi/lm/wrk\_gradient.md) |
| src/reversi/lm/wrk\_indexes.py | complete | [docs/src/reversi/lm/wrk\_indexes.md](docs/src/reversi/lm/wrk\_indexes.md) |
| src/reversi/lm/wrk\_optimize.py | complete | [docs/src/reversi/lm/wrk\_optimize.md](docs/src/reversi/lm/wrk\_optimize.md) |
| src/reversi/lm/wrk\_plot.py | complete | [docs/src/reversi/lm/wrk\_plot.md](docs/src/reversi/lm/wrk\_plot.md) |
| src/reversi/lm/wrk\_positions.py | complete | [docs/src/reversi/lm/wrk\_positions.md](docs/src/reversi/lm/wrk\_positions.md) |
| src/reversi/lm/wrk\_save.py | complete | [docs/src/reversi/lm/wrk\_save.md](docs/src/reversi/lm/wrk\_save.md) |
| src/reversi/lm/wrk\_su\_analysis.py | complete | [docs/src/reversi/lm/wrk\_su\_analysis.md](docs/src/reversi/lm/wrk\_su\_analysis.md) |
| src/reversi/lm/wrk\_validate.py | complete | [docs/src/reversi/lm/wrk\_validate.md](docs/src/reversi/lm/wrk\_validate.md) |
| src/reversi/lm/wrk\_vld\_positions.py | complete | [docs/src/reversi/lm/wrk\_vld\_positions.md](docs/src/reversi/lm/wrk\_vld\_positions.md) |
| src/reversi/lm/wrk\_wmaps.py | complete | [docs/src/reversi/lm/wrk\_wmaps.md](docs/src/reversi/lm/wrk\_wmaps.md) |
| src/reversi/lm/wrk\_zed.py | complete | [docs/src/reversi/lm/wrk\_zed.md](docs/src/reversi/lm/wrk\_zed.md) |
| src/reversi/mobility.py | complete | [docs/src/reversi/mobility.md](docs/src/reversi/mobility.md) |
| src/reversi/pattern.py | complete | [docs/src/reversi/pattern.md](docs/src/reversi/pattern.md) |
| src/reversi/random\_game.py | complete | [docs/src/reversi/random\_game.md](docs/src/reversi/random\_game.md) |
| src/reversi/regab.py | complete | [docs/src/reversi/regab.md](docs/src/reversi/regab.md) |
| src/reversi/tools/binio.py | complete | [docs/src/reversi/tools/binio.md](docs/src/reversi/tools/binio.md) |
| src/reversi/tools/cache\_manager.py | complete | [docs/src/reversi/tools/cache\_manager.md](docs/src/reversi/tools/cache\_manager.md) |
| src/reversi/tools/opt\_lbfgs.py | complete | [docs/src/reversi/tools/opt\_lbfgs.md](docs/src/reversi/tools/opt\_lbfgs.md) |
| src/reversi/tools/prng.py | complete | [docs/src/reversi/tools/prng.md](docs/src/reversi/tools/prng.md) |
| src/reversi/tools/state\_machine.py | complete | [docs/src/reversi/tools/state\_machine.md](docs/src/reversi/tools/state\_machine.md) |

## Test files

| File | State | Suite/std\_run | Doc |
| --- | --- | --- | --- |
| test/reversi/closecheck.py | complete | 0/0/0/0/0 | [docs/test/reversi/closecheck.md](docs/test/reversi/closecheck.md) |
| test/reversi/fixtures.py | complete | 0/0/0/0/0 | [docs/test/reversi/fixtures.md](docs/test/reversi/fixtures.md) |
| test/reversi/lm/test\_client.py | complete | 11/0/2/0/0 | [docs/test/reversi/lm/test\_client.md](docs/test/reversi/lm/test\_client.md) |
| test/reversi/lm/test\_hlp\_analytics.py | complete | 8/0/0/0/0 | [docs/test/reversi/lm/test\_hlp\_analytics.md](docs/test/reversi/lm/test\_hlp\_analytics.md) |
| test/reversi/lm/test\_hlp\_anova.py | complete | 18/0/0/0/0 | [docs/test/reversi/lm/test\_hlp\_anova.md](docs/test/reversi/lm/test\_hlp\_anova.md) |
| test/reversi/lm/test\_hlp\_config\_schemas.py | complete | 32/0/0/0/0 | [docs/test/reversi/lm/test\_hlp\_config\_schemas.md](docs/test/reversi/lm/test\_hlp\_config\_schemas.md) |
| test/reversi/lm/test\_hlp\_design\_matrix.py | complete | 16/0/0/0/0 | [docs/test/reversi/lm/test\_hlp\_design\_matrix.md](docs/test/reversi/lm/test\_hlp\_design\_matrix.md) |
| test/reversi/lm/test\_hlp\_final\_log\_print.py | complete | 3/0/0/0/0 | [docs/test/reversi/lm/test\_hlp\_final\_log\_print.md](docs/test/reversi/lm/test\_hlp\_final\_log\_print.md) |
| test/reversi/lm/test\_hlp\_generate.py | complete | 18/0/0/0/0 | [docs/test/reversi/lm/test\_hlp\_generate.md](docs/test/reversi/lm/test\_hlp\_generate.md) |
| test/reversi/lm/test\_hlp\_gradient.py | complete | 15/0/0/0/0 | [docs/test/reversi/lm/test\_hlp\_gradient.md](docs/test/reversi/lm/test\_hlp\_gradient.md) |
| test/reversi/lm/test\_hlp\_indexes.py | complete | 15/0/0/0/0 | [docs/test/reversi/lm/test\_hlp\_indexes.md](docs/test/reversi/lm/test\_hlp\_indexes.md) |
| test/reversi/lm/test\_hlp\_optimize.py | complete | 20/0/0/0/0 | [docs/test/reversi/lm/test\_hlp\_optimize.md](docs/test/reversi/lm/test\_hlp\_optimize.md) |
| test/reversi/lm/test\_hlp\_plot.py | complete | 12/0/0/0/0 | [docs/test/reversi/lm/test\_hlp\_plot.md](docs/test/reversi/lm/test\_hlp\_plot.md) |
| test/reversi/lm/test\_hlp\_su\_analysis.py | complete | 39/0/0/0/0 | [docs/test/reversi/lm/test\_hlp\_su\_analysis.md](docs/test/reversi/lm/test\_hlp\_su\_analysis.md) |
| test/reversi/lm/test\_hlp\_validate.py | complete | 7/0/0/0/0 | [docs/test/reversi/lm/test\_hlp\_validate.md](docs/test/reversi/lm/test\_hlp\_validate.md) |
| test/reversi/lm/test\_hlp\_wmaps.py | complete | 16/0/0/0/0 | [docs/test/reversi/lm/test\_hlp\_wmaps.md](docs/test/reversi/lm/test\_hlp\_wmaps.md) |
| test/reversi/lm/test\_hlp\_zed.py | complete | 10/0/0/0/0 | [docs/test/reversi/lm/test\_hlp\_zed.md](docs/test/reversi/lm/test\_hlp\_zed.md) |
| test/reversi/lm/test\_lm\_worker\_full\_chain.py | complete | 10/0/4/0/1 | [docs/test/reversi/lm/test\_lm\_worker\_full\_chain.md](docs/test/reversi/lm/test\_lm\_worker\_full\_chain.md) |
| test/reversi/lm/test\_logistic\_model.py | complete | 31/0/0/0/0 | [docs/test/reversi/lm/test\_logistic\_model.md](docs/test/reversi/lm/test\_logistic\_model.md) |
| test/reversi/lm/test\_model\_weights.py | complete | 5/0/0/0/0 | [docs/test/reversi/lm/test\_model\_weights.md](docs/test/reversi/lm/test\_model\_weights.md) |
| test/reversi/lm/test\_multi\_ply\_ef.py | complete | 27/0/3/0/0 | [docs/test/reversi/lm/test\_multi\_ply\_ef.md](docs/test/reversi/lm/test\_multi\_ply\_ef.md) |
| test/reversi/lm/test\_multi\_ply\_strategies.py | complete | 10/0/0/0/0 | [docs/test/reversi/lm/test\_multi\_ply\_strategies.md](docs/test/reversi/lm/test\_multi\_ply\_strategies.md) |
| test/reversi/lm/test\_wrk\_analytics.py | complete | 20/0/4/0/0 | [docs/test/reversi/lm/test\_wrk\_analytics.md](docs/test/reversi/lm/test\_wrk\_analytics.md) |
| test/reversi/lm/test\_wrk\_anova.py | complete | 7/0/0/0/0 | [docs/test/reversi/lm/test\_wrk\_anova.md](docs/test/reversi/lm/test\_wrk\_anova.md) |
| test/reversi/lm/test\_wrk\_client\_check.py | complete | 7/0/0/0/0 | [docs/test/reversi/lm/test\_wrk\_client\_check.md](docs/test/reversi/lm/test\_wrk\_client\_check.md) |
| test/reversi/lm/test\_wrk\_config.py | complete | 14/0/0/0/0 | [docs/test/reversi/lm/test\_wrk\_config.md](docs/test/reversi/lm/test\_wrk\_config.md) |
| test/reversi/lm/test\_wrk\_design\_matrix.py | complete | 3/0/0/0/0 | [docs/test/reversi/lm/test\_wrk\_design\_matrix.md](docs/test/reversi/lm/test\_wrk\_design\_matrix.md) |
| test/reversi/lm/test\_wrk\_features.py | complete | 3/0/0/0/0 | [docs/test/reversi/lm/test\_wrk\_features.md](docs/test/reversi/lm/test\_wrk\_features.md) |
| test/reversi/lm/test\_wrk\_final\_log\_print.py | complete | 6/0/0/0/0 | [docs/test/reversi/lm/test\_wrk\_final\_log\_print.md](docs/test/reversi/lm/test\_wrk\_final\_log\_print.md) |
| test/reversi/lm/test\_wrk\_generate.py | complete | 6/0/3/0/0 | [docs/test/reversi/lm/test\_wrk\_generate.md](docs/test/reversi/lm/test\_wrk\_generate.md) |
| test/reversi/lm/test\_wrk\_gradient.py | complete | 6/0/2/0/0 | [docs/test/reversi/lm/test\_wrk\_gradient.md](docs/test/reversi/lm/test\_wrk\_gradient.md) |
| test/reversi/lm/test\_wrk\_indexes.py | complete | 2/0/0/0/0 | [docs/test/reversi/lm/test\_wrk\_indexes.md](docs/test/reversi/lm/test\_wrk\_indexes.md) |
| test/reversi/lm/test\_wrk\_optimize.py | complete | 6/0/3/0/0 | [docs/test/reversi/lm/test\_wrk\_optimize.md](docs/test/reversi/lm/test\_wrk\_optimize.md) |
| test/reversi/lm/test\_wrk\_plot.py | complete | 10/0/2/0/0 | [docs/test/reversi/lm/test\_wrk\_plot.md](docs/test/reversi/lm/test\_wrk\_plot.md) |
| test/reversi/lm/test\_wrk\_positions.py | complete | 12/0/0/0/0 | [docs/test/reversi/lm/test\_wrk\_positions.md](docs/test/reversi/lm/test\_wrk\_positions.md) |
| test/reversi/lm/test\_wrk\_save.py | complete | 4/0/0/0/0 | [docs/test/reversi/lm/test\_wrk\_save.md](docs/test/reversi/lm/test\_wrk\_save.md) |
| test/reversi/lm/test\_wrk\_su\_analysis.py | complete | 10/0/1/1/0 | [docs/test/reversi/lm/test\_wrk\_su\_analysis.md](docs/test/reversi/lm/test\_wrk\_su\_analysis.md) |
| test/reversi/lm/test\_wrk\_validate.py | complete | 12/0/3/0/0 | [docs/test/reversi/lm/test\_wrk\_validate.md](docs/test/reversi/lm/test\_wrk\_validate.md) |
| test/reversi/lm/test\_wrk\_vld\_positions.py | complete | 15/0/4/0/0 | [docs/test/reversi/lm/test\_wrk\_vld\_positions.md](docs/test/reversi/lm/test\_wrk\_vld\_positions.md) |
| test/reversi/lm/test\_wrk\_wmaps.py | complete | 4/0/0/0/0 | [docs/test/reversi/lm/test\_wrk\_wmaps.md](docs/test/reversi/lm/test\_wrk\_wmaps.md) |
| test/reversi/lm/test\_wrk\_zed.py | complete | 3/0/0/0/0 | [docs/test/reversi/lm/test\_wrk\_zed.md](docs/test/reversi/lm/test\_wrk\_zed.md) |
| test/reversi/paths.py | complete | 0/0/0/0/0 | [docs/test/reversi/paths.md](docs/test/reversi/paths.md) |
| test/reversi/tags.py | complete | 0/0/0/0/0 | [docs/test/reversi/tags.md](docs/test/reversi/tags.md) |
| test/reversi/test\_base\_model.py | complete | 9/0/0/0/0 | [docs/test/reversi/test\_base\_model.md](docs/test/reversi/test\_base\_model.md) |
| test/reversi/test\_board.py | complete | 353/0/18/0/0 | [docs/test/reversi/test\_board.md](docs/test/reversi/test\_board.md) |
| test/reversi/test\_endgame\_solver.py | complete | 84/0/6/0/0 | [docs/test/reversi/test\_endgame\_solver.md](docs/test/reversi/test\_endgame\_solver.md) |
| test/reversi/test\_feature.py | complete | 33/0/1/0/0 | [docs/test/reversi/test\_feature.md](docs/test/reversi/test\_feature.md) |
| test/reversi/test\_fixtures.py | complete | 13/0/0/0/0 | [docs/test/reversi/fixtures.md](docs/test/reversi/fixtures.md) |
| test/reversi/test\_game\_position\_database.py | complete | 22/0/0/0/0 | [docs/test/reversi/test\_game\_position\_database.md](docs/test/reversi/test\_game\_position\_database.md) |
| test/reversi/test\_index.py | complete | 10/0/0/0/0 | [docs/test/reversi/test\_index.md](docs/test/reversi/test\_index.md) |
| test/reversi/test\_mobility.py | complete | 33/0/1/0/0 | [docs/test/reversi/test\_mobility.md](docs/test/reversi/test\_mobility.md) |
| test/reversi/test\_paths.py | complete | 3/0/0/0/0 | [docs/test/reversi/test\_paths.md](docs/test/reversi/test\_paths.md) |
| test/reversi/test\_pattern.py | complete | 76/0/3/0/0 | [docs/test/reversi/test\_pattern.md](docs/test/reversi/test\_pattern.md) |
| test/reversi/test\_random\_game.py | complete | 43/0/1/0/0 | [docs/test/reversi/test\_random\_game.md](docs/test/reversi/test\_random\_game.md) |
| test/reversi/test\_regab.py | complete | 49/0/36/0/0 | [docs/test/reversi/test\_regab.md](docs/test/reversi/test\_regab.md) |
| test/reversi/tools/test\_binio.py | complete | 56/0/0/0/0 | [docs/test/reversi/tools/test\_binio.md](docs/test/reversi/tools/test\_binio.md) |
| test/reversi/tools/test\_cache\_manager.py | complete | 22/0/0/0/0 | [docs/test/reversi/tools/test\_cache\_manager.md](docs/test/reversi/tools/test\_cache\_manager.md) |
| test/reversi/tools/test\_opt\_lbfgs.py | complete | 24/0/0/0/0 | [docs/test/reversi/tools/test\_opt\_lbfgs.md](docs/test/reversi/tools/test\_opt\_lbfgs.md) |
| test/reversi/tools/test\_prng.py | complete | 32/0/2/0/0 | [docs/test/reversi/tools/test\_prng.md](docs/test/reversi/tools/test\_prng.md) |
| test/reversi/tools/test\_state\_machine.py | complete | 51/0/0/0/0 | [docs/test/reversi/tools/test\_state\_machine.md](docs/test/reversi/tools/test\_state\_machine.md) |
| test/reversi/tools/test\_usage\_binio.py | complete | 3/0/0/0/0 | [docs/test/reversi/tools/test\_usage\_binio.md](docs/test/reversi/tools/test\_usage\_binio.md) |

Test data (test/reversi/data/):

- `ab_log_ffo-01-simplified-4.csv` — the legacy C alpha-beta search game-tree log of the ffo-01-simplified 4 fixture
  position (the node-by-node trace cross-validation surface of the endgame solver)
- `ab_log_ffo-01-simplified-6.csv` — the legacy C alpha-beta search game-tree log of the ffo-01-simplified 6 fixture
  position (the node-by-node trace cross-validation surface of the endgame solver)
- `ab_log_ffo-01-simplified-7.csv` — the legacy C alpha-beta search game-tree log of the ffo-01-simplified 7 fixture
  position (the node-by-node trace cross-validation surface of the endgame solver)
- `ab_log_ffo-01-simplified-8.csv` — the legacy C alpha-beta search game-tree log of the ffo-01-simplified 8 fixture
  position (the node-by-node trace cross-validation surface of the endgame solver)
- `es_log_ffo-01-simplified-4.csv` — the legacy C minimax game-tree log of the ffo-01-simplified 4 fixture position (the
  20040 calls + the header; the node-by-node trace cross-validation surface of the endgame solver)
- `es_log_ffo-01-simplified-5.csv` — the legacy C minimax game-tree log of the ffo-01-simplified 5 fixture position (the
  2256 calls + the header; the node-by-node trace cross-validation surface of the endgame solver)
- `es_log_ffo-01-simplified-6.csv` — the legacy C minimax game-tree log of the ffo-01-simplified 6 fixture position (the
  519 calls + the header; the node-by-node trace cross-validation surface of the endgame solver)
- `es_log_ffo-01-simplified-7.csv` — the legacy C minimax game-tree log of the ffo-01-simplified 7 fixture position (the
  142 calls + the header; the node-by-node trace cross-validation surface of the endgame solver)
- `es_log_ffo-01-simplified-8.csv` — the legacy C minimax game-tree log of the ffo-01-simplified 8 fixture position (the
  46 calls + the header; the node-by-node trace cross-validation surface of the endgame solver)
- `es_plain_log_ffo-01-simplified-4.csv` — the legacy C minimax plain-format game-tree log of the ffo-01-simplified 4
  fixture position (the node-by-node trace cross-validation surface of the endgame solver)
- `es_plain_log_ffo-01-simplified-5.csv` — the legacy C minimax plain-format game-tree log of the ffo-01-simplified 5
  fixture position (the node-by-node trace cross-validation surface of the endgame solver)
- `es_plain_log_ffo-01-simplified-6.csv` — the legacy C minimax plain-format game-tree log of the ffo-01-simplified 6
  fixture position (the node-by-node trace cross-validation surface of the endgame solver)
- `es_plain_log_ffo-01-simplified-7.csv` — the legacy C minimax plain-format game-tree log of the ffo-01-simplified 7
  fixture position (the node-by-node trace cross-validation surface of the endgame solver)
- `es_plain_log_ffo-01-simplified-8.csv` — the legacy C minimax plain-format game-tree log of the ffo-01-simplified 8
  fixture position (the node-by-node trace cross-validation surface of the endgame solver)
- `ffo_12_log_sample.csv` — the FFO-12 legacy C solve-log sample (the `position_hash` parity fixture, the deterministic
  1002-row stride — 1003 lines incl. the header)
- `gpdb-ffo.txt` — the legacy C FFO-12 opening corpus verbatim (368 lines; the future ENDGAME-SOLVER port's
  cross-validation surface — the C `endgame_solver` Makefile targets point at it)
- `gpdb-sample-games.txt` — the legacy C sample-games corpus verbatim (1037 lines; the C solver / perf-verification
  input)
- `gpdb-test-db.txt` — the legacy C game-position-database test file verbatim (the gpdb loader fixture, the
  `gpdb_verify` cross-validation surface: 6 entries + 11 documented syntax errors)
- `prng_golden.txt` — the committed PRNG golden (the 18436 lines, the 20 sections)
- `regab-batch8-ec8-100.tsv` — the REGAB batch-8 solved-positions fixture (ec 8, 100 games, TSV)
- `regab-batch9-ec8-1000.tsv` — the REGAB batch-9 solved-positions fixture (ec 8, 1000 games, TSV)
- `rlm_00.json` — the JSON5 unit-test config (the base rlm\_00 fixture of the NO-DB mock-ctx suites)
- `rlm_01.json` — the unit-test config (the Design Matrix data structure)
- `rlm_02.json` — the unit-test config (the gradient worker)
- `rlm_03.json` — the LONG-tier full-worker-chain config (the A2050 feature set)
- `rlm_04.json` — the shorter full-worker-chain config (EDGE + MOBILITY)
- `rlm_05.json` — the SU-analysis experiment config (the 2M corpus, ec 20, stops at SU\_ANALYSIS)
- `rlm_06.json` — the SU-analysis experiment config (the 100M tier, ec 20)
- `rlm_fixture_simple_ec0.json` — the rlm fixture-simple JSON5 config (the EC=0 mock-ctx unit suites)
- `rlm_fixture_simple_ec1.json` — the rlm fixture-simple JSON5 config (the EC=1 mock-ctx unit suites)
- `rlm_fixture_simple_ec2.json` — the rlm fixture-simple JSON5 config (the EC=2 mock-ctx unit suites)
- `rlm_fixture_simple_ec3.json` — the rlm fixture-simple JSON5 config (the EC=3 mock-ctx unit suites)
- `rlm_fixture_simple_ec4.json` — the rlm fixture-simple JSON5 config (the EC=4 mock-ctx unit suites)
- `rlm_fixture_simple_ec5.json` — the rlm fixture-simple JSON5 config (the EC=5 mock-ctx unit suites)
- `rlm_fixture_simple_ec6.json` — the rlm fixture-simple JSON5 config (the EC=6 mock-ctx unit suites)
- `rlm_fixture_simple_ec7.json` — the rlm fixture-simple JSON5 config (the EC=7 mock-ctx unit suites)
- `rlm_fixture_simple_ec8.json` — the rlm fixture-simple JSON5 config (the EC=8 mock-ctx unit suites)
- `rlm_fixture_simple_ec9.json` — the rlm fixture-simple JSON5 config (the EC=9 mock-ctx unit suites)
- `rlm_fixture_simple_ec10.json` — the rlm fixture-simple JSON5 config (the EC=10 mock-ctx unit suites)
- `rlm_fixture_simple_ec11.json` — the rlm fixture-simple JSON5 config (the EC=11 mock-ctx unit suites)
- `rlm_fixture_simple_ec12.json` — the rlm fixture-simple JSON5 config (the EC=12 mock-ctx unit suites)
- `rlm_fixture_simple_ec13.json` — the rlm fixture-simple JSON5 config (the EC=13 mock-ctx unit suites)
- `rlm_fixture_simple_ec14.json` — the rlm fixture-simple JSON5 config (the EC=14 mock-ctx unit suites)
- `rlm_fixture_simple_ec15.json` — the rlm fixture-simple JSON5 config (the EC=15 mock-ctx unit suites)
- `rlm_fixture_simple_ec16.json` — the rlm fixture-simple JSON5 config (the EC=16 mock-ctx unit suites)
- `rlm_fixture_simple_ec17.json` — the rlm fixture-simple JSON5 config (the EC=17 mock-ctx unit suites)
- `rlm_fixture_simple_ec18.json` — the rlm fixture-simple JSON5 config (the EC=18 mock-ctx unit suites)
- `rlm_fixture_simple_ec19.json` — the rlm fixture-simple JSON5 config (the EC=19 mock-ctx unit suites)
- `rlm_fixture_simple_ec20.json` — the rlm fixture-simple JSON5 config (the EC=20 mock-ctx unit suites)

## Index

- notes/naming.md — canonical domain naming convention (board vocabulary, D4, feature types)
- notes/design\_principles.md — the house design policy of the pipeline (dual scalar/array API, pydantic, numba kernels)
- notes/rules.md — active legislation: the register of the rules in force.
- notes/decisions.md — open historical decision log (append-only)
- notes/hist\_decisions/decisions\_000.md — closed decision volume 000 (D-001…D-116, 2026-08-25 → 2026-09-06)
- notes/hist\_decisions/decisions\_001.md — closed decision volume 001 (D-117…D-158, 2026-09-06 → 2026-09-11)
- notes/hist\_decisions/decisions\_002.md — closed decision volume 002 (D-159…D-206, 2026-09-11 → 2026-09-15)
- notes/hist\_decisions/decisions\_003.md — closed decision volume 003 (D-207…D-257, 2026-09-15 → 2026-09-19)
- notes/hist\_decisions/decisions\_004.md — closed decision volume 004 (D-258…D-300, 2026-09-19 → 2026-09-23)
- notes/hist\_decisions/decisions\_005.md — closed decision volume 005 (D-301…D-332, 2026-09-23 → 2026-09-29)
- notes/hist\_decisions/decisions\_006.md — closed decision volume 006 (D-333…D-425, 2026-09-29 → 2026-10-03)
- notes/hist\_decisions/decisions\_007.md — closed decision volume 007 (D-426…D-626, 2026-10-04 → 2026-11-13)
- notes/analyses/ — the one-off analyses (work\_report.md: the 18-years vs 6-weeks work comparison of D-433;
  rules\_compliance\_audit\_2026-11-15.md: the capillary rules-compliance audit of session 128).
- notes/ideas.md — the OPEN backlog
- notes/ideas\_closed.md — the CLOSED ideas (done | dropped)
- notes/decisions\_rules.md — the decisions-log format rules
- notes/log\_rules.md — session-journal format rules
- notes/docs\_rules.md — mirror-doc format rules
- notes/overview\_rules.md — the format rules of notes/overview.md
- notes/wsutils.md — the workspace-utils rules
- notes/probe\_rules.md — verification-apparatus rules
- notes/latex\_rules.md — the LaTeX book (the latex/ zone) governance: build, structure, the spell + visual tools
- notes/hist\_log/log\_000.md — session journal, volume 000 (sessions 1–24, closed 2026-09-01)
- notes/hist\_log/log\_001.md — session journal, volume 001 (sessions 25–30, closed 2026-09-08)
- notes/hist\_log/log\_002.md — session journal, volume 002 (sessions 31–37, closed 2026-09-18)
- notes/hist\_log/log\_003.md — session journal, volume 003 (sessions 38–89, closed 2026-09-29)
- notes/hist\_log/log\_004.md — session journal, volume 004 (sessions 90–101, closed 2026-10-11)
- notes/hist\_log/log\_005.md — session journal, volume 005 (sessions 102–127, closed 2026-11-15)
- notes/log.md — the session journal (volume 006, sessions 128–..., open)
