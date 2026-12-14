"""Rendu d'un épisode : voix + images en duotone + montage calé sur les temps de la musique.

Usage :
  python src/render.py stories/cronos/partie-1.yaml -o out/
  python src/render.py stories/cronos/partie-1.yaml -o out/ --fake-voice   # test sans réseau
"""
import argparse
import bisect
import json
import math
import re
import subprocess
import unicodedata
from pathlib import Path

import yaml
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import beats as beatlib
import images

ROOT = Path(__file__).resolve().parent.parent
MUSIC = ROOT / "assets/music/ancient-war.mp3"
LOGO = ROOT / "assets/brand/logo.png"
BEBAS = str(ROOT / "assets/fonts/BebasNeue-Regular.ttf")

W, H, FPS = 1920, 1080, 30  # format horizontal 16:9
VOICE_START = 0.35       # la voix démarre juste après le premier temps
TAIL = 1.4               # musique après la dernière phrase
TARGET = 61.0            # durée visée : une minute minimum
MAX_DUR = 90.0           # au-delà, la musique boucle
CUT_EVERY = 2            # un changement de plan tous les 2 temps
WHITE, YELLOW, BLACK = (250, 248, 240), (255, 204, 0), (0, 0, 0)


def norm(w: str) -> str:
    w = unicodedata.normalize("NFD", w.lower())
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in w if unicodedata.category(c) != "Mn"))


def fake_words(text: str) -> list[dict]:
    out, t = [], 0.0
    for w in text.split():
        d = 0.12 + 0.045 * len(w)
        out.append({"text": w.strip(".,;:!?«»"), "start": t, "end": t + d})
        t += d + (0.25 if w[-1] in ".!?" else 0.05)
    return out


def group_words(words: list[dict]) -> list[dict]:
    """Regroupe les mots en sous-titres courts (3 mots / 16 caractères max)."""
    groups, cur = [], []
    for i, w in enumerate(words):
        gap = w["start"] - cur[-1]["end"] if cur else 0
        if cur and (len(cur) >= 3 or len(" ".join(x["text"] for x in cur + [w])) > 16 or gap > 0.35):
            groups.append(cur)
            cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    out = []
    for i, g in enumerate(groups):
        end = groups[i + 1][0]["start"] if i + 1 < len(groups) else g[-1]["end"] + 0.4
        out.append({"start": g[0]["start"], "end": min(end, g[-1]["end"] + 0.6), "words": g})
    return out


def text_w(d, s, f):
    return d.textlength(s, font=f)


def draw_centered(d, y, s, font, fill, stroke=8):
    d.text(((W - text_w(d, s, font)) / 2, y), s, font=font, fill=fill,
           stroke_width=stroke, stroke_fill=BLACK)


def draw_subtitle(d, group, keywords, font, t, y=800):
    """Sous-titre net : capitales condensées, ombre portée, mots clés en jaune, apparition mot à mot."""
    words = [w["text"].upper() for w in group["words"]]
    space = text_w(d, " ", font)
    total = sum(text_w(d, w, font) for w in words) + space * (len(words) - 1)
    x = (W - total) / 2
    for w, raw in zip(words, group["words"]):
        if t >= raw["start"] - 0.05:
            col = YELLOW if norm(raw["text"]) in keywords else WHITE
            d.text((x + 5, y + 6), w, font=font, fill=(0, 0, 0))
            d.text((x, y), w, font=font, fill=col)
        x += text_w(d, w, font) + space


def make_card(word: str, font_path: str) -> Image.Image:
    """Carte plein écran « à la Not Rich Yet » : mot géant noir sur fond jaune, plus large que l'écran."""
    card = Image.new("RGB", (W + 400, H), YELLOW)
    noise = Image.effect_noise((W + 400, H), 18).point(lambda v: 255 - (255 - v) // 5)
    card = Image.composite(card, Image.new("RGB", card.size, (205, 160, 0)), noise)
    d = ImageDraw.Draw(card)
    size = 980
    f = ImageFont.truetype(font_path, size)
    while d.textlength(word, font=f) > (W + 380) and size > 200:
        size -= 20
        f = ImageFont.truetype(font_path, size)
    bbox = d.textbbox((0, 0), word, font=f)
    x = (card.width - (bbox[2] - bbox[0])) / 2 - bbox[0]
    y = (H - (bbox[3] - bbox[1])) / 2 - bbox[1]
    d.text((x, y), word, font=f, fill=(8, 6, 0))
    return card


def mix_audio(voice: Path | None, dur: float, out: Path):
    """Musique + voix, musique baissée automatiquement sous la voix, volume TikTok (-14 LUFS)."""
    if voice is None:
        cmd = ["ffmpeg", "-v", "error", "-y", "-stream_loop", "-1", "-t", f"{dur}", "-i", str(MUSIC), "-af",
               f"volume=0.6,afade=t=out:st={dur - 1.2}:d=1.2", str(out)]
    else:
        ms = int(VOICE_START * 1000)
        fc = (
            f"[1:a]adelay={ms}|{ms},aformat=channel_layouts=stereo,acompressor=threshold=0.1:ratio=3,"
            f"volume=1.6,asplit=2[v1][v2];"
            f"[0:a]atrim=0:{dur},volume=0.55[m];"
            f"[m][v1]sidechaincompress=threshold=0.03:ratio=6:attack=15:release=350[md];"
            f"[md][v2]amix=inputs=2:normalize=0:duration=first,"
            f"afade=t=out:st={dur - 1.2}:d=1.2,loudnorm=I=-14:TP=-1.5:LRA=11[a]"
        )
        cmd = ["ffmpeg", "-v", "error", "-y", "-stream_loop", "-1", "-i", str(MUSIC), "-i", str(voice),
               "-filter_complex", fc, "-map", "[a]", "-t", f"{dur}", "-ar", "44100", str(out)]
    subprocess.run(cmd, check=True)


def render(story_path: Path, outdir: Path, fake_voice: bool = False) -> Path:
    ep = yaml.safe_load(story_path.read_text())
    outdir.mkdir(parents=True, exist_ok=True)
    slug = f"{norm(ep['serie'])}-p{ep['partie']}"
    music = beatlib.load(MUSIC)

    # 1. Voix
    voice = outdir / f"{slug}-voix.mp3"
    if fake_voice:
        words, voice_file = fake_words(ep["texte"]), None
    else:
        import tts
        words, voice_file = tts.synthesize(" ".join(ep["texte"].split()), voice), voice
    for w in words:
        w["start"] += VOICE_START
        w["end"] += VOICE_START
    dur = min(max(TARGET, words[-1]["end"] + TAIL), MAX_DUR)
    if words[-1]["end"] + TAIL > MAX_DUR:
        print(f"ATTENTION : voix trop longue ({words[-1]['end']:.1f} s), raccourcir le texte")
    elif words[-1]["end"] < TARGET - 8:
        print(f"ATTENTION : voix courte ({words[-1]['end']:.1f} s), allonger le texte")

    # 2. Plans calés sur la musique (grille prolongée si la musique boucle)
    loop = music["duration"]
    music["beats"] = music["beats"] + [b + loop for b in music["beats"] if b + loop > music["beats"][-1]]
    music["strong"] = music["strong"] + [s + loop for s in music["strong"]]
    cuts = [0.0] + [b for b in music["beats"][CUT_EVERY::CUT_EVERY] if b < dur]
    strong = set(round(s, 1) for s in music["strong"])

    # 3. Images (domaine public) pour chaque plan
    pool = []
    for q in ep.get("images", []):
        pool += images.fetch(q, 3)
        print(f"  {len(pool)} images après « {q} »")
    if not pool:
        pool = [images.fallback_card(LOGO)]
    # on parcourt toutes les photos avant d'en réutiliser une, jamais deux fois de suite
    import random
    rng = random.Random(slug)
    shots, bag = [], []
    for _ in cuts:
        if not bag:
            bag = pool[:]
            rng.shuffle(bag)
            if shots and len(bag) > 1 and bag[-1] is shots[-1]:
                bag.insert(0, bag.pop())
        shots.append(bag.pop())

    # 4. Éléments fixes
    f_sub = ImageFont.truetype(BEBAS, 118)
    keywords = {norm(k) for k in ep.get("mots_cles", [])}
    subs = group_words(words)

    # Cartes mot géant : un mot clé tombe sur une coupe -> ce plan devient une carte jaune
    cards, last = {}, -99
    for w in words:
        if norm(w["text"]) not in keywords:
            continue
        ci = min(range(len(cuts)), key=lambda i: abs(cuts[i] - w["start"]))
        if abs(cuts[ci] - w["start"]) < 0.3 and ci - last >= 4 and ci > 0:
            cards[ci] = make_card(w["text"].upper(), BEBAS)
            last = ci
    sub_starts = [s["start"] for s in subs]
    vign = Image.new("L", (W, H), 0)
    ImageDraw.Draw(vign).ellipse((-260, -160, W + 260, H + 160), fill=255)
    vign = vign.resize((W // 4, H // 4)).filter(ImageFilter.GaussianBlur(40)).resize((W, H))
    black = Image.new("RGB", (W, H), BLACK)
    flash = Image.new("RGB", (W, H), (255, 244, 200))

    # 5. Image par image -> ffmpeg
    audio = outdir / f"{slug}-audio.m4a"
    mix_audio(voice_file, dur, audio)
    video = outdir / f"{slug}.mp4"
    ff = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-i", str(audio), "-map", "0:v", "-map", "1:a",
         "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", str(video)],
        stdin=subprocess.PIPE)
    beats_all = music["beats"]
    for fi in range(int(dur * FPS)):
        t = fi / FPS
        ci = bisect.bisect_right(cuts, t) - 1
        t0 = cuts[ci]
        dt = t - t0
        bi = bisect.bisect_right(beats_all, t) - 1
        pulse = math.exp(-(t - beats_all[bi]) * 12) if bi >= 0 else 0
        if ci in cards:
            # carte : le mot géant glisse de droite à gauche
            seg = (cuts[ci + 1] if ci + 1 < len(cuts) else dur) - t0
            off = int(380 * min(1, dt / max(seg, 0.1)) ** 0.6)
            fr = cards[ci].crop((off, 0, off + W, H))
        else:
            img = shots[ci]
            # zoom « coup de poing » à chaque coupe + poussée lente + pulsation sur chaque temps
            z = 1.0 + 0.07 * math.exp(-dt * 10) + 0.025 * dt + 0.012 * pulse
            sw, sh = int(W / z), int(H / z)
            sx = (img.width - sw) // 2
            sy = (img.height - sh) // 2
            fr = img.crop((sx, sy, sx + sw, sy + sh)).resize((W, H), Image.BILINEAR)
            fr = Image.composite(fr, black, vign)
            si = bisect.bisect_right(sub_starts, t) - 1
            if si >= 0 and t < subs[si]["end"]:
                draw_subtitle(ImageDraw.Draw(fr), subs[si], keywords, f_sub, t)

        if dt < 0.07 and ci > 0:
            a = 0.5 if round(t0, 1) in strong else 0.32
            fr = Image.blend(fr, flash, a * (1 - dt / 0.07))
        ff.stdin.write(fr.tobytes())
    ff.stdin.close()
    ff.wait()
    (outdir / f"{slug}.json").write_text(json.dumps({
        "video": video.name, "legende": ep.get("legende", ""), "serie": ep["serie"],
        "partie": ep["partie"], "total": ep["total"], "duree": round(dur, 2),
    }, ensure_ascii=False, indent=2))
    print(f"OK {video} ({dur:.1f} s, {len(cuts)} plans)")
    return video


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("stories", nargs="+", type=Path)
    ap.add_argument("-o", "--out", type=Path, default=Path("out"))
    ap.add_argument("--fake-voice", action="store_true")
    a = ap.parse_args()
    for s in a.stories:
        render(s, a.out, a.fake_voice)
