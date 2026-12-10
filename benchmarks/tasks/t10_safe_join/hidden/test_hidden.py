import os

import pytest

from web.paths import safe_join


def test_symlink_escape_rejected(tmp_path):
    base = tmp_path / "files"
    outside = tmp_path / "outside"
    base.mkdir()
    outside.mkdir()
    (outside / "secret.txt").write_text("x")
    os.symlink(outside, base / "link")
    with pytest.raises(ValueError):
        safe_join(str(base), "link/secret.txt")


def test_absolute_path_to_prefix_sibling_rejected(tmp_path):
    base = tmp_path / "files"
    evil = tmp_path / "files-evil"
    base.mkdir()
    evil.mkdir()
    with pytest.raises(ValueError):
        safe_join(str(base), str(evil / "x"))


def test_base_itself_allowed(tmp_path):
    base = tmp_path / "files"
    base.mkdir()
    assert safe_join(str(base), ".") == os.path.realpath(base)


def test_nested_ok(tmp_path):
    base = tmp_path / "files"
    (base / "a").mkdir(parents=True)
    assert safe_join(str(base), "a/b.txt") == os.path.realpath(base / "a" / "b.txt")
