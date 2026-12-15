# Talent Market Scout · Design note

## What the graph owns

A hiring manager needs to know which claims can survive a follow-up question. Scout keeps the search history, original compensation and source URL alongside every brief. The same validated Pydantic object drives the dashboard, Markdown and JSON.

A LangGraph StateGraph separates decisions from work. The assessment node checks the request. If it is specific, planning starts immediately. A second route after each fetch checks the unique count against the target. The agent widens the title list and date window at most twice, keeping geography fixed. A weak sample stays visible.

The state keeps the original and revised request, unanswered questions, answers, approved plan, search attempts, deduplicated postings, warnings and final result. Each node returns only its changes. This makes it possible to explain a number without reconstructing a conversation from model messages.

## Where the user decides

“Engineer” could mean several professions. The graph calls interrupt before any job search. The server resumes the same checkpoint with Command and the original thread ID. If two replies leave the request vague, Scout stops before making a speculative search. Optional plan review lets the user correct titles, days or the target before fetching. A separate LangGraph Store remembers the currency only when requested. SQLite restores that preference after restart.

## Evidence and failure modes

In live mode the model selects bounded arguments for a LangChain tool for Ashby and optional Adzuna searches. LangGraph sends groups of twenty ads to parallel skill extraction workers. A reducer collects the results and restores source order. Code rejects unsupported mentions, merges aliases and calculates statistics. The model can select an evidenced finding for the summary and reorder supported skills. On malformed extraction, a dictionary can preserve partial results. Source errors appear in run notes. Adzuna returns snippets and provider salary estimates, which do not count as disclosed pay. The included replay uses captured listing fields and dictionary mentions so its results are reproducible without a model.

The San Francisco product-manager example has eleven listings, all from one company. Its pay distribution is precise for that sample and weak evidence for a citywide offer. Salary tiers can span multiple regions. The New York example has two employers, with twelve of sixteen ads from Ramp. Counts can reflect one employer’s wording. A mention can describe a partner team. Advertised demand alone cannot establish talent scarcity.

## Next steps

Expand employer coverage and measure the share of results contributed by the largest employer. Label a set of role and skill matches with recruiters to evaluate false positives. Calibrate the outlook against qualified applications and time to fill. Persistent checkpoints and authenticated sessions would support longer reviews across devices.
