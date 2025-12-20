# MECHANISM - Educational Video Generator

MECHANISM is an automated system for generating educational video tutorials from documentation. It uses VHS terminal recording, Edge TTS narration, and FFmpeg composition with Claude Code as the orchestration layer.

## Quick Start

```bash
# Install pixi (if not already installed)
curl -fsSL https://pixi.sh/install.sh | bash

# Install dependencies
pixi install
brew install vhs  # VHS is not available via conda

# Generate an episode
pixi run generate-ep01

# Validate an episode
pixi run validate-ep01

# Run tests
pixi run test
```

## Key Features

- **Voice-first methodology**: Narration plays FIRST, then action executes
- **Real terminal recording**: No simulated output, actual command execution
- **Intelligent caching**: Voice segments cached with MD5 hashes
- **Automated validation**: Transcript-command-screen sync checking
- **Auto-fix loop**: Automatically corrects timing and sync issues

## Project Structure

```
.
├── CLAUDE.md              # Claude Code instructions
├── README.md              # This file
├── pyproject.toml         # Project configuration
├── generate_real.py       # Legacy generator (use mechanism CLI)
│
├── src/mechanism/         # Core package
│   ├── cli.py             # CLI entry point
│   ├── generate/          # Video generation modules
│   │   ├── voice.py       # TTS with caching
│   │   ├── tape.py        # VHS tape generation
│   │   ├── record.py      # Terminal recording
│   │   ├── audio.py       # Audio assembly
│   │   └── merge.py       # Final merge
│   └── validate/          # Validation framework
│       ├── sync_checker.py
│       ├── screenshot.py
│       └── auto_fix.py
│
├── tests/                 # Test suite
│
└── output/                # Generated artifacts (gitignored)
    └── cc-training/       # Claude Code tutorial project
        └── episode-01-intro/
            ├── script.yaml
            ├── segments/
            ├── final.mp4
            └── ...
```

## CLI Commands

```bash
# Generate video for an episode
mechanism generate <episode-dir>
mechanism generate output/cc-training/episode-01-intro

# Validate an episode
mechanism validate <episode-dir>
mechanism validate output/cc-training/episode-01-intro --fix

# Extract a frame from video
mechanism extract-frame <video> <timestamp> <output.png>
```

## Script Format

Episodes are defined in `script.yaml`:

```yaml
title: "Episode Title"

settings:
  voice: "en-GB-SoniaNeural"
  rate: "+7%"
  default_result_pause: 1.0

terminal:
  width: 1200
  height: 700
  font_size: 18
  theme: "Catppuccin Mocha"

segments:
  - id: "01-intro"
    voice: "Welcome to the tutorial."
    action: ""
    result_pause: 0.5

  - id: "02-command"
    voice: "Let's check the version."
    action: "claude --version"
    result_pause: 1.5
```

## How It Works

1. **Voice Generation**: Edge TTS generates MP3 for each segment
2. **Tape Generation**: VHS tape file with timing from voice durations
3. **Terminal Recording**: VHS records real terminal session
4. **Audio Assembly**: Voice + silence gaps concatenated
5. **Final Merge**: Video stretched/synced with audio track

### Voice-First Flow

```
VOICE plays → breath (0.15s) → ACTION executes → result_pause → repeat
```

## Existing Project

The `output/cc-training/` directory contains Claude Code tutorial episodes:

| Episode | Description |
|---------|-------------|
| episode-01-intro | Getting Started with Claude Code |

## Requirements

- [Pixi](https://pixi.sh/) - Package manager
- [VHS](https://github.com/charmbracelet/vhs) - `brew install vhs`
- FFmpeg - Installed via pixi
- Python 3.11+

## Development

```bash
# Run tests
pixi run test

# Validate episode
pixi run validate-ep01

# Generate episode (requires real Claude CLI)
pixi run generate-ep01
```

## License

MIT
