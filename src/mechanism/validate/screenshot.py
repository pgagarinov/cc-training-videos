"""Screenshot extraction and analysis for video validation."""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional
import subprocess


@dataclass
class ScreenExpectation:
    """What we expect to see on screen."""

    segment_id: str
    expected_command: Optional[str]
    expected_output_contains: Optional[list[str]] = None
    timestamp: float = 0.0


@dataclass
class FrameAnalysis:
    """Analysis result for a single frame."""

    frame_path: Path
    timestamp: float
    segment_id: str
    matches_expectation: bool
    visible_text: Optional[str] = None
    notes: Optional[str] = None


class ScreenshotAnalyzer:
    """Extract and prepare video frames for analysis."""

    def __init__(self, video_path: Path):
        self.video_path = Path(video_path)

        if not self.video_path.exists():
            raise FileNotFoundError(f"Video not found: {self.video_path}")

    def extract_frame(self, timestamp: float, output_path: Path) -> Path:
        """Extract a single frame at the given timestamp.

        Args:
            timestamp: Time in seconds
            output_path: Where to save the PNG frame

        Returns:
            Path to the extracted frame
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            "ffmpeg",
            "-y",
            "-ss",
            str(timestamp),
            "-i",
            str(self.video_path),
            "-vframes",
            "1",
            "-q:v",
            "2",
            str(output_path),
        ]

        result = subprocess.run(cmd, capture_output=True, text=True)

        if not output_path.exists():
            raise RuntimeError(f"Failed to extract frame: {result.stderr}")

        return output_path

    def extract_segment_frames(
        self, segments: list[dict], output_dir: Path, settings: dict
    ) -> list[Path]:
        """Extract frames at key moments for each segment.

        Args:
            segments: List of segment dicts from script.yaml
            output_dir: Directory to save frames
            settings: Script settings (for timing calculation)

        Returns:
            List of paths to extracted frames
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        frames = []
        current_time = 0.0
        default_pause = settings.get("default_result_pause", 1.0)
        breath_pause = 0.15  # Standard breath pause

        for segment in segments:
            seg_id = segment.get("id", "unknown")
            voice_duration = segment.get("_voice_duration", 3.0)  # Estimated if not set
            result_pause = segment.get("result_pause", default_pause)
            action = segment.get("action", "")

            # Calculate when the action should be visible
            # Voice plays first, then breath, then action
            action_time = current_time + voice_duration + breath_pause

            if action:
                # Extract frame shortly after action executes
                frame_time = action_time + 0.5  # 0.5s after action starts
                frame_path = output_dir / f"{seg_id}_action.png"

                try:
                    self.extract_frame(frame_time, frame_path)
                    frames.append(frame_path)
                except RuntimeError:
                    pass  # Frame extraction failed, skip

            # Move to next segment
            current_time = action_time + result_pause

        return frames

    def prepare_validation_dir(self, episode_path: Path) -> Path:
        """Create and return the validation directory for an episode."""
        validation_dir = episode_path / "validation" / "frames"
        validation_dir.mkdir(parents=True, exist_ok=True)
        return validation_dir
