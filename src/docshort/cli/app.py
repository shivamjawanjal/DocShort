"""Main CLI application for DocShort AI.

Usage:
    docushort init <name> [--path <dir>] [--json]
    docushort project info [--path <dir>] [--json]
    docushort doctor [--path <dir>] [--strict] [--json]
    docushort version
"""

from __future__ import annotations

import argparse
import contextlib
from importlib.metadata import version as _pkg_version

from docshort.cli.commands.project import cmd_doctor, cmd_info, cmd_init
from docshort.config.manager import ConfigManager
from docshort.logging.manager import setup_logging

SUCCESS = 0
ERROR = 1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="docushort",
        description="Generate documentary-style short videos from a single topic using AI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # init
    init_parser = sub.add_parser("init", help="Initialize a new DocShort project")
    init_parser.add_argument("name", help="Human-readable project name")
    init_parser.add_argument("--path", help="Target directory (default: <name> in cwd)")
    init_parser.add_argument("--json", action="store_true", help="Output in JSON format")

    # project info
    info_parser = sub.add_parser("project", help="Project operations")
    info_sub = info_parser.add_subparsers(dest="subcommand", required=True)
    info_cmd = info_sub.add_parser("info", help="Show project metadata summary")
    info_cmd.add_argument("--path", help="Project root directory (default: cwd)")
    info_cmd.add_argument("--json", action="store_true", help="Output in JSON format")

    # doctor
    doctor_parser = sub.add_parser("doctor", help="Validate project structural integrity")
    doctor_parser.add_argument("--path", help="Project root directory (default: cwd)")
    doctor_parser.add_argument("--strict", action="store_true", help="Verify asset checksums")
    doctor_parser.add_argument("--json", action="store_true", help="Output in JSON format")

    # version
    sub.add_parser("version", help="Show DocShort version")

    return parser


def main() -> int:
    """Entry point for the CLI."""
    with contextlib.suppress(Exception):
        _init_logging()

    parser = _build_parser()
    args = parser.parse_args()

    if args.command == "version":
        ver = _pkg_version("docshort")
        print(f"DocShort AI v{ver}")
        return SUCCESS

    if args.command == "init":
        return cmd_init(name=args.name, path=args.path, json_output=args.json)

    if args.command == "project" and args.subcommand == "info":
        return cmd_info(path=args.path, json_output=args.json)

    if args.command == "doctor":
        return cmd_doctor(path=args.path, strict=args.strict, json_output=args.json)

    parser.print_help()
    return ERROR


def _init_logging() -> None:
    try:
        cm = ConfigManager()
        cfg = cm.load()
        setup_logging(cfg)
    except Exception:
        pass
