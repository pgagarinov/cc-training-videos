"""Pytest fixtures for MECHANISM tests."""

from pathlib import Path
import tempfile

import pytest
import yaml


@pytest.fixture
def sample_script():
    """Create a sample script.yaml for testing."""
    return {
        "title": "Test Episode",
        "settings": {
            "voice": "en-GB-SoniaNeural",
            "rate": "+7%",
            "default_result_pause": 1.0,
        },
        "terminal": {
            "width": 1200,
            "height": 700,
            "font_size": 18,
            "theme": "Catppuccin Mocha",
        },
        "segments": [
            {
                "id": "01-intro",
                "voice": "Welcome to the test episode.",
                "action": "",
                "result_pause": 0.5,
            },
            {
                "id": "02-version",
                "voice": "Let's check the version using the version flag.",
                "action": "claude --version",
                "result_pause": 1.5,
            },
            {
                "id": "03-help",
                "voice": "Use slash help to see available commands.",
                "action": "/help",
                "result_pause": 2.0,
            },
        ],
    }


@pytest.fixture
def temp_episode_dir(sample_script):
    """Create a temporary episode directory with script.yaml."""
    with tempfile.TemporaryDirectory() as tmpdir:
        episode_dir = Path(tmpdir) / "test-episode"
        episode_dir.mkdir(parents=True)

        script_path = episode_dir / "script.yaml"
        with open(script_path, "w") as f:
            yaml.dump(sample_script, f)

        yield episode_dir


@pytest.fixture
def mismatched_script():
    """Script with voice-action mismatch for testing validation."""
    return {
        "title": "Mismatched Episode",
        "settings": {
            "voice": "en-GB-SoniaNeural",
            "rate": "+7%",
            "default_result_pause": 1.0,
        },
        "segments": [
            {
                "id": "01-mismatch",
                "voice": "Use slash status to check your session.",  # Says status
                "action": "/help",  # But runs help
                "result_pause": 2.0,
            },
        ],
    }


@pytest.fixture
def temp_mismatched_dir(mismatched_script):
    """Create a temporary directory with mismatched script."""
    with tempfile.TemporaryDirectory() as tmpdir:
        episode_dir = Path(tmpdir) / "mismatched-episode"
        episode_dir.mkdir(parents=True)

        script_path = episode_dir / "script.yaml"
        with open(script_path, "w") as f:
            yaml.dump(mismatched_script, f)

        yield episode_dir
