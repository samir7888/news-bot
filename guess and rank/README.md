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
