#!/usr/bin/env python3
"""MECHANISM CLI - Educational Video Generator."""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from .validate import SyncChecker, ScreenshotAnalyzer, AutoFixer


def cmd_validate(args):
    """Run validation on an episode."""
    episode_path = Path(args.episode_dir)

    if not episode_path.exists():
        print(f"Error: Episode directory not found: {episode_path}")
        sys.exit(1)

    print(f"Validating: {episode_path}")
    print("-" * 40)

    checker = SyncChecker(episode_path)
    report = checker.validate_all()

    print(f"Segments checked: {report.segments_checked}")
    print(f"Passed: {report.passed}")
    print(f"Failed: {report.failed}")
    print()

    if report.issues:
        print("Issues found:")
        for issue in report.issues:
            print(f"  [{issue.segment_id}] {issue.issue_type}")
            print(f"    {issue.description}")
            if issue.suggestion:
                print(f"    Suggestion: {issue.suggestion}")
            print()

        if args.fix:
            print("Attempting auto-fix...")
            fixer = AutoFixer(episode_path)
            result = fixer.run_fix_loop()

            if result.success:
                print(f"Fixed in {result.iterations} iteration(s)")
                for fix in result.fixes_applied:
                    print(f"  - {fix}")
            else:
                print("Could not fully fix all issues")
                print("Remaining issues:")
                for issue in result.remaining_issues:
                    print(f"  [{issue.segment_id}] {issue.description}")

            sys.exit(0 if result.success else 1)

        sys.exit(1)
    else:
        print("All checks passed!")
        sys.exit(0)


def cmd_extract_frame(args):
    """Extract a single frame from a video."""
    video_path = Path(args.video)
    output_path = Path(args.output)

    if not video_path.exists():
        print(f"Error: Video not found: {video_path}")
        sys.exit(1)

    analyzer = ScreenshotAnalyzer(video_path)
    frame_path = analyzer.extract_frame(args.timestamp, output_path)

    print(f"Frame extracted: {frame_path}")


def cmd_generate(args):
    """Generate a video for an episode."""
    episode_path = Path(args.episode_dir)
    script_path = episode_path / "script.yaml"

    if not script_path.exists():
        print(f"Error: Script not found: {script_path}")
        sys.exit(1)

    from .generate import RealVideoGenerator

    generator = RealVideoGenerator(script_path)

    if args.rebuild_merge:
        asyncio.run(generator.rebuild_merge_only())
    else:
        asyncio.run(generator.generate(skip_record=args.skip_record))


def main():
    parser = argparse.ArgumentParser(
        prog="mechanism",
        description="MECHANISM - Educational Video Generator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # validate command
    validate_parser = subparsers.add_parser(
        "validate", help="Validate transcript-command-screen sync"
    )
    validate_parser.add_argument("episode_dir", help="Path to episode directory")
    validate_parser.add_argument(
        "--fix", action="store_true", help="Attempt to auto-fix issues"
    )
    validate_parser.set_defaults(func=cmd_validate)

    # extract-frame command
    frame_parser = subparsers.add_parser(
        "extract-frame", help="Extract a frame from video"
    )
    frame_parser.add_argument("video", help="Path to video file")
    frame_parser.add_argument("timestamp", type=float, help="Timestamp in seconds")
    frame_parser.add_argument("output", help="Output PNG path")
    frame_parser.set_defaults(func=cmd_extract_frame)

    # generate command
    generate_parser = subparsers.add_parser("generate", help="Generate video for episode")
    generate_parser.add_argument("episode_dir", help="Path to episode directory")
    generate_parser.add_argument(
        "--skip-record",
        action="store_true",
        help="Skip terminal recording (voice + tape only)",
    )
    generate_parser.add_argument(
        "--rebuild-merge",
        action="store_true",
        help="Rebuild merged video using existing raw video and voices",
    )
    generate_parser.set_defaults(func=cmd_generate)

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(1)

    args.func(args)


if __name__ == "__main__":
    main()
