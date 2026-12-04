# Load-Test Method & Benchmark Report

- **Run Timestamp (UTC):** `2026-12-04T04:51:00Z`
- **Target Environment:** `local uvicorn (1 worker, CPU-only; Docker not installed on dev host)`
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
| `GET /api/v1/priorities` | 10 | 600 | 0.86 | **693.9** | 8.37 | 20.92 | 27.18 | 0 | 0.00% |
| `GET /api/v1/priorities` | 25 | 600 | 1.14 | **527.3** | 31.68 | 120.86 | 164.2 | 0 | 0.00% |
| `GET /api/v1/priorities` | 50 | 600 | 1.05 | **573.8** | 57.86 | 243.72 | 345.34 | 0 | 0.00% |
| `POST /api/v1/ingest/metrics` | 10 | 600 | 0.92 | **649.6** | 11.4 | 26.88 | 53.69 | 0 | 0.00% |
| `POST /api/v1/ingest/metrics` | 25 | 600 | 1.55 | **386.8** | 49.45 | 154.87 | 214.04 | 0 | 0.00% |
| `POST /api/v1/ingest/metrics` | 50 | 600 | 1.48 | **404.4** | 79.38 | 332.85 | 541.15 | 0 | 0.00% |

## Observations & Bottlenecks

- **Read Path (`GET /api/v1/priorities`):** Sustained **527–694 RPS** with **0.00% error rate** across concurrencies 10–50 (`P50 = 8.4–57.9 ms`, `P95 = 20.9–243.7 ms`) thanks to `state_version`-keyed caching.
- **Write Path (`POST /api/v1/ingest/metrics`):** Sustained **387–650 RPS** with **0.00% error rate** across concurrencies 10–50 (`P50 = 11.4–79.4 ms`, `P95 = 26.9–332.9 ms`) as SQLite WAL + thread-safe runtime lock serializes concurrent validated writes cleanly.
- **Production Scaling Note:** For multi-replica horizontal scaling beyond a single utility control room, migrate SQLite WAL + in-process snapshot cache to PostgreSQL + Redis while keeping the identical API contract.
