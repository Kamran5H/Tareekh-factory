"""Progress bars and ETA tracking for long-running operations."""
import sys
import threading
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field


@dataclass
class ProgressState:
    current: int = 0
    total: int = 0
    start_time: float = field(default_factory=time.time)
    last_update: float = field(default_factory=time.time)
    description: str = ""
    unit: str = "items"
    show_eta: bool = True
    show_rate: bool = True
    bar_width: int = 40


class ProgressBar:
    """Thread-safe progress bar with ETA calculation."""

    def __init__(self, total: int, description: str = "", unit: str = "items",
                 bar_width: int = 40, show_eta: bool = True, show_rate: bool = True,
                 file=sys.stdout):
        self.state = ProgressState(
            total=total,
            description=description,
            unit=unit,
            bar_width=bar_width,
            show_eta=show_eta,
            show_rate=show_rate,
        )
        self._file = file
        self._lock = threading.Lock()
        self._finished = False

    def update(self, n: int = 1, description: str | None = None):
        """Increment progress by n."""
        with self._lock:
            if self._finished:
                return
            self.state.current = min(self.state.current + n, self.state.total)
            self.state.last_update = time.time()
            if description:
                self.state.description = description
            self._render()

    def set_progress(self, current: int, description: str | None = None):
        """Set absolute progress value."""
        with self._lock:
            if self._finished:
                return
            self.state.current = min(max(current, 0), self.state.total)
            self.state.last_update = time.time()
            if description:
                self.state.description = description
            self._render()

    def _render(self):
        """Render the progress bar."""
        s = self.state
        if s.total <= 0:
            return

        pct = s.current / s.total
        filled = int(s.bar_width * pct)
        bar = "█" * filled + "░" * (s.bar_width - filled)

        elapsed = time.time() - s.start_time
        rate = s.current / elapsed if elapsed > 0 else 0

        parts = []
        if s.description:
            parts.append(f"{s.description}: ")
        parts.append(f"|{bar}| {s.current}/{s.total} ({pct:.1%})")

        if s.show_rate and rate > 0:
            parts.append(f" {rate:.1f} {s.unit}/s")

        if s.show_eta and s.current > 0 and s.current < s.total:
            remaining = (s.total - s.current) / rate if rate > 0 else 0
            eta_str = self._format_time(remaining)
            parts.append(f" ETA: {eta_str}")

        elapsed_str = self._format_time(elapsed)
        parts.append(f" [{elapsed_str}]")

        line = "".join(parts)
        self._file.write("\r" + line + " " * 10)
        self._file.flush()

    @staticmethod
    def _format_time(seconds: float) -> str:
        """Format seconds as human-readable time."""
        if seconds < 60:
            return f"{seconds:.0f}s"
        elif seconds < 3600:
            m = int(seconds // 60)
            s = int(seconds % 60)
            return f"{m}m{s:02d}s"
        else:
            h = int(seconds // 3600)
            m = int((seconds % 3600) // 60)
            return f"{h}h{m:02d}m"

    def finish(self, description: str | None = None):
        """Mark progress as complete."""
        with self._lock:
            if self._finished:
                return
            self._finished = True
            self.state.current = self.state.total
            if description:
                self.state.description = description
            self._render()
            self._file.write("\n")
            self._file.flush()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is None:
            self.finish()
        else:
            self._file.write("\n")
            self._file.flush()


@contextmanager
def progress_bar(total: int, description: str = "", **kwargs):
    """Context manager for progress bar."""
    bar = ProgressBar(total, description, **kwargs)
    try:
        yield bar
    except Exception:
        bar._file.write("\n")
        bar._file.flush()
        raise
    else:
        bar.finish()


class MultiProgress:
    """Manage multiple progress bars (e.g., parallel scene rendering)."""

    def __init__(self, file=sys.stdout):
        self.bars: dict[str, ProgressBar] = {}
        self._file = file
        self._lock = threading.Lock()

    def add(self, key: str, total: int, description: str = "", **kwargs) -> ProgressBar:
        """Add a new progress bar."""
        with self._lock:
            bar = ProgressBar(total, description, file=self._file, **kwargs)
            self.bars[key] = bar
            return bar

    def update(self, key: str, n: int = 1, description: str | None = None):
        """Update a specific progress bar."""
        with self._lock:
            if key in self.bars:
                self.bars[key].update(n, description)

    def finish(self, key: str, description: str | None = None):
        """Finish a specific progress bar."""
        with self._lock:
            if key in self.bars:
                self.bars[key].finish(description)
                del self.bars[key]

    def finish_all(self):
        """Finish all progress bars."""
        with self._lock:
            for bar in self.bars.values():
                bar.finish()
            self.bars.clear()


# Convenience functions for common operations

def render_with_progress(items: list, process_fn: Callable, description: str = "Processing",
                         unit: str = "items", **kwargs) -> list:
    """Process items with a progress bar, return results."""
    results = []
    with ProgressBar(len(items), description, unit, **kwargs) as bar:
        for i, item in enumerate(items):
            result = process_fn(item)
            results.append(result)
            bar.update(1, f"{description} ({i+1}/{len(items)})")
    return results


async def arender_with_progress(items: list, process_fn: Callable, description: str = "Processing",
                                 unit: str = "items", **kwargs) -> list:
    """Async version of render_with_progress."""
    results = []
    with ProgressBar(len(items), description, unit, **kwargs) as bar:
        for i, item in enumerate(items):
            result = await process_fn(item)
            results.append(result)
            bar.update(1, f"{description} ({i+1}/{len(items)})")
    return results


def timed_operation(description: str, **kwargs):
    """Decorator to time a function and show progress."""
    def decorator(fn):
        def wrapper(*args, **kw):
            start = time.time()
            with ProgressBar(1, description, "op", **kwargs) as bar:
                try:
                    result = fn(*args, **kw)
                    bar.finish(f"{description} ✓")
                    return result
                except Exception as e:
                    bar._file.write(f"\r{description} ✗ ({e})\n")
                    raise
        return wrapper
    return decorator


if __name__ == "__main__":
    # Demo
    import time
    print("Single progress bar:")
    with ProgressBar(100, "Rendering scenes", "scene") as bar:
        for i in range(100):
            time.sleep(0.02)
            bar.update(1)

    print("\nMulti-progress:")
    mp = MultiProgress()
    bars = {f"Scene {i:02d}": mp.add(f"Scene {i:02d}", 50, f"Scene {i:02d}") for i in range(1, 4)}
    for i in range(50):
        time.sleep(0.01)
        for key in bars:
            mp.update(key, 1)
    mp.finish_all()
