from abdul.cli import build_parser


def test_parser_commands():
    parser = build_parser()
    args = parser.parse_args(["doctor"])
    assert args.command == "doctor"
    chat = parser.parse_args(["chat", "hello"])
    assert chat.message == ["hello"]
    evolve = parser.parse_args(["evolve", "--dry-run"])
    assert evolve.command == "evolve"
