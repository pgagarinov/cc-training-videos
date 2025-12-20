"""Terminal recording using VHS."""

import subprocess
from pathlib import Path


class TerminalRecorder:
    """Record terminal sessions using VHS."""

    def record(self, tape_path: Path, working_dir: Path) -> Path:
        """Record a terminal session.

        Args:
            tape_path: Path to the VHS tape file
            working_dir: Working directory for recording

        Returns:
            Path to the raw video file
        """
        raw_video = working_dir / "raw.mp4"

        result = subprocess.run(
            ["vhs", str(tape_path.resolve())],
            cwd=str(working_dir),
            capture_output=True,
            text=True,
        )

        if not raw_video.exists():
            raise RuntimeError(f"VHS recording failed: {result.stderr}")

        return raw_video
