from pathlib import Path

from abdul.evolution.loop import parse_proposal, run_evolution
from abdul.evolution.patch import apply_changes, is_allowed_path
from abdul.llm.mock import MockLLM
from abdul.paths import repo_root


def test_path_allowlist():
    assert is_allowed_path("README.md")
    assert is_allowed_path("abdul/agent.py")
    assert not is_allowed_path(".env")
    assert not is_allowed_path("../secret")
    assert not is_allowed_path("data/abdul.sqlite")


def test_apply_and_reject_too_many_files(tmp_path: Path):
    (tmp_path / "README.md").write_text("hello\n", encoding="utf-8")
    ok = apply_changes(
        tmp_path,
        [{"path": "README.md", "action": "search_replace", "old": "hello", "new": "hello world"}],
        max_files=5,
        max_lines=50,
    )
    assert ok["ok"] is True
    assert "hello world" in (tmp_path / "README.md").read_text(encoding="utf-8")


def test_parse_proposal():
    proposal = parse_proposal('```json\n{"summary": "x", "changes": []}\n```')
    assert proposal["summary"] == "x"


def test_evolution_dry_run_with_mock(tmp_settings, monkeypatch):
    root = repo_root()
    probe = root / "tests" / "evolve_probe.md"
    probe.write_text("probe\n", encoding="utf-8")
    original = probe.read_text(encoding="utf-8")
    llm = MockLLM(
        script=[
            (
                '{"summary": "Update evolve probe", "rationale": "prove the loop", '
                '"studied": ["tests/evolve_probe.md"], "changes": ['
                '{"path": "tests/evolve_probe.md", "action": "search_replace", "old": "probe", '
                '"new": "probe-evolved"}]}'
            )
        ]
    )
    monkeypatch.setenv("ABDUL_EVOLVE_SKIP_BASELINE", "1")
    monkeypatch.setenv("ABDUL_EVOLVE_SKIP_STUDY", "1")
    try:
        result = run_evolution(dry_run=True, settings=tmp_settings, llm=llm)
        assert result["status"] == "dry_run_ok"
        # Dry-run must restore the working tree.
        assert probe.read_text(encoding="utf-8") == original
        assert result.get("log_path")
        assert Path(result["log_path"]).exists()
    finally:
        if probe.exists():
            probe.unlink()
