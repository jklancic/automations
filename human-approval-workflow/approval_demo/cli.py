"""Interactive human gate; a missing/non-interactive decision is never approval."""

import argparse
import sys
from pathlib import Path

from .workflow import OUTPUT_ROOT, run_review


def main(argv: list[str] | None = None, *, output_root: Path = OUTPUT_ROOT) -> int:
    parser = argparse.ArgumentParser(description="Synthetic public API PR review with an explicit human approval gate.")
    parser.add_argument("pull_request", type=Path, help="One synthetic UTF-8 .json PR snapshot")
    args = parser.parse_args(argv)

    def request_human_choice(packet: dict) -> str | None:
        if not sys.stdin.isatty():
            print("[HUMAN] No interactive reviewer is available; no decision will be supplied.")
            return None
        print(f"[HUMAN] Review as the designated {packet['required_reviewer_role']} (role is not authenticated).")
        print("[HUMAN] Choose exactly: approve, reject, request_changes")
        try:
            return input("Decision: ").strip()
        except EOFError:
            return None

    try:
        return run_review(args.pull_request, reviewer=request_human_choice,
                          output_root=output_root).exit_code
    except OSError:
        print("[RESULT] Technical failure: could not complete run artifacts; no saved-result guarantee.")
        return 1
