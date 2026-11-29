"""Bounded sequential regression runs; saves actual output and failures."""

from datetime import datetime, timezone
import json
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
FOLDER = Path(__file__).resolve().parent / "evidence" / "tests"


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir",help="save fresh results without replacing historical logs")
    args=parser.parse_args()
    folder=Path(args.output_dir) if args.output_dir else FOLDER/("run-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    folder.mkdir(parents=True, exist_ok=True)
    results = []
    for challenge in ("challenge5", "challenge4", "challenge3"):
        # Faulthandler gives useful thread stacks for a stalled preexisting test.
        code = ("import faulthandler,unittest; faulthandler.dump_traceback_later(60,repeat=True); "
                f"s=unittest.defaultTestLoader.discover('challenges/{challenge}',pattern='test_*.py'); "
                "r=unittest.TextTestRunner(verbosity=2).run(s); raise SystemExit(not r.wasSuccessful())")
        argv = [sys.executable, "-c", code]
        try:
            # Existing C3/C4 contracts are checked on the preserved original
            # configuration; C5 includes explicit auto/chat/task routing tests.
            environment=dict(os.environ)
            if challenge != "challenge5":
                environment["DESK_AWS_ACCOUNT"]="original"
            process = subprocess.run(argv, cwd=ROOT, env=environment,capture_output=True, text=True, encoding="utf-8", timeout=180)
            result = dict(suite=challenge, exit_code=process.returncode, output=process.stdout + process.stderr)
        except subprocess.TimeoutExpired as exc:
            def decode(value):
                return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else value or ""
            result = dict(suite=challenge, exit_code=None, timeout_seconds=180, output=decode(exc.stdout) + decode(exc.stderr))
        results.append(result)
        (folder / f"{challenge}.txt").write_text(result["output"], encoding="utf-8")
        (folder / "summary.json").write_text(json.dumps(dict(completed_utc=datetime.now(timezone.utc).isoformat(), suites=results), indent=2) + "\n", encoding="utf-8")
        print(f"{challenge}: {'PASS' if result['exit_code'] == 0 else 'FAIL/TIMEOUT'}", flush=True)
    return int(any(r["exit_code"] != 0 for r in results))


if __name__ == "__main__":
    raise SystemExit(main())
