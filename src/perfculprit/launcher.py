"""Starts one command and reports its cost.  Run with ``python -I -S``.

A child's ru_maxrss starts at the memory its parent had when it forked.  Starting commands from
this small process instead of from the main program keeps that floor low, and the floor itself is
reported so that values near it can be marked as not measurable.
"""

import json
import os
import subprocess
import sys
import time


def main() -> None:
    result_path, command = sys.argv[1], sys.argv[2:]
    with open("/proc/self/status") if os.path.exists("/proc/self/status") else open(os.devnull) as stream:
        floor = next((int(line.split()[1]) * 1024 for line in stream if line.startswith("VmHWM:")), 0)
    start = time.perf_counter_ns()
    try:
        child = subprocess.Popen(command)
    except OSError as exc:
        with open(result_path, "w", encoding="utf-8") as stream:
            json.dump({"error": f"cannot start {command[0]!r}: {exc.strerror}"}, stream)
        return
    wait_ns = run_ns = None
    if hasattr(os, "waitid"):
        os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
        try:  # the zombie's scheduler statistics are still readable before it is reaped
            with open(f"/proc/{child.pid}/schedstat") as stream:
                run_ns, wait_ns = (int(v) for v in stream.read().split()[:2])
        except (OSError, ValueError):
            pass
    _, status, usage = os.wait4(child.pid, 0)
    wall = time.perf_counter_ns() - start
    scale = 1 if sys.platform == "darwin" else 1024
    busy = (run_ns or 0) + (wait_ns or 0)
    with open(result_path, "w", encoding="utf-8") as stream:
        json.dump(
            {
                "wall_ns": wall,
                "cpu_ns": round((usage.ru_utime + usage.ru_stime) * 1e9),
                "rss_bytes": usage.ru_maxrss * scale,
                "rss_floor": floor,
                "wait_share": (wait_ns or 0) / busy if busy else None,
                "exit_code": os.waitstatus_to_exitcode(status),
            },
            stream,
        )


if __name__ == "__main__":
    main()
