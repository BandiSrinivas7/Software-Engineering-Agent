from conf.loader import load


def test_defaults_used():
    assert load({}, {})["db"]["port"] == 5432


def test_env_beats_file():
    assert load({"debug": False}, {"debug": True})["debug"] is True
