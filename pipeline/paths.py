from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"
CLEAN = DATA / "clean"
METRICS = DATA / "metrics"
DB = DATA / "monitor.duckdb"
CONFIG = ROOT / "config"
WEB_DATA = ROOT / "web" / "public" / "data" / "sessions"
