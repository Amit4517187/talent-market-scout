# Verification | 15 December 2026

## Automated and local checks

- A clean clone installed the pinned dependencies and ran the commands in the GitHub workflow locally. The locked dependencies installed, `pip check` passed and LangGraph compiled. The macOS run used Python 3.13. The Docker build installed the pinned requirements on Linux with Python 3.12.
- 20 tests passed. Zero failures, errors or skips. All 15 original tests ran. The graph integration tests use scripted model responses and controlled jobs data.
- Real LangGraph Send fan-out processed 201, 215, 500 and 1,000 fixture rows. A delayed worker proved overlap. Every ID reached the merged brief once, in original order. Separate tests cover model extraction failure, unsupported terms and dictionary fallback.
- Same-thread checkpointing, independent thread state, vague replies, edited plans, bounded expansion and empty results passed. The preference tests exercised the LangGraph Store and SQLite restart and deletion.
- Salary tests covered hourly, weekly, monthly and annual values, missing or reversed ranges, and currency exclusion. Snapshot medians and skill counts were recomputed from evidence. Both snapshots regenerated without changes.

## Browser and container

Docker built and started the container on localhost. Chrome confirmed the LangGraph replay status, clarification, edited plan approval, salary and skill display, 16 HTTPS evidence links in the New York result, both downloads, a 390-pixel layout without horizontal overflow, and a fresh San Francisco result. The final browser run reported zero console or page errors. The dashboard shows request-level loading. It does not stream individual graph nodes.

## Real jobs API

Ashby returned HTTP 200. The LangGraph jobs-only checks called Ashby directly. They generated a clear brief with 11 postings after three attempts and a clarified brief with 16 postings after one approved search. Both include original requests, evidence and the search histories. [Read the reports](samples/jobs-api/README.md).

A second run exercised the requested cases through LangGraph with real Ashby data and rules-based analysis.

| Request | Result |
| --- | --- |
| Data Analyst, Bangalore | No pause, zero matches after three attempts |
| Engineer, Texas | Role and location pause, then zero matches for Software Engineer in Austin |
| Software Engineer, Austin | No pause, zero matches after three attempts |
| Data Scientist, Hyderabad | No pause, zero matches after three attempts |
| Backend Developer, London | No pause, zero matches after three attempts |
| Product Manager, San Francisco | 11 matches after three attempts |
| Software Engineer, New York City | 16 matches after two attempts |
| Engineer, missing location | Role and location pause, then 16 matches for Software Engineer in New York City |
| Pipe Organ Tuner, Bozeman | Zero matches after three attempts |
| Cave Cartographer, Mars | Zero matches after three attempts |

These zeros describe the three configured employer boards. Adzuna pagination, INR normalization and throttling were exercised with fixtures. GBP, EUR and USD normalization paths were also tested with fixtures or snapshots. Live Adzuna requests require credentials.

## Authenticated provider checks

On 15 December, Adzuna supplied 94 listings in the San Francisco check and 109 in the clarified New York check. Groq authenticated and selected the jobs tool in both larger searches. Some skill batches hit Groq request and rate limits and used dictionary extraction. A separate Groq and Ashby run completed the clarification, approved search, and brief with 16 postings and zero warnings. NVIDIA returned HTTP 403 on hosted inference.

## Remaining checks and deliverables

- The smaller San Francisco verification still needs a clean Groq run without extraction or tool-selection fallback.
- The hosted GitHub Actions result is separate from the clean local run. No deployment was published.
- A history scan checked common credential patterns and excluded the confidential assessment, private environment files and screenshots. Git object verification passed.
- The one-page note and recording script are ready. The final walkthrough appends a 22-second recap of the saved live checks to the narrated snapshot walkthrough.
