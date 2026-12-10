def format_report(rows: list[dict], fmt: str = "text") -> str:
    """Render rows (list of dicts with identical keys)."""
    if not rows:
        return ""
    keys = list(rows[0])
    if fmt == "text":
        return "\n".join(", ".join(f"{k}={r[k]}" for k in keys) for r in rows)
    raise ValueError(f"unsupported format: {fmt}")
