# Geography Shorts bot

Automatic YouTube Shorts **and Facebook Reels** about the world map. A GitHub Actions workflow
renders one video per run and posts it to both platforms, rotating through three formats
(round robin):

| # | Format | What viewers see |
|---|--------|------------------|
| 1 | **Guess the country** | 10 country shapes on a 3D satellite globe, countdown, flag reveal |
| 2 | **Countries ranked by _topic_** | trending topic (military, population, beauty ...) from #25 up to #1, flags raised off the globe |
| 3 | **Famous _things_ from each country** | footballers, actors, singers, movies, landmarks ... pop out of every country, "Part N" series |

Everything lives in [`guess and rank/`](guess%20and%20rank/README.md). The workflow is
[`.github/workflows/guess-rank-shorts.yml`](.github/workflows/guess-rank-shorts.yml)
(2 runs a day, or **Actions -> guess-rank-shorts -> Run workflow** to run it by hand).

## Secrets (Settings -> Secrets and variables -> Actions)

| Secret | For | How to get it |
|--------|-----|---------------|
| `CLIENT_ID`, `CLIENT_SECRET`, `REFRESH_TOKEN` | YouTube upload | Google Cloud OAuth "Desktop app" client, then run `python get_refresh_token.py` once |
| `GEMINI_API_KEY` (and/or `GROQ_API_KEY`) | writes rankings / famous lists as structured JSON | aistudio.google.com / console.groq.com (free) |
| `FB_PAGE_ID`, `FB_PAGE_ACCESS_TOKEN` | Facebook Page Reels | run `python get_facebook_token.py` (steps in [`guess and rank/README.md`](guess%20and%20rank/README.md#facebook-reels)) |

Facebook is optional: without the two `FB_*` secrets the bot simply posts to YouTube only.

## Run locally

```bash
cd "guess and rank"
pip install -r requirements.txt
python autopilot.py --kind famous --dry-run          # render only, no upload
python autopilot.py --kind rank --sample --preview 6 # offline, first 6 seconds
```
