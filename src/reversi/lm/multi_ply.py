#
# multi_ply.py
#
# This file is part of the reversi program
# http://github.com/rcrr/reversi-v2
#
# Author Roberto Corradini mailto:rob_corradini@yahoo.it
# Copyright 2026 Roberto Corradini. All rights reserved.
#
# License
#
# This program is free software; you can redistribute it and/or modify it
# under the terms of the GNU General Public License as published by the
# Free Software Foundation; either version 3, or (at your option) any
# later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 59 Temple Place - Suite 330, Boston, MA  02111-1307.
# or visit the site <http://www.gnu.org/licenses/>.
#

"""
The unified multi-ply evaluation-function factory: the three search strategies over a
ModelWeights, selectable by name.

- 'es' (the DEFAULT): the exact-solver navigation (the D8 priority clusters, the opponent-
  mobility look-ahead, the stable ordering, the threaded move set) — the fastest.
- 'alphabeta': the fixed best-first group-order alpha-beta (the original `multi_ply_ef`).
- 'minimax': the plain full-width minimax (no pruning, no ordering) — the slowest, the
  reference the other two are checked bit-identical against.

All three are the EXACT same minimax (the wide root window of the pruned variants contains
the EF value range, so the pruning and the move ordering change only the node counts, never
the value): they return bit-identical f32 values. `make_evaluation_function(mw)` defaults to
'es'; `make_evaluation_function(mw, strategy)` selects the other two. An unknown strategy
name raises a ValueError.

`make_evaluation_function_with_move(mw, strategy)` is the es with-move twin: it yields
(values, best_moves), the values bit-identical to the value-only form, plus the root's best
move (the argmax child) at zero extra node cost. The module is also a command-line tool
(`python -m reversi.lm.multi_ply -d <model.dat> -g <position> [-s es] [-i]`): it runs the
evaluation and prints the value and the best move, or (with `-i` and no `-g`) just the model's
registration plate.
"""

import argparse
import sys
from pathlib import Path
from typing import Callable

import numpy as np
import numpy.typing as npt
from pydantic import ConfigDict, validate_call

from reversi.board import (PositionArray, bitboard_count, game_position_from_str,
                           game_position_print, make_position, move_to_str)
from reversi.lm.model_weights import ModelWeights, model_weights_read_file
from reversi.lm.multi_ply_ef import make_evaluation_function as _make_alphabeta
from reversi.lm.multi_ply_es import make_evaluation_function as _make_es
from reversi.lm.multi_ply_minimax import make_evaluation_function as _make_minimax

__all__ = ['make_evaluation_function', 'make_evaluation_function_with_move',
           'STRATEGIES', 'STRATEGIES_WITH_MOVE', 'DEFAULT_STRATEGY']

# The es strategy's values-only view: the single es factory now yields (values, best_moves), so
# this thin wrapper discards the best move (the values are bit-identical to the full form — the
# best move is a zero-node-cost by-product, D-705).
def _make_es_values_only(mw: ModelWeights) -> Callable[[PositionArray], npt.NDArray[np.float32]]:
    ef = _make_es(mw)

    def ef_values(positions: PositionArray) -> npt.NDArray[np.float32]:
        values, _ = ef(positions)
        return values
    return ef_values


# The strategy name -> the per-strategy factory (each returns the strict-array `ef`).
STRATEGIES: dict = {
    'es': _make_es_values_only,
    'alphabeta': _make_alphabeta,
    'minimax': _make_minimax,
}

# The strategy name -> the per-strategy WITH-MOVE factory. Only 'es' exposes the root's best
# move at zero extra node cost (the wide root window visits every child, so the argmax is a
# by-product of the value search); the alphabeta / minimax twins prune the root, so the argmax
# is not free there (yet).
STRATEGIES_WITH_MOVE: dict = {
    'es': _make_es,
}

# The default strategy (the exact-solver navigation, the fastest of the three).
DEFAULT_STRATEGY = 'es'


@validate_call(config=ConfigDict(arbitrary_types_allowed=True))
def make_evaluation_function(
        mw: ModelWeights,
        strategy: str = DEFAULT_STRATEGY,
) -> Callable[[PositionArray], npt.NDArray[np.float32]]:
    """
    The multi-ply evaluation-function factory over a ModelWeights, the search strategy
    selectable by name: 'es' (the default, the fastest), 'alphabeta', 'minimax'. All three
    return bit-identical f32 values (the exact minimax). An unknown strategy name raises a
    ValueError.
    """
    if strategy not in STRATEGIES:
        raise ValueError(
            f'unknown multi-ply strategy {strategy!r} (choose from {sorted(STRATEGIES)})')
    return STRATEGIES[strategy](mw)


@validate_call(config=ConfigDict(arbitrary_types_allowed=True))
def make_evaluation_function_with_move(
        mw: ModelWeights,
        strategy: str = DEFAULT_STRATEGY,
) -> Callable[[PositionArray], tuple]:
    """
    The multi-ply evaluation-function factory WITH the root best move: the es strategy yields
    (values, best_moves) — the values bit-identical to `make_evaluation_function`, plus the
    root's argmax child (the move the search picks as best), captured at zero extra node cost.
    Only 'es' supports the with-move form (the alphabeta / minimax twins prune the root, so the
    argmax is not a free by-product there).
    """
    if strategy not in STRATEGIES_WITH_MOVE:
        raise ValueError(
            f'multi-ply best-move form not available for strategy {strategy!r} '
            f'(available: {sorted(STRATEGIES_WITH_MOVE)})')
    return STRATEGIES_WITH_MOVE[strategy](mw)


def _print_targa(mw: ModelWeights) -> None:
    """Print the model's registration plate (the targa) straight from the .dat: the name, the
    horizon (ec), the weight count, the feature set, the optimisation + validation summary, and
    the config fingerprint. The v2 .dat is self-describing, so no external config is needed."""
    oi, tp, vm = mw.opt_info, mw.training_pop_stats, mw.vld_metrics
    print(f"name         = {mw.name}")
    print(f"version      = {mw.version}  (ec = {mw.ec}, logit_clipping = {mw.logit_clipping})")
    print(f"weights      = {int(mw.w_dense.size)}")
    print(f"feature set  = {mw.feature_set.name}")
    print(f"training pop = {tp.get('count')} samples (mean {tp.get('mean'):.6f}, "
          f"std {tp.get('std_dev'):.6f})")
    print(f"optimizer    = {oi.get('reason')} after {oi.get('iters')} iters "
          f"(f {oi.get('f'):.6f}, g_norm {oi.get('g_norm'):.6f})")
    print(f"validation   = {vm.get('vld_samples')} samples "
          f"(RMSE {vm.get('vld_rmse_y'):.6f}, MAE {vm.get('vld_mae_y'):.6f})")
    if mw.config_checksum:
        print(f"config sha3  = {mw.config_checksum}")


def main(argv=None):
    """
    The command line form:

        python -m reversi.lm.multi_ply -d <model.dat> -g <64-char position> [-s es|alphabeta|minimax]
        python -m reversi.lm.multi_ply -d <model.dat> -i

    `-d` the model .dat (the horizon B is the model's ec — choosing the model sets the search
    depth A - B), `-g` the 64-character position, `-s` the strategy (default es), `-i` print the
    model's registration plate. With `-i` and no `-g` the targa is printed and the program exits
    cleanly (inspect the model without a run). A run prints the position, the context (the model,
    A, B, the depth), the value, and the best move.
    """
    parser = argparse.ArgumentParser(
        prog='python -m reversi.lm.multi_ply',
        description='Run a multi-ply evaluation function (or inspect a model) from the command line.')
    parser.add_argument('-d', '--dat', required=True, help='the model .dat file path')
    parser.add_argument('-g', '--game-position', dest='game_position', default=None,
                        help='the 64-character game position string')
    parser.add_argument('-s', '--strategy', choices=('es', 'alphabeta', 'minimax'),
                        default=DEFAULT_STRATEGY, help='the search strategy (default: es)')
    parser.add_argument('-i', '--info', action='store_true',
                        help="print the model's registration plate (the targa) from the .dat")
    args = parser.parse_args(argv)

    mw = model_weights_read_file(Path(args.dat))

    if args.info:
        _print_targa(mw)
        if args.game_position is None:
            return   # inspect-only: the targa is printed, no run, no error

    if args.game_position is None:
        parser.error('-g (the game position) is required to run an evaluation')

    gp = game_position_from_str(args.game_position)
    pos = make_position(np.array([int(gp['mover'])], dtype=np.uint64),
                        np.array([int(gp['opponent'])], dtype=np.uint64))
    a_empty = 64 - int(bitboard_count(gp['mover'] | gp['opponent']))
    b_horizon = mw.ec
    values, best_moves = make_evaluation_function_with_move(mw, args.strategy)(pos)
    bm = int(best_moves[0])
    best_str = move_to_str(np.uint8(bm)) if bm >= 0 else 'none (no legal move / at horizon)'
    game_position_print(gp, output=sys.stdout)
    print()
    print(f"model       = {mw.name}")
    print(f"strategy    = {args.strategy}")
    print(f"A (empty)   = {a_empty}")
    print(f"B (horizon) = {b_horizon}")
    print(f"depth       = {a_empty - b_horizon}")
    print(f"value       = {float(values[0]):.6f}")
    print(f"best move   = {best_str}")


if __name__ == '__main__':
    main()
