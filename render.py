import json


def markdown(b):
    a = b['recommendations']
    o = b['hiring_outlook']
    notes = b['run_notes']
    r = notes['request']
    lines = [f"# {r['role']} · {r['location']}", f"Market brief · {notes['as_of']}", b['summary'], '## Findings']
    lines += [f"- **{i['confidence']} · n={i['postings']}** — {i['finding']}" for i in b['insights']]
    lines += ['## Recommendations', f"**Title** — {a['title']}", f"**Base salary** — {a['salary_band']}", '**Lead skills** — ' + (', '.join(a['skills']) or 'Verify with the hiring manager.'), '## Hiring outlook', f"**{o['rating']}** — {o['reason']}", '## Run notes', f"{notes['analysed']} postings analysed. {r['mode']} workplace preference. Seniority — {r['seniority'] or 'any'}."]
    for qa in notes['clarifications']:
        lines.append(f"- {qa['question']} → {qa['answer']}")
    if not notes['clarifications']:
        lines.append('No questions asked.')
    for i, t in enumerate(notes['attempts'], 1):
        lines.append(f"- Search {i} ({t['selection']}) · {', '.join(t['titles'])} · {t['days']} days · {', '.join(t['boards'])} · {t['cumulative']} unique of {t['target']} targeted")
    lines += ['- ' + s for s in notes['warnings'] + notes['assumptions']] + ['## Source postings']
    for p in b['evidence']:
        pay = p['pay'] or {}
        amount = f"{pay.get('currencyCode')} {pay.get('minValue')}–{pay.get('maxValue')} / {pay.get('interval')}" if pay else 'No base range'
        lines.append(f"- [{p['employer']} · {p['title']}]({p['url']}) · {p['location']} · {p['date']} · {amount} · {', '.join(p['skills'])}")
    return '\n\n'.join(lines) + '\n'


def export(brief, path):
    path.mkdir(exist_ok=True, parents=True)
    (path / 'brief.json').write_text(json.dumps(brief, indent=2, ensure_ascii=False), encoding='utf-8')
    (path / 'brief.md').write_text(markdown(brief), encoding='utf-8')
