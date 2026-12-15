"""Read public Ashby boards. Search only listed jobs and their primary locations."""
import re, os, time
from datetime import date
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import httpx
import gzip, json
from pathlib import Path
from models import Posting, Request, Plan
import adzuna


def norm(s):
    return ' '.join(re.findall('[\\w+#]+', s.casefold()))


def contains(text, term):
    return bool(norm(term)) and f' {norm(term)} ' in f' {norm(text)} '


def salary(pay, currency):
    if not pay or pay.get('currencyCode') != currency:
        return None
    factor = {'1 YEAR': 1, '1 HOUR': 2080, '1 MONTH': 12, '1 WEEK': 52}.get(pay.get('interval'))
    lo, hi = (pay.get('minValue'), pay.get('maxValue'))
    if factor and all((type(x) in (int, float) for x in (lo, hi))) and (0 < lo <= hi < 1000000000000.0):
        return (lo + hi) * factor / 2

# Avoid repeatedly hitting a throttled board during graph expansions.
class RateLimited(ValueError):
    pass


cooldowns = {}


@lru_cache(maxsize=24)
def board(name, bucket):
    if cooldowns.get(name, 0) > time.monotonic():
        raise RateLimited()
    for n in range(2):
        try:
            r = httpx.get(
                f'https://api.ashbyhq.com/posting-api/job-board/{name}',
                params={'includeCompensation': 'true'},
                timeout=14,
            )
            r.raise_for_status()
            jobs = r.json()['jobs']
            if not isinstance(jobs, list):
                raise ValueError()
            return jobs
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 429:
                retry = e.response.headers.get("Retry-After", "60")
                cooldowns[name] = time.monotonic() + (int(retry) if retry.isdigit() else 60)
                raise
            if e.response.status_code < 500:
                raise
        except httpx.RequestError:
            if n:
                raise
        time.sleep(0.5)
    raise ValueError('unavailable')


def match(x, name, req, titles, days, today):
    if not x['isListed'] or not any((contains(x['title'], t) for t in titles)):
        return
    if req.seniority and (not contains(x['title'], req.seniority)):
        return
    if req.mode != 'Any' and norm(req.mode).replace(' ', '') != norm(x.get('workplaceType', '')).replace(' ', ''):
        return
    loc = x['location']
    address = (x.get('address') or {}).get('postalAddress') or {}
    aliases = {'nyc': 'new york', 'new york city': 'new york', 'sf': 'san francisco', 'bangalore': 'bengaluru', 'us': 'united states', 'usa': 'united states', 'uk': 'united kingdom', 'tx': 'texas', 'ca': 'california'}

    def canonical(s):
        return aliases.get(norm(s), norm(s))
    places = [loc, *filter(None, address.values()), *loc.split(',')]
    if norm(req.location) not in ['worldwide', 'global'] and (not all((any((contains(canonical(p), canonical(part)) for p in places)) for part in req.location.split(',')))):
        return
    stamp = x['publishedAt'][:10]
    if not 0 <= (date.fromisoformat(today) - date.fromisoformat(stamp)).days < days:
        return
    pay = next(
        (p for p in (x.get('compensation') or {}).get('summaryComponents', []) if p['compensationType'] == 'Salary'),
        None,
    )
    if not x['jobUrl'].startswith('https://'):
        return
    return Posting(
        id=x['id'],
        employer={'openai': 'OpenAI', 'ramp': 'Ramp', 'elevenlabs': 'ElevenLabs'}.get(name, name),
        title=x['title'].strip(),
        date=stamp,
        location=loc,
        url=x['jobUrl'],
        pay=pay,
        annual=salary(pay, req.currency),
        text=clean_text(x.get('descriptionPlain')),
    ).model_dump()


def job_tool(req: Request, plan: Plan, today: str, replay=False):
    names = list(dict.fromkeys((n.strip() for n in os.getenv('BOARDS', 'openai,ramp,elevenlabs').split(',') if re.fullmatch('[a-zA-Z0-9_-]+', n.strip()))))[:12]
    if replay:
        names = list(snapshot())

    def search_jobs(titles: list[str], days: int) -> dict:
        """Fetch public job postings for the fixed location. Supply authorized title phrases and lookback days."""
        if not titles or any((t not in plan.titles for t in titles)) or (not 1 <= days <= plan.days):
            raise ValueError('Outside plan')

        def read(name):
            posts = []
            skipped = 0
            try:
                jobs = snapshot()[name] if replay else board(name, int(time.time() // 600))
            except httpx.HTTPStatusError as e:
                return ([], [f'{name}: HTTP {e.response.status_code}'])
            except (httpx.HTTPError, ValueError, TypeError, KeyError) as e:
                return ([], [f'{name}: {type(e).__name__}'])
            for x in jobs:
                try:
                    row = match(x, name, req, titles, days, today)
                    if row:
                        posts.append(row)
                except (ValueError, TypeError, KeyError, AttributeError):
                    skipped += 1
            return (posts, [f'{name}: skipped {skipped} malformed rows'] if skipped else [])
        posts = []
        warnings = [] if names else ['No valid boards configured']
        with ThreadPoolExecutor(4) as pool:
            for rows, errors in pool.map(read, names):
                posts.extend(rows)
                warnings.extend(errors)
        sources = names.copy()
        if not replay and os.getenv('JOBS_PROVIDER', 'auto').lower() != 'ashby':
            credentials = adzuna.configured()
            if all(credentials):
                rows, errors = adzuna.search(req, titles, days, today, credentials)
                posts.extend(rows)
                warnings.extend(errors)
                sources.append('Adzuna')
            elif any(credentials):
                warnings.append('Adzuna: both credentials are required.')
        return dict(posts=posts, warnings=warnings, boards=sources)
    if replay:
        return search_jobs
    from langchain_core.tools import tool
    @tool
    def fetch_postings(titles: list[str], days: int) -> dict:
        """Search configured public jobs APIs using approved title phrases and lookback days."""
        return search_jobs(titles, days)

    return fetch_postings

@lru_cache(maxsize=1)
def snapshot():
    with gzip.open(Path(__file__).with_name('snapshot.json.gz'), 'rt') as f:
        return json.load(f)


def clean_text(text):
    """Trim common legal footers and benefits to reduce false skill matches."""
    return re.split(
        '(?im)^\\s*(?:ABOUT OPENAI|BENEFITS(?: AND PERKS)?|WE ARE AN EQUAL OPPORTUNITY|EQUAL OPPORTUNITY STATEMENT|COMPENSATION AND BENEFITS)\\b',
        text or '',
        maxsplit=1,
    )[0][:16000]
