#
# multi_ply_es.py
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
The multi-ply evaluation function with the exact-solver (es) search strategy.

This is the es-based twin of `multi_ply_ef`: the SAME search-based evaluation over a
ModelWeights (descend from the position's empty count to the model horizon, the horizon leaf
the compiled EF, the at/above-horizon double-pass terminal the exact WOF), but the move
navigation is the es strategy instead of the fixed best-first group order:

- the candidate moves of a node are generated in the 10 D8 priority clusters (the centre, the
  corners, then the rings outwards; the ascending square order within a cluster);
- each candidate look-aheads the child's legal-move set (the opponent's resulting mobility);
- a stable ascending insertion sort on that count visits first the move leaving the opponent the
  fewest moves;
- the node's own move set is threaded through the search state (precomputed by the parent's
  ordering look-ahead), so a node never recomputes its legal moves at entry.

The two strategies are the EXACT same minimax (the wide root window contains the EF value
range, so the root value is order-independent): they return bit-identical values and differ
only in the number of nodes visited — the dynamic mobility ordering cuts the search tree the
same way it does in the endgame solver.

The batch is a single njit call over the lanes on numba's workqueue (`prange`), as in
`multi_ply_ef`.

The search kernel passes the per-model plan (the dense weights, the z2y affine, the mobility /
pattern-block arrays, the horizon) as 19 INDIVIDUAL parameters — not a bundled tuple — and the
per-node mutable data (the f64 window, the threaded move set, the per-level ordering scratch)
lives in the two state arrays. The kernels are compiled WITH the numba cache (`cache=True`).
This is the D-662 workaround: numba 0.68's fresh-cache loader aborts on a wide heterogeneous
TUPLE parameter, and — for the es kernel — a literal `1` root level made `_es_eval` compile to a
second signature whose `.numba.unresolved$` cross-reference the loader then failed to patch at
load; passing the plan unpacked and the root level as a runtime int64 keeps every kernel to a
single cached part that reloads cleanly (the `ef` twin has always passed its plan unpacked).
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

__all__ = ['make_evaluation_function', 'make_evaluation_function_with_move']


# The 10 D8 priority-cluster masks of the es move ordering (the same partition the endgame
# solver es uses): the centre, the corners, then the rings outwards. The candidate moves of a
# node are generated cluster by cluster, in the ascending square order within a cluster, before
# the stable sort on the look-ahead mobility count.
_ES_PRIORITY_MASKS = np.array([
    0x0000001818000000,  # 0: D4, E4, E5, D5 (the centre)
    0x8100000000000081,  # 1: A1, H1, H8, A8 (the corners)
    0x2400810000810024,  # 2: C1, F1, F8, C8, A3, H3, H6, A6
    0x0000240000240000,  # 3: C3, F3, F6, C6
    0x1800008181000018,  # 4: D1, E1, E8, D8, A4, H4, H5, A5
    0x0000182424180000,  # 5: D3, E3, E6, D6, C4, F4, F5, C5
    0x0018004242001800,  # 6: D2, E2, E7, D7, B4, G4, G5, B5
    0x0024420000422400,  # 7: C2, F2, F7, C7, B3, G3, G6, B6
    0x4281000000008142,  # 8: B1, G1, G8, B8, A2, H2, H7, A7
    0x0042000000004200,  # 9: B2, G2, G7, B7
], dtype=np.uint64)
N_GROUPS = 10

# The int64 `state` layout: the 1-element header (the threaded own move set) + the per-level
# ordering scratch (5 x 64 slots: candidate squares, child mover / opponent bitboards, child
# move sets, look-ahead counts). A node's scratch must survive its children's recursion (the
# per-depth move lists), so it is a shared region sliced by level.
_STATE_HEADER = 1
_SQ_BASE = 0
_CM_BASE = 64
_CO_BASE = 128
_RES_BASE = 192
_CNT_BASE = 256
_SCRATCH_STRIDE = 320
_MAX_LEVEL = 160
_STATE_SIZE = _STATE_HEADER + _MAX_LEVEL * _SCRATCH_STRIDE


# The 19 per-model plan components (passed as individual kernel parameters, the D-662 form):
# the dense weights, then the `prepare_multi_ply_plan` 17-tuple, then the horizon stone count.
#   0  w_dense
#   1  expanded_offsets        2  a1            3  b1            4  has_intercept
#   5  mob_masks               6  mob_sides
#   7  n_squares_arr           8  bit_shifts_matrix   9  powers_3
#   10 n_groups_arr            11 group_size_arr  12 idx_sort_matrix
#   13 current_col             14 col_offsets
#   15 num_planes_arr          16 pack_masks_3d   17 pack_shifts_3d
#   18 horizon_stones


@nb.njit(cache=True)
def _es_eval(mover, opponent, level, wstate, state, cnt, capture_best, bm,
             w_dense, expanded_offsets, a1, b1,
             has_intercept,
             mob_masks, mob_sides,
             n_squares_arr, bit_shifts_matrix, powers_3,
             n_groups_arr, group_size_arr, idx_sort_matrix,
             current_col, col_offsets,
             num_planes_arr, pack_masks_3d, pack_shifts_3d,
             horizon_stones):
    """
    The float32 es alpha-beta of the multi-ply EF (the exact-solver navigation, the value-only
    variant), the 24-parameter form (the 5 head parameters + the 19 unpacked plan). The node's
    own legal-move set is threaded through `state[0]`
    (precomputed by the parent's ordering look-ahead — no recompute at entry). The horizon node
    is the compiled EF leaf, EXCEPT the at/above-horizon double-pass terminal (the exact WOF);
    a no-move node below the horizon passes (the sides swap, the value negates). The move loop
    generates the candidates in the 10 D8 priority clusters, look-aheads each child's
    legal-move set (the opponent's resulting mobility), stable-sorts ascending on that count,
    and recurses with the zero-window propagation (the child window is the negated parent
    window) and the child move set threaded down; the cutoff fires at value >= beta.

    Each visited node increments `cnt[0]`; when `capture_best` is true the root (level 1) also
    records its argmax child square in `bm[0]` (the best move, -1 if the root has no legal
    move) — both at zero extra node cost over the value-only form.

    Returns:
        The value of the position, from the mover's point of view (f64 internally; the f32
        leaf values are promoted, exactly as in `multi_ply_ef._ab_eval`).
    """
    cnt[0] = cnt[0] + 1
    own = np.uint64(state[0])
    # The horizon: the compiled EF leaf (the stones only grow, so >= is the exact horizon test)
    # — the at/above-horizon double-pass terminal excepted (the exact WOF).
    if _popcount(mover | opponent) >= horizon_stones:
        if not own and not legal_moves_of(opponent, mover):
            return np.float32(final_value_of(mover, opponent))
        return _ef_leaf_value(mover, opponent, w_dense, expanded_offsets, a1, b1,
                              has_intercept,
                              mob_masks, mob_sides,
                              n_squares_arr, bit_shifts_matrix, powers_3,
                              n_groups_arr, group_size_arr, idx_sort_matrix,
                              current_col, col_offsets,
                              num_planes_arr, pack_masks_3d, pack_shifts_3d)
    if not own:
        opp = legal_moves_of(opponent, mover)
        if not opp:
            # The terminal below the horizon: the exact WOF (the mover's point of view), as f32.
            return np.float32(final_value_of(mover, opponent))
        # The pass: thread the opponent's move set down, negate the window.
        sa, sb = wstate[0], wstate[1]
        state[0] = int(opp)
        wstate[0], wstate[1] = -wstate[1], -wstate[0]
        value = _es_eval(opponent, mover, level + 1, wstate, state,
                         cnt, capture_best, bm,
                         w_dense, expanded_offsets, a1, b1,
                         has_intercept,
                         mob_masks, mob_sides,
                         n_squares_arr, bit_shifts_matrix, powers_3,
                         n_groups_arr, group_size_arr, idx_sort_matrix,
                         current_col, col_offsets,
                         num_planes_arr, pack_masks_3d, pack_shifts_3d,
                         horizon_stones)
        wstate[0], wstate[1] = sa, sb
        return -value
    # The ordering look-ahead: the candidates in the priority-cluster order, each with its
    # child position and the child's legal-move set (the opponent's resulting mobility) — the
    # scratch in the node's own level slice (it must survive the children's recursion).
    sqo = _STATE_HEADER + (level - 1) * _SCRATCH_STRIDE
    n = 0
    for i in range(N_GROUPS):
        to_search = own & _ES_PRIORITY_MASKS[i]
        while to_search:
            s = bitboard_bsf(to_search)
            to_search = to_search & (to_search - Bitboard(1))
            m = Bitboard(1) << Bitboard(s)
            fl = flips_of_move(mover, opponent, m)
            cm = opponent ^ fl
            co = (mover ^ fl) | m
            state[sqo + _CM_BASE + n] = int(cm)
            state[sqo + _CO_BASE + n] = int(co)
            r = legal_moves_of(np.uint64(state[sqo + _CM_BASE + n]),
                               np.uint64(state[sqo + _CO_BASE + n]))
            state[sqo + _RES_BASE + n] = int(r)
            state[sqo + _CNT_BASE + n] = _popcount(r)
            state[sqo + _SQ_BASE + n] = s
            n += 1
    # The stable insertion sort on the look-ahead count (ascending: the move leaving the
    # opponent the fewest moves first; the ties keep the generation order).
    for i in range(1, n):
        j = i
        while j > 0 and state[sqo + _CNT_BASE + j - 1] > state[sqo + _CNT_BASE + j]:
            a = sqo + _SQ_BASE + j - 1; b = sqo + _SQ_BASE + j
            t = state[a]; state[a] = state[b]; state[b] = t
            a = sqo + _CM_BASE + j - 1; b = sqo + _CM_BASE + j
            t = state[a]; state[a] = state[b]; state[b] = t
            a = sqo + _CO_BASE + j - 1; b = sqo + _CO_BASE + j
            t = state[a]; state[a] = state[b]; state[b] = t
            a = sqo + _RES_BASE + j - 1; b = sqo + _RES_BASE + j
            t = state[a]; state[a] = state[b]; state[b] = t
            a = sqo + _CNT_BASE + j - 1; b = sqo + _CNT_BASE + j
            t = state[a]; state[a] = state[b]; state[b] = t
            j -= 1
    alpha = wstate[0]
    beta = wstate[1]
    best = alpha
    best_sq = -1
    for i in range(n):
        sa, sb = wstate[0], wstate[1]
        state[0] = state[sqo + _RES_BASE + i]   # thread the child's move set down
        wstate[0], wstate[1] = -beta, -alpha
        value = _es_eval(np.uint64(state[sqo + _CM_BASE + i]),
                         np.uint64(state[sqo + _CO_BASE + i]), level + 1, wstate, state,
                         cnt, capture_best, bm,
                         w_dense, expanded_offsets, a1, b1,
                         has_intercept,
                         mob_masks, mob_sides,
                         n_squares_arr, bit_shifts_matrix, powers_3,
                         n_groups_arr, group_size_arr, idx_sort_matrix,
                         current_col, col_offsets,
                         num_planes_arr, pack_masks_3d, pack_shifts_3d,
                         horizon_stones)
        wstate[0], wstate[1] = sa, sb
        value = -value
        if value > best:
            best = value
            best_sq = state[sqo + _SQ_BASE + i]
            # The node's alpha rises with the best child: the NEXT sibling's window is derived
            # from it (the zero-window tightening, the source of the pruning).
            alpha = value
            if value >= beta:
                if capture_best and level == 1:
                    bm[0] = best_sq
                return best
    if capture_best and level == 1:
        bm[0] = best_sq
    return best


@nb.njit(parallel=True, cache=True)
def _search_prange(movers, opponents, out, best_moves, node_counts, capture_best, window,
                   w_dense, expanded_offsets, a1, b1,
                   has_intercept,
                   mob_masks, mob_sides,
                   n_squares_arr, bit_shifts_matrix, powers_3,
                   n_groups_arr, group_size_arr, idx_sort_matrix,
                   current_col, col_offsets,
                   num_planes_arr, pack_masks_3d, pack_shifts_3d,
                   horizon_stones):
    """
    The batch es search over the lanes strictly above the horizon, as a single njit call: the
    lanes loop on numba's workqueue (`prange`), each lane the compiled `_es_eval` with the root
    window [-R, +R] and the root move set threaded. Each lane gets its own 1-element node
    counter and best-move slot (no cross-lane race in the parallel region); the signature is
    the movers / opponents / out / best_moves / node_counts arrays, the capture_best flag, the
    scalar root window, then the 19 unpacked plan parameters (D-662).
    """
    n = movers.shape[0]
    # The root level as a runtime int64 (not a literal): a literal 1 here made numba compile
    # _es_eval for a SECOND signature, and the _search_prange -> _es_eval forward reference then
    # failed to patch at cache load (D-662). A variable keeps _es_eval to a single cached part.
    root_level = np.int64(1)
    for i in nb.prange(n):
        wstate = np.zeros(2, dtype=np.float64)
        wstate[0], wstate[1] = -window, window
        # The per-lane int64 es state, allocated in the parallel region (np.zeros is allowed):
        # the threaded root move set in the header, the per-level ordering scratch zeroed.
        state = np.zeros(_STATE_SIZE, dtype=np.int64)
        state[0] = int(legal_moves_of(movers[i], opponents[i]))
        cnt = np.zeros(1, dtype=np.int64)
        bm = np.full(1, -1, dtype=np.int64)
        out[i] = _es_eval(movers[i], opponents[i], root_level, wstate, state,
                          cnt, capture_best, bm,
                          w_dense, expanded_offsets, a1, b1,
                          has_intercept,
                          mob_masks, mob_sides,
                          n_squares_arr, bit_shifts_matrix, powers_3,
                          n_groups_arr, group_size_arr, idx_sort_matrix,
                          current_col, col_offsets,
                          num_planes_arr, pack_masks_3d, pack_shifts_3d,
                          horizon_stones)
        node_counts[i] = cnt[0]
        best_moves[i] = bm[0]
    return out


def _search_pool(positions, mw, window, capture_best,
                 w_dense, expanded_offsets, a1, b1,
                 has_intercept,
                 mob_masks, mob_sides,
                 n_squares_arr, bit_shifts_matrix, powers_3,
                 n_groups_arr, group_size_arr, idx_sort_matrix,
                 current_col, col_offsets,
                 num_planes_arr, pack_masks_3d, pack_shifts_3d,
                 horizon_stones):
    """The batch es search over the above-horizon lanes (one njit prange call): returns the
    values, the root best moves (-1 where unset), and the per-lane node counts."""
    n = positions.shape[0]
    out = np.empty(n, dtype=np.float32)
    best_moves = np.full(n, -1, dtype=np.int64)
    node_counts = np.zeros(n, dtype=np.int64)
    if n == 0:
        return out, best_moves, node_counts
    _search_prange(positions['mover'], positions['opponent'], out, best_moves, node_counts,
                   capture_best, window,
                   w_dense, expanded_offsets, a1, b1,
                   has_intercept,
                   mob_masks, mob_sides,
                   n_squares_arr, bit_shifts_matrix, powers_3,
                   n_groups_arr, group_size_arr, idx_sort_matrix,
                   current_col, col_offsets,
                   num_planes_arr, pack_masks_3d, pack_shifts_3d,
                   horizon_stones)
    return out, best_moves, node_counts


@validate_call(config=ConfigDict(arbitrary_types_allowed=True))
def make_evaluation_function(mw: ModelWeights) -> Callable[[PositionArray], npt.NDArray[np.float32]]:
    """
    The multi-ply es evaluation-function factory: the search-based evaluation over the model,
    with the exact-solver (es) move navigation (the dynamic mobility ordering + the threaded
    move set). The returned `ef` is strict-array (the client array-EF contract) and returns
    bit-identical values to `multi_ply_ef.make_evaluation_function` (the exact minimax, the
    wide root window). See the module docstring for the search contract.
    """
    plan17 = prepare_multi_ply_plan(mw)
    horizon_stones = np.int64(64 - mw.ec)
    # The 19-element plan, built as a tuple here then unpacked with `*plan` into the 19
    # individual kernel parameters (D-662 — never passed as a bundled tuple).
    plan = (mw.w_dense,) + tuple(plan17) + (horizon_stones,)
    window = int(np.ceil(64.0 / (1.0 - 2.0 * mw.logit_clipping))) + 1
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
            out[above], _, _ = _search_pool(flat[above], mw, window, False, *plan)
        return out.reshape(positions.shape)

    return ef


@validate_call(config=ConfigDict(arbitrary_types_allowed=True))
def make_evaluation_function_with_move(
        mw: ModelWeights,
) -> Callable[[PositionArray], tuple]:
    """
    The multi-ply es evaluation-function factory WITH the root best move: the same search as
    `make_evaluation_function` (bit-identical values, the same node count) but the returned
    `ef` yields a `(values, best_moves)` pair. `best_moves` is the root's argmax child square
    (the move the search itself picks as best), captured at zero extra node cost; it is -1
    where the position sits at the horizon (the depth-0 client leaf, no search) or has no
    legal move.
    """
    plan17 = prepare_multi_ply_plan(mw)
    horizon_stones = np.int64(64 - mw.ec)
    plan = (mw.w_dense,) + tuple(plan17) + (horizon_stones,)
    window = int(np.ceil(64.0 / (1.0 - 2.0 * mw.logit_clipping))) + 1
    client_ef = make_evaluation_function_array(mw)

    @validate_call(config=ConfigDict(arbitrary_types_allowed=True))
    def ef(positions: PositionArray) -> tuple:
        ecs = 64 - bitboard_count(positions['mover'] | positions['opponent'])
        if ecs.size and int(ecs.min()) < mw.ec:
            bad = int(ecs.min())
            raise ValueError(
                f'every position empty count must be >= the model empty count '
                f'{mw.ec} (the search horizon): found {bad}')
        flat = positions.ravel()
        ecs_flat = ecs.ravel()
        out = np.empty(flat.shape, dtype=np.float32)
        best = np.full(flat.shape, -1, dtype=np.int64)
        horizon = ecs_flat == mw.ec
        if horizon.any():
            out[horizon] = client_ef(flat[horizon])
        above = ~horizon
        if above.any():
            out[above], best[above], _ = _search_pool(flat[above], mw, window, True, *plan)
        return out.reshape(positions.shape), best.reshape(positions.shape)

    return ef
