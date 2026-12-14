# 3D Globe Geography Quiz Shorts Generator (Python + Three.js)

Generates vertical (9:16) \"Guess the Country\" geography quiz videos using **real country boundaries** (Natural Earth) and a **Three.js WebGL globe** rendered in a headless browser.

## How it works
- **Python**: loads quiz config, resolves country codes/names, loads Natural Earth boundaries, downloads/caches flags + Earth texture, builds a render manifest.
- **Three.js (WebGL, in browser)**: renders a 3D globe, country silhouette/flag reveal, HUD/countdown/progress, and deterministic frame-by-frame animation.
- **Playwright + Chrome/Edge**: captures frames.
- **FFmpeg**: encodes frames to MP4 and muxes continuous background music.

No Blender. No paid APIs.

## Requirements
- Python 3.11+
- FFmpeg on PATH (fmpeg -version)
- Google Chrome or Microsoft Edge installed (used for headless rendering)
- Internet on first run (downloads Natural Earth data, flag PNGs, Earth texture, Three.js CDN)

## Setup
`powershell
python -m pip install -r requirements.txt
`

(Playwright Python package is used to control the installed Chrome/Edge; no Playwright browser download required.)

## Quick validation (no video render)
`powershell
python main.py --config config/quizzes/sample_quiz.json --validate-only
`

## Render the sample video
`powershell
python main.py --config config/quizzes/sample_quiz.json
`

Output:
- output/guess_the_country.mp4

Intermediate files:
- 	emp/render_manifest.json
- web/manifest.json
- 	emp/frames/
- 	emp/guess_the_country_silent.mp4

## Fast test config
`powershell
python main.py --config config/quizzes/sample_quiz_fast.json
`

## Config format
See config/quizzes/sample_quiz.json.

Key fields:
- ideo: title, duration, resolution [width,height], fps
- questions[]: { \"country\": \"ISO_A3_or_name\", \"difficulty\": \"easy|medium|hard|impossible\" }
- isuals: toggle intro/countdown/flags/names/progress/subscribe/final score
- udio.background_music: path to MP3/WAV (looped). If missing, a placeholder track is generated.
- output: directory + filename

## Project structure
- main.py - CLI/orchestration
- web/index.html - Three.js renderer (globe, country meshes, HUD, timeline)
- src/quiz/ - config/question resolution
- src/geography/ - Natural Earth loading, country lookup, flags, texture helpers
- src/rendering/web_renderer.py - Playwright frame capture
- src/audio/ - music mux / placeholder music
- ssets/ - cached flags/earth/music
- data/countries/ - cached Natural Earth dataset

## Notes / limitations
- First render needs internet for Three.js CDN + assets; after assets are cached, only Three.js CDN still requires internet (can be vendored locally if needed).
- Country shapes are simplified for performance.
- Some tiny territories may be small/hard to see at quiz zoom.
- This is a deterministic render pipeline (no Blender dependency).

---

## Autopilot: Guess + Rank Shorts (GitHub Actions)

Workflow: `.github/workflows/guess-rank-shorts.yml` (2 uploads/day, round robin).

| Run | Video |
|-----|-------|
| odd  | **Guess the country** — 10 countries by shape on the globe, countdown, flag reveal |
| even | **Countries ranked by _topic_** — the LLM picks a trending topic and returns the top 25 as structured JSON; the camera flies from #25 up to #1 |

```bash
cd "guess and rank"
python autopilot.py                                   # next kind in the rotation (uploads!)
python autopilot.py --kind rank --topic population --dry-run
python autopilot.py --kind rank --sample --preview 6  # offline, first 6 s only
python check_frames.py rank 2 25 52 thumb             # stills of the last manifest
```

**Ranking pipeline** — `src/rank/`
- `topics.py` curated trending topics (military, population, beauty, GDP, happiness, passports …) with least-recently-used rotation; the LLM may also propose a new trending one.
- `llm.py` Gemini `responseSchema` structured output, Groq `json_schema` fallback; validated with pydantic in `ranking.py`.
- `geo.py` resolves every country against Natural Earth 1:50m (`../data`), keeps island chains together (Indonesia, Japan) and leaves far territories (Alaska, French Guiana) out of the camera framing.
- `web/rank.html` Three.js renderer: tiered heading (STRONG → … → GODLY), gold #1–3, raised flag with side walls and drop shadow, border draw-on → colour flood → ripple, spotlight lighting, great-circle camera flights, clouds in the opening swoop, SSAA.
- `audio.py` music bed + synthesized whoosh/pop/impact SFX, ducking, loudness −14 LUFS.

**Quality gate** — `src/publish/qa.py` checks dark/frozen frames, loudness and duration and writes a contact sheet; a broken render is never uploaded.

**State** — `state/rotation.json` (last kind, used topics, history) and `state/quiz_state.json` (guess country rotation) are committed by the workflow.

Env knobs: `KIND`, `RANK_TOPIC`, `RANK_COUNT` (25), `RENDER_FPS` (30), `RENDER_SSAA` (1.25), `MUSIC_VOL`, `YT_PRIVACY`, `GEMINI_MODEL`, `GROQ_MODEL`, `DRY_RUN`.
Add more `.mp3` files to `assets/music/` and the ranking videos rotate between them.

### Photo verification (famous video)

Image search can return anything (cats, random people), so no photo is used unless it proves who it is:
1. the result's title / URL must contain the person's or thing's name (`Harry Kane`, not just `Kane`);
2. for people the picture must contain 1-2 human faces (OpenCV ResNet-SSD detector, confidence >= 0.70; override with `FACE_CONF`) - cats, objects and team/crowd photos are rejected;
3. safe-search is on, and the Wikipedia fallback must return the matching article (not a namesake).
The log shows every rejection (`[images] reject ...`). If nothing verifies, that item is dropped; a run needs at least 6 countries with photos.
Models (`~/.rembg`, `~/.cache/geoshorts`) are cached by the workflow.
