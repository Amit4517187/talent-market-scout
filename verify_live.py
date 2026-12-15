"""Exercise two real jobs API runs. A configured model is required unless --jobs-only is selected."""
import argparse
import json
from pathlib import Path
from uuid import uuid4

from langgraph.types import Command

from agent import build, configured_model
from models import Request, Brief
from nodes import intake
from render import export


def run(graph, request, model, answers, path):
    config = {'configurable': {'thread_id': uuid4().hex}, 'max_concurrency': 4}
    result = graph.invoke(intake(request, model), config)
    interaction = dict(
        original_request=request.model_dump(), mode='model' if model else 'jobs-only',
        model=model.model_name if model else None, pauses=[],
    )
    for kind, answer in answers:
        pauses = result.get('__interrupt__', [])
        if len(pauses) != 1 or pauses[0].value['kind'] != kind:
            raise SystemExit(f'{path.name}: expected {kind} pause.')
        checkpoint = graph.get_state(config)
        if not checkpoint.next or checkpoint.values['original'] != request.model_dump():
            raise SystemExit(f'{path.name}: missing checkpoint state.')
        interaction['pauses'].append(dict(prompt=pauses[0].value, answer=answer))
        result = graph.invoke(Command(resume=answer), config)
    if result.get('__interrupt__') or 'brief' not in result:
        raise SystemExit(f'{path.name}: did not finish with a brief.')
    brief = Brief.model_validate(result['brief'])
    notes = brief.run_notes
    interaction.update(plan=result['plan'], attempts=[a.model_dump() for a in notes.attempts],
                       execution_date=notes.as_of, posting_count=notes.analysed)
    export(brief.model_dump(), path)
    (path / 'interaction.json').write_text(json.dumps(interaction, indent=2) + '\n', encoding='utf-8')
    print(f'{path.name}: {notes.analysed} postings, {len(notes.attempts)} attempts, '
          f'{[a.selection for a in notes.attempts]}, warnings={notes.warnings}')
    return bool(brief.evidence) and (not model or (
        not notes.warnings and all(a.selection == 'model' for a in notes.attempts)
    ))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs-only', action='store_true', help='Use rules with real jobs APIs.')
    args = parser.parse_args()
    model = None if args.jobs_only else configured_model()
    if not model and not args.jobs_only:
        raise SystemExit('Configure GROQ_API_KEY, NVIDIA_API_KEY, or OPENAI_API_KEY privately in .env before running the model check.')
    graph = build(model)
    path = Path('runs/jobs-only' if args.jobs_only else 'runs/live-check')
    clear = run(graph, Request(role='Product Manager', location='San Francisco'), model, [], path / 'clear')
    ambiguous = run(graph, Request(role='Engineer', location='Texas', approve=True), model, [
        ('clarify', {'role': 'Software Engineer', 'location': 'New York City'}),
        ('approve', {'titles': ['Software Engineer'], 'target': 5, 'days': 90}),
    ], path / 'ambiguous')
    if not (clear and ambiguous):
        raise SystemExit(f'Integration inconclusive. See {path} for evidence and warnings.')
    print(f'Both runs verified. See {path}.')


if __name__ == '__main__':
    main()
