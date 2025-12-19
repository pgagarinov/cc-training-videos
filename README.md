# Claude Code Training Videos

Automated tutorial video generation for Claude Code using VHS terminal recording, Edge TTS narration, and FFmpeg composition.

## Quick Start

```bash
# Install dependencies
pip install edge-tts pyyaml
brew install vhs ffmpeg

# Generate a video
python generate_video.py scripts/episode_01_intro.yaml -o output/episode_01
```

## Episodes

| # | Title | Duration | Description |
|---|-------|----------|-------------|
| 01 | Getting Started | ~3 min | Installation, first run, basic interaction |
| 02 | The Interface | ~2.5 min | Slash commands, status, context management |
| 03 | CLI Commands | ~2.5 min | Flags, options, print mode, piping |

## How It Works

1. **YAML Script** defines narration text and terminal actions
2. **Edge TTS** generates speech audio segment-by-segment
3. **VHS** records terminal with simulated Claude responses
4. **FFmpeg** combines video, audio, and subtitles

The key innovation is the **"narration first, action second"** flow:
- Narration plays while screen is static
- Action happens during 1.5s silence gap
- Viewer hears what will happen, then sees it

See [METHODOLOGY.md](METHODOLOGY.md) for complete technical details.

## Directory Structure

```
.
├── README.md
├── METHODOLOGY.md      # Detailed technical documentation
├── generate_video.py   # Main generation script
├── scripts/            # YAML episode definitions
│   ├── episode_01_intro.yaml
│   ├── episode_02_interface.yaml
│   └── episode_03_cli_commands.yaml
└── videos/             # Generated MP4 files
```

## Requirements

- Python 3.10+
- [VHS](https://github.com/charmbracelet/vhs) (terminal recorder)
- [FFmpeg](https://ffmpeg.org/) (video processing)
- [Edge TTS](https://github.com/rany2/edge-tts) (text-to-speech)

## License

MIT
