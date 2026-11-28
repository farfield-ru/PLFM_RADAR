"""AERIS-10 visualization showcase: Qt Quick (Qt 6) presentation demo.

Shows every visualization type used by the project's GUIs and simulations
(range-Doppler heatmap with CFAR overlay, range waterfall, A-scope range
profile, Doppler spectrum, AGC strip charts, geo map with tracks and trails,
target table, status tiles, log, antenna pattern cuts and heatmap), plus a
classic rotating-sweep PPI scope.  It runs from the project's existing fake
data sources (see ``showcase.sources``).
"""

import sys
from pathlib import Path

# radar_protocol.py and the v7 package live in 9_3_GUI/
_GUI_DIR = str(Path(__file__).resolve().parents[1])
if _GUI_DIR not in sys.path:
    sys.path.insert(0, _GUI_DIR)
