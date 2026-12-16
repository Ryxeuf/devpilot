"""CLI state directory guard. Reject accidental checkout-local state."""
import argparse
from pathlib import Path

def state_path(raw):
    if not raw.strip():
        raise argparse.ArgumentTypeError("state-dir must not be empty")
    path=Path(raw).expanduser().resolve()
    if path == Path("/") or path == Path.home().resolve():
        raise argparse.ArgumentTypeError("state-dir must be a dedicated directory")
    for parent in (path,*path.parents):
        if (parent/".git").exists() or (parent/".git").is_symlink():
            raise argparse.ArgumentTypeError("state-dir must be outside Git worktrees")
    if path.exists() and not path.is_dir():
        raise argparse.ArgumentTypeError("state-dir must be a directory")
    return path
