from __future__ import annotations
import argparse
import json
import shutil
import subprocess
from pathlib import Path

from src.utils.logger import setup_logger, get_logger
from src.utils.config import load_config, save_json
from src.utils.validation import validate_quiz_config
from src.quiz.question_manager import build_questions
from src.quiz.quiz_loader import QuizLoader
from src.audio.audio_mixer import (
    ensure_placeholder_music, mux_music,
    compute_sfx_timestamps, build_sfx_track,
)
from src.rendering.web_renderer import render_quiz_video, find_browser

logger = get_logger("geoquiz")

EARTH_TEXTURE_URLS = [
    "https://upload.wikimedia.org/wikipedia/commons/c/cd/Land_ocean_ice_2048.jpg",
    "https://raw.githubusercontent.com/mrdoob/three.js/dev/examples/textures/planets/earth_atmos_2048.jpg",
    "https://eoimages.gsfc.nasa.gov/images/imagerecords/57000/57730/land_ocean_ice_2048.png",
]

def ensure_earth_texture(assets_dir: str = "assets/earth") -> Path | None:
    assets = Path(assets_dir)
    assets.mkdir(parents=True, exist_ok=True)
    for name in ["earth_day.jpg", "earth_day.png", "blue_marble.jpg", "blue_marble.png", "earth_texture.jpg", "earth_texture.png"]:
        p = assets / name
        if p.exists() and p.stat().st_size > 50_000:
            logger.info(f"Using Earth texture: {p}")
            return p
    dest = assets / "earth_day.jpg"
    import requests
    for url in EARTH_TEXTURE_URLS:
        try:
            logger.info(f"Downloading Earth texture from {url}")
            r = requests.get(url, timeout=180, headers={"User-Agent":"geoquiz/1.0"})
            if r.status_code == 200 and len(r.content) > 100_000:
                dest.write_bytes(r.content)
                logger.info(f"Saved Earth texture: {dest} ({len(r.content)/1024/1024:.1f} MB)")
                return dest
            else:
                logger.warning(f"Texture download failed ({r.status_code}, {len(r.content)} bytes): {url}")
        except Exception as e:
            logger.warning(f"Texture download error: {e}")
    logger.warning("No Earth texture downloaded. Place an equirectangular Earth texture at assets/earth/earth_day.jpg")
    return None


def _to_web_path(p: str | None) -> str | None:
    if not p:
        return None
    path = Path(p)
    try:
        rel = path.resolve().relative_to(Path.cwd().resolve())
        return '/' + rel.as_posix()
    except Exception:
        # if already relative
        s = path.as_posix()
        return s if s.startswith('/') else '/' + s


def build_manifest(config_path: str) -> Path:
    raw = load_config(config_path)
    cfg = validate_quiz_config(raw)

    earth_texture = ensure_earth_texture()

    loader = QuizLoader(data_dir="data/countries", flags_dir="assets/flags")
    loader.load()
    questions = build_questions(raw, loader)

    # add web paths
    for q in questions:
        q["flag_path_web"] = _to_web_path(q.get("flag_path"))
    earth_texture_web = _to_web_path(str(earth_texture)) if earth_texture else None

    out_dir = Path(cfg.output.directory)
    out_dir.mkdir(parents=True, exist_ok=True)
    final_name = cfg.output.filename
    if not final_name.lower().endswith(".mp4"):
        final_name += ".mp4"
    silent_video = Path("temp") / (Path(final_name).stem + "_silent.mp4")
    final_video = out_dir / final_name
    manifest_path = Path("temp") / "render_manifest.json"
    frames_dir = Path("temp") / "frames"

    manifest = {
        "config": {
            "video": {
                "title": cfg.video.title,
                "question_count": len(questions),
                "duration": cfg.video.duration,
                "width": cfg.video.width,
                "height": cfg.video.height,
                "fps": cfg.video.fps,
            },
            "visuals": cfg.visuals.model_dump(),
            "audio": cfg.audio.model_dump(),
            "output": cfg.output.model_dump(),
        },
        "questions": questions,
        "earth_texture": str(earth_texture.resolve()) if earth_texture and earth_texture.exists() else None,
        "earth_texture_web": earth_texture_web,
        "render_video_path": str(silent_video.resolve()),
        "frames_dir": str(frames_dir.resolve()),
        "final_video_path": str(final_video.resolve()),
    }
    save_json(manifest, manifest_path)
    # copy for web renderer
    web_manifest = Path("web") / "manifest.json"
    save_json(manifest, web_manifest)
    logger.info(f"Manifest written: {manifest_path} ({len(questions)} questions)")
    return manifest_path


def encode_frames_to_video(frames_dir: Path, out_video: Path, fps: int) -> Path:
    ffmpeg = shutil.which('ffmpeg') or 'ffmpeg'
    out_video.parent.mkdir(parents=True, exist_ok=True)
    pattern = str(frames_dir / 'frame_%04d.png')
    cmd = [ffmpeg,'-y','-framerate',str(fps),'-i',pattern,'-c:v','libx264','-pix_fmt','yuv420p','-crf','18','-preset','medium','-movflags','+faststart',str(out_video)]
    logger.info('Encoding frames to video: ' + ' '.join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError('ffmpeg frame encode failed: ' + (r.stderr or r.stdout)[-1000:])
    return out_video


def cmd_render(args):
    manifest_path = build_manifest(args.config)
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))

    browser = find_browser()
    if not browser:
        raise RuntimeError("No Chrome/Edge browser found. Install Google Chrome or Microsoft Edge to render.")

    frames_dir = Path(manifest.get("frames_dir", "temp/frames"))
    width = int(manifest["config"]["video"]["width"])
    height = int(manifest["config"]["video"]["height"])
    fps = int(manifest["config"]["video"]["fps"])
    duration = float(manifest["config"]["video"]["duration"])

    render_quiz_video(manifest_path=manifest_path, frames_dir=frames_dir, width=width, height=height, fps=fps, duration=duration, browser_path=browser)

    silent_video = Path(manifest["render_video_path"])
    final_video = Path(manifest["final_video_path"])
    encode_frames_to_video(frames_dir, silent_video, fps=fps)

    # Music mux
    music_path = manifest["config"]["audio"].get("background_music")
    music_volume = float(manifest["config"]["audio"].get("music_volume", 0.25))
    if music_path:
        music_path = Path(music_path)
    if not music_path or not music_path.exists():
        logger.info("No background music file found; generating placeholder music.")
        music_path = ensure_placeholder_music("assets/music/placeholder_background.mp3", duration=int(duration) + 2)

    # SFX track (countdown ticks + reveal dings)
    sfx_track = None
    audio_cfg = manifest["config"].get("audio", {})
    want_sfx = audio_cfg.get("countdown_sfx", True) or audio_cfg.get("transition_sfx", True)
    if want_sfx:
        try:
            ts = compute_sfx_timestamps(manifest)
            sfx_track = build_sfx_track(
                timestamps=ts,
                total_duration=duration,
                sfx_dir=Path("temp") / "sfx",
                out_path=Path("temp") / "sfx_track.wav",
            )
        except Exception as e:
            logger.warning(f"SFX track generation failed (continuing without SFX): {e}")

    mux_music(silent_video, music_path, final_video, music_volume=music_volume, sfx_track=sfx_track)
    print(f"\\nSUCCESS: {final_video}")
    return 0


def cmd_validate(args):
    manifest_path = build_manifest(args.config)
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    print(f"Manifest OK: {manifest_path}")
    print(f"Questions: {len(manifest['questions'])}")
    for q in manifest["questions"]:
        print(f"  {q['index']+1}. {q['name']} ({q['country_code']}) [{q['difficulty']}] polygons={len(q['polygons'])} flag={bool(q.get('flag_path_web') or q.get('flag_path'))}")
    browser = find_browser()
    print(f"Browser: {browser or 'NOT FOUND (need Chrome/Edge)'}")
    return 0


def main():
    setup_logger()
    p = argparse.ArgumentParser(description="3D Globe Geography Quiz Shorts Generator (Three.js + Python)")
    p.add_argument("--config", "-c", default="config/quizzes/sample_quiz.json", help="Path to quiz JSON config")
    p.add_argument("--blender", help="(Ignored) legacy arg; Blender is no longer used")
    p.add_argument("--validate-only", action="store_true", help="Validate config and prepare manifest without rendering")
    args = p.parse_args()

    if args.validate_only:
        raise SystemExit(cmd_validate(args))
    raise SystemExit(cmd_render(args))

if __name__ == "__main__":
    main()
