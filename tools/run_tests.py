"""Run explicitly selected unittest modules in separate, bounded processes."""

import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def run_module(module, timeout):
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join((str(ROOT), str(ROOT / "src")))
    with tempfile.TemporaryDirectory(prefix="som-unittest-") as directory:
        report = Path(directory) / "result.json"
        try:
            process = subprocess.run(
                [sys.executable, "-m", "tests.support.run_module", module, str(report)],
                cwd=ROOT, env=environment, capture_output=True, text=True, timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return {"module": module, "passed": False, "reason": "timeout", "tests": 0}
        if not report.exists():
            return {"module": module, "passed": False, "reason": "worker_error", "tests": 0,
                    "log": process.stdout + process.stderr}
        result = json.loads(report.read_text(encoding="utf-8"))
        result["passed"] = result["passed"] and process.returncode == 0
        if not result["passed"]:
            result["log"] = process.stdout + process.stderr
        return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("modules", nargs="*", help="Canonical tests.* module names.")
    parser.add_argument("--full", action="store_true", help="Explicitly run the entire active suite.")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--output", type=Path, help="Write a JSON result summary.")
    args = parser.parse_args(argv)
    if args.jobs < 1 or args.timeout <= 0:
        parser.error("--jobs and --timeout must be positive")
    if bool(args.modules) == args.full:
        parser.error("supply module names or --full")
    modules = args.modules
    if args.full:
        modules = [".".join(p.relative_to(ROOT).with_suffix("").parts)
                   for p in sorted((ROOT / "tests").rglob("test_*.py"))]
    modules = list(dict.fromkeys(modules))
    for module in modules:
        if not module.startswith("tests.") or not all(part.isidentifier() for part in module.split(".")):
            parser.error(f"invalid test module: {module}")
        path = ROOT.joinpath(*module.split(".")).with_suffix(".py")
        if not path.is_file() or not path.name.startswith("test_"):
            parser.error(f"not an executable test module: {module}")
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for result in pool.map(lambda module: run_module(module, args.timeout), modules):
            results.append(result)
            print(f"{'PASS' if result['passed'] else 'FAIL'} {result['module']} ({result['tests']} tests)", flush=True)
            if result.get("log"):
                print(result["log"], flush=True)
    if args.output:
        args.output.write_text(json.dumps(results, indent=2), encoding="utf-8")
    passed = sum(result["passed"] for result in results)
    print(f"{passed}/{len(results)} modules passed; {sum(r['tests'] for r in results)} tests run.")
    return int(passed != len(results))


if __name__ == "__main__":
    raise SystemExit(main())
