# Documented failure

**Status: not yet generated.** This file is written by
`experiments/E3/E3_agent_strategies.ipynb` (section 7) from a failure that actually occurs in
the recorded execution traces (`experiments/E3/results/e3_traces.jsonl`). The experiments have not been run with Ollama yet,
so no failure has been observed and none is documented here. Nothing in this file is written by
hand.

When the E3 notebook runs, it picks the first observed failure in this order and fills the 11
required sections (case id, original input, expected output, actual output, nodes visited,
`graph.stream` trace and LLM call log, error, root cause, corrective mechanism, outcome,
remaining limitations):

1. a first report draft rejected by the evidence checker (retry loop used), with the same case
   without retry for comparison;
2. an LLM route rejected by the deterministic guard of the triage router;
3. any case that missed one of its expected criteria.

If none of these happens, the file says so instead of inventing a failure.
