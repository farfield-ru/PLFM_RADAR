#!/usr/bin/env python3
"""
AERIS-10 Visualization Showcase (Qt 6 / Qt Quick, GPU-rendered)
================================================================
A presentation demo that shows every visualization type in the project
plus a classic rotating-sweep PPI scope, fed by the existing fake data
sources (FT2232H mock stream, V65 demo simulator, real-data co-sim replay,
v7 target simulator).

Usage:
  python GUI_Showcase.py                     # windowed, DEMO frame source
  python GUI_Showcase.py --fullscreen --tour 15
  python GUI_Showcase.py --source replay --replay path/to/capture.npy
  python GUI_Showcase.py --api software      # VMs / remote desktops without a GPU
  python GUI_Showcase.py --stills out/       # export one PNG per scene and exit

Keys: <- / -> or PgUp / PgDn (presenter clickers), 1-8 jump, Space tour,
      M / D / R source, T add target, I texture smoothing, F fullscreen, Q quit.
"""

import sys

from showcase.app import main

if __name__ == "__main__":
    sys.exit(main())
