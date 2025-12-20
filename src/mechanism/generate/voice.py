"""TTS voice generation with intelligent caching."""

import hashlib
import subprocess
from pathlib import Path

import edge_tts


class VoiceGenerator:
    """TTS generation with intelligent caching."""

    def __init__(
        self, voice_name: str = "en-GB-SoniaNeural", voice_rate: str = "+7%"
    ):
        self.voice_name = voice_name
        self.voice_rate = voice_rate

    def _get_text_hash(self, text: str) -> str:
        """Get hash of voice text for change detection."""
        return hashlib.md5(text.encode()).hexdigest()[:8]

    def _get_duration(self, audio_path: Path) -> float:
        """Get audio duration using ffprobe."""
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(audio_path),
            ],
            capture_output=True,
            text=True,
        )
        return float(result.stdout.strip())

    async def generate_segment(
        self, text: str, output_dir: Path, segment_id: str
    ) -> tuple[Path, float]:
        """Generate or retrieve cached voice file.

        Args:
            text: The text to speak
            output_dir: Directory to store voice files
            segment_id: Unique identifier for this segment

        Returns:
            Tuple of (voice_file_path, duration_seconds)
        """
        seg_dir = output_dir / segment_id
        seg_dir.mkdir(parents=True, exist_ok=True)

        voice_file = seg_dir / "voice.mp3"
        dur_file = seg_dir / "voice.dur"
        hash_file = seg_dir / "voice.hash"

        text_hash = self._get_text_hash(text)

        # Check if cached version is still valid
        needs_regen = True
        if voice_file.exists() and hash_file.exists():
            stored_hash = hash_file.read_text().strip()
            if stored_hash == text_hash:
                needs_regen = False

        if needs_regen:
            # Generate new voice file
            communicate = edge_tts.Communicate(
                text, self.voice_name, rate=self.voice_rate
            )
            await communicate.save(str(voice_file))

            # Store duration and hash
            duration = self._get_duration(voice_file)
            dur_file.write_text(f"{duration:.3f}")
            hash_file.write_text(text_hash)
        else:
            duration = float(dur_file.read_text().strip())

        return voice_file, duration
