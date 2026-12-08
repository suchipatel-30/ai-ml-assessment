"""Command line interface: ``python -m fileengine process data.csv``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from fileengine.bootstrap import build_processor
from fileengine.config.settings import get_settings
from fileengine.core.exceptions import FileEngineError
from fileengine.core.logging_setup import get_logger, setup_logging

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fileengine", description="Universal File Processing Engine"
    )
    parser.add_argument(
        "--env", choices=["dev", "staging", "prod"], help="override FILEENGINE_ENV"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    proc = sub.add_parser(
        "process", help="read, transform and export one or more files"
    )
    proc.add_argument("inputs", nargs="+", type=Path)
    proc.add_argument(
        "--output-dir", type=Path, help="override the configured output directory"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = get_settings(args.env)
        setup_logging(settings)
        log = get_logger("fileengine.cli")
        if args.output_dir:
            settings = settings.model_copy(update={"output_dir": args.output_dir})

        processor = build_processor(settings)
        failures = 0
        for path in args.inputs:
            try:
                result = processor.process(path)
                print(
                    f"OK      {path} -> {result.output_path} ({result.record_count} records)"
                )
            except FileEngineError as exc:
                failures += 1
                log.error(
                    "processing failed",
                    extra={
                        "input_file": str(path),
                        "error_code": exc.code,
                        "error_context": exc.context,
                    },
                )
                print(f"FAILED  {path}: [{exc.code}] {exc.message}", file=sys.stderr)
        return EXIT_FAILED if failures else EXIT_OK
    except FileEngineError as exc:
        print(f"error: [{exc.code}] {exc.message}", file=sys.stderr)
        return EXIT_USAGE
