#!/usr/bin/env python3
"""
AERIS-10 Radar Console V8 (Qt 6 / Qt Quick, GPU-rendered)
=========================================================
Operator console for the AERIS-10 radar.  It reuses the V7 backend
(radar_protocol, v7.workers, v7.replay, v7.software_fpga) under a Qt Quick
front end in which every view is drawn on the GPU.

Sources: LIVE (FT2232H / FT601 hardware), MOCK (built-in packet generator),
REPLAY (co-sim directory, raw IQ .npy, HDF5 recordings through a software
FPGA) and SIM (offline demonstration with simulated targets).

Usage:
  python GUI_V8_Quick.py                       # choose a source, press START
  python GUI_V8_Quick.py --mode live           # connect to hardware at launch
  python GUI_V8_Quick.py --mode replay --replay capture.h5
  python GUI_V8_Quick.py --lang en             # English UI (default: saved choice, else Russian)
  python GUI_V8_Quick.py --api software        # VMs / remote desktops without a GPU
  python GUI_V8_Quick.py --snapshots out/      # export one PNG per view and exit

Keys: Ctrl+1..9 views, F5 start/stop, Ctrl+R record, Space replay play/pause,
      Left/Right replay step, Tab / Shift+Tab next/previous target,
      F11 full screen, Ctrl+Q quit.
"""

import sys

from v8.app import main

if __name__ == "__main__":
    sys.exit(main())
