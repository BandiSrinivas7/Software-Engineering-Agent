import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def demo_repo(tmp_path):
    dest = tmp_path / "repo"
    shutil.copytree(ROOT / "examples" / "demo" / "repo", dest)
    return dest


@pytest.fixture
def ws(tmp_path):
    from sweagent.sandbox import Workspace

    root = tmp_path / "ws"
    root.mkdir()
    return Workspace(root)
