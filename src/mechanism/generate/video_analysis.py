"""Video analysis for detecting segment boundaries using frame differencing.

This module analyzes raw video recordings to detect when screen content changes,
allowing accurate placement of voice audio without relying on calculated timestamps.
"""

import subprocess
import tempfile
from pathlib import Path


def detect_activity_periods(
    video_path: Path, fps: int = 5, threshold: int = 1000, stable_frames: int = 3
) -> list[dict]:
    """Detect periods of activity (typing/response) in video.

    Uses frame differencing to find when screen content is changing vs stable.
    When Claude is responding, frames change rapidly. When done, screen is static.

    Args:
        video_path: Path to the video file
        fps: Frames per second to extract (default 5)
        threshold: Pixel difference threshold for "activity" (default 1000)
        stable_frames: Number of consecutive stable frames to end activity (default 3)

    Returns:
        List of activity periods:
        {
            "start": float,      # Activity start time in seconds
            "end": float,        # Activity end time (screen stable)
            "duration": float,   # How long activity lasted
        }
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)

        # Extract frames at specified fps
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(video_path),
                "-vf",
                f"fps={fps}",
                str(tmpdir / "frame_%05d.png"),
            ],
            capture_output=True,
        )

        frames = sorted(tmpdir.glob("frame_*.png"))
        if len(frames) < 2:
            return []

        # Detect activity by comparing consecutive frames
        activity_periods = []
        in_activity = False
        activity_start = 0.0
        stable_count = 0

        for i in range(1, len(frames)):
            # Compare frames using ImageMagick
            result = subprocess.run(
                [
                    "compare",
                    "-metric",
                    "AE",
                    str(frames[i - 1]),
                    str(frames[i]),
                    "/dev/null",
                ],
                capture_output=True,
                text=True,
            )

            try:
                # AE metric returns pixel count in stderr
                diff = int(result.stderr.strip().split()[0])
            except (ValueError, IndexError):
                diff = 0

            time_sec = i / fps
            is_changing = diff > threshold

            # State machine: STABLE -> ACTIVE -> STABLE
            if not in_activity and is_changing:
                # Transition to active
                in_activity = True
                activity_start = time_sec
                stable_count = 0

            elif in_activity and not is_changing:
                stable_count += 1
                if stable_count >= stable_frames:
                    # Activity ended
                    in_activity = False
                    end_time = time_sec - (stable_frames / fps)  # Adjust for delay
                    activity_periods.append(
                        {
                            "start": activity_start,
                            "end": end_time,
                            "duration": end_time - activity_start,
                        }
                    )
                    stable_count = 0
            else:
                stable_count = 0

        # Handle case where activity continues to end of video
        if in_activity:
            end_time = len(frames) / fps
            activity_periods.append(
                {
                    "start": activity_start,
                    "end": end_time,
                    "duration": end_time - activity_start,
                }
            )

        return activity_periods


def get_segment_timestamps(
    video_path: Path, segments: list[dict], fps: int = 5, min_duration: float = 0.3
) -> dict[str, float]:
    """Match segments to detected activity periods and return voice timestamps.

    For each segment with an action, finds when that action completes in the video
    (when screen becomes stable) and returns that as the timestamp for voice overlay.

    Args:
        video_path: Path to the raw video file
        segments: List of segment definitions from script
        fps: Frames per second for analysis
        min_duration: Minimum activity duration to consider (filters noise)

    Returns:
        Dict mapping segment_id to timestamp (in seconds) when voice should start.
        For action segments: timestamp when action completed (screen stable).
        For voice-only segments: timestamp when segment starts.
    """
    all_activity = detect_activity_periods(video_path, fps=fps)

    # Filter out very short activity periods (likely noise/artifacts)
    activity_periods = [p for p in all_activity if p["duration"] >= min_duration]

    # Match action segments to activity periods in order
    # Assumption: significant activity periods occur in same order as segments
    timestamps = {}
    activity_idx = 0

    for segment in segments:
        seg_id = segment.get("id", "")
        action = segment.get("action", "").strip()

        if not action:
            # Voice-only segment - estimate based on previous segment
            # For now, use 0 for first segment, or end of previous activity
            if activity_idx > 0 and activity_idx <= len(activity_periods):
                # Start after previous activity ends + small buffer
                prev_end = activity_periods[activity_idx - 1]["end"]
                timestamps[seg_id] = prev_end + 0.5
            else:
                timestamps[seg_id] = 0.0
        else:
            # Action segment - find matching activity period
            if activity_idx < len(activity_periods):
                period = activity_periods[activity_idx]
                # Voice starts when action completes (screen becomes stable)
                timestamps[seg_id] = period["end"]
                activity_idx += 1
            else:
                # No more activity periods - segment might be missing from video
                # Use a fallback timestamp (end of video)
                timestamps[seg_id] = None  # Signal that segment is missing

    return timestamps


def analyze_video(video_path: Path, segments: list[dict] = None) -> dict:
    """Analyze video and return comprehensive timing information.

    Args:
        video_path: Path to video file
        segments: Optional list of segments to match

    Returns:
        Dict with analysis results:
        {
            "duration": float,           # Video duration
            "activity_periods": list,    # Detected activity periods
            "timestamps": dict,          # Segment timestamps (if segments provided)
        }
    """
    # Get video duration
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        capture_output=True,
        text=True,
    )
    duration = float(result.stdout.strip())

    # Detect activity
    activity_periods = detect_activity_periods(video_path)

    result = {
        "duration": duration,
        "activity_periods": activity_periods,
    }

    # Match to segments if provided
    if segments:
        result["timestamps"] = get_segment_timestamps(video_path, segments)

    return result


def print_analysis(video_path: Path, segments: list[dict] = None):
    """Print human-readable video analysis."""
    print(f"\n{'='*60}")
    print(f"VIDEO ANALYSIS: {video_path.name}")
    print(f"{'='*60}")

    analysis = analyze_video(video_path, segments)

    print(f"\nDuration: {analysis['duration']:.2f}s")
    print(f"\nDetected Activity Periods ({len(analysis['activity_periods'])}):")
    print("-" * 50)

    for i, period in enumerate(analysis["activity_periods"]):
        duration_str = f"{period['duration']:.1f}s"
        if period["duration"] < 2:
            activity_type = "command typed"
        elif period["duration"] < 5:
            activity_type = "short response"
        else:
            activity_type = "long response"

        print(
            f"  {i+1}. {period['start']:5.1f}s - {period['end']:5.1f}s "
            f"({duration_str:>5}) - {activity_type}"
        )

    if segments and "timestamps" in analysis:
        print(f"\nSegment Timestamps:")
        print("-" * 50)
        for seg in segments:
            seg_id = seg.get("id", "")
            ts = analysis["timestamps"].get(seg_id)
            action = seg.get("action", "")[:30] or "(voice only)"
            if ts is None:
                status = "MISSING"
            else:
                status = f"{ts:.1f}s"
            print(f"  {seg_id}: {status} - {action}")
