from jobs.dispatcher import Dispatcher, chunked


def collatz(value):
    steps = 0
    while value != 1:
        value = value // 2 if value % 2 == 0 else 3 * value + 1
        steps += 1
    return steps


JOBS = [(collatz, value) for value in range(1000, 1400)]


def bench_job_dispatcher():
    dispatcher = Dispatcher()
    try:
        results = []
        for chunk in chunked(JOBS, 80):
            results.extend(dispatcher.run(chunk))
    finally:
        dispatcher.close()
    return len(results), sum(results)
