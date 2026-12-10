from __future__ import annotations
from typing import Any
from src.quiz.quiz_loader import QuizLoader
from src.quiz.difficulty import normalize_difficulty
from src.quiz.country_pool import sample_questions


def build_questions(config: dict[str, Any], loader: QuizLoader) -> list[dict[str, Any]]:
    questions_cfg = config.get("questions", [])

    # If the config has no explicit question list, auto-sample from the full
    # country pool: 4 easy, 3 medium, 2 hard, 1 impossible — different every run.
    if not questions_cfg:
        questions_cfg = sample_questions(loader._gdf)

    out = []
    for i, q in enumerate(questions_cfg):
        country = q.get("country") or q.get("code") or q.get("iso")
        diff = normalize_difficulty(q.get("difficulty", "easy"))
        if not country:
            raise ValueError(f"Question {i+1} missing country")
        qq = loader.resolve_question(country, diff, i)
        out.append({
            "index": i,
            "country_code": qq.country_code,
            "iso_a2": qq.iso_a2,
            "name": qq.name,
            "difficulty": qq.difficulty,
            "centroid_lat": qq.centroid_lat,
            "centroid_lon": qq.centroid_lon,
            "polygons": qq.polygons,
            "flag_path": qq.flag_path,
        })
    return out
