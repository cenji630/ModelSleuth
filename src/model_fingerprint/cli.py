"""Small, independent commands; private artifacts are explicit inputs/outputs."""

import argparse
import getpass
import json
import sys
from pathlib import Path

from . import __version__
from .api import ApiClient
from .calibration import calibrate, load_head
from .collection import collect, load_references
from .config import load_config, load_suite, public_config
from .detection import detect
from .evaluation import evaluate
from .extraction import extract_answer
from .model import Bank
from .storage import FingerprintError, digest, read_json, write_json


def _log(value):
    print(json.dumps(value, ensure_ascii=False), file=sys.stderr, flush=True)


def _print(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def _files(patterns):
    import glob

    paths = []
    for pattern in patterns:
        matched = sorted(glob.glob(pattern))
        if not matched:
            raise FingerprintError("No files match: " + pattern)
        paths.extend(matched)
    if len(set(Path(p).resolve() for p in paths)) != len(paths):
        raise FingerprintError("Reference paths overlap or repeat.")
    return paths


def _network_options(parser):
    parser.add_argument(
        "--config", required=True, help="JSON config; exact endpoint, protocol and wire model"
    )
    parser.add_argument(
        "--key-stdin", action="store_true", help="Read a hidden key; otherwise use configured env var"
    )
    parser.add_argument("--workers", type=int, default=3, help="Concurrent requests (default3)")
    parser.add_argument(
        "--retries", type=int, default=2, help="Additional retries per slot, including format failures"
    )
    parser.add_argument(
        "--interval", type=float, default=1.0, help="Shared minimum start interval in seconds"
    )
    parser.add_argument(
        "--timeout", type=float, default=180.0, help="HTTP timeout; use stream:true for slow gateways"
    )
    parser.add_argument(
        "--resume", action="store_true", help="Reuse valid slots; exact config/suite/model required"
    )


def parser():
    ap = argparse.ArgumentParser(
        prog="sleuth", description="ModelSleuth — output-only fingerprints with your private probes"
    )
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("validate", help="Validate a suite and/or API config offline")
    p.add_argument("--suite")
    p.add_argument("--config")
    p = sub.add_parser("extract", help="Extract one complete ordered answer from raw text")
    p.add_argument("--suite", required=True)
    p.add_argument("--probe", required=True)
    p.add_argument("--text-file", required=True)
    p = sub.add_parser("collect", help="Collect/resume one model into one reference JSON")
    _network_options(p)
    p.add_argument("--suite", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--repeats", type=int, default=8)
    p.add_argument(
        "--dataset", default="reference", help="Use a different ID, e.g. test-2026, for held-out tests"
    )
    p = sub.add_parser("train", help="Fit a bank using only your references")
    p.add_argument("--suite", required=True)
    p.add_argument("--refs", nargs="+", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--strength", type=float, default=16.0)
    p = sub.add_parser("detect", help="Run all bank probes once against a target API")
    _network_options(p)
    p.add_argument("--bank", required=True)
    p.add_argument("--name", default="target")
    p.add_argument("--output-dir", required=True)
    p.add_argument("--calibration")
    p = sub.add_parser("score", help="Score saved raw answers offline; zero API calls")
    p.add_argument("--bank", required=True)
    p.add_argument("--answers", required=True)
    p.add_argument("--output")
    p.add_argument("--calibration")
    p = sub.add_parser("evaluate", help="Evaluate labeled held-out reference-format files")
    p.add_argument("--bank", required=True)
    p.add_argument("--tests", nargs="+", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--calibration")
    p = sub.add_parser("calibrate", help="Nested reference-only calibration; zero API calls")
    p.add_argument("--bank", required=True)
    p.add_argument("--refs", nargs="+", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--folds", type=int, default=4)
    p = sub.add_parser("demo", help="Offline synthetic end-to-end walkthrough; no keys required")
    p.add_argument("--suite", default="examples/suite.json")
    p.add_argument("--output-dir", required=True)
    return ap


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "validate":
            if not args.suite and not args.config:
                raise FingerprintError("Supply --suite and/or --config.")
            result = {}
            if args.suite:
                suite = load_suite(args.suite)
                result["suite"] = {"sha256": suite["sha256"], "probes": len(suite["probes"])}
            if args.config:
                config = load_config(args.config)
                result["config"] = {
                    "protocol": config["protocol"],
                    "model": config["model"],
                    "sha256": digest(public_config(config)),
                }
            _print(result)
        elif args.command == "extract":
            suite = load_suite(args.suite)
            probe = next((p for p in suite["probes"] if p["id"] == args.probe), None)
            if probe is None:
                raise FingerprintError("Unknown probe ID: " + args.probe)
            answer = extract_answer(Path(args.text_file).read_text(encoding="utf-8"), probe)
            _print({"ranking": answer.indices, "method": answer.method, "text": answer.text})
        elif args.command in {"collect", "detect"}:
            config = load_config(args.config)
            bank = Bank.load(args.bank) if args.command == "detect" else None
            suite = bank.suite if bank else load_suite(args.suite)
            head = load_head(args.calibration, bank) if bank and args.calibration else None
            key = getpass.getpass("API key (hidden): ") if args.key_stdin else None
            client = ApiClient(config, key=key, timeout=args.timeout)
            options = {
                "workers": args.workers,
                "retries": args.retries,
                "interval": args.interval,
                "resume": args.resume,
                "progress": _log,
            }
            try:
                if bank:
                    result = detect(client, bank, args.output_dir, name=args.name, head=head, **options)
                    _print(result["result"])
                    return 0 if result["collection"]["complete"] else 2
                result = collect(
                    client,
                    suite,
                    args.name,
                    args.output_dir,
                    repeats=args.repeats,
                    dataset=args.dataset,
                    **options,
                )
                _print(result)
                return 0 if result["complete"] else 2
            finally:
                client.close()
        elif args.command == "train":
            suite = load_suite(args.suite)
            sources = _files(args.refs)
            rows = load_references(sources, suite)
            bank = Bank.fit(rows, suite, strength=args.strength)
            bank.metadata["source_sha256"] = {str(p): digest(read_json(p)) for p in sources}
            bank.save(args.output)
            _print(
                {
                    "bank": args.output,
                    "models": bank.models,
                    "questions": len(suite["probes"]),
                    "samples_per_question": bank.metadata["samples_per_question"],
                }
            )
        elif args.command in {"score", "evaluate"}:
            from .calibration import apply_head

            bank = Bank.load(args.bank)
            head = load_head(args.calibration, bank) if args.calibration else None
            if args.command == "score":
                document = read_json(args.answers)
                answers = document.get("answers", document)
                result = bank.predict(answers)
                if head:
                    result = apply_head(bank, result, head)
                if args.output:
                    write_json(args.output, result)
                _print(result)
            else:
                result = evaluate(bank, load_references(_files(args.tests), bank.suite), head=head)
                write_json(args.output, result)
                _print(
                    {
                        k: result[k]
                        for k in [
                            "metrics",
                            "single_question",
                            "tested_labels",
                            "untested_labels",
                            "incomplete_episodes",
                        ]
                    }
                )
        elif args.command == "calibrate":
            bank = Bank.load(args.bank)
            root = Path(args.output_dir)
            if root.exists():
                raise FingerprintError("Calibration output directory exists; choose a new path.")
            rows = load_references(_files(args.refs), bank.suite)
            head, report = calibrate(bank, rows, folds=args.folds, progress=_log)
            write_json(root / "calibration.json", head)
            write_json(root / "report.json", report)
            _print(
                {
                    "calibration": str(root / "calibration.json"),
                    "gate_passed": head["gate_passed"],
                    "beta": head["beta"],
                    "raw": report["raw"],
                    "nested": report["nested"],
                }
            )
            return 0 if head["gate_passed"] else 2
        elif args.command == "demo":
            from .demo import run_demo

            _print(run_demo(args.suite, args.output_dir))
        return 0
    except (FingerprintError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print(
            "Interrupted. Completed collection slots were checkpointed; rerun with --resume.", file=sys.stderr
        )
        return 130
