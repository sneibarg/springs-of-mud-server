"""Load the repository's skill scripts under stable Python module names."""

import importlib.util
import sys
from types import ModuleType

from tests.support.paths import REPO_ROOT


def load_skill_tool(skill: str) -> ModuleType:
    if skill not in {"collection-query", "collection-modify"}:
        raise ValueError(f"Unknown collection skill: {skill}")
    stem = skill.replace("-", "_")
    name = f"som_{stem}"
    if name in sys.modules:
        return sys.modules[name]
    path = REPO_ROOT / ".codex" / "skills" / skill / "scripts" / f"{stem}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load collection skill script: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module
