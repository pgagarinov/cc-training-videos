"""Tests for timing validation."""

import pytest

from mechanism.validate import SyncChecker


class TestTiming:
    """Validate timing constraints."""

    def test_reasonable_pauses(self, temp_episode_dir):
        """Pauses should be within acceptable range."""
        checker = SyncChecker(temp_episode_dir)
        report = checker.check_timing()

        # Our sample script has reasonable pauses
        assert report.is_passing

    def test_detects_short_ai_pause(self, temp_episode_dir):
        """Should warn when AI response pause is too short."""
        # Modify the script to have a short AI response pause
        import yaml

        script_path = temp_episode_dir / "script.yaml"
        with open(script_path) as f:
            script = yaml.safe_load(f)

        # Add a segment with AI response and short pause
        script["segments"].append(
            {
                "id": "04-ai-response",
                "voice": "Let me ask Claude a question.",
                "action": "What is Python?",  # AI response (no slash or dash)
                "result_pause": 1.0,  # Too short for AI
            }
        )

        with open(script_path, "w") as f:
            yaml.dump(script, f)

        checker = SyncChecker(temp_episode_dir)
        report = checker.check_timing()

        # Should find timing issue
        assert not report.is_passing
        assert any(i.issue_type == "timing_too_short" for i in report.issues)


class TestTotalDuration:
    """Test episode duration constraints."""

    def test_has_video_duration_method(self, temp_episode_dir):
        """SyncChecker should have method to get video duration."""
        checker = SyncChecker(temp_episode_dir)

        # Video doesn't exist yet, should return None
        duration = checker.get_video_duration()
        assert duration is None
