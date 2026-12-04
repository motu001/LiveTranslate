"""Windowed entry point; initialize diagnostics before importing native libraries."""
import atexit
import multiprocessing
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def initialize_streams(force=False):
    if not force and sys.stdout is not None and sys.stderr is not None:
        return
    log_dir = ROOT / "logs"
    log_dir.mkdir(exist_ok=True)
    stream = (log_dir / f"startup_{datetime.now():%Y%m%d_%H%M%S}_{__import__('os').getpid()}.log").open(
        "a", encoding="utf-8", buffering=1
    )
    atexit.register(stream.close)
    if force or sys.stdout is None:
        sys.stdout = stream
    if force or sys.stderr is None:
        sys.stderr = stream


initialize_streams(force=__name__ == "__main__")


def run():
    try:
        import main
        main.main()
    except Exception:
        import traceback
        traceback.print_exc()
        sys.stderr.flush()
        return 1
    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(run())
