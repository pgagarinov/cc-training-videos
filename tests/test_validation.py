"""Tests for the validation system itself."""

import pytest

from mechanism.validate import SyncChecker, AutoFixer, ScreenshotAnalyzer


class TestValidation:
    """Test the validation system."""

    def test_validate_all(self, temp_episode_dir):
        """validate_all should run all checks."""
        checker = SyncChecker(temp_episode_dir)
        report = checker.validate_all()

        # Should have checked multiple segments
        assert report.segments_checked > 0

    def test_report_properties(self, temp_episode_dir):
        """SyncReport should have correct properties."""
        checker = SyncChecker(temp_episode_dir)
        report = checker.validate_all()

        assert hasattr(report, "is_passing")
        assert hasattr(report, "issues")
        assert hasattr(report, "segments_checked")
        assert hasattr(report, "passed")
        assert hasattr(report, "failed")


class TestAutoFixer:
    """Test automated issue resolution."""

    def test_fix_loop_with_passing_script(self, temp_episode_dir):
        """Fix loop should succeed immediately for valid script."""
        fixer = AutoFixer(temp_episode_dir)
        result = fixer.run_fix_loop()

        assert result.success
        assert result.iterations == 1
        assert len(result.remaining_issues) == 0

    def test_can_load_and_save_script(self, temp_episode_dir):
        """AutoFixer should be able to load and save scripts."""
        fixer = AutoFixer(temp_episode_dir)

        script = fixer.load_script()
        assert "title" in script
        assert "segments" in script

        # Should be able to save without error
        fixer.save_script(script)

    def test_applies_timing_fix(self, temp_episode_dir):
        """Should apply timing fixes when needed."""
        import yaml

        # Create a script with timing issue
        script_path = temp_episode_dir / "script.yaml"
        with open(script_path) as f:
            script = yaml.safe_load(f)

        script["segments"].append(
            {
                "id": "04-ai",
                "voice": "Ask Claude something.",
                "action": "What is 2+2?",
                "result_pause": 1.0,  # Too short
            }
        )

        with open(script_path, "w") as f:
            yaml.dump(script, f)

        fixer = AutoFixer(temp_episode_dir)
        result = fixer.run_fix_loop()

        # Should have applied a fix
        assert len(result.fixes_applied) > 0


class TestScreenshotAnalyzer:
    """Test screenshot extraction."""

    def test_prepare_validation_dir(self, temp_episode_dir):
        """Should create validation directory."""
        # Create a dummy video file first
        video_path = temp_episode_dir / "final.mp4"
        video_path.touch()

        analyzer = ScreenshotAnalyzer(video_path)
        validation_dir = analyzer.prepare_validation_dir(temp_episode_dir)

        assert validation_dir.exists()
        assert validation_dir.is_dir()
        assert "frames" in str(validation_dir)

    def test_raises_for_missing_video(self, temp_episode_dir):
        """Should raise error for missing video."""
        video_path = temp_episode_dir / "nonexistent.mp4"

        with pytest.raises(FileNotFoundError):
            ScreenshotAnalyzer(video_path)
