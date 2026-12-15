"""Run locally with uvicorn app:app. Each thread has an unguessable resume token."""
from collections import deque
from pathlib import Path
import os
from secrets import compare_digest
from threading import BoundedSemaphore, Lock
from time import monotonic
from uuid import uuid4
from fastapi import FastAPI, HTTPException, Cookie, Response
from preferences import preferences
from pydantic import BaseModel, Field
from fastapi.responses import FileResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi import Depends
from pydantic import ValidationError
from models import Request, Plan
from nodes import intake, assess, clarify, approve, plan_search, fetch
from analysis import aggregate, report
from render import markdown
try:
    from agent import build, configured_model
    from langgraph.types import Command
    model = configured_model()
except ModuleNotFoundError as error:
    print('Replay only. Missing dependency:', error.name)
    model = None
    build = None
def demo_access(credentials: HTTPBasicCredentials | None = Depends(HTTPBasic(auto_error=False))):
    password = os.getenv('SCOUT_DEMO_PASSWORD')
    if password and (credentials is None or not compare_digest(
        credentials.password.encode(), password.encode()
    )):
        raise HTTPException(401, 'Enter the demo password.', headers={'WWW-Authenticate': 'Basic'})


app = FastAPI(dependencies=[Depends(demo_access)])
pending = {}
pending_lock = Lock()
PAUSE_TTL = 900
MAX_PAUSED = 64
live_starts = deque()
live_slots = BoundedSemaphore(2)


def reserve_live_start():
    with pending_lock:
        now = monotonic()
        while live_starts and live_starts[0] <= now - 3600:
            live_starts.popleft()
        if len(live_starts) >= int(os.getenv('SCOUT_LIVE_RUNS_PER_HOUR', '12')):
            raise HTTPException(429, 'Live search budget reached. Use replay or try again later.')
        live_starts.append(now)


def advance_live(token, run, answer=None):
    try:
        return advance(token, run, answer, live=True)
    finally:
        live_slots.release()


ROOT = Path(__file__).parent


def replay_steps(s):
    """Lightweight replay for installations without graph dependencies."""
    while True:
        s.update(assess(s, None))
        if not s['questions']:
            break
        if s['rounds'] >= 2:
            yield dict(stopped='Please restart with a specific job title and location.')
            return
        answers = (yield dict(kind='clarify', questions=s['questions']))
        s.update(clarify(s, answers))
    s.update(plan_search(s, None))
    if s['request']['approve']:
        answer = (yield dict(kind='approve', plan=s['plan']))
        s.update(approve(s, answer))
    for _ in range(3):
        s.update(fetch(s, None))
        if len(s['posts']) >= s['plan']['target']:
            break
    s.update(aggregate(s, None))
    yield dict(brief=report(s))


def graph_steps(state, llm, token):
    graph = build(llm)
    config = {'configurable': {'thread_id': token}, 'max_concurrency': 4}
    result = graph.invoke(state, config)
    while result.get('__interrupt__'):
        answer = (yield result['__interrupt__'][0].value)
        result = graph.invoke(Command(resume=answer), config)
    yield ({'brief': result['brief']} if 'brief' in result else {'stopped': result['stopped']})


def advance(token, run, answer=None, live=False):
    value = run.send(answer)
    if 'kind' in value:
        with pending_lock:
            if len(pending) >= MAX_PAUSED:
                raise HTTPException(429, 'Too many paused searches. Try again later.')
            pending[token] = (run, value, monotonic() + PAUSE_TTL, live)
        value = {**value, 'thread': token}
    elif 'brief' in value:
        value['markdown'] = markdown(value['brief'])
    return value

@app.get('/')
def index():
    return FileResponse(ROOT / 'static/index.html')

@app.get('/status')
def status():
    return dict(graph=bool(build), model=bool(model))

class Preference(BaseModel):
    currency: str | None = Field(default=None, pattern="^[A-Z]{3}$")


@app.get("/preferences")
def get_preferences(scout_profile: str | None = Cookie(default=None)):
    return {"currency": preferences.load(scout_profile)}


@app.put("/preferences")
def set_preferences(body: Preference, response: Response, scout_profile: str | None = Cookie(default=None)):
    profile = scout_profile or uuid4().hex
    preferences.save(profile, body.currency)
    if body.currency:
        response.set_cookie("scout_profile", profile, httponly=True, samesite="lax", max_age=31536000)
    else:
        response.delete_cookie("scout_profile")
    return {"currency": body.currency}


def expire_pauses():
    now = monotonic()
    for token, (_, _, deadline, _) in list(pending.items()):
        if deadline <= now:
            del pending[token]


@app.post('/start')
def start(request: Request, replay: bool = False):
    with pending_lock:
        expire_pauses()
    if not build and (not replay):
        raise HTTPException(503, 'Install graph dependencies or use replay.')
    if not replay and model is None:
        raise HTTPException(503, 'Configure GROQ_API_KEY, NVIDIA_API_KEY, or OPENAI_API_KEY or select snapshot replay.')
    token = uuid4().hex
    llm = None if replay else model
    state = intake(request, llm, replay)
    run = graph_steps(state, llm, token) if build else replay_steps(state)
    if replay:
        return advance(token, run)
    if not live_slots.acquire(blocking=False):
        raise HTTPException(429, 'Live search is busy. Try again shortly.')
    try:
        reserve_live_start()
    except Exception:
        live_slots.release()
        raise
    return advance_live(token, run)

@app.post('/resume/{token}')
def resume(token: str, answer: dict):
    with pending_lock:
        expire_pauses()
        if token not in pending:
            raise HTTPException(404, 'This session ended. Start a new search.')
        run, pause, _, live = pending[token]
        if pause['kind'] == 'approve':
            editable = {k: answer[k] for k in ('titles', 'target', 'days') if k in answer}
            try:
                Plan.model_validate({**pause['plan'], **editable})
            except ValidationError:
                raise HTTPException(422, 'Check the title list, days and target.')
        elif any(not isinstance(answer.get(key, ''), str) or len(answer.get(key, '')) > 100
                 for key in pause['questions']):
            raise HTTPException(422, 'Provide text answers of up to 100 characters.')
        if live and not live_slots.acquire(blocking=False):
            raise HTTPException(429, 'Live search is busy. Try again shortly.')
        del pending[token]
    return advance_live(token, run, answer) if live else advance(token, run, answer)
