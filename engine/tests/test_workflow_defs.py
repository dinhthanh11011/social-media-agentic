import pytest

from sma import paths
from sma.workflow.defs import WorkflowError, WorkflowRepo, parse_yaml, topo_order

TYPES = {"demo.sleep", "demo.fail"}


def demo_text():
    return (paths.workflows_dir() / "demo.yaml").read_text()


def test_parse_demo():
    wf = parse_yaml(demo_text(), TYPES)
    assert wf.name == "demo"
    assert [s.id for s in wf.steps] == ["prepare", "think", "render", "notes", "finish"]
    assert wf.steps[1].gate is True
    assert wf.steps[2].slot == "renders"


def test_topo_order():
    order = topo_order(parse_yaml(demo_text(), TYPES))
    assert order.index("prepare") < order.index("think") < order.index("render") < order.index("finish")


Y = """
name: x
steps:
  - {id: a, type: demo.sleep, needs: [b]}
  - {id: b, type: demo.sleep, needs: [a]}
"""


def test_cycle_rejected():
    with pytest.raises(WorkflowError, match="cycle"):
        parse_yaml(Y, TYPES)


def test_unknown_need_rejected():
    with pytest.raises(WorkflowError, match="zzz"):
        parse_yaml("name: x\nsteps:\n  - {id: a, type: demo.sleep, needs: [zzz]}\n", TYPES)


def test_unknown_type_rejected():
    with pytest.raises(WorkflowError, match="nope"):
        parse_yaml("name: x\nsteps:\n  - {id: a, type: nope}\n", TYPES)


def test_duplicate_id_rejected():
    with pytest.raises(WorkflowError, match="duplicate"):
        parse_yaml("name: x\nsteps:\n  - {id: a, type: demo.sleep}\n  - {id: a, type: demo.sleep}\n", TYPES)


def test_save_bumps_version(conn):
    repo = WorkflowRepo(conn)
    _, v1 = repo.save(demo_text(), TYPES)
    _, v2 = repo.save(demo_text().replace("seconds: 1", "seconds: 2"), TYPES)
    assert (v1, v2) == (1, 2)
    row_id, wf = repo.current("demo")
    assert wf.steps[-1].params["seconds"] == 2
    assert repo.get(row_id).name == "demo"
    assert repo.list()[0]["version"] == 2


def test_disabled_step_kept_in_order():
    wf = parse_yaml(demo_text().replace("  - id: notes\n", "  - id: notes\n    enabled: false\n"), TYPES)
    notes = next(s for s in wf.steps if s.id == "notes")
    assert notes.enabled is False and len(wf.steps) == 5


def test_seed_from_dir_only_when_changed(conn):
    repo = WorkflowRepo(conn)
    repo.seed_from_dir(paths.workflows_dir(), TYPES)
    repo.seed_from_dir(paths.workflows_dir(), TYPES)
    assert repo.list()[0]["version"] == 1


def test_seed_does_not_override_user_edit(conn):
    repo = WorkflowRepo(conn)
    repo.seed_from_dir(paths.workflows_dir(), TYPES)
    repo.save(demo_text().replace("seconds: 1", "seconds: 9"), TYPES)
    repo.seed_from_dir(paths.workflows_dir(), TYPES)
    _, wf = repo.current("demo")
    assert wf.steps[-1].params["seconds"] == 9


def test_seed_skips_invalid_file(conn, tmp_path):
    (tmp_path / "bad.yaml").write_text("name: bad\nsteps:\n  - {id: a, type: unknown.type}\n")
    (tmp_path / "ok.yaml").write_text("name: ok\nsteps:\n  - {id: a, type: demo.sleep}\n")
    repo = WorkflowRepo(conn)
    repo.seed_from_dir(tmp_path, TYPES)
    assert [w["name"] for w in repo.list()] == ["ok"]
