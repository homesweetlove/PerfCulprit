"""Runs inside the measured interpreter: one process per sample, standard library only.

Reads a JSON request on stdin and writes a JSON result to the path named in the request, so the
workload may print whatever it likes.  This file must not import anything from ``perfculprit``: it is
started with the project's interpreter, where the package need not be installed.
"""

import sys

# The interpreter puts this file's directory first on sys.path; names like ``config`` or ``report``
# there would shadow the project's own modules.
if sys.path and sys.path[0].replace("\\", "/").rstrip("/").endswith("/perfculprit"):
    del sys.path[0]

import asyncio
import cProfile
import gc
import importlib.util
import inspect
import json
import os
import statistics
import threading
import time
import traceback
import tracemalloc
from itertools import repeat

MAX_LOOPS = 10_000_000


def schedstat():
    """(run_ns, wait_ns) summed over live threads, or None.  Wait is time spent runnable in a run
    queue: another process had the core.  Same source as RamFlow's foreground signal."""
    run = wait = 0
    try:
        for tid in os.listdir("/proc/self/task"):
            with open(f"/proc/self/task/{tid}/schedstat") as stream:
                fields = stream.read().split()
            run += int(fields[0])
            wait += int(fields[1])
    except (OSError, IndexError, ValueError):
        return None
    return run, wait


def peak_rss():
    """Peak resident set in bytes.  VmHWM belongs to this program image; ru_maxrss would also count
    the parent's memory at the moment of fork."""
    try:
        with open("/proc/self/status") as stream:
            for line in stream:
                if line.startswith("VmHWM:"):
                    return int(line.split()[1]) * 1024
    except OSError:
        pass
    try:
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak if sys.platform == "darwin" else peak * 1024
    except ImportError:
        return None


def load(request):
    root = request["root"]
    paths = [os.path.normpath(os.path.join(root, p)) for p in request["pythonpath"]]
    paths = [p for p in paths if os.path.isdir(p)]
    path = os.path.join(root, request["file"])
    sys.path[:0] = [*paths, os.path.dirname(path)]
    os.environ["PYTHONPATH"] = os.pathsep.join(paths)
    os.chdir(root)
    spec = importlib.util.spec_from_file_location("perfculprit_workload", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["perfculprit_workload"] = module
    spec.loader.exec_module(module)
    name = request["function"]
    function = getattr(module, name)
    setup = getattr(module, "setup_" + name.removeprefix("bench_"), None)
    if inspect.iscoroutinefunction(function):
        coroutine = function

        def function(*args):
            return asyncio.run(coroutine(*args))

    return function, setup


def foreign_modules(request):
    """Project modules that did not come from the snapshot.  Both sides would then run the same code
    and every comparison would pass.  Two ways to notice: the file lies in the user's checkout (an
    editable install), or it is an installed copy of a module that this change edits."""
    root, repo = os.path.realpath(request["root"]) + os.sep, os.path.realpath(request["repo"]) + os.sep
    skip = (os.path.realpath(sys.prefix) + os.sep, os.path.realpath(sys.base_prefix) + os.sep)
    foreign = set()
    for name, module in list(sys.modules.items()):
        file = getattr(module, "__file__", None)
        if not file or name == "__main__":  # __main__ is this script
            continue
        real = os.path.realpath(file)
        if real.startswith(root):
            continue
        if real.startswith(repo) and not real.startswith(skip) and "site-packages" not in real:
            foreign.add(real[len(repo) :])
        elif name.split(".")[0] not in sys.stdlib_module_names:
            tail = name.replace(".", "/") + ("/__init__.py" if os.path.basename(real) == "__init__.py" else ".py")
            for path in request["changed"]:
                folder = path[: -len(tail)]
                # a directory that is itself a package cannot be where this top-level name comes from
                if path.endswith(tail) and folder[-1:] in ("", "/"):
                    if not os.path.isfile(os.path.join(request["root"], folder, "__init__.py")) or not folder:
                        foreign.add(path)
    return sorted(foreign)


def timed_batch(function, setup, loops):
    """Total (wall_ns, cpu_ns) of ``loops`` calls.  With a setup function, every call gets fresh
    input and only the call itself is timed."""
    wall, cpu = time.perf_counter_ns, time.process_time_ns
    if setup is None:
        c0, w0 = cpu(), wall()
        for _ in repeat(None, loops):
            function()
        w1, c1 = wall(), cpu()
        return w1 - w0, c1 - c0
    total_wall = total_cpu = 0
    for _ in repeat(None, loops):
        value = setup()
        c0, w0 = cpu(), wall()
        function(value)
        w1, c1 = wall(), cpu()
        total_wall += w1 - w0
        total_cpu += c1 - c0
    return total_wall, total_cpu


def calibrate(function, setup, request):
    """Loops that fill the batch time.  An expensive setup function may use five times that."""
    target = request["min_batch_ms"] * 1e6
    loops = 1
    while True:
        began = time.perf_counter_ns()
        wall, _ = timed_batch(function, setup, loops)
        total = time.perf_counter_ns() - began
        if wall >= target or total >= 5 * target or loops >= MAX_LOOPS:
            return {"loops": loops, "per_call_ns": total / loops}
        guess = int(loops * min(target * 1.2 / max(wall, 1), 5 * target / max(total, 1))) + 1
        loops = min(MAX_LOOPS, max(loops + 1, min(guess, loops * 100)))


def measure(function, setup, request):
    loops = request["loops"]
    if request["warmup"]:
        timed_batch(function, setup, max(1, loops // 4))
    batches, run_total, wait_total = [], 0, 0
    for _ in range(request["batches"]):
        gc.collect()
        before = schedstat()
        wall, cpu = timed_batch(function, setup, loops)
        after = schedstat()
        if before and after:
            run_total += max(0, after[0] - before[0])
            wait_total += max(0, after[1] - before[1])
        batches.append((wall / loops, cpu / loops))
    busy = run_total + wait_total
    return {
        "wall_ns": statistics.median(b[0] for b in batches),
        "cpu_ns": statistics.median(b[1] for b in batches),
        "wait_share": wait_total / busy if busy else None,
        "rss_bytes": peak_rss(),
    }


def call(function, setup):
    if setup is None:
        return function()
    return function(setup())


def memory(function, setup, request):
    """Traced peak of one call, and bytes still held per call after repeated calls."""
    call(function, setup)  # caches filled by the first call are not a leak
    peaks, traced = [], []
    tracemalloc.start()
    for _ in range(request["peak_calls"]):
        began = time.perf_counter_ns()
        value = setup() if setup else None
        gc.collect()
        start = tracemalloc.get_traced_memory()[0]
        tracemalloc.reset_peak()
        result = function(value) if setup else function()
        peaks.append(max(0, tracemalloc.get_traced_memory()[1] - start))
        del result, value
        traced.append(time.perf_counter_ns() - began)
    result = {"peak_bytes": statistics.median(peaks), "traced_ns": statistics.median(traced)}
    if not request["leak_steps"]:
        return result
    held = []
    for _ in range(request["leak_steps"]):
        gc.collect()
        held.append(tracemalloc.get_traced_memory()[0])
        for _ in repeat(None, request["leak_chunk"]):
            call(function, setup)
    gc.collect()
    held.append(tracemalloc.get_traced_memory()[0])
    tracemalloc.stop()
    steps = [(b - a) / request["leak_chunk"] for a, b in zip(held, held[1:])]
    # A leak is still growing in the last third.  A cache that fills up and stops is not a leak.
    cut = len(steps) * 2 // 3
    leak = min(statistics.median(steps[:cut]), statistics.median(steps[cut:]))
    return {**result, "leak_bytes_per_call": max(0, leak)}


def profile(function, setup, request):
    """Deterministic call profile.  Both sides run the same number of calls, so counts compare 1:1."""
    root = os.path.realpath(request["root"]) + os.sep
    profiler = cProfile.Profile()
    for _ in repeat(None, request["calls"]):
        args = (setup(),) if setup else ()
        profiler.enable()
        function(*args)
        profiler.disable()
    profiler.create_stats()

    def key(code):
        file, line, name = code
        real = os.path.realpath(file) if file not in ("~", "") and not file.startswith("<") else file
        inside = real.startswith(root) and "site-packages" not in real
        return [real[len(root) :].replace(os.sep, "/") if inside else None, line, name]

    rows = []
    for code, (_, calls, own, _, callers) in profiler.stats.items():
        edges = [[*key(caller), data[1], data[3]] for caller, data in callers.items()]
        rows.append([*key(code), calls, own, edges])
    return {"rows": rows}


class LineTracer:
    """Exact execution counts, and optionally traced memory, for lines in selected files."""

    def __init__(self, root, files, with_memory):
        self.targets = {os.path.realpath(os.path.join(root, f)): f for f in files}
        self.names = {}
        self.counts = {}
        self.with_memory = with_memory
        self.grown = {}
        self.line = None  # the line that is running, and the traced bytes when it (re)started
        self.start = 0
        self.stack = []

    def switch(self, line):
        """Charge what happened since the last event to the running line, then run ``line``."""
        if self.line:
            current, peak = tracemalloc.get_traced_memory()
            entry = self.grown.setdefault(self.line, [0, 0])
            entry[0] += current - self.start  # net growth
            entry[1] = max(entry[1], peak - self.start)  # largest temporary rise
        tracemalloc.reset_peak()
        self.line, self.start = line, tracemalloc.get_traced_memory()[0]

    def local(self, frame, event, arg):
        if event == "line":
            line = (self.names[frame.f_code.co_filename], frame.f_lineno)
            self.counts[line] = self.counts.get(line, 0) + 1
            if self.with_memory:
                self.switch(line)
        elif event == "return" and self.with_memory:
            self.switch(self.stack.pop() if self.stack else None)
        return self.local

    def enter(self, frame, event, arg):
        file = frame.f_code.co_filename
        if file not in self.names:
            self.names[file] = self.targets.get(os.path.realpath(file))
        if not self.names[file]:
            return None
        if self.with_memory:
            self.stack.append(self.line)
            self.switch(None)
        return self.local


def lines(function, setup, request):
    value = setup() if setup else None
    if not request["memory"]:
        tracer = LineTracer(request["root"], request["files"], False)
    else:
        call(function, setup)
        gc.collect()
        tracemalloc.start()
        tracer = LineTracer(request["root"], request["files"], True)
    threading.settrace(tracer.enter)
    sys.settrace(tracer.enter)
    try:
        result = function(value) if setup else function()
    finally:
        sys.settrace(None)
        threading.settrace(None)  # type: ignore[arg-type]
    if tracer.with_memory:
        tracer.switch(None)
        tracemalloc.stop()
    del result
    return {
        "counts": [[f, n, c] for (f, n), c in tracer.counts.items()],
        "memory": [[f, n, net, rise] for (f, n), (net, rise) in tracer.grown.items()],
    }


def leaks(function, setup, request):
    """Project lines whose allocations are still alive, counted over the second half of the calls,
    when bounded caches have had time to fill."""
    root = os.path.realpath(request["root"]) + os.sep
    calls = request["leak_steps"] // 2 * request["leak_chunk"]
    call(function, setup)
    tracemalloc.start(6)
    snapshots = []
    for _ in range(2):
        for _ in repeat(None, calls):
            call(function, setup)
        gc.collect()
        snapshots.append(tracemalloc.take_snapshot())
    tracemalloc.stop()
    before, after = snapshots
    held = {}
    for stat in after.compare_to(before, "traceback"):
        if stat.size_diff <= 0:
            continue
        for frame in reversed(stat.traceback):  # innermost frame first
            real = os.path.realpath(frame.filename)
            if real.startswith(root) and "site-packages" not in real:
                site = (real[len(root) :].replace(os.sep, "/"), frame.lineno)
                held[site] = held.get(site, 0) + stat.size_diff
                break
    return {"sites": [[f, n, size / calls] for (f, n), size in sorted(held.items(), key=lambda kv: -kv[1])[:50]]}


MODES = {"leaks": leaks, "calibrate": calibrate, "measure": measure, "memory": memory, "profile": profile, "lines": lines}


def main():
    request = json.load(sys.stdin)
    try:
        function, setup = load(request)
        result = MODES[request["mode"]](function, setup, request)
        result["foreign_modules"] = foreign_modules(request)
    except BaseException as exc:  # SystemExit from the workload must be reported as well
        frames = traceback.format_exception(exc)
        result = {"error": f"{type(exc).__name__}: {exc}"[:500], "traceback": "".join(frames)[-4000:]}
    with open(request["result"], "w", encoding="utf-8") as stream:
        json.dump(result, stream)


if __name__ == "__main__":
    main()
