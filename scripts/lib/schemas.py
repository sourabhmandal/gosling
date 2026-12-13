"""Pydantic models for every file the pipeline reads or writes.

`uv run python scripts/gen_schemas.py` exports these to scripts/schemas/*.schema.json.
Agent-authored files (EDL, graphics, notes, clean transcripts, review items) use extra="forbid"
so typos are rejected instead of silently ignored.
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Loose(BaseModel):
    model_config = ConfigDict(extra="allow")


# ----------------------------------------------------------------- transcripts (04_transcripts)
class Word(Strict):
    i: int = Field(ge=0, description="word index within the clip, 0-based, contiguous")
    w: str = Field(description="word text (raw: as heard; clean: corrected)")
    s: float = Field(ge=0, description="start, seconds from clip start")
    e: float = Field(ge=0, description="end, seconds from clip start")
    conf: float = Field(ge=0, le=1, default=1.0)
    spk: Optional[str] = Field(default=None, description="speaker label, only if diarized/mapped")


class WordsFile(Strict):
    """<clip>.words.json: raw, immutable after transcribe (speaker labels may be added by merge_speakers)."""
    schema_version: int = 1
    clip: str
    language: Optional[str] = None
    backend: Optional[str] = None
    model: Optional[str] = None
    speech: bool = True
    duration_s: Optional[float] = None
    speakers: list[str] = []
    words: list[Word] = []


class CleanFile(Strict):
    """<clip>.clean.json: same words/timestamps as raw; only `w` text may differ. `groups` = caption lines."""
    schema_version: int = 1
    clip: str
    words: list[Word]
    groups: list[tuple[int, int]] = Field(default=[], description="caption groups as inclusive [first_i, last_i]")


# ----------------------------------------------------------------- ingest (03_analysis/manifest.json)
Role = Literal["a_roll", "b_roll", "screen", "music", "still", "unknown"]


class ManifestClip(Loose):
    id: str
    path: str = Field(description="absolute path to the ORIGINAL file")
    rel_path: str
    role: Role = "unknown"
    role_source: Literal["folder", "override", "guess"] = "guess"
    status: Literal["ok", "error", "missing"] = "ok"
    error: Optional[str] = None
    hash: str = ""
    size: int = 0
    duration_s: float = 0
    fps: Optional[str] = Field(default=None, description="exact ratio, e.g. '30000/1001'")
    fps_float: Optional[float] = None
    vfr: bool = False
    nb_frames: Optional[int] = None
    width: Optional[int] = None
    height: Optional[int] = None
    rotation: int = 0
    codec: Optional[str] = None
    has_video: bool = False
    has_audio: bool = False
    audio_channels: int = 0
    timecode: Optional[str] = None
    creation_time: Optional[str] = None
    proxy: Optional[str] = None
    mezzanine: Optional[str] = None
    multicam_group: Optional[str] = None
    speaker: Optional[str] = None
    speech: Optional[bool] = None


class Manifest(Loose):
    schema_version: int = 1
    generated_at: str = ""
    clips: list[ManifestClip] = []
    facts: dict[str, Any] = {}


# ----------------------------------------------------------------- analyze (03_analysis)
class Scene(Loose):
    index: int
    start_s: float
    end_s: float
    borderline: bool = False
    score: Optional[float] = None


class ScenesFile(Loose):
    clip: str
    fps: Optional[str] = None
    threshold: float = 27.0
    scenes: list[Scene] = []


class Silence(Loose):
    s: float
    e: float
    d: float


class SilenceFile(Loose):
    clip: str
    threshold_db: float = -35
    min_silence_s: float = 0.5
    silences: list[Silence] = []


class SceneNote(Strict):
    scene: int = Field(description="index into <clip>.scenes.json scenes")
    shot_type: Literal["wide", "medium", "close", "extreme_close", "screen", "insert", "graphic", "other"]
    subject: str
    description: str = ""
    usability: Literal["good", "ok", "bad"]
    energy: Literal["low", "medium", "high"]
    on_screen_text: bool = False
    screen_state: Optional[str] = Field(default=None, description="tutorial mode: e.g. 'login screen'")
    sensitive: bool = Field(default=False, description="possible private/NSFW/avoid-listed content")
    tags: list[str] = []
    confidence: float = Field(ge=0, le=1)


class NotesFile(Strict):
    schema_version: int = 1
    clip: str
    summary: str = ""
    scenes: list[SceneNote]


# ----------------------------------------------------------------- review queue
class ReviewOption(Strict):
    key: str
    label: str
    default: bool = False
    apply: list[dict[str, Any]] = Field(default=[], description="ops applied by `review.py apply` (see docs/contracts.md)")


class ReviewItem(Strict):
    id: str = ""
    stage: str
    kind: str
    severity: Literal["high", "medium", "low"] = "medium"
    clip: Optional[str] = None
    words: Optional[list[int]] = None
    time_hint: Optional[str] = None
    question: str
    options: list[ReviewOption] = []
    evidence: dict[str, Any] = {}
    confidence: Optional[float] = Field(default=None, description="confidence in the default option, 0..1")
    refs: list[str] = Field(default=[], description="ids of EDL/graphics entries this item concerns")
    dedupe_key: Optional[str] = None
    status: Literal["pending", "deferred", "resolved", "auto_resolved", "applied", "obsolete"] = "pending"
    resolution: Optional[dict[str, Any]] = None
    created_at: Optional[str] = None


class ReviewQueue(Strict):
    schema_version: int = 1
    next_id: int = 1
    items: list[ReviewItem] = []


# ----------------------------------------------------------------- EDL (05_edl/edl.json), agent-authored
class WordRef(Strict):
    clip: str
    word: int = Field(ge=0)


class Cut(Strict):
    id: str = ""
    clip: str
    in_word: Optional[int] = Field(default=None, ge=0)
    out_word: Optional[int] = Field(default=None, ge=0)
    scene: Optional[int] = Field(default=None, ge=0, description="no-speech clips: one scene index")
    scenes: Optional[tuple[int, int]] = Field(default=None, description="no-speech clips: inclusive scene range")
    role: Literal["hook", "body", "outro", "cold_open", "broll_seq", "step"] = "body"
    note: str = ""
    review: Optional[str] = None
    locked: bool = Field(default=False, description="set by timeline_sync: manual Resolve change, never regenerate")
    speed: float = Field(default=1.0, gt=0, description="retime hint; recorded as a marker, not applied")
    angle: Optional[str] = Field(default=None, description="multicam: clip id of the camera to show")

    @model_validator(mode="after")
    def _one_kind(self):
        by_words = self.in_word is not None or self.out_word is not None
        by_scene = self.scene is not None or self.scenes is not None
        if by_words == by_scene:
            raise ValueError("a cut needs either in_word+out_word or scene/scenes (not both, not neither)")
        if by_words and (self.in_word is None or self.out_word is None):
            raise ValueError("in_word and out_word must both be set")
        return self


class BRoll(Strict):
    id: str = ""
    clip: str
    at: WordRef
    dur_s: float = Field(gt=0, le=30)
    src_in_s: Optional[float] = Field(default=None, ge=0)
    scene: Optional[int] = Field(default=None, ge=0, description="use this scene's start as src_in")
    reason: str = ""
    review: Optional[str] = None


class Chapter(Strict):
    id: str = ""
    title: str
    at: WordRef


class Marker(Strict):
    id: str = ""
    kind: Literal["note", "punch_in", "zoom", "retime", "beat", "camera_switch", "review", "todo"] = "note"
    at: WordRef
    note: str = ""
    dur_s: Optional[float] = None


class Music(Strict):
    id: str = ""
    clip: str
    at: Optional[WordRef] = Field(default=None, description="null = timeline start")
    src_in_s: float = 0
    dur_s: Optional[float] = Field(default=None, description="null = to end of timeline/clip")
    note: str = ""


class EDL(Strict):
    schema_version: int = 1
    title: str = "main"
    video_type: Optional[Literal["talking_head", "tutorial", "cinematic"]] = None
    profile: Optional[str] = None
    target_seconds: Optional[float] = None
    cuts: list[Cut] = []
    broll: list[BRoll] = []
    chapters: list[Chapter] = []
    markers: list[Marker] = []
    music: list[Music] = []
    notes: str = ""


# ----------------------------------------------------------------- graphics (05_edl/graphics.json)
class GraphicItem(Strict):
    id: str = ""
    template: str
    at: WordRef
    dur_s: Optional[float] = Field(default=None, gt=0, description="null = template default")
    params: dict[str, Any] = {}
    review: Optional[str] = None
    note: str = ""


class GraphicsFile(Strict):
    schema_version: int = 1
    people: dict[str, dict[str, str]] = Field(default={}, description="speaker -> {name, title}")
    items: list[GraphicItem] = []


class TemplateParam(Loose):
    type: Literal["string", "number", "boolean", "color"] = "string"
    required: bool = False
    max_chars: Optional[int] = None
    default: Any = None
    description: str = ""


class TemplateManifest(Loose):
    name: str
    description: str = ""
    params: dict[str, TemplateParam] = {}
    default_duration_s: float = 4.0
    alpha: bool = True
    entry: str = "index.html"


# ----------------------------------------------------------------- questions (prompts/questions.json)
class QuestionOption(Loose):
    label: str
    sets: dict[str, Any] = {}
    followup: Optional[str] = None


class Question(Loose):
    id: str
    stage: str
    text: str
    type: Literal["single_select", "multi_select", "text", "number", "boolean", "list", "map", "check"] = "single_select"
    options: list[QuestionOption] = []
    config_path: Optional[str] = None
    ask_when: str = "config_path is null"
    remember_scope: Literal["project", "global", "never"] = "project"
    recommended: Optional[int] = None
    default: Any = None
    blocking: bool = False
    level: Literal["minimal", "normal", "thorough"] = "normal"
    help: str = ""


ALL_MODELS = {
    "words": WordsFile, "clean": CleanFile, "manifest": Manifest, "scenes": ScenesFile,
    "silence": SilenceFile, "notes": NotesFile, "review_item": ReviewItem, "review_queue": ReviewQueue,
    "edl": EDL, "graphics": GraphicsFile, "template": TemplateManifest, "question": Question,
}


def format_errors(exc: Exception) -> list[str]:
    """pydantic ValidationError -> ['cuts.3.in_word: Input should be ...', ...]"""
    errs = getattr(exc, "errors", None)
    if not callable(errs):
        return [str(exc)]
    out = []
    for e in exc.errors():
        loc = ".".join(str(x) for x in e.get("loc", ()))
        out.append(f"{loc}: {e.get('msg')}")
    return out
