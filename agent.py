"""Graph routing and model boundaries."""
import os

from dotenv import load_dotenv
from langgraph.graph import StateGraph,START,END
from langgraph.types import interrupt
from langgraph.checkpoint.memory import InMemorySaver
from langchain_openai import ChatOpenAI

from models import State
from nodes import assess,clarify,approve,plan_search,fetch
from analysis import aggregate,report

load_dotenv()

def configured_model():
    if os.getenv('OPENAI_API_KEY'):
        return ChatOpenAI(model=os.getenv('OPENAI_MODEL','gpt-4.1-mini'),temperature=0,timeout=30,max_retries=1)

def ask(s):
    return clarify(s,interrupt(dict(kind='clarify',questions=s['questions'])))

def review_plan(s):
    return approve(s,interrupt(dict(kind='approve',plan=s['plan'])))

def build(model=None):
    g=StateGraph(State)
    g.add_node('assess',lambda s:assess(s,model))
    g.add_node('clarify',ask)
    g.add_node('stop',lambda s:dict(stopped='Please restart with a specific job title and location.'))
    g.add_node('plan',lambda s:plan_search(s,model))
    g.add_node('approve',review_plan)
    g.add_node('fetch',lambda s:fetch(s,model))
    g.add_node('analyse',lambda s:aggregate(s,model))
    g.add_node('write',lambda s:dict(brief=report(s)))
    g.add_edge(START,'assess')
    g.add_conditional_edges('assess',lambda s:'plan' if not s['questions'] else 'clarify' if s['rounds']<2 else 'stop',['plan','clarify','stop'])
    g.add_edge('clarify','assess')
    g.add_edge('stop',END)
    g.add_conditional_edges('plan',lambda s:'approve' if s['request']['approve'] else 'fetch',['approve','fetch'])
    g.add_edge('approve','fetch')
    g.add_conditional_edges('fetch',lambda s:'fetch' if len(s['posts'])<s['plan']['target'] and len(s['attempts'])<3 else 'analyse',['analyse','fetch'])
    g.add_edge('analyse','write')
    g.add_edge('write',END)
    return g.compile(checkpointer=InMemorySaver())
