"""Main CLI application for DocShort AI.

Usage:
    docshort init <name> [--path <dir>] [--json]
    docshort project info [--path <dir>] [--json]
    docshort asset import <uri> [--path <dir>] [--target <dir>] [--json]
    docshort asset list [--path <dir>] [--type <type>] [--status <status>] [--json]
    docshort asset info <id> [--path <dir>] [--json]
    docshort asset validate [<id>] [--path <dir>] [--json]
    docshort asset export <id> <dest> [--path <dir>] [--json]
    docshort asset remove <id> [--path <dir>] [--delete-file] [--json]
    docshort asset discover [--path <dir>] [--auto-register] [--json]
    docshort timeline info [--path <dir>] [--json]
    docshort timeline validate [--path <dir>] [--json]
    docshort timeline export [--path <dir>] [--json]
    docshort timeline stats [--path <dir>] [--json]
    docshort doctor [--path <dir>] [--strict] [--json]
    docshort generate --prompt <text> [--path <dir>] [--duration <sec>]
        [--style <style>] [--audience <aud>] [--tone <tone>] [--lang <code>] [--json]
    docshort version
"""

from __future__ import annotations

import argparse
import contextlib
from importlib.metadata import version as _pkg_version

from docshort.cli.commands.asset import (
    cmd_discover,
    cmd_export,
    cmd_import,
    cmd_list,
    cmd_remove,
    cmd_validate,
)
from docshort.cli.commands.asset import (
    cmd_info as cmd_asset_info,
)
from docshort.cli.commands.generate import cmd_generate
from docshort.cli.commands.project import cmd_doctor, cmd_info, cmd_init
from docshort.cli.commands.timeline import (
    cmd_export as cmd_timeline_export,
)
from docshort.cli.commands.timeline import (
    cmd_info as cmd_timeline_info,
)
from docshort.cli.commands.timeline import (
    cmd_stats as cmd_timeline_stats,
)
from docshort.cli.commands.timeline import (
    cmd_validate as cmd_timeline_validate,
)
from docshort.config.manager import ConfigManager
from docshort.logging.manager import setup_logging

SUCCESS = 0
ERROR = 1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="docshort",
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

    # asset
    asset_parser = sub.add_parser("asset", help="Asset management operations")
    asset_sub = asset_parser.add_subparsers(dest="subcommand", required=True)

    # asset import
    import_cmd = asset_sub.add_parser("import", help="Import an external file into the project")
    import_cmd.add_argument("uri", help="Source URI or file path to import")
    import_cmd.add_argument("--path", help="Project root directory (default: cwd)")
    import_cmd.add_argument("--target", help="Subdirectory within assets/ (e.g. stock/images)")
    import_cmd.add_argument("--json", action="store_true", help="Output in JSON format")

    # asset list
    list_cmd = asset_sub.add_parser("list", help="List registered assets")
    list_cmd.add_argument("--path", help="Project root directory (default: cwd)")
    list_cmd.add_argument(
        "--type",
        dest="asset_type",
        help="Filter by type (image, video, audio, ...)",
    )
    list_cmd.add_argument("--status", help="Filter by status (ready, in_use, archived, ...)")
    list_cmd.add_argument("--json", action="store_true", help="Output in JSON format")

    # asset info
    ainfo_cmd = asset_sub.add_parser("info", help="Show detailed information for an asset")
    ainfo_cmd.add_argument("asset_id", help="Asset UUID")
    ainfo_cmd.add_argument("--path", help="Project root directory (default: cwd)")
    ainfo_cmd.add_argument("--json", action="store_true", help="Output in JSON format")

    # asset validate
    validate_cmd = asset_sub.add_parser("validate", help="Validate asset integrity")
    validate_cmd.add_argument("asset_id", nargs="?", help="Asset UUID (omit to validate all)")
    validate_cmd.add_argument("--path", help="Project root directory (default: cwd)")
    validate_cmd.add_argument("--json", action="store_true", help="Output in JSON format")

    # asset export
    export_cmd = asset_sub.add_parser("export", help="Export an asset to an external path")
    export_cmd.add_argument("asset_id", help="Asset UUID")
    export_cmd.add_argument("destination", help="Absolute output path")
    export_cmd.add_argument("--path", help="Project root directory (default: cwd)")
    export_cmd.add_argument("--json", action="store_true", help="Output in JSON format")

    # asset remove
    remove_cmd = asset_sub.add_parser("remove", help="Remove an asset from the project")
    remove_cmd.add_argument("asset_id", help="Asset UUID")
    remove_cmd.add_argument("--path", help="Project root directory (default: cwd)")
    remove_cmd.add_argument(
        "--delete-file",
        action="store_true",
        help="Also delete the file from disk",
    )
    remove_cmd.add_argument("--json", action="store_true", help="Output in JSON format")

    # asset discover
    discover_cmd = asset_sub.add_parser("discover", help="Scan for unregistered files")
    discover_cmd.add_argument("--path", help="Project root directory (default: cwd)")
    discover_cmd.add_argument(
        "--auto-register",
        action="store_true",
        help="Auto-register discovered files",
    )
    discover_cmd.add_argument("--json", action="store_true", help="Output in JSON format")

    # timeline
    timeline_parser = sub.add_parser("timeline", help="Timeline operations")
    timeline_sub = timeline_parser.add_subparsers(dest="subcommand", required=True)

    tl_info = timeline_sub.add_parser("info", help="Show timeline metadata summary")
    tl_info.add_argument("--path", help="Project root directory (default: cwd)")
    tl_info.add_argument("--json", action="store_true", help="Output in JSON format")

    tl_validate = timeline_sub.add_parser("validate", help="Validate timeline structure")
    tl_validate.add_argument("--path", help="Project root directory (default: cwd)")
    tl_validate.add_argument("--json", action="store_true", help="Output in JSON format")

    tl_export = timeline_sub.add_parser("export", help="Export timeline as AITL JSON")
    tl_export.add_argument("--path", help="Project root directory (default: cwd)")
    tl_export.add_argument("--json", action="store_true", help="Output in JSON format")

    tl_stats = timeline_sub.add_parser("stats", help="Show timeline statistics")
    tl_stats.add_argument("--path", help="Project root directory (default: cwd)")
    tl_stats.add_argument("--json", action="store_true", help="Output in JSON format")

    # doctor
    doctor_parser = sub.add_parser("doctor", help="Validate project structural integrity")
    doctor_parser.add_argument("--path", help="Project root directory (default: cwd)")
    doctor_parser.add_argument("--strict", action="store_true", help="Verify asset checksums")
    doctor_parser.add_argument("--json", action="store_true", help="Output in JSON format")

    # generate
    gen_parser = sub.add_parser("generate", help="Execute the full AI generation pipeline")
    gen_parser.add_argument("--prompt", required=True, help="Topic or prompt for video generation")
    gen_parser.add_argument("--path", help="Project root directory (default: cwd)")
    gen_parser.add_argument(
        "--duration",
        type=float,
        help="Target duration in seconds (overrides config)",
    )
    gen_parser.add_argument("--style", help="Script style (e.g. documentary, cinematic)")
    gen_parser.add_argument("--audience", help="Target audience (e.g. general, technical)")
    gen_parser.add_argument("--tone", help="Narrative tone (overrides config default)")
    gen_parser.add_argument("--lang", default="en", help="ISO 639-1 language code (default: en)")
    gen_parser.add_argument("--json", action="store_true", help="Output in JSON format")

    # version
    sub.add_parser("version", help="Show DocShort version")

    return parser


def main() -> int:
    """Entry point for the CLI."""
    with contextlib.suppress(Exception):
        _init_logging()

    parser = _build_parser()
    args = parser.parse_args()

    if args.command == "generate":
        return cmd_generate(
            path=args.path,
            prompt=args.prompt,
            duration=args.duration,
            style=args.style,
            audience=args.audience,
            tone=args.tone,
            language=args.lang,
            json_output=args.json,
        )

    if args.command == "version":
        ver = _pkg_version("docshort")
        print(f"DocShort AI v{ver}")
        return SUCCESS

    if args.command == "init":
        return cmd_init(name=args.name, path=args.path, json_output=args.json)

    if args.command == "project" and args.subcommand == "info":
        return cmd_info(path=args.path, json_output=args.json)

    if args.command == "asset":
        return _dispatch_asset(args)

    if args.command == "timeline":
        return _dispatch_timeline(args)

    if args.command == "doctor":
        return cmd_doctor(path=args.path, strict=args.strict, json_output=args.json)

    parser.print_help()
    return ERROR


def _dispatch_asset(args: argparse.Namespace) -> int:
    """Route asset subcommands to the appropriate function."""
    sub = args.subcommand

    if sub == "import":
        return cmd_import(
            uri=args.uri,
            path=args.path,
            target_dir=args.target,
            json_output=args.json,
        )
    if sub == "list":
        return cmd_list(
            path=args.path,
            asset_type=getattr(args, "asset_type", None),
            status=args.status,
            json_output=args.json,
        )
    if sub == "info":
        return cmd_asset_info(
            asset_id=args.asset_id,
            path=args.path,
            json_output=args.json,
        )
    if sub == "validate":
        return cmd_validate(
            asset_id=args.asset_id,
            path=args.path,
            json_output=args.json,
        )
    if sub == "export":
        return cmd_export(
            asset_id=args.asset_id,
            destination=args.destination,
            path=args.path,
            json_output=args.json,
        )
    if sub == "remove":
        return cmd_remove(
            asset_id=args.asset_id,
            path=args.path,
            delete_file=args.delete_file,
            json_output=args.json,
        )
    if sub == "discover":
        return cmd_discover(
            path=args.path,
            auto_register=args.auto_register,
            json_output=args.json,
        )

    return ERROR


def _dispatch_timeline(args: argparse.Namespace) -> int:
    """Route timeline subcommands to the appropriate function."""
    sub = args.subcommand

    if sub == "info":
        return cmd_timeline_info(
            path=args.path,
            json_output=args.json,
        )
    if sub == "validate":
        return cmd_timeline_validate(
            path=args.path,
            json_output=args.json,
        )
    if sub == "export":
        return cmd_timeline_export(
            path=args.path,
            json_output=args.json,
        )
    if sub == "stats":
        return cmd_timeline_stats(
            path=args.path,
            json_output=args.json,
        )

    return ERROR


def _init_logging() -> None:
    try:
        cm = ConfigManager()
        cfg = cm.load()
        setup_logging(cfg)
    except Exception:
        pass
