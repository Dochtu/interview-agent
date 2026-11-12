"""Summarize uvicorn timing events from stdin."""

import math
import re
import sys
from collections import defaultdict

EVENT = re.compile(
    r"interview_metric operation=(\S+) outcome=(\S+) duration_ms=(\d+(?:\.\d+)?)"
)


def main() -> None:
    durations = defaultdict(list)
    timeouts = defaultdict(int)
    for line in sys.stdin:
        match = EVENT.search(line)
        if match is None:
            continue
        operation, outcome, duration = match.groups()
        durations[operation].append(float(duration))
        timeouts[operation] += outcome == "timeout"

    print(f"{'operation':<24} {'count':>8} {'p95_ms':>10} {'timeout_rate':>13}")
    for operation, samples in sorted(durations.items()):
        ordered = sorted(samples)
        count = len(ordered)
        p95 = ordered[math.ceil(count * 0.95) - 1]
        print(f"{operation:<24} {count:>8} {p95:>10.1f} {timeouts[operation] / count:>12.1%}")


if __name__ == "__main__":
    main()
