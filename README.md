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
Put background music mp3 files in music/ (YouTube Audio Library).

## Film styles skill

The [Lemo-Opuscar library](./lemo-opuscar/) is installed locally, and its Copilot skill is in
`.github/skills/lemo-opuscar/`. The skill routes geography/history Shorts to this project's
Mapbot generator and uses Lemo-Opuscar for named film styles or original code-rendered films.
Mapbot directs map camera moves from each scene's narration, animates map evidence as it is
introduced, and keeps timed reveals within the spoken line. When the research supports human
actions or consequences, story scenes can pair animated characters with clocks, trains, calendars,
or compasses; contemporary scenes use city settings and casual clothing. Captions are grouped into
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
