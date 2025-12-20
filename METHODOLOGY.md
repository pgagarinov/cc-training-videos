# Claude Code Training Video Generation - Methodology

> **Note**: This document describes the original architecture. The current MECHANISM system
> uses **real Claude sessions** (not fake/simulated) and has been significantly refactored.
> See `CLAUDE.md` for current usage and `src/mechanism/` for implementation.

## Overview

This document describes the automated system for generating tutorial videos for Claude Code. The system produces synchronized terminal recordings with text-to-speech narration and subtitles, all from declarative YAML script files.

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           VIDEO GENERATION PIPELINE                         │
└─────────────────────────────────────────────────────────────────────────────┘

    ┌──────────────┐
    │  YAML Script │  (episode_XX.yaml)
    │   - title    │
    │   - segments │
    │   - voice    │
    └──────┬───────┘
           │
           ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         generate_video.py                                   │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐              │
│  │ generate_audio()│  │generate_subtitles│  │generate_vhs_tape│              │
│  │                 │  │                 │  │                 │              │
│  │ - TTS per segment│  │ - SRT format    │  │ - VHS commands  │              │
│  │ - Measure duration│ │ - Timed to audio│  │ - Fake claude   │              │
│  │ - Add silence gaps│ │                 │  │ - Bash aliases  │              │
│  └────────┬────────┘  └────────┬────────┘  └────────┬────────┘              │
│           │                    │                    │                       │
│           ▼                    ▼                    ▼                       │
│    narration.mp3        subtitles.srt        terminal.tape                  │
└─────────────────────────────────────────────────────────────────────────────┘
           │                    │                    │
           │                    │                    ▼
           │                    │           ┌───────────────┐
           │                    │           │      VHS      │
           │                    │           │ (charmbracelet)│
           │                    │           └───────┬───────┘
           │                    │                   │
           │                    │                   ▼
           │                    │            terminal.mp4
           │                    │                   │
           ▼                    ▼                   ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                              FFmpeg Combine                                 │
│                                                                             │
│   1. Time-stretch video to match audio duration                             │
│   2. Overlay subtitles                                                      │
│   3. Mux audio track                                                        │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
           │
           ▼
    ┌──────────────┐
    │ Final Video  │  (episode_XX_name.mp4)
    │  - Terminal  │
    │  - Narration │
    │  - Subtitles │
    └──────────────┘
```

## Core Problem: OAuth Authentication in VHS

### The Challenge

VHS (Video Hosting Service by Charmbracelet) runs commands in a clean shell environment. When `claude` is executed, it attempts OAuth authentication, which fails and produces error messages in the video.

### Solution: Fake Claude Executable

We intercept the `claude` command using bash aliases that point to a Python script that simulates Claude's output:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        COMMAND INTERCEPTION                                 │
└─────────────────────────────────────────────────────────────────────────────┘

  User types: "claude"
       │
       ▼
  ┌─────────────────┐
  │ Bash checks:    │
  │ 1. Aliases ✓    │◄─── alias claude="/path/to/fake/claude"
  │ 2. Functions    │
  │ 3. PATH         │
  └────────┬────────┘
           │
           ▼
  ┌─────────────────┐
  │ Fake Claude     │  (Python script)
  │ - Counter file  │  /tmp/fake_claude_counter
  │ - Pre-defined   │
  │   responses     │
  └────────┬────────┘
           │
           ▼
  ┌─────────────────┐
  │ Simulated Output│
  │ (from YAML)     │
  └─────────────────┘
```

### VHS Shell Configuration

VHS only accepts standard shell names (`bash`, `zsh`, etc.), not custom scripts. The solution:

```bash
# In VHS tape:
Set Shell "bash"

# Hidden initialization:
Hide
Type "exec bash --norc --noprofile"
Enter
Type "source /path/to/bashrc && clear"
Enter
Show

# bashrc contents:
rm -f /tmp/fake_claude_counter
alias claude="/path/to/fake/claude"
export PS1="$ "
```

## Timing Synchronization Algorithm

### The Flow: Narration First, Then Action

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    SEGMENT TIMING STRUCTURE                                 │
└─────────────────────────────────────────────────────────────────────────────┘

Time ──────────────────────────────────────────────────────────────────────►

Segment N:
├─────────── Narration Duration ───────────┤─ Action ─┤─ 0.5s ─┤
│                                          │   Time   │  Pause │
│  "Let's run the status command to see    │          │        │
│   our current session information."      │ /status  │        │
│                                          │  output  │        │
└──────────────────────────────────────────┴──────────┴────────┘
     ▲                                          ▲          ▲
     │                                          │          │
  Subtitle                               Actions in    Gap before
  displayed                              silence       next segment

Segment N+1:
├─────────── Narration Duration ───────────┤─ Action ─┤─ 0.5s ─┤
```

### Timing Calculation

```python
# For each segment:
audio_timeline:
    - narration_audio (TTS-generated, measured duration)
    - silence_gap (1.5s if segment has actions, else 0)

vhs_timeline:
    - Sleep(narration_duration)  # Narration plays, screen static
    - Execute actions            # Type commands, show output
    - Sleep(500ms)               # Pause before next segment

subtitle_timeline:
    - start: cumulative_time
    - end: cumulative_time + narration_duration
    - advance: narration_duration + action_time(1.5s)
```

### Timeline Verification (Text-Level)

Before generating videos, verify alignment:

```
Time     │ Audio                    │ VHS                      │ Subtitle
─────────┼──────────────────────────┼──────────────────────────┼─────────────────
0.0s     │ Narration 0 plays        │ Sleep 9.3s               │ "In this episode..."
9.3s     │ Narration 1 plays        │ Sleep 6.0s               │ "Let's start Claude..."
15.3s    │ Silence (1.5s)           │ Type 'claude', output    │ (no subtitle)
16.8s    │ Narration 2 plays        │ Sleep 7.9s               │ "/status command..."
24.7s    │ Silence (1.5s)           │ Type '/status', output   │ (no subtitle)
```

## YAML Script Format

### Structure

```yaml
title: "Claude Code Tutorial - Part N: Topic"

voice:
  name: "en-GB-SoniaNeural"  # Microsoft Edge TTS voice
  rate: "-10%"               # Slightly slower for clarity

terminal:
  width: 1200
  height: 700
  font_size: 18
  theme: "Catppuccin Mocha"

segments:
  - narration: |
      Introduction text that will be spoken.
      This describes what we're ABOUT to do.
    duration: 8  # Fallback if TTS measurement fails
    terminal:
      simulate:
        - type: "claude"
        - enter: true
        - output: |
            Claude Code v1.0.33
            Model: claude-sonnet-4-20250514
            /help for commands, /exit to quit
        - type: " /status"
        - enter: true
        - output: |
            Session Status
            Model: claude-sonnet-4-20250514
            Context: 1.2k / 200k tokens (0.6%)
```

### Simulate Block Actions

| Action | Description | Example |
|--------|-------------|---------|
| `type` | Type text at cursor | `type: "claude --help"` |
| `enter` | Press Enter key | `enter: true` |
| `output` | Expected output (for fake claude) | Multi-line string |
| `pause` | Wait N seconds | `pause: 2.0` |
| `clear` | Clear screen (Ctrl+L) | `clear: true` |
| `newline` | Press Enter without command | `newline: true` |

## Fake Claude Script

### Counter-Based Response System

```python
#!/usr/bin/env python3
import sys
import os

COUNTER_FILE = "/tmp/fake_claude_counter"

def get_counter():
    try:
        with open(COUNTER_FILE) as f:
            return int(f.read().strip())
    except:
        return 0

def increment_counter():
    counter = get_counter() + 1
    with open(COUNTER_FILE, "w") as f:
        f.write(str(counter))
    return counter

# Responses extracted from YAML simulate blocks
RESPONSES = [
    # Invocation 1: claude (startup)
    {
        "immediate": '''╭──────────────────────────────────────╮
│ Claude Code v1.0.33                  │
│ Model: claude-sonnet-4-20250514      │
│ /help for commands, /exit to quit    │
╰──────────────────────────────────────╯

> ''',
        "interactive": True
    },
    # Invocation 2: --help flag
    {
        "immediate": "1.0.33 (Claude Code)\n",
        "interactive": False
    },
    # ... more responses
]

def main():
    invocation = increment_counter()
    args = sys.argv[1:]

    if invocation <= len(RESPONSES):
        resp = RESPONSES[invocation - 1]
        print(resp["immediate"], end="")

        if resp["interactive"]:
            # Read stdin for interactive prompts
            for line in sys.stdin:
                # Output pre-defined response
                pass

if __name__ == "__main__":
    main()
```

## Audio Generation

### Text-to-Speech with Edge TTS

```python
async def generate_audio(self):
    """Generate TTS audio segment-by-segment and measure actual durations."""

    for i, segment in enumerate(self.segments):
        narration = segment.get("narration", "").strip()
        if narration:
            # Generate audio for this segment
            communicate = edge_tts.Communicate(
                narration,
                voice="en-GB-SoniaNeural",
                rate="-10%"  # Slower for clarity
            )
            await communicate.save(segment_path)

            # Measure actual duration with ffprobe
            duration = get_audio_duration(segment_path)
            self.segment_durations.append(duration)
```

### Silence Gap Insertion

```python
# Create silence file for action time
subprocess.run([
    "ffmpeg", "-y",
    "-f", "lavfi",
    "-i", "anullsrc=r=24000:cl=mono",
    "-t", "1.5",  # 1.5 seconds of silence
    "-acodec", "libmp3lame",
    silence_path
])

# Concatenate: narration + silence + narration + silence + ...
with open(concat_list, "w") as f:
    for segment_audio, silence in zip(segments, silences):
        f.write(f"file '{segment_audio}'\n")
        if silence:
            f.write(f"file '{silence}'\n")
```

## Subtitle Generation (SRT Format)

### Algorithm

```python
def generate_subtitles(self):
    current_time = 0

    for i, segment in enumerate(self.segments):
        narration = segment.get("narration", "")
        duration = self.segment_durations[i]  # Actual TTS duration
        action_time = 1.5 if has_actions(segment) else 0

        if narration:
            # Subtitle spans the narration duration only
            start = format_srt_time(current_time)
            end = format_srt_time(current_time + duration)

            write_subtitle(start, end, narration)

        # Advance by narration + action time (silence gap)
        current_time += duration + action_time
```

### SRT Output Format

```srt
1
00:00:00,000 --> 00:00:09,311
In this episode, we'll explore the Claude Code interface.
We'll look at session status, context management, and how to navigate effectively.

2
00:00:09,311 --> 00:00:15,335
Let's start Claude and explore the interface.
Remember, we just type claude to begin.

3
00:00:16,835 --> 00:00:24,731
The slash status command shows your current session information.
Let's see what information Claude provides about its state.
```

Note the gap between subtitle 2 (ends 15.335s) and subtitle 3 (starts 16.835s) - this 1.5s gap is when the action happens in silence.

## VHS Tape Generation

### Tape File Structure

```tape
Output terminal.mp4
Set Width 1200
Set Height 700
Set FontSize 18
Set Theme "Catppuccin Mocha"
Set TypingSpeed 70ms
Set Shell "bash"

# Hidden initialization
Hide
Type "exec bash --norc --noprofile"
Enter
Sleep 300ms
Type "source /path/to/bashrc && clear"
Enter
Sleep 500ms
Show

# Segment 0: Intro (no actions)
Sleep 9.3s

# Segment 1: Narration plays first
Sleep 6.0s
Type "claude"
Sleep 300ms
Enter
Sleep 150ms
Sleep 1000ms    # Wait for output
Sleep 2250ms    # Output display time
Sleep 3000ms    # Extra pause for reading
Sleep 500ms     # Gap before next segment

# Segment 2: Narration plays first
Sleep 7.9s
Type " /status"
...
```

### Key Timing Elements

| Element | Duration | Purpose |
|---------|----------|---------|
| `Sleep {duration}s` | Narration length | Wait while audio plays |
| `Sleep 300ms` | After Type | Brief pause after typing |
| `Sleep 150ms` | After Enter | Wait for command execution |
| `Sleep {output_time}ms` | Variable | Time for output to appear |
| `Sleep 500ms` | End of segment | Gap before next narration |

## Video Combination (FFmpeg)

### Time Stretching

```bash
# Calculate speed factor
speed_factor = audio_duration / video_duration

# Stretch video to match audio
ffmpeg -y \
  -i terminal.mp4 \
  -i narration.mp3 \
  -filter_complex "[0:v]setpts=${speed_factor}*PTS[v]" \
  -map "[v]" -map "1:a" \
  -c:v libx264 -c:a aac \
  -shortest \
  output_extended.mp4
```

### Subtitle Overlay

```bash
ffmpeg -y \
  -i output_extended.mp4 \
  -vf "subtitles=subtitles.srt:force_style='FontSize=12,PrimaryColour=&HFFFFFF&,OutlineColour=&H000000&,Outline=1,MarginV=20'" \
  -c:a copy \
  final_output.mp4
```

## Directory Structure

```
video-gen/
├── generate_video.py          # Main generation script
├── scripts/
│   ├── episode_01_intro.yaml
│   ├── episode_02_interface.yaml
│   └── episode_03_cli_commands.yaml
└── output/
    ├── episode_01/
    │   ├── audio_segments/
    │   │   ├── segment_000.mp3
    │   │   ├── segment_001.mp3
    │   │   ├── silence_001.mp3
    │   │   └── concat.txt
    │   ├── scripts/
    │   │   ├── bashrc           # Alias definitions
    │   │   └── claude           # Fake claude executable
    │   ├── narration.mp3        # Combined audio
    │   ├── subtitles.srt        # Timed subtitles
    │   ├── terminal.tape        # VHS commands
    │   ├── terminal.mp4         # Raw terminal recording
    │   └── episode_01_intro.mp4 # Final output
    ├── episode_02/
    └── episode_03/
```

## Usage

### Generate a Single Episode

```bash
cd video-gen
python generate_video.py scripts/episode_01_intro.yaml -o output/episode_01
```

### Manual VHS Recording (if subprocess fails)

```bash
cd output/episode_01
vhs terminal.tape
```

### Combine Manually

```bash
# Get durations
video_dur=$(ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 terminal.mp4)
audio_dur=$(ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 narration.mp3)
speed=$(python3 -c "print($audio_dur / $video_dur)")

# Combine with time stretch
ffmpeg -y -i terminal.mp4 -i narration.mp3 \
  -filter_complex "[0:v]setpts=${speed}*PTS[v]" \
  -map "[v]" -map "1:a" -c:v libx264 -c:a aac -shortest \
  extended.mp4

# Add subtitles
ffmpeg -y -i extended.mp4 \
  -vf "subtitles=subtitles.srt:force_style='FontSize=12'" \
  -c:a copy final.mp4
```

## Verification (Text-Level)

Before generating videos, verify timing alignment:

```python
# Print timeline comparison
for i, segment in enumerate(segments):
    duration = segment_durations[i]
    action_time = 1.5 if has_actions(segment) else 0

    print(f"{current_time:7.1f}s | Narration {i} | {duration}s | {narration[:40]}...")
    if action_time:
        print(f"{current_time + duration:7.1f}s | Silence    | {action_time}s | (action happens)")

    current_time += duration + action_time
```

## References

- **VHS**: https://github.com/charmbracelet/vhs
- **Edge TTS**: https://github.com/rany2/edge-tts
- **FFmpeg**: https://ffmpeg.org/documentation.html
- **SRT Format**: https://en.wikipedia.org/wiki/SubRip

## Live Capture Mode

In addition to the simulated mode (described above), the system supports **live capture mode** which records real Claude CLI responses.

### Two-Phase Workflow

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         LIVE CAPTURE PIPELINE                               │
└─────────────────────────────────────────────────────────────────────────────┘

Phase 1: CAPTURE                         Phase 2: POST-PRODUCTION
─────────────────                        ────────────────────────
YAML Script (prompts only)               capture_manifest.json
       │                                        │
       ▼                                        ▼
generate_live_vhs_tape()                 generate_audio()
       │                                        │
       ▼                                        ▼
VHS + real claude CLI ──► Review ──►     narration.mp3 + subtitles.srt
       │                                        │
       ▼                                        ▼
terminal_raw.mp4                         combine_video()
capture_manifest.json                           │
                                                ▼
                                          final.mp4
```

### Authentication

Live mode supports multiple authentication methods:

1. **ANTHROPIC_API_KEY** environment variable (if set)
2. **Claude subscription** OAuth (accessed from keychain automatically)

For subscription users, no additional configuration is needed - the claude CLI uses existing authentication.

### Usage

```bash
# Phase 1: Capture real Claude responses
pixi run python generate_video.py scripts/episode_01.yaml --mode live --phase capture

# [Review captured video, update YAML narration]

# Phase 2: Generate final video with narration
pixi run python generate_video.py scripts/episode_01.yaml --mode live --phase post-produce

# Or run both phases with interactive pause
pixi run python generate_video.py scripts/episode_01.yaml --mode live --phase full
```

### Output Structure (Live Mode)

```
output/episode_XX/
├── capture/
│   ├── terminal_raw.mp4      # Raw VHS recording with real Claude
│   ├── capture_manifest.json # Segment metadata for post-production
│   ├── terminal.tape         # Generated VHS tape file
│   └── scripts/
│       └── bashrc            # Shell configuration
├── audio_segments/           # TTS audio files
├── narration.mp3             # Combined narration
├── subtitles.srt             # Timed subtitles
└── episode_XX_name.mp4       # Final output
```

### When to Use Each Mode

| Mode | Use Case |
|------|----------|
| **Simulated** | Scripted demos with exact, reproducible output |
| **Live** | Real-world demos showing actual Claude behavior |

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2024-12 | Initial implementation with PATH interception |
| 1.1 | 2024-12 | Switch to bash alias approach for VHS compatibility |
| 2.0 | 2024-12 | Narration-first flow with silence gaps for action sync |
| 3.0 | 2024-12 | Live capture mode with real Claude CLI support |
| 4.0 | 2024-12 | MECHANISM refactor: real Claude, per-segment audio sync |
| 4.1 | 2024-12 | VHS Wait issues fixed: Sleep for Claude commands, Escape for interactive viewers |
