"""Run locally with uvicorn app:app. Each thread has an unguessable resume token."""
from pathlib import Path
from uuid import uuid4
from fastapi import FastAPI, HTTPException, Cookie, Response
from preferences import preferences
from pydantic import BaseModel, Field
from fastapi.responses import FileResponse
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
app = FastAPI()
pending = {}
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


def advance(token, run, answer=None):
    value = run.send(answer)
    if 'kind' in value:
        pending[token] = (run, value)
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


@app.post('/start')
def start(request: Request, replay: bool=False):
    if not build and (not replay):
        raise HTTPException(503, 'Install graph dependencies or use replay.')
    token = uuid4().hex
    llm = None if replay else model
    state = intake(request, llm, replay)
    return advance(token, graph_steps(state, llm, token) if build else replay_steps(state))

@app.post('/resume/{token}')
def resume(token: str, answer: dict):
    if token not in pending:
        raise HTTPException(404, 'This session ended. Start a new search.')
    run, pause = pending[token]
    if pause['kind'] == 'approve':
        try:
            Plan.model_validate({**pause['plan'], **answer})
        except ValidationError:
            raise HTTPException(422, 'Check the title list, days and target.')
    if not pending.pop(token, None):
        raise HTTPException(409, 'Already resumed.')
    return advance(token, run, answer)
