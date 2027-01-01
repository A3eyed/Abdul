from abdul.memory.store import MemoryStore


def test_memory_persists_across_store_instances(tmp_path):
    db = tmp_path / "abdul.sqlite"
    first = MemoryStore(db)
    first.add_message("s1", "user", "hello")
    first.add_message("s1", "assistant", "hi")
    first.remember("User lives in Nairobi", key="location")

    second = MemoryStore(db)
    messages = second.get_messages("s1")
    assert [m["content"] for m in messages] == ["hello", "hi"]
    facts = second.recall("Nairobi")
    assert facts
    assert "Nairobi" in facts[0]["value"]


def test_reminders_tick(memory: MemoryStore):
    memory.add_reminder("stretch")
    due = memory.due_reminders()
    assert due and due[0]["text"] == "stretch"
    assert memory.complete_reminder(due[0]["id"]) is True
    assert memory.due_reminders() == []
