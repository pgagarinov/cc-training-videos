"""Transcript-command-screen synchronization checker."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
import re
import subprocess
import yaml


@dataclass
class SyncIssue:
    """A synchronization issue found during validation."""

    segment_id: str
    issue_type: str  # "transcript_mismatch", "timing_too_short", "screen_mismatch"
    description: str
    expected: str
    actual: str
    timestamp: Optional[float] = None
    suggestion: Optional[str] = None


@dataclass
class SyncReport:
    """Report from synchronization validation."""

    episode_path: Path
    issues: list[SyncIssue] = field(default_factory=list)
    segments_checked: int = 0
    passed: int = 0
    failed: int = 0

    @property
    def is_passing(self) -> bool:
        return len(self.issues) == 0

    def add_issue(self, issue: SyncIssue) -> None:
        self.issues.append(issue)
        self.failed += 1

    def add_pass(self) -> None:
        self.passed += 1


class SyncChecker:
    """Validates transcript-command-screen synchronization."""

    # Common command patterns to extract from voice text
    COMMAND_PATTERNS = [
        r"slash (\w+)",  # "slash help" -> "help"
        r"/(\w+)",  # "/help" -> "help"
        r"--(\w+)",  # "--version" -> "version"
        r"run `([^`]+)`",  # "run `ls -la`" -> "ls -la"
        r"type `([^`]+)`",  # "type `claude`" -> "claude"
        r"execute `([^`]+)`",  # "execute `npm test`" -> "npm test"
    ]

    def __init__(self, episode_path: Path):
        self.episode_path = Path(episode_path)
        self.script_path = self.episode_path / "script.yaml"
        self.video_path = self.episode_path / "final.mp4"

        if not self.script_path.exists():
            raise FileNotFoundError(f"Script not found: {self.script_path}")

        with open(self.script_path) as f:
            self.script = yaml.safe_load(f)

        self.segments = self.script.get("segments", [])

    def extract_mentioned_command(self, voice_text: str) -> Optional[str]:
        """Extract the command mentioned in voice text."""
        voice_lower = voice_text.lower()

        for pattern in self.COMMAND_PATTERNS:
            match = re.search(pattern, voice_lower)
            if match:
                return match.group(1)

        return None

    def check_transcript_command_sync(self) -> SyncReport:
        """Verify voice mentions match the action commands."""
        report = SyncReport(episode_path=self.episode_path)

        for segment in self.segments:
            seg_id = segment.get("id", "unknown")
            voice = segment.get("voice", "")
            action = segment.get("action", "")

            report.segments_checked += 1

            # Skip voice-only segments
            if not action:
                report.add_pass()
                continue

            # Extract what voice mentions
            mentioned = self.extract_mentioned_command(voice)

            if mentioned:
                # Check if the mentioned command matches the action
                action_lower = action.lower()

                # Handle slash commands
                if mentioned.startswith("/"):
                    expected_in_action = mentioned
                elif action.startswith("/"):
                    expected_in_action = action[1:]  # Remove leading slash
                else:
                    expected_in_action = mentioned

                if expected_in_action not in action_lower and mentioned not in action_lower:
                    report.add_issue(
                        SyncIssue(
                            segment_id=seg_id,
                            issue_type="transcript_mismatch",
                            description=f"Voice mentions '{mentioned}' but action is '{action}'",
                            expected=mentioned,
                            actual=action,
                            suggestion=f"Update voice text to match action '{action}' or change action to match voice",
                        )
                    )
                else:
                    report.add_pass()
            else:
                # No specific command mentioned in voice - that's OK
                report.add_pass()

        return report

    def check_timing(self) -> SyncReport:
        """Validate timing constraints."""
        report = SyncReport(episode_path=self.episode_path)

        settings = self.script.get("settings", {})
        default_pause = settings.get("default_result_pause", 1.0)

        for segment in self.segments:
            seg_id = segment.get("id", "unknown")
            action = segment.get("action", "")
            result_pause = segment.get("result_pause", default_pause)

            report.segments_checked += 1

            # Check for potentially too-short pauses for complex actions
            if action:
                # AI response detection - must be a question/prompt to Claude,
                # not a shell command or slash command
                is_slash_command = action.startswith("/")
                is_shell_command = (
                    action.startswith("claude ") or  # CLI commands like "claude --help"
                    action.startswith("--") or
                    " --" in action or  # Commands with flags
                    action in ["claude"]  # Just starting claude
                )
                is_ai_response = not is_slash_command and not is_shell_command

                if is_ai_response and result_pause < 3.0:
                    report.add_issue(
                        SyncIssue(
                            segment_id=seg_id,
                            issue_type="timing_too_short",
                            description=f"AI response pause ({result_pause}s) may be too short",
                            expected=">=3.0s for AI responses",
                            actual=f"{result_pause}s",
                            suggestion=f"Increase result_pause to at least 3.0s",
                        )
                    )
                else:
                    report.add_pass()
            else:
                report.add_pass()

        return report

    def get_video_duration(self) -> Optional[float]:
        """Get video duration using ffprobe."""
        if not self.video_path.exists():
            return None

        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(self.video_path),
            ],
            capture_output=True,
            text=True,
        )

        try:
            return float(result.stdout.strip())
        except ValueError:
            return None

    def validate_all(self) -> SyncReport:
        """Run all validation checks."""
        report = SyncReport(episode_path=self.episode_path)

        # Check transcript-command sync
        transcript_report = self.check_transcript_command_sync()
        report.issues.extend(transcript_report.issues)
        report.segments_checked += transcript_report.segments_checked
        report.passed += transcript_report.passed
        report.failed += transcript_report.failed

        # Check timing
        timing_report = self.check_timing()
        report.issues.extend(timing_report.issues)

        return report
