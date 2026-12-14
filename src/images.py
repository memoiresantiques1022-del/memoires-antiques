"""Photos réalistes libres de droits (Pexels, Openverse CC0/domaine public, Met, Art Institute)
passées dans l'étalonnage jaune/or de la chaîne."""
import hashlib
import io
import os
from pathlib import Path

import requests
from PIL import Image, ImageOps

W, H = 1920, 1080  # format horizontal
UA = {"User-Agent": "memoires-antiques-video-bot/1.0"}
CACHE = Path(".cache/images")

# Étalonnage : ombres noires -> or sombre -> jaune -> hautes lumières crème
STOPS = [(0.0, (4, 3, 0)), (0.45, (110, 80, 0)), (0.78, (250, 196, 0)), (1.0, (255, 246, 205))]
GRADE_MIX = 0.72  # part du duotone jaune ; le reste garde les couleurs réelles de la photo


def _lut():
    lut = []
    for c in range(3):
        for v in range(256):
            t = v / 255
            for (t0, c0), (t1, c1) in zip(STOPS, STOPS[1:]):
                if t <= t1:
                    k = (t - t0) / (t1 - t0)
                    lut.append(int(c0[c] + (c1[c] - c0[c]) * k))
                    break
    return lut


LUT = _lut()


def duotone(img: Image.Image) -> Image.Image:
    img = ImageOps.autocontrast(img, cutoff=1)
    g = img.convert("L")
    duo = Image.merge("RGB", (g, g, g)).point(LUT)
    return Image.blend(img, duo, GRADE_MIX)


def cover(img: Image.Image, w: int = W, h: int = H) -> Image.Image:
    """Recadre pour remplir w x h (légère marge pour le zoom), centré un peu vers le haut."""
    s = max(w / img.width, h / img.height)
    img = img.resize((int(img.width * s) + 1, int(img.height * s) + 1), Image.LANCZOS)
    left = (img.width - w) // 2
    top = int((img.height - h) * 0.35)
    return img.crop((left, top, left + w, top + h))


def _get(url: str, **kw):
    r = requests.get(url, headers=UA, timeout=30, **kw)
    r.raise_for_status()
    return r


def _pexels(query: str, n: int) -> list[str]:
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return []
    r = requests.get("https://api.pexels.com/v1/search", timeout=30,
                     headers={**UA, "Authorization": key},
                     params={"query": query, "orientation": "landscape", "per_page": n})
    r.raise_for_status()
    return [p["src"]["large2x"] for p in r.json().get("photos", [])][:n]


def _openverse(query: str, n: int) -> list[str]:
    data = _get("https://api.openverse.org/v1/images/", params={
        "q": query, "license": "cc0,pdm", "size": "large", "mature": "false", "page_size": n * 2,
    }).json().get("results", [])
    return [d["url"] for d in data if d.get("url")][:n]


def _met(query: str, n: int) -> list[str]:
    ids = _get("https://collectionapi.metmuseum.org/public/collection/v1/search",
               params={"hasImages": "true", "q": query}).json().get("objectIDs") or []
    urls = []
    for oid in ids[: n * 4]:
        try:
            o = _get(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}").json()
        except requests.RequestException:
            continue
        if o.get("isPublicDomain") and o.get("primaryImage"):
            urls.append(o["primaryImageSmall"] or o["primaryImage"])
        if len(urls) >= n:
            break
    return urls


def _artic(query: str, n: int) -> list[str]:
    data = _get("https://api.artic.edu/api/v1/artworks/search", params={
        "q": query, "limit": n * 2, "fields": "id,image_id,is_public_domain",
        "query[term][is_public_domain]": "true",
    }).json().get("data", [])
    return [f"https://www.artic.edu/iiif/2/{d['image_id']}/full/843,/0/default.jpg"
            for d in data if d.get("image_id")][:n]


def fetch(query: str, n: int = 2) -> list[Image.Image]:
    """Renvoie jusqu'à n images (déjà en duotone, 1080x1920) pour une recherche."""
    CACHE.mkdir(parents=True, exist_ok=True)
    urls = []
    for source in (_pexels, _openverse, _met, _artic):
        try:
            urls += source(query, n - len(urls))
        except requests.RequestException as e:
            print(f"  [images] {source.__name__} indisponible pour « {query} » : {e}")
        if len(urls) >= n:
            break
    urls = urls[:n]
    out = []
    for url in urls:
        f = CACHE / (hashlib.sha1(url.encode()).hexdigest() + ".jpg")
        try:
            if not f.exists():
                f.write_bytes(_get(url).content)
            img = Image.open(io.BytesIO(f.read_bytes())).convert("RGB")
        except (requests.RequestException, OSError):
            continue
        if min(img.size) < 300:
            continue
        out.append(duotone(cover(img, int(W * 1.12), int(H * 1.12))))
    return out


def fallback_card(logo: Path) -> Image.Image:
    """Image de secours si aucune photo n'est trouvée : le casque de la chaîne."""
    bg = Image.new("RGB", (int(W * 1.12), int(H * 1.12)), (6, 5, 0))
    lg = Image.open(logo).convert("RGB").resize((1000, 1000))
    bg.paste(lg, ((bg.width - 1000) // 2, (bg.height - 1000) // 2))
    return bg
