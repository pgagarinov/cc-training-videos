"""VHS tape generation for terminal recording.

This module generates VHS tape files that control terminal recording. The key challenge
is synchronizing command execution with Claude Code's variable response times.

## VHS Timing Strategy

Different command types require different waiting strategies:

1. **Bash commands** (`claude --version`, `claude --help`):
   - Use `Wait@{timeout}s /^[$]/` to wait for bash prompt
   - Reliable because bash prompt is predictable
   - Add 500ms delay after Wait for terminal to settle

2. **Claude startup** (`claude`):
   - Use `Sleep` instead of Wait
   - Claude's UI has `? for shortcuts` below prompt which breaks Wait patterns

3. **Claude prompts** (questions, code generation):
   - Use `Sleep {result_pause}s`
   - Response time varies; result_pause should be generous

4. **Interactive viewers** (`/help`, `/status`):
   - These show tabbed viewers that capture keyboard input
   - Must press `Escape` to dismiss before next command
   - Sequence: Sleep -> Escape -> Sleep 500ms

5. **Exit** (`/exit`):
   - Use `Sleep` - returns to bash but Wait has timing issues

## Why Not Use Wait for Everything?

VHS Wait commands have issues with Claude's terminal UI:
- `Wait` checks only the last line; Claude's `? for shortcuts` appears below prompt
- `Wait+Screen` can match old prompt lines still visible on screen (e.g., `> /help`)
- VHS needs ~500ms delay after Wait before accepting input

For reliability, Sleep is used for most Claude commands.
"""

from pathlib import Path
from typing import Any


class TapeGenerator:
    """Generate VHS tape files for terminal recording."""

    def __init__(
        self,
        width: int = 1200,
        height: int = 700,
        font_size: int = 18,
        theme: str = "Catppuccin Mocha",
    ):
        self.width = width
        self.height = height
        self.font_size = font_size
        self.theme = theme

    def generate(
        self,
        segments: list[dict[str, Any]],
        segment_data: dict[str, dict],
        output_path: Path,
    ) -> Path:
        """Generate VHS tape for real terminal recording.

        Args:
            segments: List of segment definitions from script
            segment_data: Dict with voice durations and pauses per segment
            output_path: Where to write the tape file

        Returns:
            Path to the generated tape file
        """
        tape_content = []

        # Header
        tape_content.append("Output raw.mp4")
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
        tape_content.append("Type 'export PS1=\"$ \"'")
        tape_content.append("Enter")
        tape_content.append("Sleep 100ms")
        tape_content.append("Type clear")
        tape_content.append("Enter")
        tape_content.append("Sleep 300ms")
        tape_content.append("Show")
        tape_content.append("")

        # Generate segment commands
        for segment in segments:
            seg_id = segment.get("id", "")
            action = segment.get("action", "").strip()

            if seg_id not in segment_data:
                continue

            data = segment_data[seg_id]
            voice_dur = data["duration"]
            result_pause = data["result_pause"]

            tape_content.append(f"# Segment: {seg_id}")

            # Wait for voice to play + breath
            breath = 0.15  # Reduced from 0.3 as per timing update
            total_wait = voice_dur + breath
            tape_content.append(f"Sleep {total_wait:.2f}s")

            # Execute action
            if action:
                # Escape for VHS
                escaped = action.replace("\\", "\\\\").replace('"', '\\"')
                tape_content.append(f'Type "{escaped}"')
                tape_content.append("Enter")

                # Wait for prompt to reappear
                timeout = max(result_pause * 3, 30)  # At least 30s, or 3x result_pause

                # Determine what prompt to wait for based on action type
                used_wait = False
                skip_final_sleep = False
                if action.startswith("claude ") or action == "claude --version" or action == "claude --help":
                    # Bash commands that return to bash prompt (use Wait for last line)
                    tape_content.append(f"Wait@{timeout:.0f}s /^[$]/")
                    used_wait = True
                elif action in ("/help", "/status"):
                    # /help and /status show interactive viewers - press Escape to dismiss
                    tape_content.append(f"Sleep {result_pause}s")
                    tape_content.append("Escape")
                    tape_content.append("Sleep 500ms")
                    skip_final_sleep = True
                else:
                    # All other commands (inside Claude, starting Claude, or /exit):
                    # Use Sleep since Wait has issues with Claude's UI
                    # result_pause is already set appropriately for each command type
                    pass

                # VHS needs a small delay after Wait before terminal is ready for next input
                if used_wait:
                    tape_content.append("Sleep 500ms")

                # Small pause after prompt appears for visual clarity
                if not skip_final_sleep:
                    tape_content.append(f"Sleep {result_pause}s")
            else:
                # Voice-only segment, just wait
                tape_content.append(f"Sleep {result_pause}s")
            tape_content.append("")

        with open(output_path, "w") as f:
            f.write("\n".join(tape_content))

        return output_path
