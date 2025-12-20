"""Audio track assembly for MECHANISM videos."""

import subprocess
from pathlib import Path


class AudioAssembler:
    """Assemble audio tracks from voice segments and silence."""

    def _get_duration(self, audio_path: Path) -> float:
        """Get audio duration using ffprobe."""
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(audio_path),
            ],
            capture_output=True,
            text=True,
        )
        return float(result.stdout.strip())

    def build_track(
        self,
        segments: list[dict],
        segment_data: dict[str, dict],
        output_dir: Path,
    ) -> Path:
        """Build combined audio from voice files + silence gaps.

        Args:
            segments: List of segment definitions
            segment_data: Dict with voice file paths and pauses
            output_dir: Directory for audio output

        Returns:
            Path to the combined audio file
        """
        audio_dir = output_dir / "audio_parts"
        audio_dir.mkdir(exist_ok=True)

        concat_list = audio_dir / "concat.txt"
        parts = []

        for i, segment in enumerate(segments):
            seg_id = segment.get("id", "")

            if seg_id not in segment_data:
                continue

            data = segment_data[seg_id]
            voice_file = data["voice_file"]
            result_pause = data["result_pause"]

            # Add voice file
            parts.append(f"file '{voice_file.resolve()}'")

            # Add silence: breath (0.15s) + result_pause
            breath = 0.15
            silence_dur = breath + result_pause
            silence_file = audio_dir / f"silence_{i:03d}.mp3"

            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "anullsrc=r=24000:cl=mono",
                    "-t",
                    str(silence_dur),
                    "-q:a",
                    "9",
                    "-acodec",
                    "libmp3lame",
                    str(silence_file),
                ],
                capture_output=True,
                text=True,
            )
            parts.append(f"file '{silence_file.resolve()}'")

        # Write concat list
        with open(concat_list, "w") as f:
            f.write("\n".join(parts))

        # Concatenate
        audio_path = output_dir / "audio.m4a"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_list),
                "-c:a",
                "aac",
                str(audio_path),
            ],
            capture_output=True,
            text=True,
        )

        return audio_path
