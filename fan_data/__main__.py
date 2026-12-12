"""Local JSON interface. Run python -m fan_data --help from the repository root."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from .importer import UploadError, import_csv
from .panel import build_panel
from .store import AudienceStore, NotFoundError


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m fan_data", description="Build synthetic audiences from UTF-8 fan CSVs."
    )
    parser.add_argument("--database", type=Path, default=Path("fan-data.db"))
    parser.add_argument("--workspace", help="Trusted local workspace ID")
    parser.add_argument("--organizer", help="Organizer ID for the permission record")
    actions = parser.add_subparsers(dest="action", required=True)
    demo = actions.add_parser("demo", help="Use only the two bundled samples, without storage")
    upload = actions.add_parser("upload", help="Import a CSV and return its report")
    upload.add_argument("file", type=Path)
    for action, help_text in (
        ("show", "Check an upload's report and permission"),
        ("grant", "Confirm permission to use this upload for audience generation"),
        ("delete", "Remove an upload and all panels that used it"),
    ):
        actions.add_parser(action, help=help_text).add_argument("upload_id")
    generate = actions.add_parser("generate", help="Use one or more permitted uploads")
    generate.add_argument("upload_ids", nargs="+")
    panel = actions.add_parser("panel", help="Read a saved panel")
    panel.add_argument("panel_id")
    for command in (demo, generate):
        command.add_argument("--seed", type=int, default=42)
    for command in (demo, generate, panel):
        command.add_argument("--summary", action="store_true", help="Omit the persona list")
    args = parser.parse_args()
    if args.action != "demo" and not (args.workspace and args.organizer):
        parser.error("Pass --workspace and --organizer before the command.")
    return args


def _demo(seed: int) -> dict:
    samples = Path(__file__).parent / "samples"
    messages = []
    for filename in ("comments.csv", "livestream_chat.csv"):
        messages.extend(import_csv((samples / filename).read_bytes()).messages)
    return {"panel": build_panel(messages, seed=seed)}


def _run(args: argparse.Namespace) -> dict:
    if args.action == "demo":
        return _demo(args.seed)
    with AudienceStore(
        args.database, workspace_id=args.workspace, organizer_id=args.organizer
    ) as store:
        match args.action:
            case "upload":
                return store.upload(args.file.read_bytes())
            case "show":
                return store.get_upload(args.upload_id)
            case "grant":
                return store.grant_permission(args.upload_id)
            case "generate":
                return store.generate(args.upload_ids, seed=args.seed)
            case "panel":
                return store.get_panel(args.panel_id)
            case "delete":
                return store.delete_upload(args.upload_id)
    raise ValueError("Unknown command.")


def main() -> int:
    args = _arguments()
    try:
        result = _run(args)
    except UploadError as exc:
        print(json.dumps({"error": str(exc), **(exc.report or {})}), file=sys.stderr)
        return 1
    except (ValueError, NotFoundError, PermissionError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    except (OSError, sqlite3.Error):
        message = "Check the CSV and database paths and access."
        print(json.dumps({"error": message}), file=sys.stderr)
        return 1
    if getattr(args, "summary", False):
        del result["panel"]["personas"]
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
