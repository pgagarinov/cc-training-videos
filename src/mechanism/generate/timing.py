"""Video timing calculation for per-segment audio sync.

This module calculates when each segment appears in the video by:
1. Parsing the tape file to get expected segment timings
2. Calculating VHS compression ratio (actual vs expected duration)
3. Returning accurate video timestamps for each segment
"""

import re
import subprocess
from pathlib import Path


def get_duration(media_path: Path) -> float:
    """Get media duration using ffprobe."""
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ],
        capture_output=True,
        text=True,
    )
    return float(result.stdout.strip())


def parse_tape_segment_timings(tape_path: Path) -> dict[str, tuple[float, float]]:
    """Parse tape file to get expected timing for each segment.

    Returns dict mapping segment_id to (start_time, duration) in expected time.
    The start_time is when the segment STARTS (when voice should begin).
    """
    content = tape_path.read_text()
    lines = content.split("\n")

    segments = {}
    current_time = 0.0
    current_segment = None
    segment_start = 0.0

    # Patterns
    sleep_pattern = re.compile(r"Sleep\s+([\d.]+)(s|ms)")
    segment_pattern = re.compile(r"#\s*Segment:\s*(\S+)")
    show_pattern = re.compile(r"^Show\s*$")

    in_recording = False

    for line in lines:
        line = line.strip()

        # Track when we're past the Show command (actual recording starts)
        if show_pattern.match(line):
            in_recording = True
            current_time = 0.0
            continue

        if not in_recording:
            continue

        # Check for segment marker
        seg_match = segment_pattern.match(line)
        if seg_match:
            # Save previous segment if exists
            if current_segment:
                duration = current_time - segment_start
                segments[current_segment] = (segment_start, duration)

            current_segment = seg_match.group(1)
            segment_start = current_time
            continue

        # Parse Sleep commands
        sleep_match = sleep_pattern.match(line)
        if sleep_match:
            value = float(sleep_match.group(1))
            unit = sleep_match.group(2)
            if unit == "ms":
                value /= 1000.0
            current_time += value

    # Save last segment
    if current_segment:
        duration = current_time - segment_start
        segments[current_segment] = (segment_start, duration)

    return segments


def calculate_vhs_compression(tape_path: Path, video_path: Path) -> float:
    """Calculate VHS compression ratio.

    VHS doesn't run in real-time - it compresses Sleep commands.
    This ratio = actual_video_duration / expected_tape_duration

    Typical value is around 0.59 (video is 59% of expected duration).
    """
    # Get expected duration from tape
    tape_timings = parse_tape_segment_timings(tape_path)
    if not tape_timings:
        return 1.0

    # Sum all segment durations for total expected time
    expected_duration = sum(start + dur for _, (start, dur) in tape_timings.items())
    # Actually we want the end time of the last segment
    max_end = max(start + dur for start, dur in tape_timings.values())

    # Get actual video duration
    actual_duration = get_duration(video_path)

    if max_end <= 0:
        return 1.0

    return actual_duration / max_end


def calculate_video_timestamps(
    tape_path: Path, video_path: Path
) -> dict[str, float]:
    """Calculate when each segment starts in the actual video.

    This applies VHS compression ratio to expected tape timings
    to get actual video timestamps where voice should be placed.

    Args:
        tape_path: Path to the VHS tape file
        video_path: Path to the recorded video

    Returns:
        Dict mapping segment_id to start timestamp in seconds
    """
    # Get expected timings from tape
    tape_timings = parse_tape_segment_timings(tape_path)

    # Calculate compression ratio
    compression = calculate_vhs_compression(tape_path, video_path)

    # Apply compression to get actual video timestamps
    video_timestamps = {}
    for seg_id, (start, _) in tape_timings.items():
        video_timestamps[seg_id] = start * compression

    return video_timestamps


def calculate_video_timestamps_from_data(
    segments: list[dict],
    segment_data: dict[str, dict],
    video_path: Path,
    tape_path: Path,
) -> dict[str, float]:
    """Calculate video timestamps using segment data and compression ratio.

    Alternative method that uses segment_data directly instead of re-parsing tape.

    Args:
        segments: List of segment definitions from script
        segment_data: Dict with voice durations and pauses per segment
        video_path: Path to the recorded video
        tape_path: Path to the tape file (for compression calculation)

    Returns:
        Dict mapping segment_id to start timestamp in seconds
    """
    # Calculate compression ratio
    compression = calculate_vhs_compression(tape_path, video_path)

    # Build expected timestamps from segment data
    breath = 0.15
    expected_time = 0.0
    video_timestamps = {}

    for segment in segments:
        seg_id = segment.get("id", "")
        if seg_id not in segment_data:
            continue

        data = segment_data[seg_id]
        voice_dur = data["duration"]
        result_pause = data["result_pause"]

        # Voice starts at current expected time
        video_timestamps[seg_id] = expected_time * compression

        # Next segment starts after: voice + breath + result_pause
        expected_time += voice_dur + breath + result_pause

    return video_timestamps
