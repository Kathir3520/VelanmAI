"""Database tables (section 9). Reference data lives in RefRow (read-only, loaded by import_all)."""
from datetime import datetime, date
from typing import Optional
from sqlmodel import SQLModel, Field
from pydantic import NaiveDatetime


def now():
    return datetime.now()


class Profile(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    language: str = "ta"
    district: Optional[str] = None
    village: Optional[str] = None
    created_at: NaiveDatetime = Field(default_factory=now)


class FarmCrop(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    crop_id: str
    variety: str
    acres: float
    method: str = "transplanted"
    sowing_date: date
    water_source: Optional[str] = None
    status: str = "active"  # active / planned / done
    path: str = "new"       # new / existing
    tasks_done_json: str = "[]"


class TaskInstance(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    farm_crop_id: int = Field(index=True)
    task_id: str
    due_date: date
    due_until: date
    late_until: date
    status: str = "pending"  # pending / done / skipped / moved / problem / no_problem
    moved_reason: Optional[str] = None
    done_at: Optional[NaiveDatetime] = None


class Alert(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    level: str  # red / yellow / green
    type: str   # weather_block / task_today / pest_weather / info
    text_key: str
    data_json: str = "{}"
    audio_path_ta: Optional[str] = None
    audio_path_en: Optional[str] = None
    created_at: NaiveDatetime = Field(default_factory=now)
    for_date: Optional[date] = None
    dedupe_key: str = Field(default="", index=True)
    status: str = "new"  # new / ok / later


class Chat(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: NaiveDatetime = Field(default_factory=now)
    state_json: str = "{}"  # slots remembered across the chat
    title: Optional[str] = None      # Round 3: shown in the chat list (default = first question; farmer can rename)
    updated_at: Optional[NaiveDatetime] = None
    deleted: bool = False


class Message(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    chat_id: int = Field(index=True)
    role: str
    text: str
    lang: str = "ta"
    audio_paths_json: str = "[]"
    sources_json: str = "[]"
    extra_json: str = "{}"  # dose cards, read-back, photo request, steps
    created_at: NaiveDatetime = Field(default_factory=now)


class Followup(SQLModel, table=True):
    """Crop health follow-up: 2 days after an Ask about a crop problem, My Farm asks "how is the crop now?"."""
    id: Optional[int] = Field(default=None, primary_key=True)
    chat_id: int = Field(index=True)
    crop: Optional[str] = None            # crop_id when known, else the farmer's word
    problem_summary_ta: str = ""
    problem_summary_en: str = ""
    created_at: NaiveDatetime = Field(default_factory=now)   # demo clock (clock.now()) is passed in
    due_at: NaiveDatetime = Field(default_factory=now)
    status: str = "pending"               # pending / shown / answered / dismissed
    last_reply: Optional[str] = None
    outcome: Optional[str] = None         # better / same / worse / None


class Photo(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    path: str
    lat: Optional[float] = None
    lon: Optional[float] = None
    taken_at: NaiveDatetime = Field(default_factory=now)
    quality_ok: bool = True
    quality_json: str = "{}"
    purpose: str = "ask"  # ask / label / claim_<slot>


class Diagnosis(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    photo_id: int
    top_labels_json: str
    verifier_label: Optional[str] = None
    confidence: float = 0
    final_label: Optional[str] = None


class Claim(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    farmer_name: Optional[str] = None
    crop: Optional[str] = None
    acres: Optional[float] = None
    cause: Optional[str] = None
    event_at: Optional[NaiveDatetime] = None
    district: Optional[str] = None
    village: Optional[str] = None
    survey_no: Optional[str] = None
    insured: Optional[str] = None   # yes / no / dont_know
    loanee: Optional[str] = None    # yes / no
    path: Optional[str] = None
    docket_no: Optional[str] = None
    report_pdf_path: Optional[str] = None
    status: str = "collecting"      # collecting / photos / report / todo
    lang: str = "ta"
    spoke: bool = False
    state_json: str = "{}"          # the farmer's own story + short summary
    created_at: NaiveDatetime = Field(default_factory=now)


class ClaimMessage(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    claim_id: int = Field(index=True)
    role: str
    text: str
    audio_paths_json: str = "[]"
    extra_json: str = "{}"
    created_at: NaiveDatetime = Field(default_factory=now)


class ClaimTask(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    claim_id: int = Field(index=True)
    task_key: str
    text: str
    text_ta: str = ""
    help_en: str = ""
    help_ta: str = ""
    kind: str = "action"
    status: str = "pending"  # pending / done
    sort: int = 0
    completed_at: Optional[NaiveDatetime] = None
    reminder_at: Optional[NaiveDatetime] = None


class GlossaryCorrection(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    heard: str
    meant: str
    region: Optional[str] = None
    created_at: NaiveDatetime = Field(default_factory=now)


class WeatherCache(SQLModel, table=True):
    village_key: str = Field(primary_key=True)
    fetched_at: NaiveDatetime
    json_text: str


class AppState(SQLModel, table=True):
    """Key/value store: demo date offset, simulate-rain flag, etc."""
    key: str = Field(primary_key=True)
    value: str


class RefRow(SQLModel, table=True):
    """Read-only reference data loaded from /data CSV files by import_all."""
    id: Optional[int] = Field(default=None, primary_key=True)
    dataset: str = Field(index=True)
    row_json: str
    verified: bool = False
    is_sample: bool = False
