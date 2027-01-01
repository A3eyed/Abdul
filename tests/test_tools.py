from pathlib import Path

from abdul.tools.code import run_python, run_shell
from abdul.tools.files import FileTools
from abdul.tools.registry import build_registry


def test_file_sandbox(tmp_settings):
    files = FileTools([tmp_settings.workspace])
    written = files.write_file("notes.txt", "hello abdul")
    assert written["ok"] is True
    read = files.read_file("notes.txt")
    assert read["content"] == "hello abdul"
    listed = files.list_dir(".")
    assert any(e["name"] == "notes.txt" for e in listed["entries"])
    try:
        files.read_file("/etc/passwd")
        assert False, "should reject paths outside workspace"
    except PermissionError:
        pass


def test_run_python_and_shell(tmp_settings):
    py = run_python("print(2+2)", cwd=str(tmp_settings.workspace))
    assert py["returncode"] == 0
    assert "4" in py["stdout"]
    sh = run_shell("echo hello", cwd=str(tmp_settings.workspace), enabled=True)
    assert "hello" in sh["stdout"]
    blocked = run_shell("rm -rf /", enabled=True)
    assert "blocked" in blocked["error"]


def test_memory_tools(tmp_settings, memory):
    registry = build_registry(tmp_settings, memory)
    stored = registry.call("remember", {"value": "likes tea", "key": "drink"})
    assert stored["value"] == "likes tea"
    recalled = registry.call("recall", {"query": "tea"})
    assert recalled["facts"]
    Path(tmp_settings.workspace / "x.txt").write_text("abc", encoding="utf-8")
    listed = registry.call("list_dir", {"path": str(tmp_settings.workspace)})
    assert listed["entries"]
