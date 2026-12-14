"""Extrait quelques images clés d'une vidéo rendue et les assemble en planche."""
import subprocess
import sys
from pathlib import Path

from PIL import Image

video, out = Path(sys.argv[1]), Path(sys.argv[2])
times = [float(t) for t in (sys.argv[3:] or ["0.8", "2.0", "8", "20", "35", "50"])]
tiles = []
for t in times:
    f = out.with_name(f"{out.stem}-{t:g}s.jpg")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(video), "-frames:v", "1",
                    "-q:v", "2", str(f)], check=True)
    tiles.append(Image.open(f).resize((640, 360)))
cols = 3
rows = (len(tiles) + cols - 1) // cols
sheet = Image.new("RGB", (640 * cols, 360 * rows))
for i, t in enumerate(tiles):
    sheet.paste(t, ((i % cols) * 640, (i // cols) * 360))
sheet.save(out, quality=90)
