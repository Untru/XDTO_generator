"""Этапы и время: видно, что команда жива и где она находится."""

from __future__ import annotations

import time
from contextlib import contextmanager


def stamp() -> str:
    return time.strftime("%H:%M:%S")


@contextmanager
def stage(label: str):
    """Печать начала/конца этапа с длительностью."""
    print("[%s] %s ..." % (stamp(), label), flush=True)
    started = time.monotonic()
    try:
        yield
    finally:
        elapsed = time.monotonic() - started
        print("[%s] %s — %.1f с" % (stamp(), label, elapsed), flush=True)
