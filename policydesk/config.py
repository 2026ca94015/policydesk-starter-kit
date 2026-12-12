"""Load config.toml into a simple nested dictionary, with paths resolved from the kit folder."""
from pathlib import Path

try:
    import tomllib                      # Python 3.11 and later
except ModuleNotFoundError:
    try:
        import tomli as tomllib         # Python 3.9 and 3.10 (installed by requirements.txt)
    except ModuleNotFoundError:
        tomllib = None

ROOT = Path(__file__).resolve().parent.parent


def load(path=None):
    path = Path(path) if path else ROOT / "config.toml"
    if tomllib is None:
        raise SystemExit("On Python 3.9 or 3.10, PolicyDesk needs the 'tomli' package. Activate your virtual environment and run:\n"
                         "    pip install -r requirements.txt")
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    cfg["_root"] = ROOT
    return cfg


def resolve(cfg, rel):
    p = Path(rel)
    return p if p.is_absolute() else cfg["_root"] / p
