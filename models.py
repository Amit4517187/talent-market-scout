from typing import Literal, TypedDict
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


class Brief(BaseModel):
    summary: str
    insights: list[Insight]
    recommendations: Advice
    hiring_outlook: Outlook
    run_notes: dict
    metrics: dict
    evidence: list[dict]


class State(TypedDict, total=False):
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
