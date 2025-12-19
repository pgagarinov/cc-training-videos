# YAML Script Format Reference

## Complete Example

```yaml
title: "Claude Code Tutorial - Part 1: Getting Started"

voice:
  name: "en-GB-SoniaNeural"
  rate: "-10%"

terminal:
  width: 1200
  height: 700
  font_size: 18
  theme: "Catppuccin Mocha"

segments:
  # Segment 0: Introduction (no terminal actions)
  - narration: |
      Welcome to Claude Code. In this tutorial, we'll learn
      how to install and use Claude's command-line interface.
    duration: 8
    terminal:
      show: false  # Hide terminal for intro

  # Segment 1: First command
  - narration: |
      Let's check that Claude Code is installed by running
      the version command.
    duration: 6
    terminal:
      simulate:
        - type: "claude --version"
        - enter: true
        - output: |
            1.0.33 (Claude Code)

  # Segment 2: Interactive session
  - narration: |
      Now let's start an interactive session. Just type
      claude to begin.
    duration: 7
    terminal:
      simulate:
        - clear: true
        - type: "claude"
        - enter: true
        - output: |
            ╭──────────────────────────────────────╮
            │ Claude Code v1.0.33                  │
            │ Model: claude-sonnet-4-20250514      │
            │ /help for commands, /exit to quit    │
            ╰──────────────────────────────────────╯

            >
        - type: " What is 2 plus 2?"
        - enter: true
        - output: |
            2 plus 2 equals 4.

            >
        - pause: 2.0

  # Segment 3: Closing
  - narration: |
      That's the basics of Claude Code. In the next episode,
      we'll explore the interface in more detail.
    duration: 10
    terminal:
      show: false
```

## Top-Level Fields

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `title` | string | Yes | Video title (shown in logs) |
| `voice` | object | No | TTS voice configuration |
| `terminal` | object | No | Terminal appearance settings |
| `segments` | array | Yes | List of video segments |

## Voice Configuration

```yaml
voice:
  name: "en-GB-SoniaNeural"  # Microsoft Edge TTS voice ID
  rate: "-10%"                # Speech rate adjustment
```

### Available Voices (Examples)

| Voice ID | Language | Gender | Style |
|----------|----------|--------|-------|
| `en-GB-SoniaNeural` | British English | Female | Professional |
| `en-US-JennyNeural` | US English | Female | Casual |
| `en-US-GuyNeural` | US English | Male | Casual |
| `en-AU-NatashaNeural` | Australian | Female | Professional |

### Rate Values

- `"-20%"` - Slower (more deliberate)
- `"-10%"` - Slightly slower (recommended)
- `"+0%"` - Normal speed
- `"+10%"` - Slightly faster

## Terminal Configuration

```yaml
terminal:
  width: 1200      # Video width in pixels
  height: 700      # Video height in pixels
  font_size: 18    # Terminal font size
  theme: "Catppuccin Mocha"  # VHS theme name
```

### Available Themes

- `Catppuccin Mocha` (dark, warm)
- `Dracula` (dark, purple)
- `GitHub Dark` (dark, neutral)
- `One Dark` (dark, blue)
- `Solarized Dark`
- `Solarized Light`

## Segment Structure

```yaml
segments:
  - narration: "Text to be spoken"
    duration: 5  # Fallback duration in seconds
    terminal:
      show: true  # Show terminal (default: true)
      simulate: []  # List of terminal actions
```

### Segment Fields

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `narration` | string | No | Text for TTS narration |
| `duration` | number | No | Fallback duration (if no TTS) |
| `terminal.show` | boolean | No | Whether to show terminal (default: true) |
| `terminal.simulate` | array | No | List of terminal actions |

## Simulate Actions

### Type Text

```yaml
- type: "claude --help"
```

Types the specified text at the cursor. For commands inside Claude's interactive prompt, prefix with space:

```yaml
- type: " /status"  # Space prefix for Claude prompt
```

### Press Enter

```yaml
- enter: true
```

Presses the Enter key to execute the command.

### Expected Output

```yaml
- output: |
    Line 1 of output
    Line 2 of output
```

Defines the expected output for the fake Claude script. This is used:
1. To generate the fake claude executable
2. To calculate wait times based on line count

### Pause

```yaml
- pause: 2.0
```

Wait for specified seconds (for dramatic effect or reading time).

### Clear Screen

```yaml
- clear: true
```

Clears the terminal (Ctrl+L). Useful between major sections.

### Newline

```yaml
- newline: true
```

Presses Enter without typing anything (empty line).

## Complete Action Sequence Example

```yaml
simulate:
  # Clear screen for fresh start
  - clear: true

  # Type command at bash prompt
  - type: "claude"
  - enter: true

  # Expected Claude startup output
  - output: |
      Claude Code v1.0.33
      >

  # Type prompt inside Claude (note the space prefix)
  - type: " What is the capital of France?"
  - enter: true

  # Expected response
  - output: |
      The capital of France is Paris.
      >

  # Pause for viewer to read
  - pause: 2.0

  # Exit Claude
  - type: " /exit"
  - enter: true
  - output: |
      Session saved. Goodbye!
```

## Title Card Segments

For intro/outro segments without terminal:

```yaml
- narration: "Welcome to this tutorial on Claude Code."
  duration: 8
  terminal:
    show: false
```

The terminal is hidden, showing a blank screen while narration plays.

## Multi-Part Commands

For commands that span multiple interactions:

```yaml
# Start Claude with flags
- type: "claude --model haiku"
- enter: true
- output: |
    Claude Code v1.0.33
    Model: claude-haiku-3-20240307
    >

# First interaction
- type: " Hello"
- enter: true
- output: |
    Hi there! How can I help?
    >

# Continue flag demo
- type: " /exit"
- enter: true
- output: "Session saved."

# New command
- type: "claude -c"  # Continue previous session
- enter: true
- output: |
    Resuming session...
    >
```

## Tips

1. **Narration Length**: Keep narration concise. Long narrations create long silences after actions.

2. **Action Grouping**: Group related actions in one segment. Each segment gets one narration block.

3. **Output Lines**: More output lines = longer wait time. Keep output concise for pacing.

4. **Space Prefix**: Always use space prefix for text typed inside Claude's prompt to distinguish from bash commands.

5. **Pause Placement**: Add pauses after important output to give viewers time to read.
