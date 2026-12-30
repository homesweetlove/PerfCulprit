from export.entries import iter_entries
from export.sinks import ChecksumSink
from export.writer import write_ledger

ACCOUNTS = [(f"AC{index:06d}", index * 7919 % 100003) for index in range(200)]


def bench_ledger_export():
    sink = ChecksumSink()
    rows = write_ledger(iter_entries(ACCOUNTS, 60), sink)
    return rows, sink.result()
