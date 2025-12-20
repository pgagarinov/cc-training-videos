"""Video and audio merging for MECHANISM with per-segment sync.

This module overlays voice audio at precise video timestamps rather than
stretching video uniformly. This fixes the voice/screen desync issue where
uniform stretching causes cumulative timing drift.
"""

import subprocess
from pathlib import Path

from .timing import get_duration, calculate_video_timestamps_from_data
from .video_analysis import get_segment_timestamps


class VideoMerger:
    """Merge video with per-segment audio overlay."""

    def __init__(self, use_video_analysis: bool = True):
        """Initialize merger.

        Args:
            use_video_analysis: If True, detect actual segment timestamps from video.
                               If False, use calculated timestamps (may desync).
        """
        self.use_video_analysis = use_video_analysis

    def merge(
        self,
        video_path: Path,
        segments: list[dict],
        segment_data: dict[str, dict],
        tape_path: Path,
        output_path: Path,
    ) -> Path:
        """Merge video with voice segments overlaid at correct timestamps.

        Instead of stretching video to match audio, this method:
        1. Detects where each segment ends in the video (using frame differencing)
        2. Overlays each voice file at the detected timestamp
        3. Preserves original video timing

        Args:
            video_path: Path to raw video file
            segments: List of segment definitions from script
            segment_data: Dict with voice file paths and durations
            tape_path: Path to the tape file (fallback for timing calculation)
            output_path: Where to save merged video

        Returns:
            Path to the final merged video
        """
        # Get timestamps - either detected from video or calculated
        if self.use_video_analysis:
            print("  Analyzing video to detect segment timestamps...")
            video_timestamps = get_segment_timestamps(video_path, segments)
            # Filter out None values (missing segments)
            missing = [k for k, v in video_timestamps.items() if v is None]
            if missing:
                print(f"  Warning: Segments missing from video: {missing}")
        else:
            # Fallback to calculated timestamps
            video_timestamps = calculate_video_timestamps_from_data(
                segments, segment_data, video_path, tape_path
            )

        # Build list of voice files with timestamps
        voice_inputs = []
        for segment in segments:
            seg_id = segment.get("id", "")
            if seg_id not in segment_data or seg_id not in video_timestamps:
                continue

            # Skip segments with None timestamp (missing from video)
            timestamp = video_timestamps[seg_id]
            if timestamp is None:
                continue

            voice_file = segment_data[seg_id]["voice_file"]
            timestamp_ms = int(timestamp * 1000)
            voice_inputs.append((voice_file, timestamp_ms))

        if not voice_inputs:
            # No voice to overlay, just copy video
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(video_path), "-c", "copy", str(output_path)],
                capture_output=True,
                text=True,
            )
            return output_path

        # Build ffmpeg command with per-segment audio overlay
        cmd = ["ffmpeg", "-y", "-i", str(video_path)]

        # Add each voice file as input
        for voice_file, _ in voice_inputs:
            cmd.extend(["-i", str(voice_file)])

        # Build filter_complex for audio delays and mixing
        filter_parts = []
        delayed_streams = []

        for i, (_, timestamp_ms) in enumerate(voice_inputs):
            input_idx = i + 1  # 0 is video
            delay_filter = f"[{input_idx}:a]adelay={timestamp_ms}|{timestamp_ms}[a{i}]"
            filter_parts.append(delay_filter)
            delayed_streams.append(f"[a{i}]")

        # Mix all delayed audio streams together
        mix_inputs = "".join(delayed_streams)
        mix_filter = f"{mix_inputs}amix=inputs={len(voice_inputs)}:duration=longest:dropout_transition=0[aout]"
        filter_parts.append(mix_filter)

        filter_complex = ";".join(filter_parts)

        cmd.extend([
            "-filter_complex", filter_complex,
            "-map", "0:v",
            "-map", "[aout]",
            "-c:v", "libx264",
            "-c:a", "aac",
            "-b:a", "128k",
            str(output_path),
        ])

        result = subprocess.run(cmd, capture_output=True, text=True)

        if result.returncode != 0:
            print(f"FFmpeg error: {result.stderr}")
            raise RuntimeError(f"FFmpeg merge failed: {result.stderr}")

        return output_path

    def merge_legacy(
        self, video_path: Path, audio_path: Path, output_path: Path
    ) -> Path:
        """Legacy merge using uniform stretch (DEPRECATED).

        This method has a bug: uniform stretching causes voice/screen desync
        because VHS compression is non-linear. Use merge() instead.
        """
        video_dur = get_duration(video_path)
        audio_dur = get_duration(audio_path)

        if video_dur < audio_dur * 0.95:
            stretch = audio_dur / video_dur

            cmd = [
                "ffmpeg",
                "-y",
                "-i",
                str(video_path),
                "-i",
                str(audio_path),
                "-filter_complex",
                f"[0:v]setpts={stretch}*PTS[v]",
                "-map",
                "[v]",
                "-map",
                "1:a",
                "-c:v",
                "libx264",
                "-c:a",
                "aac",
                "-shortest",
                str(output_path),
            ]
        else:
            cmd = [
                "ffmpeg",
                "-y",
                "-i",
                str(video_path),
                "-i",
                str(audio_path),
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-shortest",
                str(output_path),
            ]

        subprocess.run(cmd, capture_output=True, text=True)

        return output_path
