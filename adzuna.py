"""Bounded requests to the Adzuna Jobs API."""
from datetime import date
from email.utils import parsedate_to_datetime
import os
from threading import Lock
import time
from urllib.parse import urlsplit

import httpx

from models import Posting

MARKETS = {
    'in': ('INR', 'india|bangalore|bengaluru|hyderabad|mumbai|pune|delhi|new delhi|chennai|kolkata|karnataka|telangana|gurgaon|gurugram|noida|ahmedabad'),
    'gb': ('GBP', 'uk|united kingdom|england|scotland|wales|london|manchester|edinburgh|bristol'),
    'us': ('USD', 'us|usa|united states|new york|new york city|nyc|san francisco|sf|texas|tx|austin|california|ca|seattle|boston|chicago|los angeles'),
    'fr': ('EUR', 'france|paris|lyon'),
    'de': ('EUR', 'germany|berlin|munich|hamburg'),
    'nl': ('EUR', 'netherlands|amsterdam'),
    'es': ('EUR', 'spain|madrid|barcelona'),
    'it': ('EUR', 'italy|rome|milan'),
    'ca': ('CAD', 'canada|toronto|vancouver|montreal'),
    'au': ('AUD', 'australia|sydney|melbourne'),
    'sg': ('SGD', 'singapore'),
    'nz': ('NZD', 'new zealand|auckland'),
}
ALIASES = {'bangalore': 'bengaluru', 'nyc': 'new york', 'new york city': 'new york',
           'sf': 'san francisco', 'tx': 'texas', 'ca': 'california'}
PAGE_SIZE = 50
MAX_PAGES = 3
_lock = Lock()
_next_request = 0.0


def market_code(place):
    for part in reversed(place.casefold().split(',')):
        for code, (_, names) in MARKETS.items():
            if part.strip() in names.split('|'):
                return code
    return None


def get_page(code, page, params):
    global _next_request
    with _lock:
        now = time.monotonic()
        if _next_request - now > 1:
            raise ValueError('Adzuna cooldown')
        time.sleep(max(0, _next_request - now))
        _next_request = time.monotonic() + 0.5
        response = httpx.get(f'https://api.adzuna.com/v1/api/jobs/{code}/search/{page}',
                             params=params, timeout=8)
        if response.status_code == 429:
            delay = 60
            retry = response.headers.get('Retry-After', '')
            try:
                delay = int(retry) if retry.isdigit() else parsedate_to_datetime(retry).timestamp() - time.time()
            except (ValueError, OverflowError):
                pass
            _next_request = time.monotonic() + max(1, delay)
        response.raise_for_status()
        return response.json()


def search(req, titles, days, today, credentials):
    # Imported here so both providers use the same posting and salary rules.
    from market import clean_text, contains, norm, salary

    code = market_code(req.location)
    if code is None:
        return [], ['Adzuna: add a supported country to the location.']
    if req.mode != 'Any':
        return [], ['Adzuna: workplace type unavailable. Used employer boards.']

    terms = [part.strip() for part in req.location.split(',')]
    country = MARKETS[code][1].split('|')[0]
    country_aliases = {'us', 'usa', 'united states', 'uk', 'united kingdom'}
    params = dict(app_id=credentials[0], app_key=credentials[1],
                  results_per_page=PAGE_SIZE, max_days_old=days, sort_by='relevance',
                  what_or=' '.join(titles))
    if terms[0].casefold() not in country_aliases | {country}:
        params['where'] = terms[0]
    if terms[0].casefold() in {'nyc', 'new york city', 'sf', 'tx', 'ca'}:
        params['where'] = ALIASES[terms[0].casefold()]

    rows, warnings = [], []
    malformed = 0
    for page in range(1, MAX_PAGES + 1):
        try:
            data = get_page(code, page, params)
            jobs = data['results']
            count = data.get('count')
            if not isinstance(jobs, list) or (count is not None and type(count) is not int):
                raise ValueError()
        except httpx.HTTPStatusError as exc:
            warnings.append(f'Adzuna: HTTP {exc.response.status_code}')
            break
        except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
            warnings.append(f'Adzuna: {type(exc).__name__}')
            break

        for job in jobs:
            try:
                title = job['title'].strip()
                if not any(contains(title, term) for term in titles):
                    continue
                if req.seniority and not contains(title, req.seniority):
                    continue
                location = job['location']
                places = [location['display_name'], *location.get('area', [])]
                if not all(
                    norm(term) in country_aliases | {country} or
                    any(contains(ALIASES.get(norm(place), norm(place)), ALIASES.get(norm(term), norm(term)))
                        for place in [*places, *(item for place in places for item in place.split(','))])
                    for term in terms
                ):
                    continue
                stamp = job['created'][:10]
                if not 0 <= (date.fromisoformat(today) - date.fromisoformat(stamp)).days < days:
                    continue
                url = job['redirect_url']
                link = urlsplit(url)
                if link.scheme not in ('https', 'http') or not link.hostname:
                    continue
                pay = None
                if str(job.get('salary_is_predicted')) == '0' and any(
                    job.get(key) is not None for key in ('salary_min', 'salary_max')
                ):
                    pay = dict(minValue=job.get('salary_min'), maxValue=job.get('salary_max'),
                               currencyCode=MARKETS[code][0], interval='1 YEAR')
                row = Posting(
                    id=f"adzuna:{code}:{job['id']}", employer=job['company']['display_name'],
                    title=title, date=stamp, location=location['display_name'], url=url,
                    pay=pay, annual=salary(pay, req.currency), text=clean_text(job.get('description')),
                ).model_dump()
                raw = {k: job[k] for k in ('salary_min', 'salary_max', 'salary_is_predicted') if k in job}
                if raw:
                    row['source_salary'] = raw
                rows.append(row)
            except (ValueError, TypeError, KeyError, AttributeError):
                malformed += 1
        if len(jobs) < PAGE_SIZE or (count is not None and count <= PAGE_SIZE * page):
            break
    if malformed:
        warnings.append(f'Adzuna: skipped {malformed} malformed rows')
    return rows, warnings


def configured():
    return (os.getenv('ADZUNA_APP_ID'), os.getenv('ADZUNA_APP_KEY'))
