"""Where this factory works. One place to change; settings/workspace.txt holds the folder."""
import os, pathlib, sys
sys.dont_write_bytecode = True
F = pathlib.Path(__file__).resolve().parents[1]
W = pathlib.Path(os.environ.get("DF_WORKSPACE") or (F / "settings/workspace.txt").read_text().strip())
RUN = W / "run"
