# Map Stories bot (animated geography & history Shorts)

Pipeline: topic -> Wikipedia notes -> Gemini storyboard (grounded in the notes) -> English voice per scene ->
animated maps (Natural Earth data) + puppet "story" scenes with script-matched 2D objects -> captions -> thumbnail -> YouTube upload.

Secrets: CLIENT_ID, CLIENT_SECRET, REFRESH_TOKEN, GEMINI_API_KEY (optional GROQ_API_KEY)

Local test (no upload):
  pip install -r requirements.txt
  GEMINI_API_KEY=... python -m mapbot.main      (Windows PowerShell: $env:DRY_RUN="1")
  -> work/final.mp4 and work/thumb.jpg

Optional env: TTS_VOICE (default en-US-AndrewNeural; en-GB-RyanNeural, hi-IN-MadhurNeural ...), TTS_RATE,
CAPTIONS=0 to turn captions off, TOPIC="Why Nepal was never colonised" to force a topic.
Put background music files (mp3, wav, m4a, or ogg) in the project `music/` directory.
Relative music paths are resolved from the project root; rendering stops with an error if no track is available.
Named public figures can appear in animated portrait cards sourced from freely licensed Wikimedia Commons images, with credits on the card and in the video description.

## Film styles skill

The [Lemo-Opuscar library](./lemo-opuscar/) is installed locally, and its Copilot skill is in
`.github/skills/lemo-opuscar/`. The skill routes geography/history Shorts to this project's
Mapbot generator and uses Lemo-Opuscar for named film styles or original code-rendered films.
Mapbot uses Edge TTS word-boundary timestamps for captions and for map reveals and camera moves
with explicit spoken-word cues. Missing or unmatched cues retain planned timing and produce a
warning. Story-scene props use fixed, event-aware
layouts anchored to tables, the ground, or the background; the script selects relevant props but
does not specify coordinates or scale. Contemporary scenes use city settings and casual clothing.
Captions are grouped into
readable phrase cards with a restrained rise/fade and keyword emphasis. Unsupported story scenes
fail validation rather than silently reverting to maps.
The existing Mapbot output is
vertical (1080x1920) and should be inspected before generating a duplicate.

To install or refresh Lemo-Opuscar's core render dependencies on Windows, open Git Bash from
the project root and run:

```sh
cd lemo-opuscar
sh plugin/skills/lemo-opuscar/scripts/setup.sh deps
```

Mapbot defaults to dry-run and will not upload. Set `DRY_RUN=0` only when you explicitly want
to publish the finished Short.

## Country flag maps

The standalone `mapbot.country_flag_renderer` module renders a local SVG from
[lipis/flag-icons](https://github.com/lipis/flag-icons) inside the corresponding
[Natural Earth](https://www.naturalearthdata.com/) country boundary. Run this once to
download missing flag assets (existing valid files are left untouched):

```powershell
python -m mapbot.country_flag_renderer --download-flags
```

GitHub API rate limits and transient network errors are retried; set
`GITHUB_TOKEN` in the environment to use an authenticated request if needed.
The flag-icons MIT license is in [`assets/flags/LICENSE`](./assets/flags/LICENSE).
The repository already includes Natural Earth 10m, 50m, and 110m country
boundaries under `data/`, so generating images does not require geography
downloads. The renderer uses the 10m boundary for the selected country and a
local 50m map for its surroundings when available. This is a stylized
cartographic background, not satellite or elevation imagery.
The video pipeline also detects the primary country in the storyboard title
and scenes, asks Gemini to include its flag map, and composites the same
accurate local flag-map inset over either the Gemini image or the PIL fallback.
In animated map and globe scenes, a country's first highlight uses its local
SVG flag and later highlights use the storyboard colour. Map and globe scene
titles are not displayed; use map labels for place names.

Example:

```python
from mapbot.country_flag_renderer import generate_country_flag_map

generate_country_flag_map(
    country_code="FR",
    output_path="output/france.png",
    country_name="FRANCE",
    year="2026",
)
```

The default image size is 1080 × 1920. `zoom` adjusts the country framing;
`extent=(west, south, east, north)` optionally supplies a map extent in degrees.
