"""Trois échantillons de voix (grave, dramatique, rapide) mixés sur la musique."""
import subprocess
import sys
from pathlib import Path

import tts
from render import MUSIC

TEXT = ("Il a avalé ses propres enfants. Vivants. Et ce n'était que le début. "
        "Avant les dieux de l'Olympe, le monde appartenait aux Titans.")
VOICES = {
    "1-henri": {"name": "fr-FR-HenriNeural", "rate": "+15%", "pitch": "-8Hz"},
    "2-remy": {"name": "fr-FR-RemyMultilingualNeural", "rate": "+12%", "pitch": "-6Hz"},
    "3-fabrice": {"name": "fr-CH-FabriceNeural", "rate": "+15%", "pitch": "-8Hz"},
}
out = Path(sys.argv[1] if len(sys.argv) > 1 else "out")
out.mkdir(parents=True, exist_ok=True)
for name, v in VOICES.items():
    raw = out / f"voix-{name}-brut.mp3"
    tts.synthesize(TEXT, raw, v)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-stream_loop", "-1", "-i", str(MUSIC), "-i", str(raw),
                    "-filter_complex", "[0:a]volume=0.35[m];[1:a]adelay=300|300,volume=1.6[v];"
                    "[m][v]amix=inputs=2:normalize=0:duration=shortest,apad=pad_dur=1[a]",
                    "-map", "[a]", "-t", "14", str(out / f"voix-{name}.mp3")], check=True)
    raw.unlink()
    print("OK", name)
