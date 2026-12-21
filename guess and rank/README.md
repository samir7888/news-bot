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

Workflow: `.github/workflows/guess-rank-shorts.yml` (2 runs/day, round robin guess -> rank -> famous; every video goes to YouTube Shorts **and** a Facebook Page Reel).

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
- `geo.py` resolves every country against Natural Earth 1:50m (`data/ne_50m_countries.geojson`), keeps island chains together (Indonesia, Japan) and leaves far territories (Alaska, French Guiana) out of the camera framing.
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


---

## Facebook Reels

Every video is also posted as a **Reel on your Facebook Page** (`src/publish/facebook.py`, Graph API `video_reels`).
YouTube and Facebook are independent: if one fails (YouTube quota, expired Facebook token) the other still posts,
the rotation moves on, and the run is marked failed so you notice. No Facebook secrets = YouTube only.

**Caption (= YouTube title + description, adapted for Facebook):** Reels have no separate title field, so the
title is the first line of the caption (the part people see before "see more"), then the description, a
call to action (`FB_CTA`) and at most 6 hashtags (`#Reels` last). `#shorts` is removed.

### Keys to add (GitHub -> Settings -> Secrets and variables -> Actions)

| Secret (Settings -> Secrets) | Required | What |
|--------|----------|------|
| `FB_PAGE_ID` | yes | numeric ID of your Facebook Page |
| `FB_PAGE_ACCESS_TOKEN` | yes | Page access token that does not expire |

Optional **Variables** (Settings -> Secrets and variables -> Actions -> *Variables* tab; leave unset for the defaults):

| Variable | Default | What |
|----------|---------|------|
| `FB_CTA` | "Follow this page for new world-map videos every day!" | call-to-action line of the caption; `none` removes it |
| `FB_API_VERSION` | `v23.0` | Graph API version (bump it if Meta retires this one) |
| `FB_ENABLED` | on | set to `0` to pause Facebook posting without deleting the secrets |

### How to get `FB_PAGE_ID` and `FB_PAGE_ACCESS_TOKEN` (about 10 minutes, once)

1. **Create a Meta app.** Go to <https://developers.facebook.com> -> *My Apps* -> *Create App*, log in with the
   Facebook account that is an **admin of the Page**. Name it anything; for the use case pick **Other**
   (then app type **Business**), or "Manage everything on your Page" if Meta offers it.
2. **Copy the app keys.** App dashboard -> *App settings* -> *Basic*: note the **App ID** and click *Show* next to the
   **App Secret**. While you are here fill in a *Privacy Policy URL* (any public page works) and pick a *Category*;
   you need that for step 6.
3. **Make a short-lived user token.** Open <https://developers.facebook.com/tools/explorer>.
   Choose your app, *User or Page* = **User Token**, then *Add a Permission* and tick:
   `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `publish_video`
   (also `business_management` if the Page belongs to a Business portfolio). Click **Generate Access Token**.
   In the Facebook popup choose **Edit settings / Opt in to current Pages -> tick your Page** -> Continue -> Done.
   Copy the token (it lasts about an hour).
4. **Turn it into the two secrets.** On your computer (`pip install requests`), run

   ```bash
   python get_facebook_token.py
   ```

   and paste the App ID, App Secret and the short token. It exchanges it for a long-lived token, lists your Pages,
   checks with Facebook that the Page token **never expires** and has the right permissions, then prints
   `FB_PAGE_ID` and `FB_PAGE_ACCESS_TOKEN`.
5. **Add both as repository secrets** (names exactly as above).
6. **Switch the app to Live.** App dashboard -> top bar toggle *App Mode: Development -> Live*. Posts made by an app that is
   still in Development mode can be visible only to people with a role on the app, so a Reel may look "posted" yet
   be invisible to everyone else. You do not need App Review when you only post to a Page you admin.
7. **Test it without touching YouTube quota:** *Actions -> guess-rank-shorts -> Run workflow*, set
   **platforms = facebook** (leave dry_run off). The Reel should appear on your Page in a minute or two.

The token stays valid until the user who created it changes their password, leaves the Page admin role or removes the
app. If uploads suddenly fail with "token invalid/expired", repeat steps 3-5.

### Troubleshooting (the log prints Facebook's error code plus a hint)

| Log says | Meaning / fix |
|----------|---------------|
| `code 190` | token invalid/expired -> repeat steps 3-5 |
| `code 200` / `10` / `283` | missing permission, or the token's user is not a Page admin -> redo step 3 with all 4 permissions |
| `code 100` | wrong `FB_PAGE_ID` (must be the numeric Page ID) or unsupported video (needs 9:16, 3-90 s, H.264/AAC; ours is) |
| `code 368` | Facebook rate/spam block on the Page -> wait, post less often |
| `FB_PAGE_ID / FB_PAGE_ACCESS_TOKEN not set -> skipping Facebook` | secrets missing; YouTube still posts |
| Reel posted but nobody sees it | app still in Development mode (step 6) |

---

## Audio: music + meme sounds

**Music** lives in `assets/music/`. Each video type prefers its own folder (80%), otherwise any other track:

| Folder | Used for | Currently |
|--------|----------|-----------|
| `rank/` | **only** "Countries ranked by ..." (preferred, 80%) | the hype/phonk track from the reference video |
| `famous/` | **only** "Famous from each country" (preferred, 80%) | the Chipi-Chipi meme track |
| `long/` | **only** the long quiz (always, never anything else) | smooth music: put yours here (see Long-form quiz) |
| `guess/` | optional: tracks made for the guess Shorts only | (none) |
| `shared/` (and loose files) | every Shorts type; guess videos use only these, the others 20% | Infraction - Sport Club Tech House |

A track in a per-format folder is **never** used for another format (a song cut to fit one particular video
sounds wrong on a different one). Famous and guess videos therefore play only `shared/` tracks: drop more
`.mp3/.m4a/.wav/.ogg` files in `shared/` for variety. The bot uses new files on the next run (no code change).
A track a little shorter than the video (up to 12%) is slowed slightly to fit instead of looping.
These are full commercial songs, so Content ID may claim them: if that happens, delete the track and add another.

**Meme sounds are never random - each clip is tied to a meaning** (`MEME_FOR` in `src/rank/audio.py`):

| Moment | Sound |
|--------|-------|
| #1 reveal (ranking) and the grand finale (famous) | riser -> bass drop / boom, then **Chin Tapak Dum Dum**, alone |
| impossible question reveal (guess) | **Moye Moye** sad hook |
| a placement the AI flagged `surprise` (shocking to most viewers; max 2, usually 0-1; never #1) | **Aayein?!** |
| everything else | no meme: normal whooshes, pops, a chime on tier changes, a boom on #3 / #2 |

Other clips in `assets/sfx/meme/` (bruh, among us, fahh ...) are kept but unused until there is a reliable signal for when they fit.
`assets/sfx/synth/` holds generated effects (boom, airhorn, riser, bass drop, chime). Rebuild/normalise the whole library with
`python tools/build_audio_assets.py <folders with the source clips>`.

---

## Long-form quiz (6+ minutes, one every 3 days)

`long_autopilot.py` + `.github/workflows/long.yml` publish a **"Guess the Country" quiz: 50 countries, 4 levels, 3 seconds each**
(about 6:07). Levels: **EASY** 15 (country shown *with its flag* + location on the globe) -> **MEDIUM** 15 (shape only, no flag)
-> **HARD** 12 -> **IMPOSSIBLE** 8 (tiny countries, wider view, no spotlight).

| Part | Length | Purpose |
|------|--------|---------|
| Hook | 4 s | 5 mystery silhouettes flash by under "CAN YOU NAME ALL 50 COUNTRIES?" - the retention decision happens here |
| Title | 3.5 s | GUESS THE COUNTRY - 50 countries, 4 levels |
| How it works | 13 s | 4 animated steps: country appears -> 3 seconds -> say it out loud -> check; then the level ladder |
| Get ready | 4 s | 3-2-1-GO |
| 4 x level | 15+15+12+8 questions | level card ("EASY COMPLETE - comment your score"), then per question 0.8 s flight + **3 s timer ring** + 2.2 s reveal (flag, name, continent) |
| Outro | 27 s | confetti, score card ("how many did you get? comment it"), animated Subscribe press, then a clean end-screen layout |

Sounds follow the same "meaning, never random" rule: tick on 3-2-1, chime on the answer, boom on level cards, the sad **Moye Moye** hook
only on the IMPOSSIBLE card ("most people fail here"), the **celebration jingle** only when you finish.
Title, description (how it works, **chapters**, score prompt, all answers as a spoiler section) and tags are generated per episode.

**Schedule.** GitHub cron cannot say "every 3 days", so the workflow wakes up daily and `tools/long_due.py` publishes only when the last
long video is >= 60 h old (skipped days cost seconds, nothing is installed). State: `state/long.json` (episode, last publish) and
`state/long_quiz_state.json` (countries used; least-recently-used rotation, so a country is not repeated until its level's pool is used up).

```bash
cd "guess and rank"
python long_autopilot.py --dry-run                                   # full render, no upload (hours on a laptop CPU)
python long_autopilot.py --counts 2,2,1,1 --preview 40 --dry-run     # quick look
# GitHub: Actions -> long-quiz -> Run workflow (force / dry_run / counts inputs)
```

**Music.** Put your smooth track(s) in `assets/music/long/` (`.mp3/.m4a/.wav`). The long quiz uses *only* that folder.
`reference-extract-REPLACE-ME.m4a` is a **placeholder** extracted from the reference video (it contains that video's own effects):
delete it once your track is in. Volume: `LONG_MUSIC_VOL` (default 0.32).

**After the first upload, in YouTube Studio:** add an **End screen** over the last 10 s (a "Video" element in the left box, "Subscribe"
in the circle) and pin a comment asking for scores. These cannot be set through the upload API.

Tuning (env / workflow inputs): `LONG_FPS` (24), `LONG_WORKERS` (CPU count, max 4: the frames are rendered in parallel parts and joined
without re-encoding), `LONG_CRF` (18), `LONG_COUNTS` (15,15,12,8). Facebook is not used for the long video (it is not a Reel).
