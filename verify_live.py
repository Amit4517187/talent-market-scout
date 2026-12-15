"""Opt-in integration check. Sends public job excerpts to the configured model."""
from pathlib import Path
from app import start, resume, build, model
from models import Request, Brief
from render import export


def main():
    if not build or not model:
        raise SystemExit("Install requirements.txt and configure OPENAI_API_KEY in .env first.")
    response = start(Request(role="Engineer", location="New York City", approve=True), False)
    if response.get("kind") != "clarify":
        raise SystemExit("Expected a clarification pause.")
    thread = response["thread"]
    response = resume(thread, {"role": "Software Engineer"})
    if response.get("kind") != "approve" or response.get("thread") != thread:
        raise SystemExit("Plan review did not resume on the same thread.")
    response = resume(thread, {"target": 5, "days": 90})
    result = Brief.model_validate(response["brief"])
    export(result.model_dump(), Path("runs/live-check"))
    notes = result.run_notes
    if notes.warnings or not result.evidence or any(a.selection != "model" for a in notes.attempts):
        raise SystemExit(f"Live check inconclusive. See runs/live-check/brief.json. {notes.warnings}")
    print(f"Passed both pauses and model tool calls with {notes.analysed} postings.")


if __name__ == "__main__":
    main()
