#
# multi_ply_minimax.py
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
The multi-ply evaluation function with the plain full-width minimax strategy.

The third of the three multi-ply search strategies (the unified factory is `multi_ply`): the
EXACT minimax with NO pruning and NO move ordering — every node visits all of its legal
children. It is the slowest of the three (no alpha-beta cutoff) and the reference the other two
are checked bit-identical against: all three are the exact same minimax (the wide root window
of the pruned variants contains the EF value range, so the pruning and the move ordering change
only the node counts, never the value) and they return bit-identical f32 values.

The search contract is the same as `multi_ply_ef` / `multi_ply_es`: descend from the
position's empty count to the model horizon, the horizon leaf the compiled EF, the
at/above-horizon double-pass terminal the exact WOF, the no-move node below the horizon a pass
(the sides swap, the value negates).

The kernel takes mover, opponent and the 19 unpacked per-model plan parameters (no bundled
tuple) and is compiled WITH the numba cache (`cache=True`) — the D-662 workaround: numba 0.68's
fresh-cache loader aborts on a wide heterogeneous tuple parameter, so the plan is passed unpacked
(see the `multi_ply_es` module docstring for the full account).
"""

from typing import Callable

import numba as nb
import numpy as np
import numpy.typing as npt
from pydantic import ConfigDict, validate_call

from reversi.board import (Bitboard, PositionArray, _popcount, bitboard_bsf, bitboard_count,
                           final_value_of, flips_of_move, legal_moves_of)
from reversi.lm.client import make_evaluation_function_array
from reversi.lm.model_weights import ModelWeights
from reversi.lm.multi_ply_ef import _ef_leaf_value, prepare_multi_ply_plan

__all__ = ['make_evaluation_function']


@nb.njit(cache=True)
def _minimax_eval(mover, opponent,
                  w_dense, expanded_offsets, a1, b1,
                  has_intercept,
                  mob_masks, mob_sides,
                  n_squares_arr, bit_shifts_matrix, powers_3,
                  n_groups_arr, group_size_arr, idx_sort_matrix,
                  current_col, col_offsets,
                  num_planes_arr, pack_masks_3d, pack_shifts_3d,
                  horizon_stones):
    """
    The full-width float32 minimax (no window, no ordering): the exact value of the position,
    from the mover's point of view. The horizon node is the compiled EF leaf, EXCEPT the
    at/above-horizon double-pass terminal (the exact WOF); a no-move node below the horizon
    passes (the sides swap, the value negates). Every legal child is visited (no pruning).

    Returns:
        The value of the position (f64 internally; the f32 leaf values are promoted, exactly
        as in `multi_ply_ef._ab_eval` and `multi_ply_es._es_eval`).
    """
    # The horizon: the compiled EF leaf (the stones only grow, so >= is the exact horizon test)
    # — the at/above-horizon double-pass terminal excepted (the exact WOF).
    if _popcount(mover | opponent) >= horizon_stones:
        if not legal_moves_of(mover, opponent) and not legal_moves_of(opponent, mover):
            return np.float32(final_value_of(mover, opponent))
        return _ef_leaf_value(mover, opponent, w_dense, expanded_offsets, a1, b1,
                              has_intercept,
                              mob_masks, mob_sides,
                              n_squares_arr, bit_shifts_matrix, powers_3,
                              n_groups_arr, group_size_arr, idx_sort_matrix,
                              current_col, col_offsets,
                              num_planes_arr, pack_masks_3d, pack_shifts_3d)
    legal = legal_moves_of(mover, opponent)
    if not legal:
        if not legal_moves_of(opponent, mover):
            # The terminal below the horizon: the exact WOF (the mover's point of view), as f32.
            return np.float32(final_value_of(mover, opponent))
        # The pass: the sides swap, the value negates (the full-width child, no window).
        return -_minimax_eval(opponent, mover,
                              w_dense, expanded_offsets, a1, b1,
                              has_intercept,
                              mob_masks, mob_sides,
                              n_squares_arr, bit_shifts_matrix, powers_3,
                              n_groups_arr, group_size_arr, idx_sort_matrix,
                              current_col, col_offsets,
                              num_planes_arr, pack_masks_3d, pack_shifts_3d,
                              horizon_stones)
    # The full-width max over every legal child (no alpha-beta window, no ordering).
    best = -1e30
    mm = legal
    while mm:
        s = bitboard_bsf(mm)
        mm &= mm - Bitboard(1)
        m = Bitboard(1) << Bitboard(s)
        fl = flips_of_move(mover, opponent, m)
        v = -_minimax_eval(opponent ^ fl, (mover ^ fl) | m,
                           w_dense, expanded_offsets, a1, b1,
                           has_intercept,
                           mob_masks, mob_sides,
                           n_squares_arr, bit_shifts_matrix, powers_3,
                           n_groups_arr, group_size_arr, idx_sort_matrix,
                           current_col, col_offsets,
                           num_planes_arr, pack_masks_3d, pack_shifts_3d,
                           horizon_stones)
        if v > best:
            best = v
    return best


@nb.njit(parallel=True, cache=True)
def _search_prange(movers, opponents, out,
                   w_dense, expanded_offsets, a1, b1,
                   has_intercept,
                   mob_masks, mob_sides,
                   n_squares_arr, bit_shifts_matrix, powers_3,
                   n_groups_arr, group_size_arr, idx_sort_matrix,
                   current_col, col_offsets,
                   num_planes_arr, pack_masks_3d, pack_shifts_3d,
                   horizon_stones):
    """
    The batch minimax over the lanes strictly above the horizon, as a single njit call: the
    lanes loop on numba's workqueue (`prange`), each lane the compiled `_minimax_eval`.
    The signature is the movers / opponents / out arrays, then the 19 unpacked plan parameters
    (D-662).
    """
    n = movers.shape[0]
    for i in nb.prange(n):
        out[i] = _minimax_eval(movers[i], opponents[i],
                               w_dense, expanded_offsets, a1, b1,
                               has_intercept,
                               mob_masks, mob_sides,
                               n_squares_arr, bit_shifts_matrix, powers_3,
                               n_groups_arr, group_size_arr, idx_sort_matrix,
                               current_col, col_offsets,
                               num_planes_arr, pack_masks_3d, pack_shifts_3d,
                               horizon_stones)
    return out


def _search_pool(positions, mw,
                 w_dense, expanded_offsets, a1, b1,
                 has_intercept,
                 mob_masks, mob_sides,
                 n_squares_arr, bit_shifts_matrix, powers_3,
                 n_groups_arr, group_size_arr, idx_sort_matrix,
                 current_col, col_offsets,
                 num_planes_arr, pack_masks_3d, pack_shifts_3d,
                 horizon_stones):
    """The batch minimax over the above-horizon lanes (one njit prange call)."""
    n = positions.shape[0]
    out = np.empty(n, dtype=np.float32)
    if n == 0:
        return out
    return _search_prange(positions['mover'], positions['opponent'], out,
                          w_dense, expanded_offsets, a1, b1,
                          has_intercept,
                          mob_masks, mob_sides,
                          n_squares_arr, bit_shifts_matrix, powers_3,
                          n_groups_arr, group_size_arr, idx_sort_matrix,
                          current_col, col_offsets,
                          num_planes_arr, pack_masks_3d, pack_shifts_3d,
                          horizon_stones)


@validate_call(config=ConfigDict(arbitrary_types_allowed=True))
def make_evaluation_function(mw: ModelWeights) -> Callable[[PositionArray], npt.NDArray[np.float32]]:
    """
    The full-width minimax evaluation-function factory (the third multi-ply strategy, the
    no-pruning reference). The returned `ef` is strict-array (the client array-EF contract)
    and returns bit-identical values to the `es` and `alphabeta` strategies (the exact
    minimax). See the module docstring for the search contract.
    """
    plan17 = prepare_multi_ply_plan(mw)
    horizon_stones = np.int64(64 - mw.ec)
    # The 19-element plan, built as a tuple here then unpacked with `*plan` into the 19
    # individual kernel parameters (the D-662 workaround — never passed as a bundled tuple):
    # the dense weights, then the `prepare_multi_ply_plan` 17-tuple, then the horizon count.
    plan = (mw.w_dense,) + tuple(plan17) + (horizon_stones,)
    client_ef = make_evaluation_function_array(mw)

    @validate_call(config=ConfigDict(arbitrary_types_allowed=True))
    def ef(positions: PositionArray) -> npt.NDArray[np.float32]:
        ecs = 64 - bitboard_count(positions['mover'] | positions['opponent'])
        if ecs.size and int(ecs.min()) < mw.ec:
            bad = int(ecs.min())
            raise ValueError(
                f'every position empty count must be >= the model empty count '
                f'{mw.ec} (the search horizon): found {bad}')
        flat = positions.ravel()
        ecs_flat = ecs.ravel()
        out = np.empty(flat.shape, dtype=np.float32)
        horizon = ecs_flat == mw.ec
        if horizon.any():
            out[horizon] = client_ef(flat[horizon])
        above = ~horizon
        if above.any():
            out[above] = _search_pool(flat[above], mw, *plan)
        return out.reshape(positions.shape)

    return ef
