from abdul.agent import Agent
from abdul.llm.mock import MockLLM


def test_agent_chat_and_session_memory(tmp_settings, memory):
    llm = MockLLM(script=['{"final": "Hello, I am Abdul."}', '{"final": "Welcome back."}'])
    agent = Agent(settings=tmp_settings, llm=llm, memory=memory)
    first = agent.chat("Hi", session_id="alpha")
    assert "Abdul" in first.reply
    second = agent.chat("I'm back", session_id="alpha")
    assert second.reply == "Welcome back."
    history = memory.get_messages("alpha")
    assert history[0]["content"] == "Hi"
    assert history[-1]["role"] == "assistant"


def test_agent_tool_loop(tmp_settings, memory):
    llm = MockLLM(
        script=[
            '{"tool": "run_python", "arguments": {"code": "print(21*2)"}}',
            '{"final": "The answer is 42."}',
        ]
    )
    agent = Agent(settings=tmp_settings, llm=llm, memory=memory)
    result = agent.chat("What is 21 times 2?", session_id="tools")
    assert result.reply == "The answer is 42."
    assert result.tool_trace
    assert result.tool_trace[0]["tool"] == "run_python"
    assert "42" in result.tool_trace[0]["result"]["stdout"]


def test_repeated_tool_calls_do_not_loop_forever(tmp_settings, memory):
    llm = MockLLM(
        script=[
            '{"tool": "remember", "arguments": {"value": "teal", "key": "color"}}',
            '{"tool": "remember", "arguments": {"value": "teal", "key": "color"}}',
            '{"final": "Saved teal."}',
        ]
    )
    agent = Agent(settings=tmp_settings, llm=llm, memory=memory)
    result = agent.chat("Remember that my favorite color is teal", session_id="loop")
    assert result.reply == "Saved teal."
    assert len(result.tool_trace) == 1


def test_remember_heuristic(tmp_settings, memory):
    llm = MockLLM(script=['{"final": "Got it."}'])
    agent = Agent(settings=tmp_settings, llm=llm, memory=memory)
    agent.chat("Remember that my name is Abdallah", session_id="mem")
    facts = memory.recall("Abdallah")
    assert facts
