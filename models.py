from typing import Literal, TypedDict, Annotated
from operator import add
from pydantic import BaseModel, Field, ConfigDict, field_validator


class Request(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    role: str = Field(default='', max_length=100)
    location: str = Field(default='', max_length=100)
    seniority: str = Field(default='', max_length=40)
    mode: Literal['Any', 'Remote', 'Hybrid', 'OnSite'] = 'Any'
    currency: str = Field(default='USD', pattern='^[A-Z]{3}$')
    approve: bool = False


class Plan(BaseModel):
    titles: list[str] = Field(min_length=1, max_length=6)
    location: str
    days: int = Field(ge=1, le=365)
    target: int = Field(ge=1, le=500)

    @field_validator('titles')
    @classmethod
    def clean(cls, v):
        if any((not x.strip() or len(x) > 100 for x in v)):
            raise ValueError('Invalid title')
        return list(dict.fromkeys((x.strip() for x in v)))


class Posting(BaseModel):
    id: str
    title: str
    employer: str
    location: str
    date: str
    url: str
    text: str = ''
    pay: dict | None = None
    annual: float | None = None
    skills: list[str] = Field(default_factory=list)


class Insight(BaseModel):
    finding: str
    confidence: Literal['Low', 'Medium', 'High']
    postings: int


class Advice(BaseModel):
    title: str
    salary_band: str
    skills: list[str]


class Outlook(BaseModel):
    rating: Literal['Favourable', 'Competitive', 'Hard to fill']
    reason: str


class Metrics(BaseModel):
    total: int
    last_30_days: int
    employers: dict[str, int]
    skills: dict[str, int]
    disclosed: int
    disclosure_pct: float | None
    comparable: int
    currency: str
    annual_median: float | None
    p25: float | None
    p75: float | None


class Attempt(BaseModel):
    titles: list[str]
    days: int
    selection: Literal['model', 'rules']
    boards: list[str]
    matched: int
    cumulative: int
    target: int


class RunNotes(BaseModel):
    as_of: str
    original: Request
    request: Request
    clarifications: list[dict]
    analysed: int
    attempts: list[Attempt]
    assumptions: list[str]
    warnings: list[str]


class Brief(BaseModel):
    summary: str
    insights: list[Insight]
    recommendations: Advice
    hiring_outlook: Outlook
    run_notes: RunNotes
    metrics: Metrics
    evidence: list[dict]


class State(TypedDict, total=False):
    chunks: Annotated[list[dict], add]
    replay: bool
    request: dict
    original: dict
    today: str
    qa: list[dict]
    questions: dict
    rounds: int
    plan: dict
    attempts: list[dict]
    warnings: list[str]
    posts: list[dict]
    brief: dict
    stopped: str
