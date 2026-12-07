# PyInstaller spec: portable build of the V8 console (GUI_V8_Quick.py).
#
# From 9_Firmware/9_3_GUI, on the target OS (PyInstaller does not cross-compile):
#     python -m pip install -r requirements_v8.txt "pyinstaller>=6.10"
#     pyinstaller --noconfirm aeris10_console.spec
#
# Output: dist/AERIS10-Console/ with AERIS10-Console(.exe). Copy or zip the whole folder;
# it runs without Python. CI builds the Windows one (.github/workflows/v8-windows.yml).
#
# The build has no console window: the log goes to
# %LOCALAPPDATA%\AERIS-10\Radar Console\console.log (~/.local/share/... on Linux).
#
# Build from an environment with only requirements_v8.txt (plus optional extras such as
# h5py): PyInstaller bundles whatever it finds importable, and the excludes below only
# drop packages known to be unused by V8.

from pathlib import Path
import shutil

NAME = "AERIS10-Console"
GUI = Path(SPECPATH)                          # 9_Firmware/9_3_GUI
FPGA = GUI.parent / "9_2_FPGA"
REAL_DATA = FPGA / "tb" / "cosim" / "real_data"

a = Analysis(
    [str(GUI / "GUI_V8_Quick.py")],
    # golden_reference.py (software FPGA for raw-IQ replay) lives in the FPGA tree
    pathex=[str(GUI), str(REAL_DATA)],
    datas=[
        (str(GUI / "v8" / "qml"), "v8/qml"),
        (str(GUI / "v8" / "translations" / "*.qm"), "v8/translations"),
    ],
    excludes=[
        "tkinter",       # GUI_V65_Tk is imported only for its DemoSimulator
        "matplotlib",    # V65/V7 plots
        "PySide6", "shiboken6",          # dev-only translation tools
        "PyQt6.QtWebEngineCore", "PyQt6.QtWebEngineWidgets", "PyQt6.QtWidgets",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=NAME,
    console=False,
    upx=False,           # UPX-packed Qt DLLs trigger antivirus false positives
)

coll = COLLECT(exe, a.binaries, a.datas, name=NAME, upx=False)

# FPGA data for REPLAY's default co-sim capture and the software FPGA. The code finds it
# as <GUI dir>/../9_2_FPGA; in the bundle the GUI dir is _internal/, so it goes next to
# the executable.
app = Path(DISTPATH) / NAME
shutil.copytree(REAL_DATA / "hex", app / "9_2_FPGA" / "tb" / "cosim" / "real_data" / "hex",
                dirs_exist_ok=True)
for mem in FPGA.glob("fft_twiddle_*.mem"):
    shutil.copy2(mem, app / "9_2_FPGA" / mem.name)
