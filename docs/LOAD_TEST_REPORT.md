# Load-Test Method & Benchmark Report

- **Run Timestamp (UTC):** `2026-12-04T05:59:06Z`
- **Target Environment:** `Docker Compose container (neurahack-water-command, python:3.11-slim, WAL+NORMAL, pre-serialized cache)`
- **Base URL:** `http://127.0.0.1:8000`
- **Host:** `Darwin arm64 (Python 3.12.13)`
- **Client:** `scripts/load_test.py` (`httpx.AsyncClient` with keep-alive pooling)

## Method

We benchmarked two critical production API paths at concurrencies **10**, **25**, and **50** (**600 requests** per cell = **3,600 total requests**):
1. `GET /api/v1/priorities` — full ranked DMA command queue served via `state_version`-keyed cache with 5-role fusion backing.
2. `POST /api/v1/ingest/metrics` — full JSON Schema Draft 2020-12 + referential DMA validation + SQLite WAL write (`source='loadtest'`, excluded from intelligence baseline and cleared on Reset).

## Results Summary

| Endpoint | Concurrency | Requests | Elapsed (s) | RPS | P50 (ms) | P95 (ms) | P99 (ms) | Errors | Error Rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `GET /api/v1/priorities` | 10 | 600 | 0.91 | **659.9** | 9.65 | 27.44 | 51.7 | 0 | 0.00% |
| `GET /api/v1/priorities` | 25 | 600 | 1.44 | **418.2** | 39.65 | 162.63 | 291.16 | 0 | 0.00% |
| `GET /api/v1/priorities` | 50 | 600 | 2.00 | **300.1** | 107.9 | 467.1 | 669.62 | 0 | 0.00% |
| `POST /api/v1/ingest/metrics` | 10 | 600 | 0.67 | **899.1** | 10.91 | 12.54 | 15.48 | 0 | 0.00% |
| `POST /api/v1/ingest/metrics` | 25 | 600 | 0.71 | **844.3** | 27.62 | 43.43 | 58.82 | 0 | 0.00% |
| `POST /api/v1/ingest/metrics` | 50 | 600 | 2.72 | **220.8** | 105.76 | 655.84 | 1157.75 | 0 | 0.00% |

## Observations & Bottlenecks

- **Read Path (`GET /api/v1/priorities`):** Sustained **300–660 RPS** with **0% error rate** (`max P95 = 467.1 ms` at concurrency 50) via `state_version`-keyed caching.
- **Write Path (`POST /api/v1/ingest/metrics`):** Sustained **221–899 RPS** with **0% error rate** (`max P95 = 655.8 ms` at concurrency 50) as SQLite WAL + runtime lock serializes concurrent validated writes.
- **Production Scaling Note:** For multi-replica horizontal scaling beyond a single utility control room, migrate SQLite WAL + in-process snapshot cache to PostgreSQL + Redis while keeping the identical API contract.
