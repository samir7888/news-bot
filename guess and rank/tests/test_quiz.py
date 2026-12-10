from __future__ import annotations
import json
from pathlib import Path

from src.utils.validation import validate_quiz_config
from src.quiz.quiz_loader import QuizLoader
from src.quiz.question_manager import build_questions


def test_validate_sample_config():
    cfg = json.loads(Path('config/quizzes/sample_quiz.json').read_text(encoding='utf-8'))
    v = validate_quiz_config(cfg)
    assert len(v.questions) == 10
    assert v.video.width == 1080
    assert v.video.height == 1920


def test_resolve_questions_and_manifest_data():
    cfg = json.loads(Path('config/quizzes/sample_quiz.json').read_text(encoding='utf-8'))
    loader = QuizLoader(data_dir='data/countries', flags_dir='assets/flags')
    loader.load()
    questions = build_questions(cfg, loader)
    assert len(questions) == 10
    names = [q['name'] for q in questions]
    assert 'China' in names
    assert 'Malawi' in names
    for q in questions:
        assert q['polygons']
        assert isinstance(q['centroid_lat'], float)
        assert isinstance(q['centroid_lon'], float)
        assert q['flag_path'] is None or Path(q['flag_path']).exists()
