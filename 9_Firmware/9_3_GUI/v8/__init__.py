"""AERIS-10 radar console V8: Qt Quick (Qt 6) operator interface.

Front end for the same backend as V7: ``radar_protocol`` (USB packets and
commands), ``v7.workers`` (acquisition, host DSP, GPS, target simulator),
``v7.replay`` and ``v7.software_fpga``.  Every view (PPI scope, range-Doppler
map, waterfall, A-scope, map, AGC strip charts, register editor, antenna
pattern, diagnostics) is drawn by the Qt Quick scene graph on the GPU.
"""

import sys
from pathlib import Path

# radar_protocol.py and the v7 package live in 9_3_GUI/
_GUI_DIR = str(Path(__file__).resolve().parents[1])
if _GUI_DIR not in sys.path:
    sys.path.insert(0, _GUI_DIR)
