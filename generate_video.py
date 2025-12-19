#!/usr/bin/env python3
"""
Video Tutorial Generator

Generates video tutorials from YAML scripts by:
1. Generating TTS audio for narration
2. Creating VHS tape files for terminal recording
3. Generating SRT subtitles
4. Combining everything with ffmpeg

Uses simulated terminal output to avoid authentication issues.
"""

import argparse
import asyncio
import subprocess
import tempfile
from pathlib import Path

import edge_tts
import yaml


class VideoGenerator:
    def __init__(self, script_path: Path, output_dir: Path):
        self.script_path = script_path
        self.output_dir = output_dir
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

    async def generate_audio(self) -> Path:
        """Generate TTS audio segment-by-segment and measure actual durations."""
        print("Generating audio...")

        voice = self.voice_config.get("name", "en-GB-SoniaNeural")
        rate = self.voice_config.get("rate", "-10%")  # Slightly slower for clarity

        audio_dir = self.output_dir / "audio_segments"
        audio_dir.mkdir(exist_ok=True)

        segment_files = []
        self.segment_durations = []  # Store actual durations for VHS timing

        for i, segment in enumerate(self.segments):
            narration = segment.get("narration", "").strip()
            if narration:
                segment_path = audio_dir / f"segment_{i:03d}.mp3"
                communicate = edge_tts.Communicate(narration, voice, rate=rate)
                await communicate.save(str(segment_path))

                # Get actual audio duration using ffprobe
                result = subprocess.run(
                    ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                     "-of", "default=noprint_wrappers=1:nokey=1", str(segment_path)],
                    capture_output=True, text=True
                )
                duration = float(result.stdout.strip())
                self.segment_durations.append(duration)
                segment_files.append(segment_path)
                print(f"  Segment {i}: {duration:.1f}s")
            else:
                # No narration - use the duration from YAML
                yaml_duration = segment.get("duration", 5)
                self.segment_durations.append(yaml_duration)

        # Calculate action time for each segment - simple fixed gap for action segments
        self.action_times = []
        for segment in self.segments:
            simulate = segment.get("terminal", {}).get("simulate", [])
            if simulate:
                # Fixed 1.5s pause after segments with actions
                # This gives time for actions to complete in silence
                action_time = 1.5
            else:
                action_time = 0  # No pause for segments without actions
            self.action_times.append(action_time)

        # Concatenate audio segments with silence gaps matching action time
        audio_path = self.output_dir / "narration.mp3"

        if segment_files:
            # Create silence files for each segment's action time
            silence_files = []
            for i, action_time in enumerate(self.action_times):
                if action_time > 0.5:  # Only add silence if there are actions
                    silence_path = audio_dir / f"silence_{i:03d}.mp3"
                    subprocess.run(
                        ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                         "-t", str(action_time), "-q:a", "9", "-acodec", "libmp3lame", str(silence_path)],
                        capture_output=True, text=True
                    )
                    silence_files.append(silence_path)
                else:
                    silence_files.append(None)

            # Create concat file list with silence after each segment (use absolute paths)
            concat_list = audio_dir / "concat.txt"
            seg_file_idx = 0
            with open(concat_list, "w") as f:
                for i, segment in enumerate(self.segments):
                    narration = segment.get("narration", "").strip()
                    if narration:
                        f.write(f"file '{segment_files[seg_file_idx].resolve()}'\n")
                        seg_file_idx += 1
                    # Add silence for action time
                    if i < len(silence_files) and silence_files[i]:
                        f.write(f"file '{silence_files[i].resolve()}'\n")

            # Concatenate with ffmpeg
            subprocess.run(
                ["ffmpeg", "-y", "-f", "concat", "-safe", "0",
                 "-i", str(concat_list), "-c", "copy", str(audio_path)],
                capture_output=True, text=True
            )

        print(f"  Audio saved to {audio_path}")
        print(f"  Total segments: {len(self.segment_durations)}, durations: {[f'{d:.1f}s' for d in self.segment_durations]}")
        return audio_path

    def generate_subtitles(self) -> Path:
        """Generate SRT subtitles using actual audio durations + action time gaps."""
        print("Generating subtitles...")

        srt_path = self.output_dir / "subtitles.srt"
        srt_content = []

        current_time = 0
        subtitle_idx = 1
        for i, segment in enumerate(self.segments):
            narration = segment.get("narration", "").strip()
            # Use actual audio duration if available, else YAML duration
            duration = self.segment_durations[i] if hasattr(self, 'segment_durations') and i < len(self.segment_durations) else segment.get("duration", 5)
            # Get action time for this segment
            action_time = self.action_times[i] if hasattr(self, 'action_times') and i < len(self.action_times) else 0

            if narration:
                start_time = self._format_srt_time(current_time)
                end_time = self._format_srt_time(current_time + duration)

                # Clean up narration for subtitles (max 2 lines)
                lines = narration.replace("\n", " ").split(". ")
                subtitle_text = "\n".join(
                    ". ".join(lines[j : j + 2]) for j in range(0, len(lines), 2)
                )

                srt_content.append(f"{subtitle_idx}")
                srt_content.append(f"{start_time} --> {end_time}")
                srt_content.append(subtitle_text.strip())
                srt_content.append("")
                subtitle_idx += 1

            # Advance time by narration duration + action time (silence gap)
            current_time += duration + action_time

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
        """Generate VHS tape file for terminal recording with simulated output."""
        print("Generating VHS tape file...")

        tape_path = self.output_dir / "terminal.tape"
        tape_content = []

        # Header settings
        width = self.terminal_config.get("width", 1200)
        height = self.terminal_config.get("height", 700)
        font_size = self.terminal_config.get("font_size", 18)
        theme = self.terminal_config.get("theme", "Catppuccin Mocha")

        tape_content.append(f"Output terminal.mp4")
        tape_content.append(f"Set Width {width}")
        tape_content.append(f"Set Height {height}")
        tape_content.append(f"Set FontSize {font_size}")
        tape_content.append(f'Set Theme "{theme}"')
        tape_content.append("Set TypingSpeed 70ms")  # Slower for better readability
        # Store absolute path to scripts dir
        abs_scripts_dir = str(scripts_dir.resolve())

        # Create a bashrc that defines claude alias and sets prompt
        rcfile = scripts_dir / "bashrc"
        with open(rcfile, "w") as f:
            f.write("rm -f /tmp/fake_claude_counter\n")
            f.write(f'alias claude="{abs_scripts_dir}/claude"\n')
            f.write('export PS1="$ "\n')
        rcfile.chmod(0o644)

        # Use standard bash shell
        tape_content.append('Set Shell "bash"')
        tape_content.append("")

        # Start clean bash (no user config) and source our bashrc
        tape_content.append("Hide")
        tape_content.append(f'Type "exec bash --norc --noprofile"')
        tape_content.append("Enter")
        tape_content.append("Sleep 300ms")
        tape_content.append(f'Type "source {abs_scripts_dir}/bashrc && clear"')
        tape_content.append("Enter")
        tape_content.append("Sleep 500ms")
        tape_content.append("Show")
        tape_content.append("")

        for seg_idx, segment in enumerate(self.segments):
            terminal = segment.get("terminal", {})
            # Use actual audio duration for this segment
            duration = self.segment_durations[seg_idx] if hasattr(self, 'segment_durations') and seg_idx < len(self.segment_durations) else segment.get("duration", 5)

            if terminal.get("show", True) is False:
                # For title card segments, just hide the terminal and wait
                # Don't send any input (no Ctrl+L) to preserve shell state
                tape_content.append(f"Sleep {duration}s")
                tape_content.append("")
                continue

            # NEW FLOW: Narration first, then action, then pause
            # Step 1: Wait for narration to play (describes what we're about to do)
            tape_content.append(f"# Segment {seg_idx}: Narration plays first")
            tape_content.append(f"Sleep {duration:.1f}s")

            # Step 2: Do the terminal actions (in silence - narration already finished)
            simulate = terminal.get("simulate", [])
            if simulate:
                for item in simulate:
                    if "type" in item:
                        escaped = self._escape_for_vhs(item["type"])
                        tape_content.append(f'Type "{escaped}"')
                        tape_content.append("Sleep 300ms")
                    elif "enter" in item:
                        tape_content.append("Enter")
                        tape_content.append("Sleep 150ms")
                    elif "output" in item:
                        # Wait for output to be visible and readable
                        output_lines = item["output"].count('\n') + 1
                        wait_time = max(800, output_lines * 250)
                        tape_content.append(f"Sleep {wait_time}ms")
                    elif "pause" in item:
                        tape_content.append(f"Sleep {int(item['pause'] * 1000)}ms")
                    elif "clear" in item:
                        tape_content.append("Hide")
                        tape_content.append("Ctrl+l")
                        tape_content.append("Sleep 100ms")
                        tape_content.append("Show")
                    elif "newline" in item:
                        tape_content.append("Enter")
                        tape_content.append("Sleep 50ms")

            # Step 3: Pause between segments (0.5s gap before next block)
            tape_content.append("Sleep 500ms")
            tape_content.append("")

        with open(tape_path, "w") as f:
            f.write("\n".join(tape_content))

        print(f"  VHS tape saved to {tape_path}")
        return tape_path

    def record_terminal(self, tape_path: Path) -> Path:
        """Run VHS to record terminal video."""
        print("Recording terminal with VHS...")

        video_path = self.output_dir / "terminal.mp4"

        # VHS outputs progress to stderr, so we just check if the file was created
        result = subprocess.run(
            ["vhs", str(tape_path)],
            cwd=self.output_dir,
            capture_output=True,
            text=True,
        )

        if not video_path.exists():
            print(f"  VHS error: {result.stderr}")
            raise RuntimeError("VHS recording failed - no output file created")

        print(f"  Terminal video saved to {video_path}")
        return video_path

    def combine_video(
        self, video_path: Path, audio_path: Path, subtitle_path: Path
    ) -> Path:
        """Combine terminal video with audio and subtitles using ffmpeg."""
        print("Combining video, audio, and subtitles...")

        final_path = self.output_dir / f"{self.script_path.stem}.mp4"
        # Use unique intermediate filename to avoid race conditions in parallel processing
        extended_path = self.output_dir / f"{self.script_path.stem}_extended.mp4"

        # Get audio duration to stretch video to match
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
            capture_output=True, text=True
        )
        audio_duration = float(result.stdout.strip())

        # Get video duration
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(video_path)],
            capture_output=True, text=True
        )
        video_duration = float(result.stdout.strip())

        # Calculate speed factor to stretch video to match audio
        speed_factor = video_duration / audio_duration
        print(f"  Video: {video_duration:.1f}s, Audio: {audio_duration:.1f}s, Speed: {speed_factor:.2f}x")

        # Step 1: Stretch video to match audio duration using setpts filter
        cmd_extend = [
            "ffmpeg", "-y",
            "-i", str(video_path),
            "-i", str(audio_path),
            "-filter_complex", f"[0:v]setpts={1/speed_factor}*PTS[v]",
            "-map", "[v]", "-map", "1:a",
            "-c:v", "libx264", "-c:a", "aac",
            "-shortest",
            str(extended_path),
        ]
        subprocess.run(cmd_extend, capture_output=True, text=True)

        # Step 2: Add subtitles (FontSize=12 for smaller text)
        cmd_subs = [
            "ffmpeg", "-y",
            "-i", str(extended_path),
            "-vf", f"subtitles={subtitle_path}:force_style='FontSize=12,PrimaryColour=&HFFFFFF&,OutlineColour=&H000000&,Outline=1,MarginV=20'",
            "-c:a", "copy",
            str(final_path),
        ]
        result = subprocess.run(cmd_subs, capture_output=True, text=True)

        if result.returncode != 0:
            print(f"  Subtitle error, using video without: {result.stderr[:200]}")
            # Fall back to extended video without subtitles
            extended_path.rename(final_path)

        # Cleanup
        if extended_path.exists():
            extended_path.unlink()

        print(f"  Final video saved to {final_path}")
        return final_path

    async def generate(self) -> Path:
        """Generate the complete video tutorial."""
        print(f"\nGenerating: {self.title}")
        print("=" * 50)

        # Generate all components
        audio_path = await self.generate_audio()
        subtitle_path = self.generate_subtitles()
        scripts_dir = self.generate_response_scripts()
        tape_path = self.generate_vhs_tape(scripts_dir)

        # Record terminal
        video_path = self.record_terminal(tape_path)

        # Combine everything
        final_path = self.combine_video(video_path, audio_path, subtitle_path)

        print("\n" + "=" * 50)
        print(f"Video complete: {final_path}")
        return final_path


async def main():
    parser = argparse.ArgumentParser(description="Generate video tutorial from YAML script")
    parser.add_argument("script", type=Path, help="Path to YAML script file")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("output"),
        help="Output directory",
    )
    args = parser.parse_args()

    generator = VideoGenerator(args.script, args.output)
    await generator.generate()


if __name__ == "__main__":
    asyncio.run(main())
