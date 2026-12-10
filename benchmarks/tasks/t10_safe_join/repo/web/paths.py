import os


def safe_join(base: str, user_path: str) -> str:
    """Join `user_path` onto `base`, refusing anything that escapes `base`."""
    target = os.path.abspath(os.path.join(base, user_path))
    if not target.startswith(os.path.abspath(base)):
        raise ValueError("path escapes base directory")
    return target
