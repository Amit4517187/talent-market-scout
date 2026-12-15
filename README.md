# Scout · Talent market briefs

Scout searches public Ashby employer boards, asks for missing hiring details and returns an evidence-backed brief. Explore the [design note](WRITEUP.md), the [clear example](samples/clear/brief.md) or the [clarified example](samples/ambiguous/brief.md). Each sample folder includes the corresponding JSON evidence.

## Run locally

Use Python 3.12 in the repository root.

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
| Live with model | Set OPENAI_API_KEY in .env, restart, choose Live and generate | Uses LangGraph, model tool calls and structured skill extraction. Default model is gpt-4.1-mini. Model charges may apply. |
| Live without key | Choose Live with an empty key | Graph and LangChain tool with rules for planning and extraction. |

The full installation runs the graph even for snapshots. If graph dependencies are missing, a replay-only generator runs the same node functions. The status indicator identifies this fallback. It requires FastAPI, Uvicorn, Pydantic 2 and HTTPX. It cannot exercise LangGraph or model calls. A configured key alone does not prove a successful model call. Check JSON run_notes.attempts for selection=model and read warnings for fallbacks.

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
- **market.py** queries the [Ashby Job Postings API](https://developers.ashbyhq.com/docs/public-job-posting-api). Set BOARDS to up to twelve comma-separated public board slugs. Responses are cached in ten-minute buckets. Network errors and 5xx get one retry. Throttled boards enter cooldown. IDs and canonical URLs deduplicate repeated searches.
- **analysis.py** splits postings into groups of 20. LangGraph Send distributes them across up to four concurrent workers. An additive state reducer collects chunks and the merge node restores original offset order before computing totals. Each worker retries structured extraction once and validates skill phrases against ad text. It calculates metrics deterministically. **render.py** renders the validated brief.

## How to read results

The snapshot contains reduced public fields for OpenAI (906), Ramp (187) and ElevenLabs (89). It stores dictionary terms in place of descriptions, with source URLs and raw base ranges. Listings may later close. Both samples use this snapshot. Regenerate with `python samples.py`. Run `python -m unittest discover -s tests -v` for offline checks. The live-tool test uses mocked network data and requires graph packages. No test needs a paid key.

Each listing contributes at most one count per normalised skill. Salary disclosure counts structured base salary entries, including ones excluded from comparisons. Annual midpoint = (low + high) / 2 times 2,080 for hourly, 52 for weekly, 12 for monthly or 1 for annual. Foreign currencies, incomplete or reversed ranges and unknown periods are excluded. No FX or equity. Quartiles use inclusive interpolation. Fewer than three comparable ranges suppress a suggested band.

High confidence requires at least 30 supporting listings across three employers. Medium requires eight across two. Otherwise confidence is Low. These heuristic cutoffs discourage treating repeated language from one company as independent evidence. A warning caps High at Medium. Each finding uses its own supporting set. The pay insight counts comparable salaries, and skill insights count mentions.

Hard to fill requires at least 30 recent ads and three sampled employers. Favourable requires at least ten matches, two employers, at most two recent ads and no warnings. All other cases use Competitive, explicitly provisional on thin evidence. These are demand proxies. A zero-result search cannot establish supply.

## Limits and privacy

Primary location, lexical title matching, short model excerpts and a small employer panel can miss jobs or include adjacent roles. The model sees the request and excerpts of public postings when enabled. Use public hiring parameters only. Sessions live in process memory. Restarting loses outstanding pauses. This is a local demo without authentication, abandoned-session expiry or cost controls. Add those before public deployment.


## Saved preferences and deployment

Use **Remember currency on this browser** to save the currency. The browser receives an opaque HTTP-only profile cookie. A shared LangGraph InMemoryStore uses a separate namespace for each profile. SQLite backs the preference across process restarts. Reduced replay uses SQLite directly. Uncheck the option to delete the record. The cookie is a convenience for this single-user demo. It does not authenticate a user. Request content and graph checkpoints do not go into the preferences database.

For a container, run these commands from the project root. The environment file stays outside the image.

~~~bash
docker build -t talent-scout .
docker run --rm --env-file .env -p 127.0.0.1:3000:3000 talent-scout
~~~

An ephemeral container loses saved preferences when removed. Use an authenticated host before exposing a paid model endpoint to other people.

## Integration verification

The CI workflow requires the installed graph to compile, runs the tests and regenerates both examples. The tests include 215 ads, out-of-order merges, two consecutive pauses, malformed model results, source failures and currency isolation. The two graph-specific tests use mocked sources and never request a paid model.

With network access and a configured key, run `python verify_live.py` for an opt-in paid check. It performs both pauses, runs a live New York search and writes the result to the ignored runs/live-check folder. It exits unsuccessfully on missing evidence, source warnings or rules fallback. The check sends job excerpts and the sample hiring request to the model provider.
