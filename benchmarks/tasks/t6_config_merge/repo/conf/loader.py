from conf.merge import merge

DEFAULTS = {"db": {"host": "localhost", "port": 5432}, "debug": False}


def load(file_cfg: dict, env_cfg: dict) -> dict:
    """Precedence (highest first): env, file, defaults."""
    return merge(merge(env_cfg, file_cfg), DEFAULTS)
