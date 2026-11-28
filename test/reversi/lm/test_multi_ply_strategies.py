#
# test_multi_ply_strategies.py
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
# Foundation, Inc., 59 Temple Place - Suite 330, Boston, MA  02111-1307, USA
# or visit the site <http://www.gnu.org/licenses/>.
#

"""
Unit tests for the three multi-ply search strategies behind the unified `multi_ply` factory:
the 'es' (the default), the 'alphabeta', and the 'minimax'.

THE ANCHORING CHAIN (why the two test classes below both exist — D-701):

The three strategies are the EXACT same minimax (the wide root window of the pruned variants
contains the EF value range, so the pruning and the move ordering change only the node
counts, never the value). Correctness rests on TWO INDEPENDENT pinned facts:

1. AGREEMENT — TestMultiPlyStrategyIdentity: es / alphabeta / minimax return BIT-IDENTICAL
   f32 values at depth 4. This proves the three strategies COMPUTE THE SAME FUNCTION: a
   strategy-specific regression (a wrong move enumeration, a broken mobility look-ahead, a
   sign flip) turns the comparison red.

2. CORRECTNESS — TestMultiPlyStrategyEndgameAnchor: at the ec0 horizon (the 64-stone board,
   the terminal depth) each strategy's value is asserted IDENTICAL (as float) to the exact
   endgame integer recomputed by the INDEPENDENT exact engine (alphabeta_solve). This pins
   the SHARED search contract (the horizon, the terminal double-pass, the pass negation, the
   negamax sign) to the ground truth — the one thing the bit-identity CANNOT prove (three
   strategies sharing the same contract bug would stay bit-identical and all be wrong).

The ground truth is certified elsewhere: alphabeta_solve (the endgame solver) is
cross-validated against the legacy C reference logs (node-by-node) and the independent DB
game-value goldens (test_endgame_solver.py); the EF leaf is bit-exact vs the client's
compute_indexes pipeline (test_multi_ply_ef.py). So every step of the chain — the leaf, the
search contract, each strategy's navigation, and the ground truth — is verified.

D-704 extends the chain with the es BEST MOVE: TestMultiPlyBestMove pins that the with-move
evaluation function (the value, bit-identical to the value-only form, plus the root's argmax
child) returns a best move IDENTICAL to the independent exact solver's (es_solve: the same es
navigation, so the same tie-breaking) and that the move costs the search ZERO extra nodes (the
with-move and value-only forms visit the identical node count).
"""

import unittest

import numpy as np

from reversi.board import make_position
from reversi.endgame_solver import alphabeta_solve, es_solve, make_game_position
from reversi.lm.model_weights import model_weights_read_file
from reversi.lm.multi_ply import (DEFAULT_STRATEGY, STRATEGIES, make_evaluation_function)
from reversi.lm.multi_ply_es import (_search_pool, make_evaluation_function_with_move,
                                     prepare_multi_ply_plan)
from test.reversi.fixtures import require_lm_fixture
from test.reversi.lm.test_multi_ply_ef import SEED, _playout_to_ec

# Depth 4: the model horizon at ec16, the positions at ec20 (A - B = 4). The playout
# generation + the full-width minimax are the cost drivers (the pruned variants are fast);
# the scale is kept small for the fast tier.
FIXTURE = 'rlm_fixture_simple_ec16'
A_EC = 20
N_POS = 8


class TestMultiPlyStrategyIdentity(unittest.TestCase):
    """The three strategies are the exact same minimax: bit-identical f32 values at depth 4."""

    @classmethod
    def setUpClass(cls):
        cls.mw = model_weights_read_file(require_lm_fixture(FIXTURE))
        rng = np.random.default_rng(SEED)
        cls.positions = np.array([_playout_to_ec(A_EC, rng) for _ in range(N_POS)])
        # Each strategy's evaluation of the position set (the factory is called per strategy:
        # a function stored as a class attribute would bind as a method and swallow `self`).
        cls.results = {name: make_evaluation_function(cls.mw, name)(cls.positions)
                       for name in STRATEGIES}

    def test_strategies_are_es_alphabeta_minimax(self):
        """The dispatcher exposes exactly the three named strategies, es the default."""
        self.assertEqual(set(STRATEGIES), {'es', 'alphabeta', 'minimax'})
        self.assertEqual(DEFAULT_STRATEGY, 'es')

    def test_all_three_bit_identical(self):
        """es, alphabeta and minimax return BIT-IDENTICAL f32 values (the exact minimax)."""
        es = self.results['es']
        for name in ('alphabeta', 'minimax'):
            np.testing.assert_array_equal(es, self.results[name],
                                           err_msg=f'es vs {name} differ')

    def test_default_is_es(self):
        """The default strategy (no argument) is es, bit-identical to the named es."""
        default = make_evaluation_function(self.mw)(self.positions)
        np.testing.assert_array_equal(default, self.results['es'])

    def test_output_contract(self):
        """Each strategy returns float32 of the batch shape, within the EF output range."""
        R = 64.0 / (1.0 - 2.0 * self.mw.logit_clipping)
        for name, got in self.results.items():
            with self.subTest(strategy=name):
                self.assertEqual(got.dtype, np.float32)
                self.assertEqual(got.shape, (N_POS,))
                self.assertTrue(np.all(np.abs(got) <= R + 1e-3))

    def test_deterministic(self):
        """Each strategy is deterministic: two calls return the same f32 bits."""
        for name in STRATEGIES:
            with self.subTest(strategy=name):
                ef = make_evaluation_function(self.mw, name)
                np.testing.assert_array_equal(ef(self.positions[:4]), ef(self.positions[:4]))

    def test_unknown_strategy_raises(self):
        """An unknown strategy name is a ValueError (the explicit dispatcher contract)."""
        with self.assertRaises(ValueError):
            make_evaluation_function(self.mw, 'bogus')


class TestMultiPlyStrategyEndgameAnchor(unittest.TestCase):
    """
    The ec0 endgame anchor (the CORRECTNESS half of the anchoring chain): the 15 generic ec4
    corpus positions over the ec0 fixture (the horizon the 64-stone board, so the search runs
    to the terminal) are evaluated by ALL THREE strategies through the dispatcher, and each
    strategy's value is asserted IDENTICAL (as float) to the exact endgame integer recomputed
    by the independent exact engine (alphabeta_solve) and pinned in ROWS. This verifies es and
    minimax DIRECTLY against the ground truth at the terminal depth — not by their depth-4
    bit-identity with alphabeta — closing the chain.
    """

    # (mover, opponent, player, game_value) — the SAME regab corpus GENERIC ec4 CMS positions
    # (batch 4) as TestMultiPlyEfVerifyEndGame: 8 negative + 7 positive, the value spread
    # -52..+58. Reusing the exact rows keeps the two anchors directly comparable.
    ROWS = (
        (225193278861520960, -225193278863634657, 0, -52),
        (9099705752508544, -225272487866333313, 0, -44),
        (2254184227026952, -2254184243804239, 0, -40),
        (35843303160216576, -107900897214921921, 0, -38),
        (-7179663585553416192, 2522871202108145663, 0, -34),
        (1063975843258318848, -1136877866521346049, 0, -32),
        (4348432994023733884, -8969126211714251517, 0, -30),
        (2307050506726940768, -6927743724409086065, 0, -28),
        (-63288202639637889, 63147465151281152, 0, 58),
        (-72944994771255425, 324442173194368, 0, 46),
        (-9151687194643544177, 8935513313018132576, 0, 44),
        (1139145856919536671, -3445129603621586112, 0, 42),
        (-36170474246533120, 36170474238144380, 1, 40),
        (3602893112585205631, 5260190954071541888, 0, 38),
        (-8086791878459465478, 5780948869245640196, 0, 36),
    )

    @classmethod
    def setUpClass(cls):
        cls.mw0 = model_weights_read_file(require_lm_fixture('rlm_fixture_simple_ec0'))
        cls.gps = make_game_position(
            np.array([r[0] for r in cls.ROWS], dtype=np.int64).astype(np.uint64),
            np.array([r[1] for r in cls.ROWS], dtype=np.int64).astype(np.uint64),
            np.array([r[2] for r in cls.ROWS], dtype=np.uint8))

    def test_exact_engine_recomputes_the_pinned_values(self):
        """The pin of the ROWS: the independent exact engine gives the pinned integers."""
        r = alphabeta_solve(self.gps)
        self.assertEqual([int(v) for v in r.game_values], [row[3] for row in self.ROWS])

    def test_all_three_strategies_identical_to_the_exact_integer_at_ec0(self):
        """The anchor: es, alphabeta AND minimax each identical (as float) to the exact
        endgame integer, on every lane, at the ec0 horizon (the terminal depth)."""
        pos = make_position(
            np.array([r[0] for r in self.ROWS], dtype=np.int64).astype(np.uint64),
            np.array([r[1] for r in self.ROWS], dtype=np.int64).astype(np.uint64))
        for name in ('es', 'alphabeta', 'minimax'):
            with self.subTest(strategy=name):
                got = make_evaluation_function(self.mw0, name)(pos)
                for g, row in zip(got, self.ROWS):
                    self.assertEqual(float(g), float(row[3]), f'{name} lane mismatch')


def _es_plan_for(mw):
    """Reconstruct the es search plan exactly as the factory does (for the direct
    `_search_pool` node-count probe): the dense weights, the 17 prepared arrays, the horizon."""
    plan17 = prepare_multi_ply_plan(mw)
    horizon_stones = np.int64(64 - mw.ec)
    return (mw.w_dense,) + tuple(plan17) + (horizon_stones,)


def _es_window_for(mw):
    """The wide root window (the EF value-range bound + 1), as the factory computes it."""
    return int(np.ceil(64.0 / (1.0 - 2.0 * mw.logit_clipping))) + 1


class TestMultiPlyBestMove(unittest.TestCase):
    """
    The multi-ply es BEST MOVE (D-704): the with-move evaluation function yields, alongside the
    (bit-identical) value, the root's argmax child — the move the search itself picks as best,
    captured at zero extra node cost. Pinned over the SAME generic ec4 anchor set as the value
    anchor, at the ec0 horizon (the terminal depth, where the es multi-ply EF IS the exact
    endgame solver):

    1. CORRECTNESS: the with-move ef's value is the exact endgame integer (the same anchor as
       the value-only form) AND its best move is IDENTICAL to the independent exact solver's
       (es_solve). Both run the SAME es navigation from the same root, so they order and break
       ties the same way and return the same move; at the terminal depth the ef's value is the
       exact value, so the agreement is a true cross-check against the independent engine.

    2. ZERO COST: the with-move ef and the value-only ef visit the EXACT same number of nodes
       (and return the same values) over the same positions — the best move is a by-product of
       the search, not an extra evaluation.
    """

    # The SAME 15 generic ec4 CMS positions (batch 4) as TestMultiPlyStrategyEndgameAnchor:
    # 8 negative + 7 positive, the value spread -52..+36.
    ROWS = (
        (225193278861520960, -225193278863634657, 0, -52),
        (9099705752508544, -225272487866333313, 0, -44),
        (2254184227026952, -2254184243804239, 0, -40),
        (35843303160216576, -107900897214921921, 0, -38),
        (-7179663585553416192, 2522871202108145663, 0, -34),
        (1063975843258318848, -1136877866521346049, 0, -32),
        (4348432994023733884, -8969126211714251517, 0, -30),
        (2307050506726940768, -6927743724409086065, 0, -28),
        (-63288202639637889, 63147465151281152, 0, 58),
        (-72944994771255425, 324442173194368, 0, 46),
        (-9151687194643544177, 8935513313018132576, 0, 44),
        (1139145856919536671, -3445129603621586112, 0, 42),
        (-36170474246533120, 36170474238144380, 1, 40),
        (3602893112585205631, 5260190954071541888, 0, 38),
        (-8086791878459465478, 5780948869245640196, 0, 36),
    )

    @classmethod
    def setUpClass(cls):
        cls.mw0 = model_weights_read_file(require_lm_fixture('rlm_fixture_simple_ec0'))
        cls.movers = np.array([r[0] for r in cls.ROWS], dtype=np.int64).astype(np.uint64)
        cls.opps = np.array([r[1] for r in cls.ROWS], dtype=np.int64).astype(np.uint64)
        cls.players = np.array([r[2] for r in cls.ROWS], dtype=np.uint8)
        cls.pos = make_position(cls.movers, cls.opps)
        cls.gps = make_game_position(cls.movers, cls.opps, cls.players)
        cls.ref = es_solve(cls.gps)
        cls.values, cls.best_moves = make_evaluation_function_with_move(cls.mw0)(cls.pos)

    def test_with_move_values_match_the_exact_integer(self):
        """The with-move ef's values are the exact endgame integers (the same anchor as the
        value-only form, and identical to the independent es_solve): adding the move changed
        nothing about the value."""
        for i, (g, row) in enumerate(zip(self.values, self.ROWS)):
            with self.subTest(lane=i):
                self.assertEqual(float(g), float(row[3]))
                self.assertEqual(float(g), float(self.ref.game_values[i]))

    def test_best_move_is_identical_to_the_exact_solver(self):
        """The with-move ef's best move is IDENTICAL to the independent exact solver's
        (es_solve): same es navigation, same tie-breaking, at the terminal depth."""
        for i in range(len(self.ROWS)):
            with self.subTest(lane=i):
                self.assertEqual(int(self.best_moves[i]), int(self.ref.best_moves[i]))

    def test_with_move_is_zero_node_cost(self):
        """The with-move ef and the value-only ef visit the EXACT same nodes (and return the
        same values and the same best move): the move is a zero-node-cost by-product."""
        plan = _es_plan_for(self.mw0)
        window = _es_window_for(self.mw0)
        flat = self.pos.ravel()
        vo, _, n_vo = _search_pool(flat, self.mw0, window, False, *plan)
        wm, bm, n_wm = _search_pool(flat, self.mw0, window, True, *plan)
        np.testing.assert_array_equal(vo, wm)
        np.testing.assert_array_equal(n_vo, n_wm)
        np.testing.assert_array_equal(bm, self.best_moves)


if __name__ == '__main__':
    unittest.main()
