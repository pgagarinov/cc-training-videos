#!/usr/bin/env python3
"""
Voice-Led Real Terminal Recording

CRITICAL: Never simulate output. Never fake Claude responses.
All terminal sessions must be real.

Flow: VOICE plays → Real action FOLLOWS → Real result appears → Pause → Repeat
"""

import argparse
import asyncio
import hashlib
import subprocess
from pathlib import Path

import edge_tts
import yaml


class RealVideoGenerator:
    def __init__(self, script_path: Path):
        self.script_path = script_path
        self.episode_dir = script_path.parent
        self.segments_dir = self.episode_dir / "segments"

        with open(script_path) as f:
            self.script = yaml.safe_load(f)

        self.title = self.script.get("title", "Episode")
        self.settings = self.script.get("settings", {})
        self.voice_name = self.settings.get("voice", "en-GB-SoniaNeural")
        self.voice_rate = self.settings.get("rate", "+7%")
        self.default_pause = self.settings.get("default_result_pause", 1.5)
        self.segments = self.script.get("segments", [])

        # Terminal settings
        self.terminal = self.script.get("terminal", {})
        self.width = self.terminal.get("width", 1200)
        self.height = self.terminal.get("height", 700)
        self.font_size = self.terminal.get("font_size", 18)
        self.theme = self.terminal.get("theme", "Catppuccin Mocha")

    def _get_text_hash(self, text: str) -> str:
        """Get hash of voice text for change detection."""
        return hashlib.md5(text.encode()).hexdigest()[:8]

    def _get_duration(self, audio_path: Path) -> float:
        """Get audio duration using ffprobe."""
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
            capture_output=True, text=True
        )
        return float(result.stdout.strip())

    async def generate_voice_segments(self) -> dict:
        """Generate voice files for each segment. Cache and skip unchanged."""
        print("Generating voice segments...")

        segment_data = {}
        generated = 0
        cached = 0

        for segment in self.segments:
            seg_id = segment["id"]
            voice_text = segment.get("voice", "").strip()

            if not voice_text:
                continue

            seg_dir = self.segments_dir / seg_id
            seg_dir.mkdir(parents=True, exist_ok=True)

            voice_file = seg_dir / "voice.mp3"
            dur_file = seg_dir / "voice.dur"
            hash_file = seg_dir / "voice.hash"

            text_hash = self._get_text_hash(voice_text)

            # Check if cached version is still valid
            needs_regen = True
            if voice_file.exists() and hash_file.exists():
                stored_hash = hash_file.read_text().strip()
                if stored_hash == text_hash:
                    needs_regen = False
                    cached += 1

            if needs_regen:
                # Generate new voice file
                communicate = edge_tts.Communicate(
                    voice_text, self.voice_name, rate=self.voice_rate
                )
                await communicate.save(str(voice_file))

                # Store duration and hash
                duration = self._get_duration(voice_file)
                dur_file.write_text(f"{duration:.3f}")
                hash_file.write_text(text_hash)
                generated += 1
                print(f"  {seg_id}: {duration:.2f}s (generated)")
            else:
                duration = float(dur_file.read_text().strip())
                print(f"  {seg_id}: {duration:.2f}s (cached)")

            segment_data[seg_id] = {
                "voice_file": voice_file,
                "duration": duration,
                "action": segment.get("action", ""),
                "result_pause": segment.get("result_pause", self.default_pause),
            }

        print(f"  Generated: {generated}, Cached: {cached}")
        return segment_data

    def generate_vhs_tape(self, segment_data: dict) -> Path:
        """Generate VHS tape for REAL terminal recording."""
        print("Generating VHS tape for real recording...")

        tape_path = self.episode_dir / "recording.tape"
        tape_content = []

        # Header
        tape_content.append(f"Output raw.mp4")
        tape_content.append(f"Set Width {self.width}")
        tape_content.append(f"Set Height {self.height}")
        tape_content.append(f"Set FontSize {self.font_size}")
        tape_content.append(f'Set Theme "{self.theme}"')
        tape_content.append("Set TypingSpeed 50ms")
        tape_content.append('Set Shell "bash"')
        tape_content.append("")

        # Initialize clean shell
        tape_content.append("Hide")
        tape_content.append('Type "exec bash --norc --noprofile"')
        tape_content.append("Enter")
        tape_content.append("Sleep 300ms")
        tape_content.append('Type \'export PS1="$ "\'')
        tape_content.append("Enter")
        tape_content.append("Sleep 100ms")
        tape_content.append("Type clear")
        tape_content.append("Enter")
        tape_content.append("Sleep 300ms")
        tape_content.append("Show")
        tape_content.append("")

        # Track if we're in an interactive Claude session
        in_claude_session = False

        # Generate segment commands
        for segment in self.segments:
            seg_id = segment["id"]
            action = segment.get("action", "").strip()

            if seg_id not in segment_data:
                continue

            data = segment_data[seg_id]
            voice_dur = data["duration"]
            result_pause = data["result_pause"]

            tape_content.append(f"# Segment: {seg_id}")

            # Wait for voice to play + breath
            breath = 0.3
            total_wait = voice_dur + breath
            tape_content.append(f"Sleep {total_wait:.2f}s")

            # Execute REAL action
            if action:
                # Check if this starts a Claude session
                if action == "claude" or action.startswith("claude "):
                    in_claude_session = True

                # Check if this exits the session
                if action == "/exit":
                    in_claude_session = False

                # Escape for VHS
                escaped = action.replace("\\", "\\\\").replace('"', '\\"')
                tape_content.append(f'Type "{escaped}"')
                tape_content.append("Enter")

            # Wait for result (REAL output takes time)
            tape_content.append(f"Sleep {result_pause}s")
            tape_content.append("")

        with open(tape_path, "w") as f:
            f.write("\n".join(tape_content))

        print(f"  Tape saved to {tape_path}")
        return tape_path

    def build_audio_track(self, segment_data: dict) -> Path:
        """Build combined audio from voice files + silence gaps."""
        print("Building audio track...")

        audio_dir = self.episode_dir / "audio_parts"
        audio_dir.mkdir(exist_ok=True)

        concat_list = audio_dir / "concat.txt"
        parts = []

        for i, segment in enumerate(self.segments):
            seg_id = segment["id"]

            if seg_id not in segment_data:
                continue

            data = segment_data[seg_id]
            voice_file = data["voice_file"]
            result_pause = data["result_pause"]

            # Add voice file
            parts.append(f"file '{voice_file.resolve()}'")

            # Add silence: breath (0.3s) + result_pause
            breath = 0.3
            silence_dur = breath + result_pause
            silence_file = audio_dir / f"silence_{i:03d}.mp3"

            subprocess.run(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                 "-t", str(silence_dur), "-q:a", "9", "-acodec", "libmp3lame",
                 str(silence_file)],
                capture_output=True, text=True
            )
            parts.append(f"file '{silence_file.resolve()}'")

        # Write concat list
        with open(concat_list, "w") as f:
            f.write("\n".join(parts))

        # Concatenate
        audio_path = self.episode_dir / "audio.m4a"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0",
             "-i", str(concat_list), "-c:a", "aac", str(audio_path)],
            capture_output=True, text=True
        )

        duration = self._get_duration(audio_path)
        print(f"  Audio track: {duration:.1f}s")
        return audio_path

    def record_terminal(self, tape_path: Path) -> Path:
        """Record REAL terminal session with VHS."""
        print("Recording REAL terminal session...")
        print("  ⚠️  This will execute actual commands!")

        raw_video = self.episode_dir / "raw.mp4"

        result = subprocess.run(
            ["vhs", str(tape_path.resolve())],
            cwd=str(self.episode_dir),
            capture_output=True,
            text=True,
        )

        if not raw_video.exists():
            print(f"  VHS error: {result.stderr}")
            raise RuntimeError("VHS recording failed")

        duration = self._get_duration(raw_video)
        print(f"  Raw video: {duration:.1f}s")
        return raw_video

    def merge_final(self, video_path: Path, audio_path: Path) -> Path:
        """Merge video with audio track."""
        print("Merging final video...")

        final_path = self.episode_dir / "final.mp4"

        video_dur = self._get_duration(video_path)
        audio_dur = self._get_duration(audio_path)

        print(f"  Video: {video_dur:.1f}s, Audio: {audio_dur:.1f}s")

        # If video is shorter, stretch it to match audio
        if video_dur < audio_dur * 0.95:  # Allow 5% tolerance
            stretch = audio_dur / video_dur
            print(f"  Stretching video {stretch:.2f}x to match audio")

            cmd = [
                "ffmpeg", "-y",
                "-i", str(video_path),
                "-i", str(audio_path),
                "-filter_complex", f"[0:v]setpts={stretch}*PTS[v]",
                "-map", "[v]", "-map", "1:a",
                "-c:v", "libx264", "-c:a", "aac",
                "-shortest",
                str(final_path),
            ]
        else:
            # Direct merge
            cmd = [
                "ffmpeg", "-y",
                "-i", str(video_path),
                "-i", str(audio_path),
                "-c:v", "copy", "-c:a", "aac",
                "-shortest",
                str(final_path),
            ]

        subprocess.run(cmd, capture_output=True, text=True)

        final_dur = self._get_duration(final_path)
        print(f"  Final: {final_path} ({final_dur:.1f}s)")
        return final_path

    async def generate(self, skip_record: bool = False) -> Path:
        """Full generation pipeline."""
        print(f"\n{'='*60}")
        print(f"GENERATING: {self.title}")
        print(f"{'='*60}")

        # Phase 1: Generate/cache voice segments
        segment_data = await self.generate_voice_segments()

        # Phase 2: Generate VHS tape
        tape_path = self.generate_vhs_tape(segment_data)

        if skip_record:
            print("\n⚠️  Skipping recording (--skip-record)")
            print(f"  Run: vhs {tape_path}")
            return tape_path

        # Phase 3: Record REAL terminal
        raw_video = self.record_terminal(tape_path)

        # Phase 4: Build audio track
        audio_path = self.build_audio_track(segment_data)

        # Phase 5: Merge
        final_path = self.merge_final(raw_video, audio_path)

        print(f"\n{'='*60}")
        print(f"COMPLETE: {final_path}")
        print(f"{'='*60}")
        return final_path

    async def rebuild_audio_only(self) -> Path:
        """Rebuild audio track without re-recording (for timing adjustments)."""
        print(f"\n{'='*60}")
        print(f"REBUILDING AUDIO: {self.title}")
        print(f"{'='*60}")

        # Load existing voice durations
        segment_data = {}
        for segment in self.segments:
            seg_id = segment["id"]
            seg_dir = self.segments_dir / seg_id
            voice_file = seg_dir / "voice.mp3"
            dur_file = seg_dir / "voice.dur"

            if voice_file.exists() and dur_file.exists():
                segment_data[seg_id] = {
                    "voice_file": voice_file,
                    "duration": float(dur_file.read_text().strip()),
                    "result_pause": segment.get("result_pause", self.default_pause),
                }

        # Rebuild audio
        audio_path = self.build_audio_track(segment_data)

        # Re-merge if raw video exists
        raw_video = self.episode_dir / "raw.mp4"
        if raw_video.exists():
            final_path = self.merge_final(raw_video, audio_path)
            print(f"\n✓ Rebuilt: {final_path}")
            return final_path
        else:
            print(f"\n✓ Audio rebuilt. Run full generation to create video.")
            return audio_path


async def main():
    parser = argparse.ArgumentParser(
        description="Voice-Led Real Terminal Recording",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Full generation (records real terminal)
  python generate_real.py episode-01/script.yaml

  # Generate voice + tape only (no recording)
  python generate_real.py episode-01/script.yaml --skip-record

  # Rebuild audio after adjusting result_pause values
  python generate_real.py episode-01/script.yaml --rebuild-audio
"""
    )
    parser.add_argument("script", type=Path, help="Path to script.yaml")
    parser.add_argument("--skip-record", action="store_true",
                        help="Skip terminal recording (voice + tape only)")
    parser.add_argument("--rebuild-audio", action="store_true",
                        help="Rebuild audio track only (no re-recording)")
    args = parser.parse_args()

    generator = RealVideoGenerator(args.script)

    if args.rebuild_audio:
        await generator.rebuild_audio_only()
    else:
        await generator.generate(skip_record=args.skip_record)


if __name__ == "__main__":
    asyncio.run(main())
