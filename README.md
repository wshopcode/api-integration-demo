# API Integration Demo

> A Python integration layer syncing CRM contacts, companies, and deals into
> an internal PostgreSQL database -- incremental updates, an OAuth2 +
> rate-limited API client with exponential backoff, and full audit logging,
> replacing a weekly 4-hour manual CSV export/import that left the internal
> database up to a week stale.

![demo](docs/screenshots/demo.gif)

[![CI](https://github.com/wshopcode/api-integration-demo/actions/workflows/ci.yml/badge.svg)](https://github.com/wshopcode/api-integration-demo/actions/workflows/ci.yml)

> **About this project.** This is a portfolio project. It reproduces a
> real-world CRM-to-warehouse sync pattern, but no real CRM vendor, company,
> or record appears anywhere here. The "CRM" is [`mock_crm/`](mock_crm/), a
> small self-contained Flask app shipped in this repo that simulates a
> CRM's REST API -- OAuth2 auth, pagination, rate limiting, and soft
> deletes -- backed by [`Faker`](https://faker.readthedocs.io/)-seeded data
> with a fixed seed. Anyone can clone this repo and reproduce every result
> below with no external account, API key, or vendor dependency.

## The problem this solves

A sales team ran their day-to-day out of a cloud CRM. The operations team
needed that CRM's contact, company, and deal data in an internal PostgreSQL
database for reporting and workflows the CRM itself couldn't support. The
process in place was a weekly CSV export from the CRM and a manual import --
4 hours of someone's time every week, up to a week of lag on the data, and a
process that only one person on the team understood end to end. The goal was
a nightly automated sync keeping the internal database within a day's lag,
handling new records, updates, and deletions, with no manual intervention
once deployed.

## How it works

```mermaid
flowchart LR
    CRM[("mock_crm\n(stand-in CRM API)")] -->|"OAuth2 + paginate"| C["syncer.crm_client\n(rate limiter +\nbackoff)"]
    C --> M["syncer.mapper\n(field_mapping.json)"]
    M -->|"required field\nmissing"| RQ[("review_queue")]
    M -->|"mapped ok"| W["syncer.writer\n(upsert / soft-delete)"]
    W --> DB[("contacts /\ncompanies / deals")]
    W --> CL[("change_log")]
    S["syncer.sync"] -->|"reads/updates"| SS[("sync_state\n(per object type)")]
    S --> C
```

1. **CRM client** (`syncer/crm_client.py`) -- a thin wrapper around the mock
   CRM's REST API: OAuth2 client-credentials auth (tokens cached and
   refreshed before expiry), pagination, a client-side token-bucket rate
   limiter that proactively throttles as the configured limit approaches,
   and exponential backoff on 429s or transient network errors as the
   safety net beneath that.
2. **Incremental fetch** -- the client requests only records with a
   `lastModifiedDate` after the last successful sync for that object type
   (`syncer/state.py`). The very first run for an object type has no prior
   watermark, so it naturally performs a full sync with no separate code
   path.
3. **Field mapper** (`syncer/mapper.py`) -- [`config/field_mapping.json`](config/field_mapping.json)
   maps each CRM field to an internal DB column, a type coercion, and
   whether it's required. A field the CRM sends that isn't in the config --
   e.g. a new custom field a CRM admin just added -- is logged once as a
   warning and skipped, never breaking the sync. Field mapping changes are
   a config edit, not a code change.
4. **Validation** (`syncer/validator.py`) -- a record missing a required
   field (e.g. a blank email) is routed to `review_queue` instead of
   blocking the rest of the sync.
5. **Database writer** (`syncer/writer.py`) -- `INSERT ... ON CONFLICT DO
   UPDATE` handles new and updated records in a single statement. A CRM
   record flagged deleted is upserted with `is_deleted=True` and a
   `deleted_at` timestamp -- never physically removed.
6. **Sync state & audit log** (`syncer/state.py`, `syncer/db.py`) --
   `sync_state` tracks the last successful sync timestamp per object type
   for safe resumption; `sync_runs` records each run's outcome and counts;
   `change_log` records every individual upsert and soft-delete against its
   run.

## Quickstart

```bash
git clone <this-repo-url>
cd pythonProject-API-integration-demo
docker-compose up -d                               # PostgreSQL 14, empty
python -m venv .venv && .venv\Scripts\activate      # Windows (bash: source .venv/bin/activate)
pip install -r requirements.txt
cp .env.example .env                                # defaults already point at the docker-compose service

python -m syncer.cli init-db                        # create the internal tables
python -m mock_crm.app                               # in a separate terminal -- the stand-in CRM
python -m scripts.generate_crm_seed                  # seeds ~500 synthetic contacts/companies/deals

python -m syncer.cli sync --full                    # initial full sync
python -m syncer.cli sync                            # incremental -- only changed records
python -m syncer.cli review list                     # records flagged for manual review
python -m syncer.cli runs list                       # sync run history
```

## Example

```bash
python -m syncer.cli sync --full
# contacts: fetched=500 upserted=497 soft_deleted=0 flagged=3
# companies: fetched=62 upserted=62 soft_deleted=0 flagged=0
# deals: fetched=166 upserted=166 soft_deleted=0 flagged=0

python -m scripts.mutate_demo_data
# Updated 5 contacts.
# Injected an unmapped 'loyaltyTier' field on 2 contacts (schema-drift demo).
# Soft-deleted company company_1 (Rodriguez, Figueroa and Sanchez).
# Created new deal deal_167.
# Added 2 new contacts with a blank email (review-queue demo).
# Forced the next 3 CRM requests to return 429 (rate-limit/backoff demo).

python -m syncer.cli sync
# WARNING syncer.crm_client: Rate limited (429), retrying in 1.0s (attempt 1/5)
# WARNING syncer.crm_client: Rate limited (429), retrying in 2.0s (attempt 2/5)
# WARNING syncer.crm_client: Rate limited (429), retrying in 4.0s (attempt 3/5)
# WARNING syncer.mapper: Unmapped contacts field 'loyaltyTier' -- add it to config/field_mapping.json ...
# contacts: fetched=9 upserted=7 soft_deleted=0 flagged=2
# companies: fetched=1 upserted=0 soft_deleted=1 flagged=0
# deals: fetched=1 upserted=1 soft_deleted=0 flagged=0
```

Only 9 contacts, 1 company, and 1 deal were fetched on the incremental run --
out of 500+62+166 total records -- because the client asked for records
modified since the last successful sync, not the whole dataset.

## Key features

- **Incremental sync**: fetches only records changed since the last
  successful run per object type (`syncer/state.py`), with the watermark
  advanced to the run's *start* time rather than the max record timestamp
  seen -- so a record modified mid-run is re-fetched next time instead of
  silently skipped.
- **Token-bucket rate limiting + exponential backoff**: proactive
  client-side throttling (`syncer/crm_client.py`'s `TokenBucket`) keeps the
  sync within the CRM's request budget in the common case; server-side 429s
  are retried with exponential backoff as the fallback.
- **JSON field-mapping config**: [`config/field_mapping.json`](config/field_mapping.json)
  -- no code changes needed for CRM field additions or renames.
- **Soft deletes**: a CRM-flagged deletion sets `is_deleted`/`deleted_at`
  in the internal DB; the row is never physically removed.
- **Sync state table**: `sync_state` tracks the last successful sync
  timestamp per object type for safe resumption; `sync_runs` records every
  run's outcome and counts, queryable via `syncer.cli runs list`.
- **Full audit log**: every upserted and soft-deleted record is logged in
  `change_log` with its `sync_run_id`.
- **Manual review queue**: incomplete records (e.g. blank email) are
  flagged in `review_queue` instead of blocking the sync, resolved via
  `syncer.cli review resolve <id>`.

## Testing & CI

```bash
docker-compose up -d
pip install -r requirements.txt
pytest -v
```

`tests/unit/` needs no database or network: field-mapping coercion and
unmapped-field handling, required-field validation, the rate limiter's
rolling-window math, and the CRM client's pagination/retry logic (mocked
HTTP responses). `tests/integration/` spins up the mock CRM in a background
thread (`werkzeug.serving.make_server`, see `tests/integration/conftest.py`)
against a live Postgres container, covering a full sync, an incremental
sync that only picks up real changes, a soft delete landing correctly, an
unmapped field not breaking the sync, and a forced 429 actually recovering
via backoff. GitHub Actions (`.github/workflows/ci.yml`) runs the same suite
against a `postgres:14` service container on every push.

## Data

The mock CRM's data is entirely synthetic, generated by
[`mock_crm/seed.py`](mock_crm/seed.py) (`Faker`, fixed seed 42) and loaded
via [`scripts/generate_crm_seed.py`](scripts/generate_crm_seed.py). The
default demo size is 500 contacts (~62 companies, ~166 deals), with 3 seeded
contacts missing an email to demonstrate the review queue.
`scripts/generate_crm_seed.py --large` scales the same generator to 40,000
contacts for the [Performance](#performance) benchmark below. Contact emails
are built from name + row index rather than a "guess a real address"
provider, since Faker's unique-email pool runs out long before 40,000 rows.

## Project structure

```
mock_crm/                 stand-in CRM: Flask app, in-memory store, rate limiter, Faker seed data
syncer/                   the deliverable: crm_client, mapper, validator, writer, sync, state, db, cli
config/field_mapping.json per-object-type CRM field -> DB column map, types, required flags
scripts/                  CRM seed generator, demo data mutator, benchmark, demo script
tests/unit/                mapper, validator, rate limiter, CRM client -- no DB or network
tests/integration/         full sync cycle against the mock CRM + a live Postgres container
docs/                      screenshots + the demo GIF
```

## Challenges & solutions

**Rate limiting.** The CRM enforces a 1,000 requests/minute cap; a 40,000
contact initial sync needs careful batching to avoid tripping it.
`syncer/crm_client.py`'s `TokenBucket` tracks a rolling per-minute request
count and pauses before the request that would exceed the limit, keeping the
sync well within bounds without unnecessary slowdowns. Exponential backoff
on an actual 429 is the fallback for whatever the proactive limiter doesn't
catch -- demonstrated in this repo by `scripts/mutate_demo_data.py` forcing
the mock CRM to return 429 on demand, since waiting for real traffic to hit
1,000 req/min isn't practical for a repeatable demo.

**Schema drift.** A CRM admin adds a new custom field mid-integration.
Because the field mapping lives in `config/field_mapping.json` and unknown
fields are silently skipped with a one-time warning log entry
(`syncer/mapper.py`), schema drift doesn't break the sync -- it just means
the new field isn't synced yet, until someone adds it to the config.

**Data inconsistency on the first full sync.** Some CRM contacts have a
blank email. Rather than failing the sync on these, `syncer/validator.py`
flags incomplete records to `review_queue` without blocking the rest of the
run -- resolved later via `syncer.cli review resolve <id>` once fixed
upstream and re-synced.

**Advancing the sync watermark correctly.** The obvious approach -- set
`sync_state.last_synced_at` to the max `lastModifiedDate` among fetched
records -- has a gap: a record modified *while* a run is still paginating
could land with a timestamp the run's window doesn't cover, and then never
get picked up again. `syncer/state.py` instead advances the watermark to the
run's *start* time. A record touched mid-run gets re-fetched (and safely
re-upserted, since upserts are idempotent) on the next run rather than
silently skipped -- a small design detail worth getting right up front,
since it doesn't manifest as a bug until a record's modification happens to
land in exactly the wrong window, which is hard to catch by inspection
alone.

**Row-by-row DB writes, not the API, are the bottleneck at scale.** The
40,000-contact benchmark made only 584 HTTP requests total against the mock
CRM (23.4/min against a 1,000/min limit) -- the proactive rate limiter
never had to slow anything down. All ~25 minutes of wall time went into
Postgres: one upsert plus one `change_log` insert per record, at a
near-constant ~39 records/second regardless of object type. Kept row-by-row
on purpose, since it's what makes each `change_log` entry an independently
auditable unit -- see [Performance](#performance).

## Lessons learned

**Decide the incremental sync design before writing the first line of
code.** The key question -- how does the API signal that a record
changed? -- determines whether incremental sync is feasible at all and
what it looks like. Retrofitting it onto a full-sync implementation later
is significantly harder than building it in from the start.

**Soft deletes are almost always the right choice for a sync integration.**
Hard-deleting a record when the source system flags it deleted is
irreversible and loses history. Soft deletes are reversible, preserve the
historical record, and let downstream queries decide whether to include
deleted rows at all.

## Performance

Numbers from an actual run of [`scripts/benchmark.py`](scripts/benchmark.py)
against a `--large`-seeded mock CRM (40,000 contacts, 5,000 companies, 13,333
deals, generated by [`scripts/generate_crm_seed.py --large`](scripts/generate_crm_seed.py))
on this machine's local Postgres container -- not a claim, a reproducible
result:

| Object type | Records | Time | Rate |
|---|---|---|---|
| Contacts | 40,000 | 1033.2s (~17.2 min) | 38.7 records/s |
| Companies | 5,000 | 125.0s (~2.1 min) | 40.0 records/s |
| Deals | 13,333 | 339.8s (~5.7 min) | 39.2 records/s |
| **Total** | **58,333** | **1497.9s (~25.0 min)** | **~38.9 records/s** |

Only **584 actual HTTP requests** were made against the mock CRM's
rate-limited API for that entire sync -- an actual rate of 23.4
requests/minute against a configured limit of 1,000/minute. At 100 records
per page, 58,333 records need only ~584 page fetches, so the token-bucket
rate limiter never had to throttle a single request. The bottleneck at this
scale isn't the API layer at all -- it's the internal database writer,
which upserts and audit-logs one record at a time (a discrete `change_log`
row per change, on purpose -- see [Challenges & solutions](#challenges--solutions))
at a near-identical ~39 records/second across all three object types,
regardless of the CRM's own throughput.

Reproduce it: `python -m scripts.generate_crm_seed --large` against a
running `python -m mock_crm.app`, then `python -m scripts.benchmark`
(writes `benchmark_results.json`).

## License

MIT -- see [LICENSE](LICENSE).
