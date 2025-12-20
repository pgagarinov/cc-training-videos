#!/usr/bin/env python3
"""
Video Tutorial Generator - Voice-First Phrase-Based Sync

Flow: VOICE → breath → ACTION → result pause → repeat

Generates video tutorials from YAML scripts by:
1. Generating TTS audio FIRST to get exact durations
2. Creating VHS tape with voice-synchronized timing
3. Building combined audio track with silence gaps for actions
4. Merging silent video with audio track
"""

import argparse
import asyncio
import json
import os
import subprocess
import tempfile
from pathlib import Path

import edge_tts
import yaml


class VideoGenerator:
    def __init__(self, script_path: Path, output_dir: Path, mode: str = "simulated"):
        self.script_path = script_path
        self.output_dir = output_dir
        self.mode = mode
        self.output_dir.mkdir(parents=True, exist_ok=True)

        with open(script_path) as f:
            self.script = yaml.safe_load(f)

        self.title = self.script.get("title", "Tutorial")
        self.voice_config = self.script.get("voice", {})
        self.terminal_config = self.script.get("terminal", {})
        self.segments = self.script.get("segments", [])

        # Collect all simulated responses for the fake command scripts
        self.responses = []
        self.response_counter = 0

        # For live mode, create capture directory
        if self.mode == "live":
            self.capture_dir = self.output_dir / "capture"
            self.capture_dir.mkdir(parents=True, exist_ok=True)

    def configure_api_key(self) -> tuple[list[str], list[str]]:
        """
        Configure API key for VHS recording.

        Returns:
            tuple of (vhs_env_lines, bashrc_lines) for different configuration methods
        """
        vhs_env_lines = []
        bashrc_lines = []

        # Method 1: Check ANTHROPIC_API_KEY environment variable
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if api_key:
            # Use VHS Env command (preferred - cleanest for VHS)
            vhs_env_lines.append(f'Env ANTHROPIC_API_KEY "{api_key}"')
            # Also add to bashrc as fallback
            bashrc_lines.append(f'export ANTHROPIC_API_KEY="{api_key}"')
            print("  Using ANTHROPIC_API_KEY from environment")
            return vhs_env_lines, bashrc_lines

        # Method 2: Check for .env file in home directory
        env_file = Path.home() / ".anthropic" / ".env"
        if env_file.exists():
            bashrc_lines.append(f'source "{env_file}"')
            print(f"  Using API key from {env_file}")
            return vhs_env_lines, bashrc_lines

        # Method 3: No API key found - rely on existing Claude CLI authentication
        # (works for subscription users with OAuth in keychain)
        print("  No ANTHROPIC_API_KEY found - using existing Claude CLI authentication")
        return vhs_env_lines, bashrc_lines

    async def generate_voice_segments(self) -> list[Path]:
        """Generate TTS voice files and measure exact durations. Must run FIRST."""
        print("Generating voice segments...")

        voice = self.voice_config.get("name", "en-GB-SoniaNeural")
        rate = self.voice_config.get("rate", "+7%")  # Slightly faster for better pacing

        audio_dir = self.output_dir / "audio_segments"
        audio_dir.mkdir(exist_ok=True)

        self.voice_files = []
        self.voice_durations = []  # Exact TTS durations for VHS timing

        for i, segment in enumerate(self.segments):
            narration = segment.get("narration", "").strip()
            if narration:
                segment_path = audio_dir / f"voice_{i:03d}.mp3"
                communicate = edge_tts.Communicate(narration, voice, rate=rate)
                await communicate.save(str(segment_path))

                # Get exact audio duration
                duration = self._get_audio_duration(segment_path)
                self.voice_durations.append(duration)
                self.voice_files.append(segment_path)
                print(f"  Segment {i}: {duration:.2f}s")
            else:
                self.voice_durations.append(0)
                self.voice_files.append(None)

        # Calculate action time for each segment (breath + action + result_pause)
        self.action_times = []
        for segment in self.segments:
            simulate = segment.get("terminal", {}).get("simulate", [])
            result_pause = segment.get("result_pause", 0.8)  # Default result viewing time
            if simulate:
                # 0.2s breath + action execution time + result_pause
                action_time = 0.2 + self._estimate_action_time(simulate) + result_pause
            else:
                action_time = 0
            self.action_times.append(action_time)

        print(f"  Generated {sum(1 for v in self.voice_files if v)} voice files")
        return self.voice_files

    def _get_audio_duration(self, audio_path: Path) -> float:
        """Get audio duration using ffprobe."""
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
            capture_output=True, text=True
        )
        return float(result.stdout.strip())

    def _estimate_action_time(self, simulate: list) -> float:
        """Estimate how long terminal actions will take."""
        time = 0
        for item in simulate:
            if "type" in item:
                # Typing at 70ms per char + 300ms pause
                time += len(item["type"]) * 0.07 + 0.3
            elif "enter" in item:
                time += 0.15
            elif "pause" in item:
                time += item["pause"]
            elif "clear" in item:
                time += 0.2
        return time

    def build_combined_audio(self) -> Path:
        """Build combined audio track with silence gaps for actions."""
        print("Building combined audio track...")

        audio_dir = self.output_dir / "audio_segments"
        audio_path = self.output_dir / "narration.mp3"
        concat_list = audio_dir / "concat.txt"

        with open(concat_list, "w") as f:
            for i, segment in enumerate(self.segments):
                # Add voice file if exists
                if self.voice_files[i]:
                    f.write(f"file '{self.voice_files[i].resolve()}'\n")

                # Add silence for action time (breath + action + result_pause)
                if self.action_times[i] > 0:
                    silence_path = audio_dir / f"silence_{i:03d}.mp3"
                    subprocess.run(
                        ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                         "-t", str(self.action_times[i]), "-q:a", "9", "-acodec", "libmp3lame",
                         str(silence_path)],
                        capture_output=True, text=True
                    )
                    f.write(f"file '{silence_path.resolve()}'\n")

        # Concatenate all audio
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0",
             "-i", str(concat_list), "-c", "copy", str(audio_path)],
            capture_output=True, text=True
        )

        total_duration = self._get_audio_duration(audio_path)
        print(f"  Combined audio: {total_duration:.1f}s")
        return audio_path

    def generate_subtitles(self) -> Path:
        """Generate SRT subtitles synced with voice-first timing."""
        print("Generating subtitles...")

        srt_path = self.output_dir / "subtitles.srt"
        srt_content = []

        current_time = 0
        subtitle_idx = 1
        for i, segment in enumerate(self.segments):
            narration = segment.get("narration", "").strip()
            voice_duration = self.voice_durations[i] if hasattr(self, 'voice_durations') else 0
            action_time = self.action_times[i] if hasattr(self, 'action_times') else 0

            if narration and voice_duration > 0:
                start_time = self._format_srt_time(current_time)
                end_time = self._format_srt_time(current_time + voice_duration)

                # Clean up narration for subtitles
                subtitle_text = narration.replace("\n", " ")

                srt_content.append(f"{subtitle_idx}")
                srt_content.append(f"{start_time} --> {end_time}")
                srt_content.append(subtitle_text.strip())
                srt_content.append("")
                subtitle_idx += 1

            # Advance: voice duration + action time (silence gap)
            current_time += voice_duration + action_time

        with open(srt_path, "w") as f:
            f.write("\n".join(srt_content))

        print(f"  Subtitles saved to {srt_path}")
        return srt_path

    def _format_srt_time(self, seconds: float) -> str:
        """Format seconds as SRT timestamp (HH:MM:SS,mmm)."""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int((seconds % 1) * 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

    def generate_response_scripts(self) -> Path:
        """Generate fake claude executable that outputs predefined responses."""
        scripts_dir = self.output_dir / "scripts"
        scripts_dir.mkdir(exist_ok=True)

        # Parse all segments to build claude invocations
        # Each invocation of "claude" command gets its own entry
        invocations = []
        current_invocation = None

        for segment in self.segments:
            terminal = segment.get("terminal", {})
            simulate = terminal.get("simulate", [])

            pending_output = None
            for item in simulate:
                if "type" in item:
                    cmd = item["type"].strip()
                    # Check if this is a claude command (at bash level, not inside session)
                    if cmd.startswith("claude") or cmd.startswith("echo") and "claude" in cmd:
                        # Save previous invocation if exists
                        if current_invocation is not None:
                            invocations.append(current_invocation)
                        current_invocation = {"cmd": cmd, "responses": []}
                    elif current_invocation is not None:
                        # This is input to current claude session
                        current_invocation["pending_input"] = cmd
                elif "output" in item:
                    output = item["output"].rstrip()
                    # Strip trailing prompt lines ($ or >) since bash/claude will provide them
                    lines = output.split('\n')
                    while lines and lines[-1].strip() in ('$', '>', '$ ', '> '):
                        lines.pop()
                    output = '\n'.join(lines)
                    if current_invocation is not None and output:
                        current_invocation["responses"].append(output)

        # Don't forget the last invocation
        if current_invocation is not None:
            invocations.append(current_invocation)

        # Create the fake claude as a Python script
        fake_claude = scripts_dir / "claude"
        with open(fake_claude, "w") as f:
            f.write("#!/usr/bin/env python3\n")
            f.write("import sys\n")
            f.write("import os\n\n")
            f.write("# Read invocation counter\n")
            f.write("counter_file = '/tmp/fake_claude_counter'\n")
            f.write("if os.path.exists(counter_file):\n")
            f.write("    with open(counter_file) as cf:\n")
            f.write("        invocation = int(cf.read().strip())\n")
            f.write("else:\n")
            f.write("    invocation = 0\n\n")

            f.write("# All invocations\n")
            f.write("invocations = [\n")

            for inv in invocations:
                responses_str = "["
                for resp in inv["responses"]:
                    escaped = resp.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
                    responses_str += f'"""{escaped}""", '
                responses_str += "]"
                f.write(f"    {responses_str},\n")

            f.write("]\n\n")

            f.write("# Increment counter for next invocation\n")
            f.write("with open(counter_file, 'w') as cf:\n")
            f.write("    cf.write(str(invocation + 1))\n\n")

            f.write("if invocation < len(invocations):\n")
            f.write("    responses = invocations[invocation]\n")
            f.write("    if responses:\n")
            f.write("        # First response is usually the banner/immediate output\n")
            f.write("        print(responses[0])\n")
            f.write("        sys.stdout.flush()\n")
            f.write("        # If there are more responses, this is interactive\n")
            f.write("        if len(responses) > 1:\n")
            f.write("            print('> ', end='', flush=True)\n")
            f.write("            resp_idx = 1\n")
            f.write("            for line in sys.stdin:\n")
            f.write("                if resp_idx < len(responses):\n")
            f.write("                    print(responses[resp_idx])\n")
            f.write("                    resp_idx += 1\n")
            f.write("                    sys.stdout.flush()\n")
            f.write("                    # Exit if this is the last response\n")
            f.write("                    if resp_idx >= len(responses):\n")
            f.write("                        break\n")
            f.write("                    # Print prompt for next input\n")
            f.write("                    print('> ', end='', flush=True)\n")

        fake_claude.chmod(0o755)
        print(f"  Generated fake claude with {len(invocations)} invocations")
        return scripts_dir

    def _escape_for_vhs(self, text: str) -> str:
        """Escape text for use in VHS Type commands."""
        # Escape backslashes first, then double quotes
        return text.replace("\\", "\\\\").replace('"', '\\"')

    def _print_output_lines(self, tape_content: list, output: str, typing_speed: int = 0):
        """Add commands to print output lines to VHS tape."""
        lines = output.rstrip().split("\n")
        for line in lines:
            # VHS has limited quote handling, so we simplify:
            # - Remove apostrophes (they cause parsing issues)
            # - Use single quotes around the entire Type command
            # - Escape double quotes for the echo command
            safe_line = line.replace("'", "")  # Remove apostrophes
            safe_line = safe_line.replace('"', '\\"')  # Escape double quotes for shell
            tape_content.append("Hide")
            tape_content.append(f'Type \'echo "{safe_line}"\'')
            tape_content.append("Enter")
            if typing_speed > 0:
                tape_content.append(f"Sleep {typing_speed}ms")
            else:
                tape_content.append("Sleep 10ms")
            tape_content.append("Show")

    def generate_vhs_tape(self, scripts_dir: Path) -> Path:
        """Generate VHS tape with voice-first timing: VOICE → breath → ACTION → result_pause."""
        print("Generating VHS tape (voice-first sync)...")

        tape_path = self.output_dir / "terminal.tape"
        tape_content = []

        # Header settings
        width = self.terminal_config.get("width", 1200)
        height = self.terminal_config.get("height", 700)
        font_size = self.terminal_config.get("font_size", 18)
        theme = self.terminal_config.get("theme", "Catppuccin Mocha")

        tape_content.append("Output terminal.mp4")
        tape_content.append(f"Set Width {width}")
        tape_content.append(f"Set Height {height}")
        tape_content.append(f"Set FontSize {font_size}")
        tape_content.append(f'Set Theme "{theme}"')
        tape_content.append("Set TypingSpeed 70ms")
        abs_scripts_dir = str(scripts_dir.resolve())

        # Create bashrc with fake claude alias
        rcfile = scripts_dir / "bashrc"
        with open(rcfile, "w") as f:
            f.write("rm -f /tmp/fake_claude_counter\n")
            f.write(f'alias claude="{abs_scripts_dir}/claude"\n')
            f.write('export PS1="$ "\n')
        rcfile.chmod(0o644)

        tape_content.append('Set Shell "bash"')
        tape_content.append("")

        # Initialize shell
        tape_content.append("Hide")
        tape_content.append('Type "exec bash --norc --noprofile"')
        tape_content.append("Enter")
        tape_content.append("Sleep 300ms")
        tape_content.append(f'Type "source {abs_scripts_dir}/bashrc && clear"')
        tape_content.append("Enter")
        tape_content.append("Sleep 500ms")
        tape_content.append("Show")
        tape_content.append("")

        for seg_idx, segment in enumerate(self.segments):
            terminal = segment.get("terminal", {})
            voice_duration = self.voice_durations[seg_idx] if hasattr(self, 'voice_durations') else 0
            result_pause = segment.get("result_pause", 0.8)
            segment_id = segment.get("id", f"segment_{seg_idx}")

            tape_content.append(f"# Segment {seg_idx}: {segment_id}")

            if terminal.get("show", True) is False:
                # Non-terminal segment - just wait for voice
                if voice_duration > 0:
                    tape_content.append(f"Sleep {voice_duration:.2f}s")
                tape_content.append("")
                continue

            # VOICE-FIRST FLOW:
            # 1. Voice plays (sleep for voice duration)
            if voice_duration > 0:
                tape_content.append(f"Sleep {voice_duration:.2f}s  # voice plays")

            # 2. Breath before action
            simulate = terminal.get("simulate", [])
            if simulate:
                tape_content.append("Sleep 200ms  # breath")

                # 3. Execute terminal actions
                for item in simulate:
                    if "type" in item:
                        escaped = self._escape_for_vhs(item["type"])
                        tape_content.append(f'Type "{escaped}"')
                        tape_content.append("Sleep 300ms")
                    elif "enter" in item:
                        tape_content.append("Enter")
                        tape_content.append("Sleep 150ms")
                    elif "output" in item:
                        # Brief wait for output to render
                        tape_content.append("Sleep 100ms")
                    elif "pause" in item:
                        tape_content.append(f"Sleep {int(item['pause'] * 1000)}ms")
                    elif "clear" in item:
                        tape_content.append("Hide")
                        tape_content.append("Ctrl+l")
                        tape_content.append("Sleep 100ms")
                        tape_content.append("Show")

                # 4. Result pause - viewer reads output
                tape_content.append(f"Sleep {int(result_pause * 1000)}ms  # result pause")

            tape_content.append("")

        with open(tape_path, "w") as f:
            f.write("\n".join(tape_content))

        print(f"  VHS tape saved to {tape_path}")
        return tape_path

    def generate_live_vhs_tape(self) -> Path:
        """Generate VHS tape file for live Claude recording (no fake script)."""
        print("Generating live VHS tape file...")

        tape_path = self.capture_dir / "terminal.tape"
        tape_content = []

        # Header settings
        width = self.terminal_config.get("width", 1200)
        height = self.terminal_config.get("height", 700)
        font_size = self.terminal_config.get("font_size", 18)
        theme = self.terminal_config.get("theme", "Catppuccin Mocha")

        tape_content.append("Output terminal_raw.mp4")
        tape_content.append(f"Set Width {width}")
        tape_content.append(f"Set Height {height}")
        tape_content.append(f"Set FontSize {font_size}")
        tape_content.append(f'Set Theme "{theme}"')
        tape_content.append("Set TypingSpeed 70ms")
        tape_content.append('Set Shell "bash"')
        tape_content.append("")

        # Get API key configuration (VHS Env lines must come after Set commands)
        vhs_env_lines, bashrc_lines = self.configure_api_key()

        # Add VHS Env commands for API key
        for line in vhs_env_lines:
            tape_content.append(line)
        if vhs_env_lines:
            tape_content.append("")

        # Create bashrc for live mode (no fake claude alias!)
        scripts_dir = self.capture_dir / "scripts"
        scripts_dir.mkdir(exist_ok=True)
        rcfile = scripts_dir / "bashrc"
        with open(rcfile, "w") as f:
            # Add any bashrc-based API key configuration
            for line in bashrc_lines:
                f.write(f"{line}\n")
            # Clean prompt
            f.write('export PS1="$ "\n')
        rcfile.chmod(0o644)

        abs_scripts_dir = str(scripts_dir.resolve())

        # Start clean bash and source our bashrc
        tape_content.append("Hide")
        tape_content.append('Type "exec bash --norc --noprofile"')
        tape_content.append("Enter")
        tape_content.append("Sleep 300ms")
        tape_content.append(f'Type "source {abs_scripts_dir}/bashrc && clear"')
        tape_content.append("Enter")
        tape_content.append("Sleep 500ms")
        tape_content.append("Show")
        tape_content.append("")

        # Process segments - use prompts from simulate blocks but wait for real responses
        for seg_idx, segment in enumerate(self.segments):
            terminal = segment.get("terminal", {})
            segment_id = segment.get("id", f"segment_{seg_idx}")

            tape_content.append(f"# Segment {seg_idx}: {segment_id}")

            if terminal.get("show", True) is False:
                # Non-terminal segment - just add a brief pause
                tape_content.append("Sleep 2s")
                tape_content.append("")
                continue

            # Get simulate block - in live mode, we execute commands but wait for real output
            simulate = terminal.get("simulate", [])
            if simulate:
                for item in simulate:
                    if "type" in item:
                        cmd = item["type"]
                        escaped = self._escape_for_vhs(cmd)
                        tape_content.append(f'Type "{escaped}"')
                        tape_content.append("Sleep 300ms")
                    elif "enter" in item:
                        tape_content.append("Enter")
                        # Wait generously for real Claude response
                        tape_content.append("Sleep 20s")
                    elif "pause" in item:
                        tape_content.append(f"Sleep {int(item['pause'] * 1000)}ms")
                    elif "clear" in item:
                        tape_content.append("Hide")
                        tape_content.append("Ctrl+l")
                        tape_content.append("Sleep 100ms")
                        tape_content.append("Show")
                    elif "newline" in item:
                        tape_content.append("Enter")
                        tape_content.append("Sleep 100ms")
                    # Skip "output" items - we're capturing real output

            tape_content.append("Sleep 1s")
            tape_content.append("")

        with open(tape_path, "w") as f:
            f.write("\n".join(tape_content))

        print(f"  Live VHS tape saved to {tape_path}")
        return tape_path

    def record_terminal(self, tape_path: Path, output_dir: Path = None) -> Path:
        """Run VHS to record terminal video."""
        print("Recording terminal with VHS...")

        if output_dir is None:
            output_dir = self.output_dir

        # Determine expected video filename from tape file
        video_filename = "terminal.mp4"
        with open(tape_path) as f:
            for line in f:
                if line.startswith("Output "):
                    video_filename = line.split(" ", 1)[1].strip()
                    break

        video_path = output_dir / video_filename

        # VHS needs absolute paths to work correctly
        abs_tape_path = tape_path.resolve()
        abs_output_dir = output_dir.resolve()

        # VHS outputs progress to stderr, so we just check if the file was created
        result = subprocess.run(
            ["vhs", str(abs_tape_path)],
            cwd=str(abs_output_dir),
            capture_output=True,
            text=True,
        )

        if not video_path.exists():
            print(f"  VHS error: {result.stderr}")
            raise RuntimeError("VHS recording failed - no output file created")

        print(f"  Terminal video saved to {video_path}")
        return video_path

    def _get_video_duration(self, video_path: Path) -> float:
        """Get video duration in seconds using ffprobe."""
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(video_path)],
            capture_output=True, text=True
        )
        return float(result.stdout.strip())

    def generate_capture_manifest(self, video_path: Path) -> Path:
        """Generate capture manifest with timing data for post-production."""
        print("Generating capture manifest...")

        manifest = {
            "video_file": str(video_path.name),
            "total_duration": self._get_video_duration(video_path),
            "segments": [],
            "notes": "Review the captured video and update narration in YAML for post-production"
        }

        # Create placeholder entries for each segment
        for i, segment in enumerate(self.segments):
            segment_data = {
                "id": segment.get("id", f"segment_{i}"),
                "narration_draft": segment.get("narration", "").strip()[:100] + "..." if segment.get("narration") else "",
                "response_text": "[REVIEW VIDEO - transcribe response here]",
                "notes": ""
            }
            manifest["segments"].append(segment_data)

        manifest_path = self.capture_dir / "capture_manifest.json"
        with open(manifest_path, "w") as f:
            json.dump(manifest, f, indent=2)

        print(f"  Manifest saved to {manifest_path}")
        return manifest_path

    async def capture(self) -> Path:
        """Phase 1: Capture real Claude responses."""
        if self.mode != "live":
            raise ValueError("capture() only works in live mode")

        print(f"\n{'='*60}")
        print(f"LIVE CAPTURE: {self.title}")
        print(f"{'='*60}")

        # Generate VHS tape for live recording
        tape_path = self.generate_live_vhs_tape()

        # Record terminal with real Claude
        video_path = self.record_terminal(tape_path, self.capture_dir)

        # Generate capture manifest
        manifest_path = self.generate_capture_manifest(video_path)

        print(f"\n{'='*60}")
        print("CAPTURE COMPLETE!")
        print(f"{'='*60}")
        print(f"  Video: {video_path}")
        print(f"  Manifest: {manifest_path}")
        print()
        print("Next steps:")
        print("  1. Review the captured video")
        print("  2. Update YAML narration to match actual responses")
        print("  3. Run: python generate_video.py <script> --mode live --phase post-produce")

        return manifest_path

    async def post_produce(self) -> Path:
        """Phase 2: Generate narration and combine with captured video."""
        if self.mode != "live":
            raise ValueError("post_produce() only works in live mode")

        manifest_path = self.capture_dir / "capture_manifest.json"
        if not manifest_path.exists():
            raise ValueError(
                f"Capture manifest not found: {manifest_path}\n"
                "Run capture phase first: --mode live --phase capture"
            )

        print(f"\n{'='*60}")
        print(f"POST-PRODUCTION: {self.title}")
        print(f"{'='*60}")

        # Load manifest for video info
        with open(manifest_path) as f:
            manifest = json.load(f)

        raw_video = self.capture_dir / manifest["video_file"]
        if not raw_video.exists():
            raise ValueError(f"Captured video not found: {raw_video}")

        # Generate audio from (updated) narration in YAML
        audio_path = await self.generate_audio()

        # Generate subtitles
        subtitle_path = self.generate_subtitles()

        # Combine video with new narration
        final_path = self.combine_video(raw_video, audio_path, subtitle_path)

        print(f"\n{'='*60}")
        print("POST-PRODUCTION COMPLETE!")
        print(f"{'='*60}")
        print(f"  Final video: {final_path}")

        return final_path

    def combine_video(
        self, video_path: Path, audio_path: Path, subtitle_path: Path
    ) -> Path:
        """Merge video with audio, stretching video to match audio duration."""
        print("Merging video with audio...")

        final_path = self.output_dir / f"{self.script_path.stem}.mp4"
        temp_path = self.output_dir / f"{self.script_path.stem}_temp.mp4"

        video_duration = self._get_video_duration(video_path)
        audio_duration = self._get_audio_duration(audio_path)

        # Calculate stretch factor (VHS often runs faster than expected)
        stretch_factor = audio_duration / video_duration
        print(f"  Video: {video_duration:.1f}s, Audio: {audio_duration:.1f}s, Stretch: {stretch_factor:.2f}x")

        # Step 1: Stretch video to match audio duration using setpts
        cmd_stretch = [
            "ffmpeg", "-y",
            "-i", str(video_path),
            "-i", str(audio_path),
            "-filter_complex", f"[0:v]setpts={stretch_factor}*PTS[v]",
            "-map", "[v]", "-map", "1:a",
            "-c:v", "libx264", "-c:a", "aac",
            "-shortest",
            str(temp_path),
        ]
        subprocess.run(cmd_stretch, capture_output=True, text=True)

        # Step 2: Add subtitles
        cmd_subs = [
            "ffmpeg", "-y",
            "-i", str(temp_path),
            "-vf", f"subtitles={subtitle_path}:force_style='FontSize=12,PrimaryColour=&HFFFFFF&,OutlineColour=&H000000&,Outline=1,MarginV=20'",
            "-c:a", "copy",
            str(final_path),
        ]
        result = subprocess.run(cmd_subs, capture_output=True, text=True)

        if result.returncode != 0:
            print(f"  Subtitle error, using video without: {result.stderr[:200]}")
            temp_path.rename(final_path)

        # Cleanup
        if temp_path.exists():
            temp_path.unlink()

        print(f"  Final video: {final_path}")
        return final_path

    def print_timeline(self):
        """Print timeline/transcript for dry-run verification."""
        print(f"\n{'='*70}")
        print(f"TIMELINE: {self.title}")
        print(f"{'='*70}\n")

        current_time = 0.0
        total_narration = 0.0
        total_action = 0.0

        for i, segment in enumerate(self.segments):
            segment_id = segment.get("id", f"segment_{i}")
            narration = segment.get("narration", "").strip()
            duration = segment.get("duration", 5)
            terminal = segment.get("terminal", {})
            simulate = terminal.get("simulate", [])
            has_actions = len(simulate) > 0
            action_time = 1.0 if has_actions else 0  # 1s pause after actions

            # Print segment header
            print(f"[{current_time:6.1f}s] ── SEGMENT {i}: {segment_id} ──")

            # Print narration
            if narration:
                narration_preview = narration.replace('\n', ' ')[:60]
                print(f"          NARRATION ({duration}s): \"{narration_preview}...\"")
                total_narration += duration

            # Print actions
            if has_actions:
                print(f"          ACTIONS:")
                for item in simulate:
                    if "type" in item:
                        print(f"            → Type: \"{item['type']}\"")
                    elif "enter" in item:
                        print(f"            → [Enter]")
                    elif "output" in item:
                        output_preview = item['output'].strip().split('\n')[0][:40]
                        print(f"            → Output: \"{output_preview}...\"")
                    elif "pause" in item:
                        print(f"            → Pause: {item['pause']}s")
                    elif "clear" in item:
                        print(f"            → [Clear screen]")
                print(f"          + 1.0s pause before next segment")
                total_action += action_time

            current_time += duration + action_time
            print()

        print(f"{'='*70}")
        print(f"SUMMARY:")
        print(f"  Total segments:      {len(self.segments)}")
        print(f"  Narration time:      {total_narration:.1f}s")
        print(f"  Action pauses:       {total_action:.1f}s")
        print(f"  Estimated duration:  {current_time:.1f}s ({current_time/60:.1f} min)")
        print(f"{'='*70}\n")

    async def generate(self, no_audio: bool = False) -> Path:
        """Generate video with voice-first sync: VOICE → breath → ACTION → result_pause."""
        print(f"\n{'='*60}")
        print(f"GENERATING: {self.title}")
        print(f"{'='*60}")

        if no_audio:
            # Quick preview mode - use YAML duration estimates
            print("(Preview mode - no audio)")
            self.voice_durations = []
            self.voice_files = []
            self.action_times = []
            for segment in self.segments:
                self.voice_durations.append(segment.get("duration", 3))
                self.voice_files.append(None)
                simulate = segment.get("terminal", {}).get("simulate", [])
                result_pause = segment.get("result_pause", 0.8)
                if simulate:
                    self.action_times.append(0.2 + self._estimate_action_time(simulate) + result_pause)
                else:
                    self.action_times.append(0)
        else:
            # Step 1: Generate voice files FIRST (get exact durations)
            await self.generate_voice_segments()

        # Step 2: Generate fake claude scripts
        scripts_dir = self.generate_response_scripts()

        # Step 3: Generate VHS tape with voice-synced timing
        tape_path = self.generate_vhs_tape(scripts_dir)

        # Step 4: Record silent video
        video_path = self.record_terminal(tape_path)

        if no_audio:
            print(f"\n{'='*60}")
            print(f"Preview video: {video_path}")
            print("Run without --no-audio for full generation with voice")
            return video_path

        # Step 5: Build combined audio track
        audio_path = self.build_combined_audio()

        # Step 6: Generate subtitles
        subtitle_path = self.generate_subtitles()

        # Step 7: Merge video with audio
        final_path = self.combine_video(video_path, audio_path, subtitle_path)

        print(f"\n{'='*60}")
        print(f"COMPLETE: {final_path}")
        print(f"{'='*60}")
        return final_path


async def main():
    parser = argparse.ArgumentParser(
        description="Generate video tutorial from YAML script",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Step 1: Check timeline/transcript (no generation)
  python generate_video.py scripts/episode_01.yaml --dry-run

  # Step 2: Generate video without audio (fast preview)
  python generate_video.py scripts/episode_01.yaml --no-audio

  # Step 3: Generate full video with audio
  python generate_video.py scripts/episode_01.yaml

  # Live mode - capture real Claude responses
  python generate_video.py scripts/episode_01.yaml --mode live --phase capture
"""
    )
    parser.add_argument("script", type=Path, help="Path to YAML script file")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("output"),
        help="Output directory",
    )
    parser.add_argument(
        "--mode",
        choices=["simulated", "live"],
        default="simulated",
        help="simulated: use fake Claude with predefined outputs (default); "
             "live: use real Claude CLI",
    )
    parser.add_argument(
        "--phase",
        choices=["capture", "post-produce", "full"],
        default="full",
        help="For live mode: capture, post-produce, or full",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print timeline/transcript without generating anything",
    )
    parser.add_argument(
        "--no-audio",
        action="store_true",
        help="Generate video only (skip TTS) for quick preview",
    )
    args = parser.parse_args()

    generator = VideoGenerator(args.script, args.output, mode=args.mode)

    # Dry-run mode - just print timeline
    if args.dry_run:
        generator.print_timeline()
        return

    if args.mode == "simulated":
        # Simulated mode with fake Claude
        await generator.generate(no_audio=args.no_audio)
    else:
        # Live mode with real Claude
        if args.phase == "capture":
            await generator.capture()
        elif args.phase == "post-produce":
            await generator.post_produce()
        else:
            # Full pipeline with pause for review
            await generator.capture()
            print()
            print("=" * 60)
            print("REVIEW PHASE")
            print("=" * 60)
            print("Please review the captured video and update the YAML")
            print("narration to match the actual Claude responses.")
            print()
            input("Press Enter when ready to continue to post-production...")
            await generator.post_produce()


if __name__ == "__main__":
    asyncio.run(main())
