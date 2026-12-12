"""Local JSON interface for the simulation workstream."""

import argparse
import json
import os
import sys
from pathlib import Path

from fan_data.panel import demo_panel

from . import Scenario, SimulationRun, fixture_run
from .evaluation import HOLDOUT, evaluate
from .providers import ChatProvider, ChoiceModel, ChoiceModelV2


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m simulation")
    actions = parser.add_subparsers(dest="action", required=True)
    demo = actions.add_parser("demo", help="Replay the fixed organizer example")
    run = actions.add_parser("run", help="Simulate an offer against a synthetic audience")
    run.add_argument("--headliner")
    run.add_argument("--concept")
    run.add_argument("--price-eur", type=float, required=True)
    check = actions.add_parser("evaluate", help="Compare offers against a held-out survey")
    check.add_argument("--survey", type=Path, default=HOLDOUT)
    for action in (run, check):
        action.add_argument("--panel", help="fan_data JSON file or - for stdin. Default: demo panel")
        action.add_argument("--provider", choices=("choice", "choice-v2", "chat"), default="choice")
        action.add_argument("--batch-size", type=int, default=25)
        action.add_argument("--retries", type=int, default=1)
    for action in (demo, run):
        action.add_argument("--details", action="store_true", help="Include responses and failed IDs")
    return parser.parse_args()


def _panel(path: str | None) -> dict:
    if path is None:
        return demo_panel()
    data = json.loads(sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("Supply fan_data JSON with a full synthetic panel.")
    return data.get("panel", data)


def _run(args: argparse.Namespace) -> dict:
    if args.action == "demo":
        run = fixture_run()
        run.execute()
    else:
        provider = ChoiceModel() if args.provider == "choice" else ChoiceModelV2() if args.provider == "choice-v2" else ChatProvider(
            os.getenv("HACKARTON_CHAT_URL", ""), os.getenv("HACKARTON_MODEL", ""),
            os.getenv("HACKARTON_API_KEY", ""),
        )
        panel = _panel(args.panel)
        if args.action == "evaluate":
            return evaluate(panel, provider, survey_path=args.survey,
                            batch_size=args.batch_size, retries=args.retries)
        scenario = Scenario(args.price_eur, args.headliner, args.concept)
        run = SimulationRun(panel, scenario, provider, batch_size=args.batch_size)
        run.execute(retries=args.retries)
    return run.report(details=args.details)


def main() -> int:
    args = _arguments()
    try:
        result = _run(args)
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError):
        print(json.dumps({"error": "Check the path and supply valid UTF-8 JSON."}), file=sys.stderr)
        return 1
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, allow_nan=False))
    return 1 if result.get("status") == "failed" else 0


if __name__ == "__main__":
    sys.exit(main())
