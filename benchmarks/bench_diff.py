"""Benchmark for the temporary pull request that checks the report comment."""

from perfculprit.gitrepo import parse_diff

DIFF = b"".join(
    b"diff --git a/f%d.py b/f%d.py\n--- a/f%d.py\n+++ b/f%d.py\n@@ -%d +%d @@ def f():\n-old\n+new\n" % (i, i, i, i, i + 1, i + 1)
    for i in range(400)
)


def bench_parse_diff():
    return parse_diff(DIFF)
