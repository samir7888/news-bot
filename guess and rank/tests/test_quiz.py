from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)

from src.quiz import country_pool
from src.quiz.question_manager import build_questions
from src.quiz.quiz_loader import QuizLoader
from src.utils.validation import validate_quiz_config

ORDER = {"easy": 0, "medium": 1, "hard": 2, "impossible": 3}


def sample_cfg() -> dict:
    return json.loads(Path("config/quizzes/sample_quiz.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def loader():
    ld = QuizLoader(data_dir="data/countries", flags_dir="assets/flags")
    ld.load()
    return ld


@pytest.fixture()
def fresh_state(tmp_path, monkeypatch):
    """Rotation state in a temp file so tests never touch (or depend on) state/quiz_state.json."""
    monkeypatch.setattr(country_pool, "_STATE_FILE", tmp_path / "quiz_state.json")


def test_validate_sample_config():
    cfg = sample_cfg()
    v = validate_quiz_config(cfg)
    assert (v.video.width, v.video.height) == (1080, 1920)
    assert v.video.question_count == 10
    assert v.questions == []          # empty on purpose: questions are sampled fresh on every run


def test_sample_config_is_plain_utf8_without_bom():
    assert not Path("config/quizzes/sample_quiz.json").read_bytes().startswith(b"\xef\xbb\xbf")


def test_auto_sampling_builds_ten_progressively_harder_questions(loader, fresh_state):
    questions = build_questions(sample_cfg(), loader)
    assert len(questions) == 10
    diffs = [q["difficulty"] for q in questions]
    assert Counter(diffs) == {"easy": 4, "medium": 3, "hard": 2, "impossible": 1}
    assert [ORDER[d] for d in diffs] == sorted(ORDER[d] for d in diffs)       # starts easy, ends hard
    assert len({q["country_code"] for q in questions}) == 10                  # no duplicate countries
    for q in questions:
        assert q["polygons"]
        assert isinstance(q["centroid_lat"], float) and isinstance(q["centroid_lon"], float)
        assert q["flag_path"] is None or Path(q["flag_path"]).exists()


def test_explicit_question_list_is_still_supported(loader, fresh_state):
    cfg = sample_cfg()
    cfg["questions"] = [{"country": "China", "difficulty": "easy"}, {"country": "Malawi", "difficulty": "hard"}]
    questions = build_questions(cfg, loader)
    assert [q["name"] for q in questions] == ["China", "Malawi"]
    assert [q["difficulty"] for q in questions] == ["easy", "hard"]


def test_rotation_does_not_repeat_countries_until_the_tier_is_used_up(loader, fresh_state):
    a = build_questions(sample_cfg(), loader)
    b = build_questions(sample_cfg(), loader)
    assert not ({q["country_code"] for q in a} & {q["country_code"] for q in b})
