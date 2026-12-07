# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

AERIS-10 is an open-source 10.5 GHz pulse-LFM phased-array radar. The repo mixes hardware (KiCad/Eagle schematics, Gerbers, BOMs, EM simulations, datasheets in folders `1_`–`8_`) with three software layers under `9_Firmware/`, all of which must agree on a shared host↔FPGA↔MCU contract:

| Layer | Path | Language |
|---|---|---|
| FPGA signal processing | `9_Firmware/9_2_FPGA/` | Verilog-2001 (Xilinx Artix-7) |
| MCU system management | `9_Firmware/9_1_Microcontroller/` | C/C++ (STM32F746) |
| Host GUI / tools | `9_Firmware/9_3_GUI/` | Python 3.12 |
| Antenna mount (stepper rotator) | `9_Firmware/9_4_Mount/` | Arduino C++ (ESP32) |
| Cross-layer contract tests | `9_Firmware/tests/cross_layer/` | Python + iverilog + C++ |

Hardware design files are CERN-OHL-P; software/firmware is MIT.

## Commands

CI (`.github/workflows/`) runs four jobs; all must pass. CONTRIBUTING.md requires running the full suite locally before committing AI-assisted changes.

```bash
# Python lint (whole repo) + GUI tests  — run from repo root
uv sync --group dev
uv run ruff check .
uv run pytest 9_Firmware/9_3_GUI/test_GUI_V65_Tk.py 9_Firmware/9_3_GUI/test_v7.py -v
QT_QPA_PLATFORM=offscreen uv run python -m unittest discover -s 9_Firmware/9_3_GUI -p test_v8.py   # V8 console (not in CI yet)
uv run pytest 9_Firmware/9_3_GUI/test_v7.py -k <name>          # single test

# FPGA regression (iverilog) — Phase 0 lint, then phases 1–4 of testbenches
cd 9_Firmware/9_2_FPGA && bash run_regression.sh               # add --quick to skip long system/golden TBs

# Single FPGA testbench (from 9_Firmware/9_2_FPGA; list the RTL deps exactly as run_regression.sh does)
iverilog -g2001 -DSIMULATION -o tb/tb_cfar.vvp tb/tb_cfar_ca.v cfar_ca.v && vvp tb/tb_cfar.vvp

# MCU host-side unit tests (plain C/C++ with mock HAL; no hardware, no framework)
cd 9_Firmware/9_1_Microcontroller/tests && make clean && make test
make test_bug4        # single test (aliases: test_bugN, test_agc, test_gps, test_gap3_*)

# Cross-layer contract tests (needs iverilog and c++) — from repo root
uv run pytest 9_Firmware/tests/cross_layer/test_cross_layer_contract.py -v

git diff --check
```

FPGA synthesis uses Vivado in batch mode with per-target TCL scripts, e.g. `vivado -mode batch -source scripts/50t/build_50t.tcl` from `9_Firmware/9_2_FPGA`. Formal checks live in `9_2_FPGA/formal/*.sby` (SymbiYosys, z3).

Package installs must be prefixed with `sfw` (e.g. `sfw uv pip install <pkg>`) per CONTRIBUTING.md; never run bare pip/npm/cargo installs.

## Architecture

### Single source of truth: `radar_system_top.v`
The FPGA top (`9_2_FPGA/radar_system_top.v`) defines host command opcodes, register bit widths, reset defaults, valid ranges, and USB status/data packet layouts. Python (`9_3_GUI/radar_protocol.py`) and STM32 code (`RadarSettings.cpp`, GPIO init in `main.cpp`) must follow it. `tests/cross_layer/contract_parser.py` regex-parses all three layers (plus XDC pin constraints) and the tests check them against each other and against independent ground truth in three tiers: static parsing, iverilog cosim of `tb_cross_layer_ft2232h.v` with Python parsing of the captured bytes, and a compiled C++ settings-parser stub. Any opcode/packet/field change has to be made in all layers together, or these tests fail.

USB protocol (see `radar_protocol.py` header): 11-byte data packets `0xAA…0x55`, status packets `0xBB` + 6×32-bit + `0x55`, 4-byte host commands `{opcode, addr, value_hi, value_lo}`.

### FPGA signal chain
ADC (AD9484, 400 MHz) → `ddc_400m` (NCO → CIC → FIR) → `matched_filter_multi_segment` / `matched_filter_processing_chain` (FFT-based pulse compression with chirp reference `.mem` files) → `range_bin_decimator` → `mti_canceller` → `doppler_processor` (dual 16-pt FFT, `xfft_16`/`fft_engine`) → `cfar_ca` → USB. TX side: `radar_transmitter` / `plfm_chirp_controller` → `dac_interface_single`. `radar_mode_controller` sequences chirps; `rx_gain_control` is the FPGA part of a hybrid AGC loop spanning FPGA, STM32 (`ADAR1000_AGC.cpp`) and GUI.

Board targets are thin wrapper tops plus matching XDC files in `constraints/` (see `constraints/README.md`): `radar_system_top_50t.v` (production XC7A50T, FT2232H), `radar_system_top` directly for the 200T dev board, and `*_te0712_dev.v` / `*_te0713*_dev.v` for Trenz boards. The `USB_MODE` parameter chooses FT601 (0) or FT2232H (1, the default) via a `generate` block.

Simulation uses `-DSIMULATION`: `tb/ad9484_interface_400m_stub.v` replaces the real ADC interface, which uses Xilinx primitives iverilog can't compile, and `adc_clk_mmcm.v` becomes a passthrough. When adding a module, add it to the `PROD_RTL`, `RECEIVER_RTL` or `SYSTEM_RTL` arrays in `run_regression.sh`.

### Bit-accurate models and golden data
- `tb/cosim/fpga_model.py` is an integer-exact Python model of the RTL chain. `gen_*_golden.py` scripts produce the committed `.hex`/`.csv` golden vectors that cosim testbenches compare against.
- `tb/cosim/real_data/golden_reference.py` plus the committed hex files (real ADI CN0566 captures) back the "exact match" real-data tests, which catch architectural changes that self-generated goldens miss.
- `9_3_GUI/v7/software_fpga.py` imports `golden_reference.py` directly, so the GUI can run a software replica of the FPGA in place of hardware.

### MCU firmware
`9_1_3_C_Cpp_Code/main.cpp` is the application: power sequencing, setup of the AD9523-1 clock generator, ADF4382 synthesizers and ADAR1000 beamformers, PA Idq/Vg closed-loop calibration over ADS7830/DAC5578, thermal and emergency-stop handling, and GPS/IMU. Device drivers are in `9_1_1_C_Cpp_Libraries/`. The tests in `tests/` compile real driver sources against headers in `tests/shims/`, which are included first so they override the real STM32/no-OS headers, and link against `stm32_hal_mock.c` / `ad_driver_mock.c`. Tests are named after the bug or safety gap they lock in (`test_bugN_*`, `test_gap3_*`). To add a test, also add it to the right `TESTS_*` group in the Makefile.

### GUI
Active GUIs are `GUI_V65_Tk.py` (Tk bring-up dashboard), `GUI_V7_PyQt.py` (PyQt6; logic in the `v7/` package: `hardware`, `processing`, `workers`, `replay`, `software_fpga`, `agc_sim`, `map_widget`) and `GUI_V8_Quick.py` (Qt Quick operator console in `v8/`, QML in `v8/qml/`; it reuses the v7 backend, and its FPGA register table in `v8/registers.py` must track `radar_system_top.v`). V8 UI text is translated with Qt Linguist: mark strings with `qsTr()` in QML and `self.tr()` / `QCoreApplication.translate()` / `QT_TRANSLATE_NOOP()` in Python (aliased calls are invisible to lupdate), then follow the `pyside6-lupdate` → translate → `pyside6-lrelease` steps in `v8/i18n.py` and commit both `v8/translations/aeris10_ru.ts` and `.qm`; `test_v8.py` fails on untranslated or missing strings. All use `radar_protocol.py`, a pure-logic module with no GUI imports that is safe to import in tests. `9_3_GUI/aeris10_console.spec` packages V8 with PyInstaller (no cross-compiling); the `v8-windows.yml` workflow tests V8 on Windows and uploads the portable build. V6 and older are deprecated. Optional GUI dependencies are listed in `requirements_*.txt`, not in `pyproject.toml`.

### Antenna mount
`9_4_Mount/aeris_mount/` is an Arduino sketch for an ESP32 driving the antenna's stepper (FOC driver; STEP 14, DIR 13, ENABLE 15) via FastAccelStepper. V8's `v8/mount.py` streams the PPI beam azimuth to it over UDP (protocol in `9_4_Mount/README.md`; the firmware's message formats and `v8/mount.py` must agree). Build with `arduino-cli compile -b esp32:esp32:esp32 9_Firmware/9_4_Mount/aeris_mount`; WiFi credentials live in the git-ignored `secrets.h`.

## Conventions

- **Testbench pass/fail markers:** `run_regression.sh` counts lines that start with `[PASS…]` / `[FAIL…]`. Without them, a test passes only if its output contains "finish", "complete" or "done", and is reported UNKNOWN (counted as a failure) otherwise.
- **Testbench timing:** add a `#1` delay after `@(posedge clk)` before driving DUT inputs with blocking assignments.
- **Pre-fetch FIFO:** `wr_full` asserts after DEPTH+1 writes, not DEPTH.
- **Adversarial tests are required:** cover boundary values, unexpected sequences, and reset in the middle of an operation, not just the happy path.
- **No legacy compatibility shims** unless the maintainer asks for them.
- **Phase 0 lint** treats part-select-out-of-range and port-width mismatches as errors (they are errors in Vivado) and warns on `case` statements without `default`.
- **Ruff is strict** (`pyproject.toml`): `T20` (no `print`), `ERA` (no commented-out code), `ARG`, `BLE` and more. Test files are exempt from ARG, T20 and ERA. Line length is 100.
- **Generated-file locations:** simulation outputs go in `5_Simulations/generated/`, FPGA reports and dumps in `9_Firmware/9_2_FPGA/reports/` (both gitignored), published reports in `docs/`, and reusable TCL in `9_2_FPGA/scripts/`. Never leave generated artifacts in the repo root. `*.vvp`/`*.vcd` are gitignored.
- **Branching:** PRs target `develop`; `main` is for releases only.
