from __future__ import annotations
from collections.abc import Iterator
import os
from pathlib import Path
from threading import Event, Thread
from interleave import interleave
import pytest
from pywodlib.jobqueue import AbstractJobQueue, JobQueue, JobStack


@pytest.mark.parametrize("queue_cls", [JobQueue, JobStack])
def test_join(queue_cls: type[AbstractJobQueue[int]]) -> None:
    jobs = queue_cls()
    jobs.join()  # An empty queue has nothing to wait for.
    jobs.put(1)
    finished = Event()

    def wait_for_jobs() -> None:
        jobs.join()
        finished.set()

    waiter = Thread(target=wait_for_jobs, daemon=True)
    worker = iter(jobs)
    with next(worker):
        waiter.start()
        assert not finished.wait(0.05)
        jobs.put(2)
    with next(worker) as job:
        assert job == 2
        assert not finished.wait(0.05)
    assert finished.wait(5)
    waiter.join()


def test_jobstack_threaded_iterpath(tmp_path: Path) -> None:
    LAYOUT = (8, 10, 12, 16)
    WORKERS = min(32, (os.cpu_count() or 1) + 4)

    paths = set()
    dirs = [tmp_path]
    for i, width in enumerate(LAYOUT):
        if i < len(LAYOUT) - 1:
            dirs2 = []
            for d in dirs:
                for x in range(width):
                    d2 = d / f"d{x}"
                    d2.mkdir()
                    dirs2.append(d2)
            dirs = dirs2
        else:
            for d in dirs:
                for x in range(width):
                    f = d / f"f{x}.dat"
                    f.touch()
                    paths.add(f)

    jobqueue = JobStack([tmp_path])

    def worker() -> Iterator[Path]:
        for ctx in jobqueue:
            with ctx as dirpath:
                for p in dirpath.iterdir():
                    if p.is_dir():
                        jobqueue.put(p)  # noqa: B038
                    else:
                        yield p

    with interleave([worker() for _ in range(WORKERS)], max_workers=WORKERS) as it:
        assert paths == set(it)
