"""Command-line interface for Abdul."""

from __future__ import annotations

import argparse
import json
import sys

from abdul import __version__
from abdul.agent import Agent
from abdul.config import load_settings
from abdul.evolution.loop import run_evolution
from abdul.llm.factory import build_llm


def cmd_chat(args: argparse.Namespace) -> int:
    agent = Agent()
    session = args.session
    print(f"Abdul {__version__}  |  {agent.llm.provider}:{agent.llm.model}  |  session={session}")
    print("Type /quit to exit, /memory to list facts, /tick for reminders.\n")
    if args.message:
        result = agent.chat(" ".join(args.message), session_id=session)
        print(result.reply)
        return 0
    while True:
        try:
            text = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not text:
            continue
        if text in {"/quit", "/exit", "quit", "exit"}:
            return 0
        if text == "/memory":
            for fact in agent.memory.recall("", limit=20):
                print(f"- {fact.get('key') or ''} {fact['value']}")
            continue
        if text == "/tick":
            print(json.dumps(agent.tick(), indent=2))
            continue
        result = agent.chat(text, session_id=session)
        print(f"abdul> {result.reply}\n")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from abdul.server import run

    settings = load_settings()
    if args.host:
        settings.host = args.host
    if args.port:
        settings.port = args.port
    print(f"Abdul UI: http://{settings.host}:{settings.port}")
    run()
    return 0


def cmd_doctor(_: argparse.Namespace) -> int:
    settings = load_settings()
    llm = build_llm(settings)
    health = llm.health()
    report = {
        "version": __version__,
        "provider": settings.provider,
        "model": settings.model,
        "paid_enabled": {
            "openai": settings.paid_openai.enabled,
            "grok": settings.paid_grok.enabled,
            "anthropic": settings.paid_anthropic.enabled,
        },
        "llm": health,
        "auto_merge": settings.evolution.auto_merge,
        "data_dir": str(settings.data_dir),
    }
    print(json.dumps(report, indent=2))
    if settings.provider in {"openai", "grok", "anthropic"}:
        print("Paid provider selected. Core usage does not require this.", file=sys.stderr)
    return 0 if health.get("ok") else 1


def cmd_evolve(args: argparse.Namespace) -> int:
    result = run_evolution(dry_run=not args.apply, apply_local=args.apply)
    print(json.dumps(result, indent=2, default=str))
    return 0 if result.get("status") in {"dry_run_ok", "no_changes", "merged", "pr_opened", "applied_local", "committed_local"} else 1


def cmd_memory(args: argparse.Namespace) -> int:
    agent = Agent()
    if args.remember:
        print(json.dumps(agent.memory.remember(args.remember, key=args.key), indent=2))
        return 0
    print(json.dumps(agent.memory.recall(args.query or "", limit=50), indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="abdul", description="Local-first personal AI assistant")
    parser.add_argument("--version", action="version", version=f"abdul {__version__}")
    sub = parser.add_subparsers(dest="command")

    chat = sub.add_parser("chat", help="Start an interactive chat")
    chat.add_argument("message", nargs="*", help="Optional one-shot message")
    chat.add_argument("--session", default="default")
    chat.set_defaults(func=cmd_chat)

    serve = sub.add_parser("serve", help="Start the local web UI")
    serve.add_argument("--host", default=None)
    serve.add_argument("--port", type=int, default=None)
    serve.set_defaults(func=cmd_serve)

    doctor = sub.add_parser("doctor", help="Check model and config health")
    doctor.set_defaults(func=cmd_doctor)

    evolve = sub.add_parser("evolve", help="Run a self-improvement cycle")
    evolve.add_argument("--dry-run", action="store_true", default=True, help="Test a change and revert it (default)")
    evolve.add_argument("--apply", action="store_true", help="Keep a passing change and open a GitHub PR")
    evolve.set_defaults(func=cmd_evolve)

    memory = sub.add_parser("memory", help="Inspect or write persistent memory")
    memory.add_argument("--query", default="")
    memory.add_argument("--remember", default="")
    memory.add_argument("--key", default=None)
    memory.set_defaults(func=cmd_memory)
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        args = parser.parse_args(["chat", *(argv or [])])
    raise SystemExit(args.func(args))
