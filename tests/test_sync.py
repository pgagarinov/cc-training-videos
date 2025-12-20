"""Tests for transcript-command synchronization."""

import pytest

from mechanism.validate import SyncChecker


class TestTranscriptSync:
    """Ensure transcript matches commands."""

    def test_voice_mentions_correct_command(self, temp_episode_dir):
        """Voice text should reference the command being executed."""
        checker = SyncChecker(temp_episode_dir)
        report = checker.check_transcript_command_sync()

        # Our sample script has correct voice-action pairs
        assert report.is_passing, f"Unexpected issues: {report.issues}"

    def test_detects_mismatch(self, temp_mismatched_dir):
        """Should detect when voice mentions wrong command."""
        checker = SyncChecker(temp_mismatched_dir)
        report = checker.check_transcript_command_sync()

        # Should find the mismatch
        assert not report.is_passing
        assert len(report.issues) >= 1

        issue = report.issues[0]
        assert issue.issue_type == "transcript_mismatch"
        assert "status" in issue.expected.lower()
        assert "/help" in issue.actual

    def test_extract_slash_command(self, temp_episode_dir):
        """Should extract slash commands from voice text."""
        checker = SyncChecker(temp_episode_dir)

        # Test various patterns
        assert checker.extract_mentioned_command("Use slash help") == "help"
        assert checker.extract_mentioned_command("Type /status") == "status"
        assert checker.extract_mentioned_command("Run --version flag") == "version"

    def test_no_command_in_voice_only_segment(self, temp_episode_dir):
        """Voice-only segments shouldn't cause issues."""
        checker = SyncChecker(temp_episode_dir)
        report = checker.check_transcript_command_sync()

        # Segment 01-intro has no action, should pass
        assert report.is_passing


class TestCommandExtraction:
    """Test command extraction from voice text."""

    def test_slash_pattern(self, temp_episode_dir):
        checker = SyncChecker(temp_episode_dir)

        assert checker.extract_mentioned_command("slash help") == "help"
        assert checker.extract_mentioned_command("SLASH STATUS") == "status"
        assert checker.extract_mentioned_command("Use the slash exit command") == "exit"

    def test_flag_pattern(self, temp_episode_dir):
        checker = SyncChecker(temp_episode_dir)

        assert checker.extract_mentioned_command("--version") == "version"
        assert checker.extract_mentioned_command("the --help flag") == "help"

    def test_no_command(self, temp_episode_dir):
        checker = SyncChecker(temp_episode_dir)

        assert checker.extract_mentioned_command("Welcome to the tutorial") is None
        assert checker.extract_mentioned_command("Let's get started") is None
