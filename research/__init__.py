"""The offline checkout runner uses the repository's source package."""
from pathlib import Path
import sys

_source = str(Path(__file__).resolve().parents[1] / "src")
if _source not in sys.path:
    sys.path.insert(0, _source)
