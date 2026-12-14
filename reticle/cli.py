"""Command line entry point and explicit source/export pairing."""

import argparse
import json
import os
import sys
from pathlib import Path
from uuid import uuid4

from . import __version__
from .batch import compare_batch, exit_status, inspect_snapshot, open_regular, recheck_report
from .batch import compare_pair as compare_pair
from .batch import select_series as select_series
from .report import hide_labels, html_report, inventory_text, text_report

MAX_RECEIPT_BYTES = 4 * 1024 * 1024


def _receipt_json(report):
    """Stop before publishing any part of a receipt too large to recheck."""
    encoder = json.JSONEncoder(ensure_ascii=False, indent=2, allow_nan=False)
    remaining = MAX_RECEIPT_BYTES - 1  # terminal newline
    chunks = []
    for chunk in encoder.iterencode(report):
        remaining -= len(chunk.encode("utf-8"))
        if remaining < 0:
            raise ValueError(
                "JSON receipt exceeds the 4 MiB recheck limit. Split the batch into "
                "smaller manifests or use text or HTML for presentation."
            )
        chunks.append(chunk)
    chunks.append("\n")
    return "".join(chunks)


def _read_bytes(path, limit, label):
    with open_regular(path, limit, label) as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"{label} exceeds size limit")
    return raw


def _write_report(path, content):
    """Publish one complete report without replacing another writer's output."""
    stage = path.with_name(f".reticle-{uuid4().hex}.tmp")
    descriptor = None
    published = False
    try:
        descriptor = os.open(stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
        try:
            stream = os.fdopen(descriptor, "w", encoding="utf-8", newline="\n")
        except BaseException:
            os.close(descriptor)
            raise
        with stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(stage, path)
        published = True
    finally:
        if descriptor is not None:
            try:
                stage.unlink()
            except OSError as error:
                outcome = f"Report saved at {path}" if published else "Report was not published"
                print(
                    f"reticle: {outcome}; staging cleanup failed at {stage}: {error}",
                    file=sys.stderr,
                )


def _load_json(raw):
    def unique(pairs):
        record = {}
        for key, value in pairs:
            if key in record:
                raise ValueError("Duplicate JSON field")
            record[key] = value
        return record

    try:
        return json.loads(raw, object_pairs_hook=unique)
    except RecursionError as error:
        raise ValueError("JSON nesting exceeds the supported depth") from error


def load_manifest(path):
    path = Path(path)
    pairs = _load_json(_read_bytes(path, 1024 * 1024, "Manifest").decode("utf-8"))
    if not isinstance(pairs, list) or not 1 <= len(pairs) <= 100:
        raise ValueError("Manifest must contain 1–100 source/export pairs")
    result = []
    for index, pair in enumerate(pairs):
        if not isinstance(pair, dict) or set(pair) - {
            "source",
            "export",
            "source_series",
            "export_series",
        }:
            raise ValueError(f"Manifest pair {index} has unknown fields or is not an object")
        if any(not isinstance(pair.get(k), str) or not pair[k] for k in ("source", "export")):
            raise ValueError(f"Manifest pair {index} needs source and export paths")
        if any(
            type(pair[k]) is not int or pair[k] < 0
            for k in ("source_series", "export_series")
            if k in pair
        ):
            raise ValueError(f"Manifest pair {index} needs nonnegative integer series indices")
        result.append(
            {
                **pair,
                "source": path.parent / pair["source"],
                "export": path.parent / pair["export"],
                "display_source": pair["source"],
                "display_export": pair["export"],
            }
        )
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="reticle",
        description="Compare microscopy TIFF calibration metadata, not pixel equality or physical accuracy.",
        epilog="Exit 0: verified agreement; 1: calibration/dimension difference or required value missing; 2: input or mapping could not be checked. JSON receipts contain absolute input paths. Recheck only trusted reports.",
    )
    parser.add_argument("source", nargs="?", help="Source TIFF")
    parser.add_argument("export", nargs="?", help="Export TIFF")
    parser.add_argument("--source-series", type=int, help="Zero-based source series index")
    parser.add_argument("--export-series", type=int, help="Zero-based export series index")
    parser.add_argument(
        "--manifest", help="JSON array of explicit source/export pairs; paths relative to manifest"
    )
    parser.add_argument("--format", choices=("text", "json", "html"), default="text")
    parser.add_argument(
        "--output", type=Path, help="Create a new report file; existing files are never overwritten"
    )
    parser.add_argument(
        "--recheck",
        type=Path,
        help="Reinspect paths in a trusted JSON receipt; retain its aggregate exit status",
    )
    parser.add_argument(
        "--list-series",
        type=Path,
        metavar="FILE",
        help="List series indices, dimensions, spacing and mapping checks in text or JSON",
    )
    parser.add_argument(
        "--hide-labels",
        action="store_true",
        help="Omit input paths, series names, identifiers and diagnostic details in text/HTML",
    )
    parser.add_argument(
        "--progress", action="store_true", help="Show pair-level progress on stderr"
    )
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    try:
        comparing = (
            args.source
            or args.export
            or args.manifest
            or args.source_series is not None
            or args.export_series is not None
            or args.progress
            or args.hide_labels
        )
        if args.recheck:
            if comparing or args.list_series or args.output or args.format != "text":
                parser.error("--recheck cannot be combined with other inputs or output options")
            receipt_bytes = _read_bytes(args.recheck, MAX_RECEIPT_BYTES, "Receipt")
            report = _load_json(receipt_bytes)
            recheck_report(report)
            status = exit_status(report)
            print(f"Receipt matches current inputs and policy; aggregate exit {status}.")
            return status
        if args.hide_labels and args.format == "json":
            parser.error(
                "JSON receipts require original identities. Use --hide-labels with text or HTML."
            )
        if args.list_series:
            if comparing or args.format == "html":
                parser.error(
                    "--list-series takes one file with --format text or json, and optional --output"
                )
            pairs = []
        elif args.manifest:
            if (
                args.source
                or args.export
                or args.source_series is not None
                or args.export_series is not None
            ):
                parser.error(
                    "--manifest cannot be combined with a positional pair or series options"
                )
            pairs = load_manifest(args.manifest)
        else:
            if not args.source or not args.export:
                parser.error("provide source and export paths, or --manifest")
            pairs = [
                {
                    "source": args.source,
                    "export": args.export,
                    "source_series": args.source_series,
                    "export_series": args.export_series,
                }
            ]
        # Preflight destinations before doing any analysis. Exclusive creation below
        # also handles a destination that appears after this check.
        inputs = [Path(pair[key]).resolve() for pair in pairs for key in ("source", "export")]
        if args.manifest:
            inputs.append(Path(args.manifest).resolve())
        if args.list_series:
            inputs.append(args.list_series.resolve())
        if args.output and args.output.resolve() in inputs:
            raise ValueError("Output cannot be an input path")
        if args.output and (args.output.exists() or args.output.is_symlink()):
            raise ValueError("Output already exists; choose a new report path")

        def progress(index, total, status):
            message = (
                "inspecting"
                if status is None
                else ("agreement", "differences", "unverified")[status]
            )
            print(f"reticle: pair {index}/{total}: {message}", file=sys.stderr, flush=True)

        if args.list_series:
            report, identity = inspect_snapshot(args.list_series)
            # The parser sees a temporary file. Report the original basename instead.
            report["basename"] = args.list_series.name
            report["sha256"] = identity["sha256"]
            status = 0 if all(s["verified_mapping"] for s in report["series"]) else 2
            render = inventory_text
        else:
            report = compare_batch(pairs, progress=progress if args.progress else None)
            status = exit_status(report)
            if args.hide_labels:
                report = hide_labels(report)
            render = html_report if args.format == "html" else text_report

        if args.format == "json" and not args.list_series:
            content = _receipt_json(report)
        elif args.format == "json":
            content = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        else:
            content = render(report)
        if args.output:
            _write_report(args.output, content)
            print(f"Report written: {args.output}; aggregate exit {status}.", file=sys.stderr)
        else:
            sys.stdout.write(content)
        return status
    except (ValueError, OSError) as error:
        print(f"reticle: {error}", file=sys.stderr)
        return 2
