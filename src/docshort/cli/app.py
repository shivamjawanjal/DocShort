"""Main CLI application for DocShort AI.

Usage:
    docushort generate --topic <str> [--duration <int>] [--tone <str>] [--config <path>] [--output <path>]
    docushort validate --input <path>
    docushort cache [clean|status|clear]
    docushort version
"""

import sys


def main() -> int:
    """Entry point for the CLI."""
    if len(sys.argv) < 2:
        print("Usage: docushort <command> [options]")
        print("Commands: generate, validate, cache, version")
        return 1

    command = sys.argv[1]
    if command == "version":
        from docshort import __version__
        print(f"DocShort AI v{__version__}")
        return 0

    print(f"Command not implemented yet: {command}")
    return 0
