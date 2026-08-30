"""Bundle the modular application into one Streamlit-in-Snowflake entry point.

Snowflake Workspaces can deploy a single staged Python file. This deterministic build
artifact keeps the repository source modular while avoiding a manual multi-file upload.
"""

from __future__ import annotations

import argparse
from pathlib import Path

BOOTSTRAP = """from __future__ import annotations

import importlib.abc
import importlib.util
import sys

_BUNDLED_MODULES = {modules!r}


class _BundledModuleLoader(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    _census_agent_bundle_loader = True

    def find_spec(self, fullname, path=None, target=None):
        if fullname not in _BUNDLED_MODULES:
            return None
        return importlib.util.spec_from_loader(
            fullname,
            self,
            is_package=fullname == "census_agent",
        )

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        if module.__name__ == "census_agent":
            module.__path__ = []
        exec(compile(_BUNDLED_MODULES[module.__name__], module.__name__, "exec"), module.__dict__)


# Replace the prior rerun's loader rather than growing sys.meta_path indefinitely.
sys.meta_path[:] = [
    finder
    for finder in sys.meta_path
    if not getattr(finder, "_census_agent_bundle_loader", False)
]
sys.meta_path.insert(0, _BundledModuleLoader())

# Streamlit reruns reuse the Python interpreter. Purge previously imported bundled modules so
# every Run uses the code embedded in this artifact instead of a stale sys.modules entry.
for module_name in tuple(sys.modules):
    if module_name == "census_agent" or module_name.startswith("census_agent."):
        sys.modules.pop(module_name, None)

"""


def build(project_root: Path) -> str:
    package_root = project_root / "src" / "census_agent"
    modules: dict[str, str] = {}
    for path in sorted(package_root.glob("*.py")):
        module_name = "census_agent" if path.name == "__init__.py" else f"census_agent.{path.stem}"
        modules[module_name] = path.read_text(encoding="utf-8")

    app_source = (project_root / "app" / "streamlit_app.py").read_text(encoding="utf-8")
    app_source = app_source.replace("from __future__ import annotations\n", "", 1)
    return BOOTSTRAP.format(modules=modules) + app_source


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("app/bundle.py"))
    args = parser.parse_args()
    project_root = Path(__file__).resolve().parent.parent
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(build(project_root), encoding="utf-8")


if __name__ == "__main__":
    main()
