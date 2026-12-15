"""Graph routing and model configuration."""
import os

from dotenv import load_dotenv
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt, Send
from langgraph.checkpoint.memory import InMemorySaver
from langchain_openai import ChatOpenAI

from models import State
from nodes import assess, clarify, approve, plan_search, fetch
from analysis import split_batches, analyse_batch, merge_batches, report
from preferences import preferences

load_dotenv()


def configured_model():
    groq_key = os.getenv("GROQ_API_KEY")
    if groq_key:
        return ChatOpenAI(
            api_key=groq_key,
            base_url="https://api.groq.com/openai/v1",
            model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
            use_responses_api=False,
            temperature=0, timeout=30, max_retries=1,
        )
    nvidia_key = os.getenv("NVIDIA_API_KEY")
    if nvidia_key:
        return ChatOpenAI(
            api_key=nvidia_key,
            base_url="https://integrate.api.nvidia.com/v1",
            model=os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-super-vl-120b-a12b"),
            use_responses_api=False,
            temperature=0, timeout=30, max_retries=1,
        )
    if os.getenv("OPENAI_API_KEY"):
        return ChatOpenAI(
            model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
            temperature=0, timeout=30, max_retries=1,
        )


def ask(state):
    answers = interrupt(dict(kind="clarify", questions=state["questions"]))
    return clarify(state, answers)


def review_plan(state):
    edits = interrupt(dict(kind="approve", plan=state["plan"]))
    return approve(state, edits)


def route_request(state):
    if not state["questions"]:
        return "draft_plan"
    return "clarify" if state["rounds"] < 2 else "stop"


def route_results(state):
    enough = len(state["posts"]) >= state["plan"]["target"]
    exhausted = len(state["attempts"]) >= 3
    return "analyse" if enough or exhausted else "fetch"


def distribute(state):
    tasks = split_batches(state)
    return [Send("extract_batch", task) for task in tasks] if tasks else "merge"


def build(model=None):
    graph = StateGraph(State)
    graph.add_node("assess", lambda s: assess(s, model))
    graph.add_node("clarify", ask)
    graph.add_node("stop", lambda s: dict(
        stopped="Please restart with a specific job title and location."
    ))
    graph.add_node("draft_plan", lambda s: plan_search(s, model))
    graph.add_node("approve", review_plan)
    graph.add_node("fetch", lambda s: fetch(s, model))
    graph.add_node("analyse", lambda s: {})
    graph.add_node("extract_batch", lambda task: analyse_batch(task, model))
    graph.add_node("merge", merge_batches)
    graph.add_node("write", lambda s: dict(brief=report(s, model)))

    graph.add_edge(START, "assess")
    graph.add_conditional_edges("assess", route_request, ["draft_plan", "clarify", "stop"])
    graph.add_edge("clarify", "assess")
    graph.add_edge("stop", END)
    graph.add_conditional_edges(
        "draft_plan", lambda s: "approve" if s["request"]["approve"] else "fetch",
        ["approve", "fetch"],
    )
    graph.add_edge("approve", "fetch")
    graph.add_conditional_edges("fetch", route_results, ["analyse", "fetch"])
    graph.add_conditional_edges("analyse", distribute, ["extract_batch", "merge"])
    graph.add_edge("extract_batch", "merge")
    graph.add_edge("merge", "write")
    graph.add_edge("write", END)
    return graph.compile(checkpointer=InMemorySaver(), store=preferences.store)
