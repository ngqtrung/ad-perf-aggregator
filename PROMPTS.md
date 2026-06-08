# PROMPTS.md

Development prompts.

Workflow: I drafted the approach first, used AI to review for gaps and edge cases, then implemented
the code locally and finished with tests and documentation.

---

## Prompt 1 — Problem intake

```
I drafted a chunked CSV aggregation approach for a Python CLI. Please review it for missing edge
cases, performance issues, and any cleaner implementation choices before I code it.
```

---

## Prompt 2 — Architecture decision

```
I was leaning toward stdlib csv.DictReader with chunked processing instead of pandas.
What tradeoffs or pitfalls should I watch for before I commit to that approach?
```

---

## Prompt 3 — Memory optimization

```
I plan to use a defaultdict of CampaignStats objects. What can I do to reduce per-object memory
overhead if there could be millions of unique campaign IDs?
```

*(→ Led to using `__slots__` on `CampaignStats`)*

---

## Prompt 4 — Test design

```
I already have the main processing flow in mind. Please sanity-check a pytest plan for CampaignStats,
parse_row edge cases, validate_header, process_file integration, sorting/filtering, and empty-file / >10 campaign cases.
```

---

## Prompt 5 — README benchmark section

```
I want to describe performance in the README without overstating it. What wording would you use
for a local benchmark command that reports processing time, peak RSS, and throughput?
```
