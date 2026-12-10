from __future__ import annotations
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, field_validator, model_validator

class VideoSettings(BaseModel):
    title: str = "Guess the Country"
    question_count: int = Field(10, ge=1, le=30)
    duration: int = Field(41, ge=10, le=180)
    resolution: list[int] = Field(default_factory=lambda: [1080, 1920])
    fps: int = Field(30, ge=15, le=60)

    @property
    def width(self) -> int:
        return int(self.resolution[0])
    @property
    def height(self) -> int:
        return int(self.resolution[1])

class QuestionItem(BaseModel):
    country: str
    difficulty: Literal["easy", "medium", "hard", "impossible"] = "easy"

class VisualSettings(BaseModel):
    show_globe_intro: bool = True
    show_countdown: bool = True
    show_flags: bool = True
    show_country_names: bool = True
    show_difficulty: bool = True
    show_progress: bool = True
    show_subscribe_reminder: bool = False
    show_final_score: bool = True

class AudioSettings(BaseModel):
    background_music: Optional[str] = "assets/music/background.mp3"
    music_volume: float = Field(0.25, ge=0.0, le=2.0)
    countdown_sfx: bool = True
    transition_sfx: bool = True

class OutputSettings(BaseModel):
    directory: str = "output"
    filename: str = "guess_the_country.mp4"

class QuizConfig(BaseModel):
    video: VideoSettings = Field(default_factory=VideoSettings)
    questions: list[QuestionItem] = Field(default_factory=list)
    visuals: VisualSettings = Field(default_factory=VisualSettings)
    audio: AudioSettings = Field(default_factory=AudioSettings)
    output: OutputSettings = Field(default_factory=OutputSettings)

    @model_validator(mode="after")
    def fill_defaults(self):
        # question_count is set after sampling in question_manager; leave questions empty here
        return self

def validate_quiz_config(data: dict[str, Any]) -> QuizConfig:
    return QuizConfig.model_validate(data)
