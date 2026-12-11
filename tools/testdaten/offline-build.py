# Aufruf im Repo-Ordner:
#   uv run python tools/testdaten/offline-build.py build --council nr --legislature 52
# Rohdaten vorher nach data/raw/parl_ws/ entpacken (rohdaten.tar.gz der leg-Releases).
# Baut die Legislatur 52 offline aus vorhandenen Rohdaten (Release rohdaten.tar.gz), ohne API:
# Sessionsliste aus den gespeicherten session.json, Snapshots immer wiederverwenden.
import glob
import json
import sys

from pipeline import build, cli
from pipeline.sources import parl_ws


def list_sessions(legislature):
    seen = {}
    for f in glob.glob("data/raw/parl_ws/*/session_*/*/session.json"):
        s = json.load(open(f))["payload"]
        seen[s["id"]] = s
    return sorted(
        (s for s in seen.values() if s["legislature"] >= legislature), key=lambda s: s["start"]
    )


def snapshot_for(council, session, refresh=False):
    try:
        return parl_ws.latest_snapshot(council, session["id"])
    except RuntimeError:
        return None


parl_ws.list_sessions = list_sessions
build.snapshot_for = snapshot_for
sys.argv = ["monitor", *sys.argv[1:]]
cli.main()
