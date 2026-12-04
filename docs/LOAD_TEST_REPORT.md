# Load-Test Method & Benchmark Report

- **Run Timestamp (UTC):** `2026-12-04T05:47:45Z`
- **Target Environment:** `Docker Compose container (neurahack-water-command, python:3.11-slim, 1 worker, CPU-only)`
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
| `GET /api/v1/priorities` | 10 | 600 | 0.99 | **605.0** | 12.86 | 34.94 | 72.91 | 0 | 0.00% |
| `GET /api/v1/priorities` | 25 | 600 | 1.50 | **401.1** | 34.74 | 172.37 | 233.54 | 0 | 0.00% |
| `GET /api/v1/priorities` | 50 | 600 | 2.41 | **249.2** | 84.73 | 615.51 | 949.3 | 0 | 0.00% |
| `POST /api/v1/ingest/metrics` | 10 | 600 | 0.76 | **790.7** | 12.44 | 14.46 | 15.74 | 0 | 0.00% |
| `POST /api/v1/ingest/metrics` | 25 | 600 | 0.82 | **732.1** | 31.89 | 43.83 | 71.97 | 0 | 0.00% |
| `POST /api/v1/ingest/metrics` | 50 | 600 | 3.36 | **178.7** | 163.42 | 821.58 | 1334.41 | 0 | 0.00% |

## Observations & Bottlenecks

- **Read Path (`GET /api/v1/priorities`):** Sustained **249–605 RPS** with **0% error rate** (`max P95 = 615.5 ms` at concurrency 50) via `state_version`-keyed caching.
- **Write Path (`POST /api/v1/ingest/metrics`):** Sustained **179–791 RPS** with **0% error rate** (`max P95 = 821.6 ms` at concurrency 50) as SQLite WAL + runtime lock serializes concurrent validated writes.
- **Production Scaling Note:** For multi-replica horizontal scaling beyond a single utility control room, migrate SQLite WAL + in-process snapshot cache to PostgreSQL + Redis while keeping the identical API contract.
