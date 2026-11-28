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
the 'es' (the default), the 'alphabeta', and the 'minimax'. All three are the EXACT same
minimax (the wide root window of the pruned variants contains the EF value range, so the
pruning and the move ordering change only the node counts, never the value) and return
BIT-IDENTICAL f32 values. Verified at depth 4 (the fast scale) over a seeded collision-free
playout set, plus the dispatcher contract (the strategy set, the es default, the unknown-name
ValueError).
"""

import unittest

import numpy as np

from reversi.lm.model_weights import model_weights_read_file
from reversi.lm.multi_ply import (DEFAULT_STRATEGY, STRATEGIES, make_evaluation_function)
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


if __name__ == '__main__':
    unittest.main()
