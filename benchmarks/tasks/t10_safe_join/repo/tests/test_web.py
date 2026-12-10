import pytest

from web.paths import safe_join


def test_normal_file(tmp_path):
    base = tmp_path / "files"
    base.mkdir()
    assert safe_join(str(base), "a.txt") == str(base / "a.txt")


def test_dotdot_rejected(tmp_path):
    base = tmp_path / "files"
    base.mkdir()
    with pytest.raises(ValueError):
        safe_join(str(base), "../secret.txt")


def test_sibling_directory_with_same_prefix_rejected(tmp_path):
    base = tmp_path / "files"
    (tmp_path / "files-private").mkdir()
    base.mkdir()
    with pytest.raises(ValueError):
        safe_join(str(base), "../files-private/key.pem")
