# MECHANISM - Educational Video Generator

## Overview

This repository contains MECHANISM, a system for generating educational videos from documentation. You (Claude Code) are the orchestration layer.

**Key Principle**: All generated artifacts go in `./output/<project-name>/`. The `output/` directory is gitignored.

## Quick Start

When asked to generate videos from documentation:

1. Read the source documentation to understand the content
2. Plan episode structure using `mechanism plan`
3. Generate scripts using `mechanism script`
4. Generate videos using `mechanism generate`
5. Validate using `mechanism validate --fix`

## Directory Structure

```
output/
└── {project-name}/                    # e.g., claude-code-tutorial
    ├── plan.json                      # Episode plan from docs analysis
    └── episode-{NN}-{slug}/           # e.g., episode-01-intro
        ├── script.yaml                # Episode script
        ├── segments/                  # Voice file cache
        │   └── {segment-id}/
        │       ├── voice.mp3
        │       ├── voice.dur
        │       └── voice.hash
        ├── recording.tape             # VHS commands
        ├── raw.mp4                    # Terminal recording
        ├── audio.m4a                  # Combined audio
        ├── final.mp4                  # Final video (deliverable)
        └── validation/                # Validation artifacts
            ├── frames/                # Extracted screenshots
            └── report.json            # Validation results
```

## CLI Reference

### mechanism plan

Analyzes documentation and outputs an episode plan.

```bash
mechanism plan <docs-path> --output <project-dir>/plan.json
```

### mechanism script

Generates script.yaml from a plan.

```bash
mechanism script <plan-path> --episode <N> --output <episode-dir>
```

### mechanism generate

Generates video (voice -> VHS recording -> merge).

```bash
mechanism generate <episode-dir>
```

Options:
- `--skip-record`: Generate voice + tape only, skip terminal recording
- `--rebuild-merge`: Rebuild merged video using existing raw video and voices

### mechanism validate

Validates transcript-command-screen sync.

```bash
mechanism validate <episode-dir> [--fix]
```

With `--fix`: runs auto-correction loop (max 3 iterations).

### mechanism extract-frame

Extracts a single frame from video at timestamp.

```bash
mechanism extract-frame <video> <timestamp> <output.png>
```

## Script Format (script.yaml)

```yaml
title: "Episode Title"

settings:
  voice: "en-GB-SoniaNeural"    # TTS voice
  rate: "+7%"                    # Voice speed adjustment
  default_result_pause: 1.0      # Default pause after commands

terminal:
  width: 1200
  height: 700
  font_size: 18
  theme: "Catppuccin Mocha"

segments:
  - id: "01-intro"
    voice: "Text that will be spoken"
    action: ""                   # No command for voice-only
    result_pause: 0.5            # Pause after this segment

  - id: "02-demo"
    voice: "Now let's run a command"
    action: "ls -la"             # Command to execute
    result_pause: 1.5
```

## Validation Protocol

After generating a video, you MUST validate it:

1. **Extract frames** at each segment's action timestamp
2. **Read each frame** using your Read tool (you can view images)
3. **Verify** the screen shows the expected command/output
4. **If mismatch**: fix script.yaml and regenerate

### Common Validation Issues

| Issue | Cause | Fix |
|-------|-------|-----|
| Voice mentions wrong command | Transcript mismatch | Update voice text in script.yaml |
| Command not visible on screen | Timing too short | Increase result_pause |
| Audio out of sync with video | VHS timing drift | Use `--rebuild-merge` |
| /status or /exit missing | Interactive viewer captured input | Automatic (Escape added) |
| Commands typed into viewer | /help or /status not dismissed | Ensure tape.py handles action |
| Multiple voices playing | Wrong audio timestamps | Disable video analysis in generator.py |

## Timing Guidelines

| Command Type | Recommended result_pause |
|--------------|--------------------------|
| Simple (ls, pwd, --version) | 1.0-1.5s |
| Medium (--help, /status) | 2.0-2.5s |
| AI response | 4.0-5.0s |
| Code generation | 7.0-8.0s |
| Claude startup | 8.0s |

Voice-first methodology: Voice plays FIRST, then a 0.15s breath pause, then the action executes.

## VHS Recording Behavior

### Wait vs Sleep

The tape generator uses different strategies for different command types:

| Command Type | Strategy | Reason |
|--------------|----------|--------|
| Bash commands (`claude --version`, `claude --help`) | `Wait` for `$ ` prompt | Predictable bash prompt |
| Claude startup (`claude`) | `Sleep` | Wait+Screen unreliable with Claude UI |
| Claude prompts (questions, code) | `Sleep` | Claude response times vary |
| Interactive viewers (`/help`, `/status`) | `Sleep` + `Escape` | Must dismiss viewer before next command |
| Exit (`/exit`) | `Sleep` | Returns to bash |

### Interactive Viewers

Claude Code's `/help` and `/status` commands show interactive tabbed viewers that capture keyboard input. The tape generator automatically:

1. Waits `result_pause` seconds for viewing
2. Presses `Escape` to dismiss the viewer
3. Waits 500ms for prompt to return

Without the Escape key, subsequent commands would be typed into the viewer instead of the Claude prompt.

### VHS Wait Command Issues

VHS `Wait` and `Wait+Screen` have timing issues with Claude's terminal UI:
- `Wait` checks only the last line (Claude's `? for shortcuts` appears below prompt)
- `Wait+Screen` can match old prompt lines still visible on screen
- VHS needs ~500ms delay after Wait before terminal accepts input

For reliability, the generator uses `Sleep` for most Claude commands instead of `Wait`.

## Example Session

**User**: "Generate videos for ../my-docs"

**You should**:

```bash
# 1. Read the documentation
# (use Read tool to understand content)

# 2. Plan the series
mechanism plan ../my-docs --output output/my-docs/plan.json

# 3. For each episode in plan:
mechanism script output/my-docs/plan.json --episode 1 --output output/my-docs/episode-01-intro
mechanism generate output/my-docs/episode-01-intro
mechanism validate output/my-docs/episode-01-intro --fix

# 4. Repeat for all episodes
```

## Existing Project

There is an existing project in `output/cc-training/` with Claude Code tutorial episodes.

To regenerate episode 01:
```bash
mechanism generate output/cc-training/episode-01-intro
```

## Critical Rules

1. **NEVER simulate terminal output** - All recordings must use real commands
2. **NEVER fake Claude responses** - Run actual Claude sessions
3. **ALWAYS validate after generation** - No broken videos allowed
4. **All outputs go in output/** - Never create artifacts in repo root
