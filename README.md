# Mémoires Antiques

Production automatique des vidéos TikTok de la chaîne **Mémoires Antiques** : mythologie grecque et romaine, histoires en plusieurs parties, une minute ou plus par vidéo.

## Comment ça marche

1. `stories/<serie>/partie-N.yaml` : le script d'un épisode (accroche, texte lu, mots clés surlignés, recherches de photos, description + hashtags).
2. `src/render.py` : voix off (edge-tts, `fr-FR-RemyMultilingualNeural`, grave et rapide) → photos libres de droits (Pexels si `PEXELS_API_KEY`, sinon Openverse CC0/domaine public, Met, Art Institute) étalonnées en jaune/or → montage horizontal 1920×1080 où chaque plan change tous les 2 temps de la musique (≈140 BPM), avec zoom et flash sur les coupes, sous-titres mot à mot.
3. `.github/workflows/apercu.yml` : sur chaque branche, génère la vidéo test et 3 échantillons de voix, publiés dans la release « apercu ».

Musique : `assets/music/ancient-war.mp3` (fournie par la chaîne). Police : Bebas Neue (licence SIL OFL).

## Lancer en local

```bash
pip install -r requirements.txt   # + ffmpeg
cd src && python render.py ../stories/cronos/partie-1.yaml -o ../out
```
