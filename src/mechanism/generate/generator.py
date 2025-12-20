"""Main video generator orchestrating all components."""

from pathlib import Path

import yaml

from .voice import VoiceGenerator
from .tape import TapeGenerator
from .record import TerminalRecorder
from .merge import VideoMerger


class RealVideoGenerator:
    """Voice-led real terminal recording generator."""

    def __init__(self, script_path: Path):
        self.script_path = Path(script_path)
        self.episode_dir = self.script_path.parent
        self.segments_dir = self.episode_dir / "segments"

        with open(script_path) as f:
            self.script = yaml.safe_load(f)

        self.title = self.script.get("title", "Episode")
        self.settings = self.script.get("settings", {})
        self.voice_name = self.settings.get("voice", "en-GB-SoniaNeural")
        self.voice_rate = self.settings.get("rate", "+7%")
        self.default_pause = self.settings.get("default_result_pause", 1.0)
        self.segments = self.script.get("segments", [])

        # Terminal settings
        terminal = self.script.get("terminal", {})
        self.width = terminal.get("width", 1200)
        self.height = terminal.get("height", 700)
        self.font_size = terminal.get("font_size", 18)
        self.theme = terminal.get("theme", "Catppuccin Mocha")

        # Initialize components
        self.voice_gen = VoiceGenerator(self.voice_name, self.voice_rate)
        self.tape_gen = TapeGenerator(
            self.width, self.height, self.font_size, self.theme
        )
        self.recorder = TerminalRecorder()
        # Disable video analysis - use calculated timestamps from tape timing
        # Video analysis detects too many false activity periods (cursor blinks, etc.)
        self.merger = VideoMerger(use_video_analysis=False)

        # Store tape path for merge
        self.tape_path = None

    async def generate_voice_segments(self) -> dict:
        """Generate voice files for each segment."""
        print("Generating voice segments...")

        segment_data = {}
        generated = 0
        cached = 0

        for segment in self.segments:
            seg_id = segment.get("id", "")
            voice_text = segment.get("voice", "").strip()

            if not voice_text:
                continue

            voice_file, duration = await self.voice_gen.generate_segment(
                voice_text, self.segments_dir, seg_id
            )

            # Check if it was cached
            hash_file = self.segments_dir / seg_id / "voice.hash"
            if hash_file.exists():
                cached += 1
            else:
                generated += 1

            segment_data[seg_id] = {
                "voice_file": voice_file,
                "duration": duration,
                "action": segment.get("action", ""),
                "result_pause": segment.get("result_pause", self.default_pause),
            }

            status = "generated" if generated > cached else "cached"
            print(f"  {seg_id}: {duration:.2f}s ({status})")

        print(f"  Generated: {generated}, Cached: {cached}")
        return segment_data

    def generate_vhs_tape(self, segment_data: dict) -> Path:
        """Generate VHS tape for recording."""
        print("Generating VHS tape...")
        self.tape_path = self.episode_dir / "recording.tape"
        self.tape_gen.generate(self.segments, segment_data, self.tape_path)
        print(f"  Tape saved to {self.tape_path}")
        return self.tape_path

    def record_terminal(self, tape_path: Path) -> Path:
        """Record terminal session."""
        print("Recording terminal session...")
        print("  Warning: This will execute actual commands!")
        raw_video = self.recorder.record(tape_path, self.episode_dir)
        print(f"  Raw video: {raw_video}")
        return raw_video

    def merge_final(self, video_path: Path, segment_data: dict) -> Path:
        """Merge video with per-segment audio overlay.

        Uses calculated video timestamps to place each voice segment
        at the correct position, avoiding uniform stretch desync.
        """
        print("Merging with per-segment sync...")
        final_path = self.episode_dir / "final.mp4"
        self.merger.merge(
            video_path,
            self.segments,
            segment_data,
            self.tape_path,
            final_path,
        )
        print(f"  Final: {final_path}")
        return final_path

    async def generate(self, skip_record: bool = False) -> Path:
        """Full generation pipeline."""
        print(f"\n{'='*60}")
        print(f"GENERATING: {self.title}")
        print(f"{'='*60}")

        # Phase 1: Generate voice segments (always fresh to avoid stale cache)
        segment_data = await self.generate_voice_segments()

        # Phase 2: Generate VHS tape with fresh durations
        tape_path = self.generate_vhs_tape(segment_data)

        if skip_record:
            print(f"\nSkipping recording (--skip-record)")
            print(f"  Run: vhs {tape_path}")
            return tape_path

        # Phase 3: Record terminal
        raw_video = self.record_terminal(tape_path)

        # Phase 4: Merge with per-segment audio overlay
        # This overlays each voice at calculated video timestamps
        # instead of uniform stretch (fixes voice/screen desync)
        final_path = self.merge_final(raw_video, segment_data)

        print(f"\n{'='*60}")
        print(f"COMPLETE: {final_path}")
        print(f"{'='*60}")
        return final_path

    async def rebuild_merge_only(self) -> Path:
        """Rebuild merged video using existing raw video and voice files.

        Useful for testing sync fixes without re-recording.
        """
        print(f"\n{'='*60}")
        print(f"REBUILDING MERGE: {self.title}")
        print(f"{'='*60}")

        # Load existing voice durations
        segment_data = {}
        for segment in self.segments:
            seg_id = segment.get("id", "")
            seg_dir = self.segments_dir / seg_id
            voice_file = seg_dir / "voice.mp3"
            dur_file = seg_dir / "voice.dur"

            if voice_file.exists() and dur_file.exists():
                segment_data[seg_id] = {
                    "voice_file": voice_file,
                    "duration": float(dur_file.read_text().strip()),
                    "result_pause": segment.get("result_pause", self.default_pause),
                }

        # Set tape path
        self.tape_path = self.episode_dir / "recording.tape"

        # Re-merge if raw video exists
        raw_video = self.episode_dir / "raw.mp4"
        if raw_video.exists() and self.tape_path.exists():
            final_path = self.merge_final(raw_video, segment_data)
            print(f"\nRebuilt: {final_path}")
            return final_path
        else:
            print(f"\nMissing raw.mp4 or recording.tape. Run full generation.")
            return self.episode_dir
