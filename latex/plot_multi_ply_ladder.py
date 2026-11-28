#!/usr/bin/env python3
#
# plot_multi_ply_ladder.py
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
plot_multi_ply_ladder.py — regenerate the section-19.6 figures (the multi-ply EF depth ladder, es
strategy). Book-figure utility, kept with the book (next to tex2txt.py).

Reads the ladder data from figures/fig320_multi_ply_data.csv (columns: depth, rmse, time_s) and writes
  figures/fig320_multi_ply_rmse.png   (RMSE vs search depth)
  figures/fig320_multi_ply_time.png   (wall time vs search depth, log scale)

To regenerate with new data: overwrite the CSV, then run, from the repo root
    python3 latex/plot_multi_ply_ladder.py
Paths resolve relative to this file, so it also works when run from latex/.
"""
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
FIGDIR = os.path.join(HERE, 'figures')
DATA = os.path.join(FIGDIR, 'fig320_multi_ply_data.csv')
RMSE_PNG = os.path.join(FIGDIR, 'fig320_multi_ply_rmse.png')
TIME_PNG = os.path.join(FIGDIR, 'fig320_multi_ply_time.png')

# --- read the ladder data ---------------------------------------------------
depth, rmse, time_s = [], [], []
with open(DATA) as fh:
    next(fh)  # header: depth,rmse,time_s
    for line in fh:
        line = line.strip()
        if not line:
            continue
        d, r, t = line.split(',')
        depth.append(int(d))
        rmse.append(float(r))
        time_s.append(float(t))

MARKER = 's'        # square, as in the reference plot
MCOLOR = 'black'    # black (yellow was illegible)
MSIZE = 6.5
FIGSIZE = (7.0, 3.94)
DPI = 150


def _style_ax(ax):
    ax.set_xticks(list(range(0, 15, 2)))
    ax.set_xlim(-0.35, 14.35)
    ax.grid(True, color='lightgray', linewidth=0.7)
    ax.set_axisbelow(True)


# --- Figure 1: RMSE vs search depth -----------------------------------------
fig, ax = plt.subplots(figsize=FIGSIZE, dpi=DPI)
ax.plot(depth, rmse, marker=MARKER, markersize=MSIZE, color=MCOLOR, linestyle='none')
_style_ax(ax)
ax.set_yticks(range(0, 9))
ax.set_ylim(0.0, 8.0)
ax.set_xlabel('Search Depth')
ax.set_ylabel('RMSE (Y)')
ax.set_title('Model 0153 - Depth 0 equal to EC=20')
fig.suptitle('Multi-ply Evaluation Function - RMSE')
fig.tight_layout(rect=(0, 0, 1, 0.94))
fig.savefig(RMSE_PNG)
plt.close(fig)

# --- Figure 2: wall time vs search depth (log scale) ------------------------
fig, ax = plt.subplots(figsize=FIGSIZE, dpi=DPI)
ax.plot(depth, time_s, marker=MARKER, markersize=MSIZE, color=MCOLOR, linestyle='none')
ax.set_yscale('log')
_style_ax(ax)
ax.set_ylim(0.03, 20000.0)
ax.set_yticks([0.1, 1, 10, 100, 1000])
ax.get_yaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
ax.set_xlabel('Search Depth')
ax.set_ylabel('Wall Time (s, log scale)')
ax.set_title('Model 0153 - 2000 positions, es strategy')
fig.suptitle('Multi-ply Evaluation Function - Wall Time')
fig.tight_layout(rect=(0, 0, 1, 0.94))
fig.savefig(TIME_PNG)
plt.close(fig)

print('wrote', os.path.relpath(RMSE_PNG, HERE))
print('wrote', os.path.relpath(TIME_PNG, HERE))
