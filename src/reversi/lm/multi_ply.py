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
"""

from typing import Callable

import numpy as np
import numpy.typing as npt
from pydantic import ConfigDict, validate_call

from reversi.board import PositionArray
from reversi.lm.model_weights import ModelWeights
from reversi.lm.multi_ply_ef import make_evaluation_function as _make_alphabeta
from reversi.lm.multi_ply_es import make_evaluation_function as _make_es
from reversi.lm.multi_ply_minimax import make_evaluation_function as _make_minimax

__all__ = ['make_evaluation_function', 'STRATEGIES', 'DEFAULT_STRATEGY']

# The strategy name -> the per-strategy factory (each returns the strict-array `ef`).
STRATEGIES: dict = {
    'es': _make_es,
    'alphabeta': _make_alphabeta,
    'minimax': _make_minimax,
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
