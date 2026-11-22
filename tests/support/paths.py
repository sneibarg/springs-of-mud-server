"""Repository paths independent of a test module's directory depth."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_ROOT = REPO_ROOT / "src"
COLLECTIONS_ROOT = REPO_ROOT / "resources" / "collections"
