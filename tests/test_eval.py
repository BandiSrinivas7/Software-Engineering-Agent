
import pytest

from conftest import ROOT
from sweagent.eval import baseline_hidden_fails, oracle_factory, run_eval, summarize

TASKS = sorted((ROOT / "benchmarks" / "tasks").iterdir())


@pytest.mark.parametrize("task", TASKS, ids=lambda p: p.name)
def test_task_is_valid_baseline_fails_hidden(task):
    assert baseline_hidden_fails(task), "hidden tests must fail on the buggy repo"


def test_oracle_resolves_every_task(tmp_path):
    results = run_eval(ROOT / "benchmarks" / "tasks", oracle_factory, tmp_path)
    assert len(results) == len(TASKS) >= 4
    assert all(r.resolved for r in results), summarize(results)
    assert "100%" in summarize(results)
