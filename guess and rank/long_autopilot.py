"""Long-form "Guess the Country" quiz (6+ minutes, 50 countries, 4 levels) - one per 3 days.

    python long_autopilot.py                      # full quiz, uploads to YouTube
    python long_autopilot.py --dry-run            # render everything, do not upload / do not save state
    python long_autopilot.py --counts 2,2,1,1 --preview 40 --dry-run     # quick look (shorter video)

Levels: EASY (flag + location) -> MEDIUM (shape only) -> HARD -> IMPOSSIBLE, 3 seconds per question.
Env: LONG_FPS (24), LONG_WORKERS (cpu count, max 4), LONG_MUSIC_VOL (0.32), LONG_COUNTS ("15,15,12,8").
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

from autopilot import OUT, TEMP, ensure_hd_texture, web  # noqa: E402  (shared helpers)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", default=os.environ.get("DRY_RUN", "").lower() in {"1", "true", "yes"})
    ap.add_argument("--preview", type=float, default=0, help="render only the first N seconds (no upload, no state)")
    ap.add_argument("--counts", default=os.environ.get("LONG_COUNTS", ""), help="questions per level, e.g. 15,15,12,8")
    ap.add_argument("--workers", type=int, default=int(os.environ.get("LONG_WORKERS", 0)))
    a = ap.parse_args()
    if a.counts:
        os.environ["LONG_COUNTS"] = a.counts

    import geopandas as gpd

    from src.geography.flag_manager import FlagManager
    from src.long import meta, plan
    from src.publish.qa import run_qa
    from src.quiz.country_pool import build_pool
    from src.rank import audio
    from src.rank.geo import CountryIndex
    from src.rendering import capture

    st = plan.load_state()
    episode = int(st.get("episode", 0)) + 1
    counts = plan.counts_from_env()
    fps = int(os.environ.get("LONG_FPS", 24))
    workers = a.workers or min(4, os.cpu_count() or 1)
    full = counts == {m["id"]: m["n"] for m in plan.MODES}
    print(f"[long] episode {episode}, counts {counts}, {fps} fps, {workers} worker(s), dry_run={a.dry_run}")

    index = CountryIndex()
    pool = build_pool(gpd.read_file("data/countries/ne_110m_admin_0_countries.geojson"))
    chosen = plan.select_countries(pool, index, counts, plan.QUIZ_STATE_FILE, random.Random())
    m = plan.build_manifest(chosen, index, FlagManager("assets/flags"), web, 1920, 1080, fps, episode)
    if full:
        plan.check_length(m)                                   # the real video must be >= 5 minutes
    m["video"]["ssaa"] = float(os.environ.get("RENDER_SSAA", 1.0))
    m["earth_texture_web"] = web(ensure_hd_texture())
    TEMP.mkdir(exist_ok=True)
    (TEMP / "long_manifest.json").write_text(json.dumps(m), encoding="utf-8")
    dur = m["video"]["duration"]
    print(f"[long] {len(m['questions'])} questions, {dur:.0f}s ({int(dur // 60)}:{int(dur % 60):02d})")

    OUT.mkdir(exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M")
    render_dur = min(dur, a.preview) if a.preview else dur
    silent = TEMP / "long_silent.mp4"
    page = "web/long.html?manifest=/temp/long_manifest.json"
    capture.render_video_parallel(ROOT, page, 1920, 1080, fps, render_dur, silent, workers=workers,
                                  qa_dir=TEMP / "qa_long", qa_every=fps, crf=int(os.environ.get("LONG_CRF", 18)))

    thumb_full, thumb = TEMP / "long_thumb_full.jpg", OUT / f"long_{episode:03d}_{stamp}_thumb.jpg"
    capture.render_thumbnail(ROOT, page, 1920, 1080, thumb_full)
    from PIL import Image
    Image.open(thumb_full).convert("RGB").resize((1280, 720), Image.LANCZOS).save(thumb, quality=90, optimize=True)

    sfx = audio.build_sfx_wav(audio.long_sfx_events(m), render_dur, TEMP / "long_sfx.wav", TEMP / "sfx_long")
    music = audio.pick_music(ROOT / "assets" / "music", stamp, "long", own_only=True)
    print(f"[long] music: {music.name if music else 'none'}")
    final = OUT / f"long_{episode:03d}_{stamp}.mp4"
    audio.final_mix(silent, music, sfx, final, music_vol=float(os.environ.get("LONG_MUSIC_VOL", 0.32)), duck=False)
    run_qa(final, TEMP / "qa_long", render_dur)

    title = meta.title(episode, len(m["questions"]))
    desc, tags = meta.description(m), meta.tags()
    print(f"[long] title: {title}\n[long] video: {final}\n[long] thumb: {thumb}")

    if a.dry_run or a.preview:
        print("[long] dry run / preview: not uploading, state unchanged")
        return
    from src.publish.uploader import upload
    vid = upload(final, thumb, title, desc, tags)
    st["episode"] = episode
    st["last_published"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    st["history"].append({"episode": episode, "video_id": vid, "title": title, "at": st["last_published"],
                          "seconds": round(dur)})
    plan.save_state(st)
    plan.remember(chosen, pool, plan.QUIZ_STATE_FILE)           # only now are the countries "used"
    gh = os.environ.get("GITHUB_OUTPUT")
    if gh:
        with open(gh, "a") as f:
            f.write(f"video={final}\nthumb={thumb}\n")


if __name__ == "__main__":
    main()
