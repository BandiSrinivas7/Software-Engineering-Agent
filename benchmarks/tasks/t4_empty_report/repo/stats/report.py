from stats.core import mean


def summarize(values: list[float]) -> dict:
    """Summary used by the dashboard."""
    return {"count": len(values), "mean": mean(values)}
