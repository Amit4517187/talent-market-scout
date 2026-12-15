# Scout · Talent market briefs

Scout searches public job APIs, asks for missing hiring details and returns an evidence-backed brief. Explore the [design note](WRITEUP.md), the [clear example](samples/clear/brief.md) or the [clarified example](samples/ambiguous/brief.md). Each sample folder includes the corresponding JSON evidence.

## Run locally

Use Python 3.12 or 3.13 in the repository root.

~~~bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python -m uvicorn app:app --port 3000
~~~

On Windows PowerShell activate with `.venv\Scripts\Activate.ps1` and use `Copy-Item .env.example .env`. Open http://localhost:3000. Use a single server process. Keep .env private.

| Mode | How to run | What happens |
|---|---|---|
| Snapshot | Default on open | Replays 1,182 listed jobs captured on 15 Dec 2026. No model or network calls. |
| Live with model | Set `GROQ_API_KEY`, `NVIDIA_API_KEY` or `OPENAI_API_KEY` in `.env`, restart and choose Live | Uses LangGraph, model tool calls and structured skill extraction. Model charges may apply. |
| Jobs API check | Run `python verify_live.py --jobs-only` | Uses the graph and real job listings with rules-based analysis. |

The full installation runs the graph even for snapshots. If graph dependencies are missing, a replay-only generator runs the same node functions. The status indicator identifies this fallback. It requires FastAPI, Uvicorn, Pydantic 2 and HTTPX. It cannot exercise LangGraph or model calls. A configured key alone does not prove a successful model call. Check JSON run_notes.attempts for selection=model and read warnings for fallbacks.

Scout uses Groq when `GROQ_API_KEY` is set and defaults to `openai/gpt-oss-20b`. Use `GROQ_MODEL` to override it. Otherwise, Scout uses NVIDIA NIM when `NVIDIA_API_KEY` is set. Set `NVIDIA_MODEL` to override the default Nemotron model with one that supports tool calls and JSON-schema output. With only an OpenAI key, Scout defaults to `gpt-4.1-mini`.

For a quick demo, choose **Engineer · New York City**, open More options, enable review, and generate. Answer **Software Engineer**. Approve the plan. Inspect Sources and Run notes, then download both formats. For a sparse case try **Product Manager · San Francisco**. The UI has separate role and location fields. Enter a state as “all Texas” or select a city. “Worldwide” removes the location filter.

## Architecture

~~~mermaid
flowchart LR
  Start --> Assess
  Assess -->|vague| Clarify -->|resume| Assess
  Assess -->|still vague after two replies| Stop
  Assess -->|clear| Plan
  Plan -->|optional| Review --> Fetch
  Plan --> Fetch
  Fetch -->|below target and attempts under three| Fetch
  Fetch -->|enough or exhausted| Analyse
  Analyse -->|Send per 20 ads| Extract --> Merge --> Brief
  Analyse -->|empty| Merge
~~~

- **agent.py** defines the graph, memory checkpointer, interrupt nodes and conditional routes. **app.py** serves the UI. POST /start accepts a Request object. POST /resume/{thread} accepts answers keyed by role or location, or plan edits. A completed response includes brief and markdown.
- **models.py** defines Pydantic contracts and the graph state. Original and request keep before/after values. Today and replay fix the data context. Questions, qa and rounds track clarification. Plan, attempts and posts hold approved constraints, search history and unique rows. Warnings capture degraded paths. Brief and stopped are alternative terminal outcomes.
- **nodes.py** plans and validates model choices. Initial defaults are 45 days and 15 unique matches. Expansions allow variants and up to 90 and 180 days. A target is a minimum, so all matching rows are analysed. In live model mode the lookback can be shorter within these caps.
- **market.py** queries the [Ashby Job Postings API](https://developers.ashbyhq.com/docs/public-job-posting-api). Set BOARDS to up to twelve comma-separated public board slugs. Responses are cached in ten-minute buckets. Network errors and 5xx get one retry. Throttled boards enter cooldown. Posting IDs and canonical URLs deduplicate repeated searches. A same-employer, title, city and date match suppresses likely cross-provider duplicates.
- **adzuna.py** adds the [Adzuna Jobs API](https://developer.adzuna.com/docs/search) when both credentials are configured. It supports listed market codes, including India, the US, the UK and selected eurozone markets. Use a city and country for locations the market map does not recognise. Each attempt reads up to three pages and respects throttling. Adzuna provides snippets and source links. Estimated salaries appear only as raw source data. Set `JOBS_PROVIDER=ashby` to run only the employer boards.
- **analysis.py** splits postings into groups of 20. LangGraph Send distributes them across up to four concurrent workers. An additive state reducer collects chunks and the merge node restores original offset order before computing totals. Each worker retries structured extraction once and validates skill phrases against ad text. It calculates metrics deterministically. A separate structured model response selects which computed demand, compensation or skill finding to lead with and orders the supported skills. It cannot add numerical claims. **render.py** renders the validated brief.

## How to read results

The snapshot contains reduced public fields for OpenAI (906), Ramp (187) and ElevenLabs (89). It stores dictionary terms in place of descriptions, with source URLs and raw base ranges. Listings may later close. The default clear and ambiguous samples use this snapshot. [Two real API runs](samples/jobs-api/README.md) include interaction logs and use rules-based analysis. Regenerate with `python samples.py`. Run `python -m unittest discover -s tests -v` for offline checks. The live-tool test uses mocked network data and requires graph packages. No test needs a paid key.

Each listing contributes at most one count per normalised skill. Salary disclosure counts structured base salary entries, including ones excluded from comparisons. Annual midpoint = (low + high) / 2 times 2,080 for hourly, 52 for weekly, 12 for monthly or 1 for annual. Foreign currencies, incomplete or reversed ranges and unknown periods are excluded. No FX or equity. Quartiles use inclusive interpolation. Fewer than three comparable ranges suppress a suggested band.

High confidence requires at least 30 supporting listings across three employers. Medium requires eight across two. Otherwise confidence is Low. These heuristic cutoffs discourage treating repeated language from one company as independent evidence. A warning caps High at Medium. Each finding uses its own supporting set. The pay insight counts comparable salaries, and skill insights count mentions.

Hard to fill requires at least 30 recent ads and three sampled employers. Favourable requires at least ten matches, two employers, at most two recent ads and no warnings. All other cases use Competitive, explicitly provisional on thin evidence. These are demand proxies. A zero-result search cannot establish supply.

## Limits and privacy

Primary location, lexical title matching, short model excerpts and a small employer panel can miss jobs or include adjacent roles. The model sees the request and excerpts of public postings when enabled. Use public hiring parameters only. Sessions live in process memory. Restarting loses outstanding pauses. Paused runs expire after 15 minutes. A single process accepts two live operations at once and starts up to 12 live runs per hour by default. The provider requests have timeouts. Use one instance to preserve resume state and enforce the shared quota.


## Saved preferences and deployment

Use **Remember currency on this browser** to save the currency. The browser receives an opaque HTTP-only profile cookie. A shared LangGraph InMemoryStore uses a separate namespace for each profile. SQLite backs the preference across process restarts. Reduced replay uses SQLite directly. Uncheck the option to delete the record. The cookie is a convenience for this single-user demo. It does not authenticate a user. Request content and graph checkpoints do not go into the preferences database.

For a container, run these commands from the project root. The environment file stays outside the image.

~~~bash
docker build -t talent-scout .
docker run --rm --env-file .env -p 127.0.0.1:3000:3000 talent-scout
~~~

An ephemeral container loses saved preferences when removed. For a private hosted demo, deploy this Dockerfile as a single instance with HTTPS and set a strong `SCOUT_DEMO_PASSWORD` through the host secret manager. Configure the API keys there and set `SCOUT_LIVE_RUNS_PER_HOUR` for the demo budget. Use port 3000. Terminate TLS and enforce body-size limits at the hosting proxy. Mount persistent storage for preferences if they need to survive redeployment.

## Integration verification

The CI workflow compiles the installed graph, runs the suite and regenerates both snapshot examples. Tests use scripted model responses and fixtures, including real LangGraph Send fan-out at 201, 215, 500 and 1,000 rows. They use neither provider credentials nor a paid model.

Run `python verify_live.py` with a model key for two paid checks. The script records the clear request and the ambiguous request with clarification and plan approval. It writes the briefs and interactions under `runs/live-check` and exits unsuccessfully if evidence is empty, provider warnings appear or a tool selection falls back to rules. `python verify_live.py --jobs-only` saves the equivalent provider check under `runs/jobs-only`. The current delivery includes the successful Ashby-only runs. See [verification results](VERIFICATION.md).
