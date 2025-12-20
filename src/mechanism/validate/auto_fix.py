"""Automated issue resolution for MECHANISM videos."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
import yaml

from .sync_checker import SyncChecker, SyncReport, SyncIssue


@dataclass
class FixResult:
    """Result of an auto-fix attempt."""

    success: bool
    iterations: int
    fixes_applied: list[str] = field(default_factory=list)
    remaining_issues: list[SyncIssue] = field(default_factory=list)


class AutoFixer:
    """Automated issue resolution without human intervention."""

    MAX_ITERATIONS = 3

    def __init__(self, episode_path: Path):
        self.episode_path = Path(episode_path)
        self.script_path = self.episode_path / "script.yaml"

    def load_script(self) -> dict:
        """Load the script.yaml file."""
        with open(self.script_path) as f:
            return yaml.safe_load(f)

    def save_script(self, script: dict) -> None:
        """Save the script.yaml file."""
        with open(self.script_path, "w") as f:
            yaml.dump(script, f, default_flow_style=False, sort_keys=False)

    def fix_timing_issue(self, script: dict, issue: SyncIssue) -> Optional[str]:
        """Fix a timing issue by adjusting result_pause."""
        seg_id = issue.segment_id

        for segment in script.get("segments", []):
            if segment.get("id") == seg_id:
                current_pause = segment.get("result_pause", 1.0)

                # Increase pause by 50%
                new_pause = current_pause * 1.5

                # Apply minimum thresholds
                if "AI response" in issue.description:
                    new_pause = max(new_pause, 4.0)
                else:
                    new_pause = max(new_pause, 2.0)

                segment["result_pause"] = round(new_pause, 1)
                return f"Increased result_pause for {seg_id}: {current_pause}s -> {new_pause}s"

        return None

    def fix_transcript_mismatch(
        self, script: dict, issue: SyncIssue
    ) -> Optional[str]:
        """Fix a transcript mismatch.

        This is a best-effort fix. Complex mismatches may need manual review.
        """
        seg_id = issue.segment_id

        for segment in script.get("segments", []):
            if segment.get("id") == seg_id:
                action = segment.get("action", "")
                voice = segment.get("voice", "")

                # If action is a slash command, try to fix voice text
                if action.startswith("/"):
                    command_name = action[1:]  # Remove leading slash
                    # Look for common patterns and fix them
                    if "slash " in voice.lower():
                        # Replace "slash X" with "slash {command_name}"
                        import re

                        new_voice = re.sub(
                            r"slash \w+",
                            f"slash {command_name}",
                            voice,
                            flags=re.IGNORECASE,
                        )
                        if new_voice != voice:
                            segment["voice"] = new_voice
                            return f"Fixed voice text for {seg_id}: mentions /{command_name}"

        return None

    def apply_fixes(self, report: SyncReport) -> list[str]:
        """Apply fixes for all issues in a report."""
        if not report.issues:
            return []

        script = self.load_script()
        fixes_applied = []

        for issue in report.issues:
            fix = None

            if issue.issue_type == "timing_too_short":
                fix = self.fix_timing_issue(script, issue)
            elif issue.issue_type == "transcript_mismatch":
                fix = self.fix_transcript_mismatch(script, issue)

            if fix:
                fixes_applied.append(fix)

        if fixes_applied:
            self.save_script(script)

        return fixes_applied

    def run_fix_loop(self, regenerate_callback=None) -> FixResult:
        """Run validation -> fix -> regenerate loop until passing.

        Args:
            regenerate_callback: Optional async function to regenerate the video
                                 after fixes are applied.

        Returns:
            FixResult with success status and details
        """
        all_fixes = []

        for iteration in range(self.MAX_ITERATIONS):
            # Run validation
            checker = SyncChecker(self.episode_path)
            report = checker.validate_all()

            if report.is_passing:
                return FixResult(
                    success=True, iterations=iteration + 1, fixes_applied=all_fixes
                )

            # Apply fixes
            fixes = self.apply_fixes(report)
            all_fixes.extend(fixes)

            if not fixes:
                # No fixes could be applied, can't proceed
                return FixResult(
                    success=False,
                    iterations=iteration + 1,
                    fixes_applied=all_fixes,
                    remaining_issues=report.issues,
                )

            # Regenerate if callback provided
            if regenerate_callback:
                regenerate_callback()

        # Max iterations reached
        checker = SyncChecker(self.episode_path)
        final_report = checker.validate_all()

        return FixResult(
            success=final_report.is_passing,
            iterations=self.MAX_ITERATIONS,
            fixes_applied=all_fixes,
            remaining_issues=final_report.issues,
        )
