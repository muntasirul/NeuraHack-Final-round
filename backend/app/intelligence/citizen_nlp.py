from __future__ import annotations

import json
import math
import re
import sqlite3
import time
import unicodedata
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.intelligence.base import (
    RoleOutput,
    clip01,
    haversine_m,
    hours_between,
    minutes_between,
    parse_utc,
)
from app.intelligence.intent_model import (
    predict_intent_distribution,
    predict_intent_proba,
)

_BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_WHITESPACE_RE = re.compile(r"\s+")
_WORD_RE = re.compile(r"[a-z0-9]+")

_BANGLISH_WORDS = frozenset(
    {
        "pani",
        "paani",
        "nai",
        "nei",
        "kom",
        "chap",
        "matro",
        "jol",
        "khub",
        "ekdom",
        "pura",
        "raat",
        "shokal",
        "bikel",
        "kono",
        "ashche",
        "ashe",
        "ashena",
        "thake",
        "lagse",
        "hocche",
    }
)
_BANGLISH_PHRASES = (
    "ase na",
    "ashe na",
    "pani kom",
    "pani nei",
    "pani nai",
    "chap kom",
)

_INTENT_PATTERNS: dict[str, tuple[str, ...]] = {
    "no_water": (
        "পানি নেই",
        "পানি নাই",
        "পানি আসে না",
        "পানি আসছেনা",
        "no water",
        "line dry",
        "dry line",
        "pani nei",
        "pani nai",
        "pani ase na",
        "pani ashena",
        "water gone",
        "no supply",
    ),
    "low_pressure": (
        "চাপ খুব কম",
        "চাপ একদম কম",
        "চাপ কম",
        "কম চাপ",
        "পানির চাপ কম",
        "low pressure",
        "pani kom",
        "chap kom",
        "trickle",
        "weak flow",
        "slow flow",
    ),
    "leak_burst": (
        "পাইপ ফাটা",
        "পাইপ লিক",
        "লিক",
        "পানি বের",
        "leak",
        "burst",
        "broken pipe",
        "pipe broken",
        "overflow",
        "wasting water",
    ),
    "waterlogging": (
        "জলাবদ্ধতা",
        "পানি জমে",
        "waterlogging",
        "water logging",
        "flooded",
    ),
}

_NEGATED_WATERLOGGING = (
    "জলাবদ্ধতা না",
    "জলাবদ্ধতা নয়",
    "জলাবদ্ধতা নেই",
    "not waterlogging",
    "no waterlogging",
    "not flooded",
)

_MIRPUR_SPECIFIC_RE = re.compile(
    r"(?:mirpur|মিরপুর)[\s\-]*(?:10|12|11|14|1|2|6|7|pallabi|পল্লবী|block)",
    re.IGNORECASE,
)


def normalize_for_nlp(text: str) -> str:
    """Apply Unicode NFC, translate Bangla digits to ASCII, lowercase, and collapse spaces."""
    nfc = unicodedata.normalize("NFC", text)
    ascii_digits = nfc.translate(_BANGLA_DIGITS)
    return _WHITESPACE_RE.sub(" ", ascii_digits).strip().lower()


def detect_language(text: str) -> str:
    """Detect script/language independently of noisy source tags: bn, banglish, or en."""
    alpha_chars = [ch for ch in text if ch.isalpha()]
    if not alpha_chars:
        return "en"
    bn_chars = sum(1 for ch in alpha_chars if 0x0980 <= ord(ch) <= 0x09FF)
    if bn_chars / len(alpha_chars) > 0.30:
        return "bn"

    norm = normalize_for_nlp(text)
    for phrase in _BANGLISH_PHRASES:
        if phrase in norm:
            return "banglish"

    tokens = set(_WORD_RE.findall(norm))
    if tokens.intersection(_BANGLISH_WORDS):
        return "banglish"
    return "en"


def extract_intents(norm_text: str) -> list[str]:
    """Extract normalized cross-language incident intents via lexicon + trained ML classifier + negation."""
    intents: list[str] = []
    for intent, phrases in _INTENT_PATTERNS.items():
        if any(p in norm_text for p in phrases):
            intents.append(intent)

    if not intents:
        ml_intent, ml_prob = predict_intent_proba(norm_text)
        if ml_intent != "general" and ml_prob >= 0.38:
            intents.append(ml_intent)

    if "waterlogging" in intents and any(neg in norm_text for neg in _NEGATED_WATERLOGGING):
        intents.remove("waterlogging")

    if not intents:
        intents.append("general")
    return sorted(intents)


def _point_in_ring(lon: float, lat: float, ring: list[list[float]]) -> bool:
    """Ray-casting point-in-polygon check for GeoJSON [lon, lat] linear ring."""
    inside = False
    n = len(ring)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = float(ring[i][0]), float(ring[i][1])
        xj, yj = float(ring[j][0]), float(ring[j][1])
        intersects = ((yi > lat) != (yj > lat)) and (
            lon < (xj - xi) * (lat - yi) / ((yj - yi) + 1e-12) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


def _point_in_geometry(lon: float, lat: float, geometry: dict[str, Any]) -> bool:
    gtype = geometry.get("type")
    coords = geometry.get("coordinates") or []
    if gtype == "Polygon" and coords:
        return _point_in_ring(lon, lat, coords[0])
    if gtype == "MultiPolygon":
        return any(_point_in_ring(lon, lat, poly[0]) for poly in coords if poly)
    return False


def _load_geo_context(conn: sqlite3.Connection) -> dict[str, Any]:
    dmas = conn.execute(
        "SELECT dma_id, name, centroid_lat, centroid_lon FROM dma_master ORDER BY dma_id"
    ).fetchall()
    known_dmas = {str(r["dma_id"]) for r in dmas}
    centroids = {
        str(r["dma_id"]): (float(r["centroid_lat"]), float(r["centroid_lon"]))
        for r in dmas
    }

    gaz_rows = conn.execute(
        "SELECT landmark_id, landmark, aliases, dma_id, lat, lon FROM landmark_gazetteer"
    ).fetchall()
    gazetteer: list[dict[str, Any]] = []
    for r in gaz_rows:
        aliases = [normalize_for_nlp(a) for a in json.loads(str(r["aliases"]))]
        norm_lm = normalize_for_nlp(str(r["landmark"]))
        if norm_lm and norm_lm not in aliases:
            aliases.append(norm_lm)
        gazetteer.append(
            {
                "landmark_id": str(r["landmark_id"]),
                "landmark": str(r["landmark"]),
                "aliases": aliases,
                "dma_id": str(r["dma_id"]),
            }
        )

    bound_rows = conn.execute(
        "SELECT dma_id, geometry, is_synthetic FROM dma_boundaries"
    ).fetchall()
    boundaries: list[dict[str, Any]] = []
    for r in bound_rows:
        boundaries.append(
            {
                "dma_id": str(r["dma_id"]),
                "geometry": json.loads(str(r["geometry"])),
                "is_synthetic": bool(r["is_synthetic"]),
            }
        )

    return {
        "known_dmas": known_dmas,
        "centroids": centroids,
        "gazetteer": gazetteer,
        "boundaries": boundaries,
    }


def resolve_report_location(
    geo_ctx: dict[str, Any],
    text: str,
    landmark: str | None = None,
    dma_id_hint: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
) -> dict[str, Any]:
    """Resolve a citizen report to a DMA using hint, gazetteer, polygon, or centroid."""
    known_dmas: set[str] = geo_ctx["known_dmas"]

    # 1. Valid explicit DMA hint.
    if dma_id_hint and dma_id_hint in known_dmas:
        return {
            "resolved_dma_id": dma_id_hint,
            "geo_confidence": 0.95,
            "resolution_method": "dma_id_hint",
            "needs_review": False,
            "matched_alias": None,
        }

    combined = normalize_for_nlp(f"{landmark or ''} {text}")

    # 2. Check ambiguous bare 'Mirpur' / 'মিরপুর' without a sector/sub-area specifier.
    has_mirpur = ("mirpur" in combined) or ("মিরপুর" in combined)
    if has_mirpur and not _MIRPUR_SPECIFIC_RE.search(combined) and "pallabi" not in combined and "পল্লবী" not in combined:
        return {
            "resolved_dma_id": None,
            "geo_confidence": 0.40,
            "resolution_method": "ambiguous_area",
            "needs_review": True,
            "matched_alias": "mirpur",
        }

    # 3. Gazetteer alias substring match (longest alias wins; multi-DMA match -> ambiguous).
    matches: list[tuple[int, str, str]] = []
    for entry in geo_ctx["gazetteer"]:
        best_for_entry: tuple[int, str] | None = None
        for alias in entry["aliases"]:
            if alias and alias in combined:
                if best_for_entry is None or len(alias) > best_for_entry[0]:
                    best_for_entry = (len(alias), alias)
        if best_for_entry is not None:
            matches.append((best_for_entry[0], entry["dma_id"], best_for_entry[1]))

    if matches:
        matched_dmas = {m[1] for m in matches}
        if len(matched_dmas) > 1:
            return {
                "resolved_dma_id": None,
                "geo_confidence": 0.40,
                "resolution_method": "ambiguous_gazetteer",
                "needs_review": True,
                "matched_alias": ",".join(sorted({m[2] for m in matches})),
            }
        matches.sort(key=lambda x: x[0], reverse=True)
        _, dma_id, alias = matches[0]
        return {
            "resolved_dma_id": dma_id,
            "geo_confidence": 0.85,
            "resolution_method": "gazetteer_alias",
            "needs_review": False,
            "matched_alias": alias,
        }

    # 4. Point-in-polygon (real geometry first, then synthetic geometry).
    if lat is not None and lon is not None:
        for is_syn, conf, method in (
            (False, 0.80, "point_in_polygon_real"),
            (True, 0.60, "point_in_polygon_synthetic"),
        ):
            for b in geo_ctx["boundaries"]:
                if b["is_synthetic"] != is_syn:
                    continue
                if _point_in_geometry(float(lon), float(lat), b["geometry"]):
                    return {
                        "resolved_dma_id": b["dma_id"],
                        "geo_confidence": conf,
                        "resolution_method": method,
                        "needs_review": False,
                        "matched_alias": None,
                    }

        # 5. Nearest centroid <= 1.5 km.
        best_dma: str | None = None
        best_dist = float("inf")
        for dma_id, (clat, clon) in geo_ctx["centroids"].items():
            dist = haversine_m(float(lat), float(lon), clat, clon)
            if dist < best_dist:
                best_dist = dist
                best_dma = dma_id
        if best_dma is not None and best_dist <= 1500.0:
            return {
                "resolved_dma_id": best_dma,
                "geo_confidence": 0.50,
                "resolution_method": "nearest_centroid",
                "needs_review": False,
                "matched_alias": None,
            }

    # 6. Unresolved.
    return {
        "resolved_dma_id": None,
        "geo_confidence": 0.25,
        "resolution_method": "unresolved",
        "needs_review": True,
        "matched_alias": None,
    }


def resolve_single_text(
    conn: sqlite3.Connection,
    text: str,
    landmark: str | None = None,
    dma_id_hint: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
) -> dict[str, Any]:
    """Convenience helper to test language, intent, and location resolution on a single report."""
    geo_ctx = _load_geo_context(conn)
    norm = normalize_for_nlp(text)
    res = resolve_report_location(
        geo_ctx,
        text=text,
        landmark=landmark,
        dma_id_hint=dma_id_hint,
        lat=lat,
        lon=lon,
    )
    res["detected_language"] = detect_language(text)
    res["intents"] = extract_intents(norm)
    return res


class _UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def analyze_reports(
    conn: sqlite3.Connection,
    as_of: str,
    lookback_hours: float = 72.0,
) -> dict[str, Any]:
    """Process all citizen reports up to `as_of`: detect language, resolve DMA, dedup, cluster."""
    as_of_dt = parse_utc(as_of)
    geo_ctx = _load_geo_context(conn)

    # Track latest leak_repaired closure timestamp per DMA so pre-repair complaints are resolved.
    latest_repair_by_dma: dict[str, str] = {}
    for wr in conn.execute(
        "SELECT dma_id, closed_at FROM work_orders WHERE status = 'closed' AND resolution_code = 'leak_repaired' AND closed_at IS NOT NULL"
    ).fetchall():
        c_ts = str(wr["closed_at"])
        if parse_utc(c_ts) <= as_of_dt:
            d_id = str(wr["dma_id"])
            prev = latest_repair_by_dma.get(d_id)
            if prev is None or parse_utc(c_ts) > parse_utc(prev):
                latest_repair_by_dma[d_id] = c_ts

    raw_rows = conn.execute(
        "SELECT * FROM citizen_reports ORDER BY ts ASC, report_id ASC"
    ).fetchall()

    processed: list[dict[str, Any]] = []
    for r in raw_rows:
        ts = str(r["ts"])
        if parse_utc(ts) > as_of_dt:
            continue
        age_h = hours_between(ts, as_of)
        if age_h > lookback_hours:
            continue

        text = str(r["text"])
        norm_text = normalize_for_nlp(text)
        detected_lang = detect_language(text)
        source_tag = str(r["language_tag"])
        intents = extract_intents(norm_text)
        ml_intent, ml_intent_prob = predict_intent_proba(norm_text)
        loc = resolve_report_location(
            geo_ctx,
            text=text,
            landmark=r["landmark"],
            dma_id_hint=r["dma_id_hint"],
            lat=r["lat"],
            lon=r["lon"],
        )
        res_dma = loc["resolved_dma_id"]
        if res_dma and res_dma in latest_repair_by_dma:
            if parse_utc(ts) < parse_utc(latest_repair_by_dma[res_dma]):
                continue

        processed.append(
            {
                "report_id": str(r["report_id"]),
                "ts": ts,
                "age_hours": round(age_h, 2),
                "channel": str(r["channel"]),
                "text": text,
                "norm_text": norm_text,
                "language_tag": source_tag,
                "detected_language": detected_lang,
                "tag_mismatch": detected_lang != source_tag,
                "intents": intents,
                "ml_intent": ml_intent,
                "ml_intent_confidence": round(ml_intent_prob, 3),
                "landmark": r["landmark"],
                "norm_landmark": normalize_for_nlp(str(r["landmark"])) if r["landmark"] else "",
                "dma_id_hint": r["dma_id_hint"],
                "lat": float(r["lat"]) if r["lat"] is not None else None,
                "lon": float(r["lon"]) if r["lon"] is not None else None,
                "duplicate_of": r["duplicate_of"],
                **loc,
            }
        )

    n = len(processed)
    uf = _UnionFind(n)
    idx_by_id = {rec["report_id"]: i for i, rec in enumerate(processed)}

    # 1. Explicit duplicate_of links.
    for i, rec in enumerate(processed):
        dup = rec["duplicate_of"]
        if dup and dup in idx_by_id:
            uf.union(i, idx_by_id[dup])

    # 2. Pairwise TF-IDF char(3-5) cosine >= 0.60 OR (intent set + landmark match) within 60 min in same DMA.
    sim_matrix = None
    if n >= 2:
        try:
            vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1)
            tfidf = vec.fit_transform([rec["norm_text"] for rec in processed])
            sim_matrix = cosine_similarity(tfidf)
        except ValueError:
            sim_matrix = None

    for i in range(n):
        ri = processed[i]
        if ri["resolved_dma_id"] is None:
            continue
        for j in range(i + 1, n):
            rj = processed[j]
            if ri["resolved_dma_id"] != rj["resolved_dma_id"]:
                continue
            dt_min = abs(minutes_between(ri["ts"], rj["ts"]))
            if dt_min > 60.0:
                continue

            text_sim = float(sim_matrix[i, j]) if sim_matrix is not None else 0.0
            same_intent_and_lm = (
                ri["intents"] == rj["intents"]
                and ri["intents"] != ["general"]
                and (
                    (ri["norm_landmark"] and ri["norm_landmark"] == rj["norm_landmark"])
                    or (not ri["norm_landmark"] and not rj["norm_landmark"])
                )
            )
            if text_sim >= 0.60 or same_intent_and_lm:
                uf.union(i, j)

    # Group into clusters.
    groups: dict[int, list[dict[str, Any]]] = {}
    for i, rec in enumerate(processed):
        root = uf.find(i)
        groups.setdefault(root, []).append(rec)

    clusters: list[dict[str, Any]] = []
    for cid, members in enumerate(groups.values(), start=1):
        members.sort(key=lambda m: (m["ts"], m["report_id"]))
        # Pick resolved DMA from members (majority / first non-None).
        dma_votes = [m["resolved_dma_id"] for m in members if m["resolved_dma_id"]]
        cluster_dma = dma_votes[0] if dma_votes else None
        lats = [m["lat"] for m in members if m["lat"] is not None]
        lons = [m["lon"] for m in members if m["lon"] is not None]
        intents = sorted({intent for m in members for intent in m["intents"]})
        channels = [m["channel"] for m in members]
        mean_geo_conf = sum(m["geo_confidence"] for m in members) / len(members)
        latest_ts = members[-1]["ts"]
        earliest_ts = members[0]["ts"]

        clusters.append(
            {
                "cluster_id": f"CL-{cid:03d}",
                "dma_id": cluster_dma,
                "report_ids": [m["report_id"] for m in members],
                "raw_count": len(members),
                "earliest_ts": earliest_ts,
                "latest_ts": latest_ts,
                "age_hours": round(hours_between(latest_ts, as_of), 2),
                "intents": intents,
                "landmark": next((m["landmark"] for m in members if m["landmark"]), None),
                "channels": channels,
                "social_count": sum(1 for c in channels if c == "social"),
                "mean_geo_confidence": round(mean_geo_conf, 3),
                "needs_review": any(m["needs_review"] for m in members),
                "lat": round(sum(lats) / len(lats), 6) if lats else None,
                "lon": round(sum(lons) / len(lons), 6) if lons else None,
                "sample_text": members[0]["text"],
            }
        )

    return {
        "as_of": as_of,
        "reports": processed,
        "clusters": clusters,
    }


def _count_incidents(dma_clusters: list[dict[str, Any]], window_hours: float = 6.0) -> int:
    """Merge clusters in the same DMA occurring within `window_hours` into incidents."""
    if not dma_clusters:
        return 0
    ordered = sorted(dma_clusters, key=lambda c: c["earliest_ts"])
    incidents = 1
    anchor_ts = ordered[0]["latest_ts"]
    for cl in ordered[1:]:
        if abs(hours_between(anchor_ts, cl["earliest_ts"])) <= window_hours:
            if parse_utc(cl["latest_ts"]) > parse_utc(anchor_ts):
                anchor_ts = cl["latest_ts"]
        else:
            incidents += 1
            anchor_ts = cl["latest_ts"]
    return incidents


def run_citizen_nlp(
    conn: sqlite3.Connection,
    as_of: str,
) -> dict[str, RoleOutput]:
    """Role 3: Multilingual citizen report NLP, dedup, landmark->DMA resolver."""
    t0 = time.perf_counter()
    dma_ids = [
        str(r["dma_id"])
        for r in conn.execute("SELECT dma_id FROM dma_master ORDER BY dma_id").fetchall()
    ]
    analysis = analyze_reports(conn, as_of, lookback_hours=72.0)
    clusters_by_dma: dict[str, list[dict[str, Any]]] = {d: [] for d in dma_ids}
    reports_by_dma: dict[str, list[dict[str, Any]]] = {d: [] for d in dma_ids}

    for cl in analysis["clusters"]:
        if cl["dma_id"] in clusters_by_dma:
            clusters_by_dma[cl["dma_id"]].append(cl)
    for rep in analysis["reports"]:
        if rep["resolved_dma_id"] in reports_by_dma:
            reports_by_dma[rep["resolved_dma_id"]].append(rep)

    outputs: dict[str, RoleOutput] = {}
    per_dma_ms = (time.perf_counter() - t0) * 1000.0 / max(len(dma_ids), 1)

    for dma_id in dma_ids:
        dma_clusters = clusters_by_dma[dma_id]
        dma_reports = reports_by_dma[dma_id]

        raw_count = len(dma_reports)
        unique_cluster_count = len(dma_clusters)
        incident_count = _count_incidents(dma_clusters, window_hours=6.0)
        recent_6h_raw = sum(1 for r in dma_reports if r["age_hours"] <= 6.0)
        recent_6h_unique = sum(1 for c in dma_clusters if c["age_hours"] <= 6.0)
        social_count = sum(1 for r in dma_reports if r["channel"] == "social")
        social_share = (social_count / raw_count) if raw_count > 0 else 0.0
        tag_mismatches = sum(1 for r in dma_reports if r["tag_mismatch"])

        if unique_cluster_count > 0:
            effective_count = unique_cluster_count + 0.5 * math.log1p(
                max(0, raw_count - unique_cluster_count)
            )
            mean_geo_conf = sum(r["geo_confidence"] for r in dma_reports) / raw_count
            decay_sum = sum(
                2.0 ** (-max(0.0, float(c["age_hours"])) / 6.0) for c in dma_clusters
            )
            decayed_effective = decay_sum * (effective_count / unique_cluster_count)
            score = clip01((decayed_effective / 5.0) * mean_geo_conf)
            confidence = clip01(0.55 + 0.40 * mean_geo_conf)
        else:
            effective_count = 0.0
            mean_geo_conf = 0.0
            decayed_effective = 0.0
            score = 0.0
            confidence = 0.84

        viral_amplification = bool(
            social_share > 0.70 and raw_count > unique_cluster_count and raw_count >= 3
        )
        if viral_amplification:
            confidence = clip01(confidence * 0.80)

        flags: list[str] = []
        if viral_amplification:
            flags.append("viral_amplification")
        if tag_mismatches > 0:
            flags.append("language_tag_mismatch")
        if any(r["needs_review"] for r in dma_reports):
            flags.append("geo_needs_review")

        # Cluster centroid if coordinates exist.
        lats = [c["lat"] for c in dma_clusters if c["lat"] is not None]
        lons = [c["lon"] for c in dma_clusters if c["lon"] is not None]
        cluster_centroid = (
            {"lat": round(sum(lats) / len(lats), 6), "lon": round(sum(lons) / len(lons), 6)}
            if lats and lons
            else None
        )

        evidence: list[dict[str, Any]] = []
        if raw_count > 0:
            evidence.append(
                {
                    "text": (
                        f"{raw_count} citizen report(s) ({recent_6h_raw} in last 6h) deduplicated to "
                        f"{unique_cluster_count} unique cluster(s) / {incident_count} incident(s)"
                    ),
                    "field": "citizen_nlp.features.unique_cluster_count",
                    "value": unique_cluster_count,
                }
            )
        if viral_amplification:
            evidence.append(
                {
                    "text": (
                        f"Social amplification detected ({int(round(social_share * 100))}% social channel; "
                        f"effective count dampened from {raw_count} to {effective_count:.1f})"
                    ),
                    "field": "citizen_nlp.features.viral_amplification",
                    "value": True,
                }
            )

        features: dict[str, Any] = {
            "raw_count": raw_count,
            "unique_cluster_count": unique_cluster_count,
            "incident_count": incident_count,
            "recent_6h_raw": recent_6h_raw,
            "recent_6h_unique": recent_6h_unique,
            "effective_count": round(effective_count, 3),
            "decayed_effective_count": round(decayed_effective, 3),
            "social_share": round(social_share, 3),
            "viral_amplification": viral_amplification,
            "mean_geo_confidence": round(mean_geo_conf, 3),
            "tag_mismatches": tag_mismatches,
            "detected_languages": sorted({r["detected_language"] for r in dma_reports}),
            "intents": sorted({it for c in dma_clusters for it in c["intents"]}),
            "cluster_centroid": cluster_centroid,
            "clusters": dma_clusters,
        }

        outputs[dma_id] = RoleOutput(
            role="citizen_nlp",
            dma_id=dma_id,
            score=score,
            confidence=confidence,
            status="ok",
            latency_ms=per_dma_ms,
            features=features,
            evidence=evidence,
            flags=flags,
        )

    return outputs


def preview_report_nlp(
    conn: sqlite3.Connection,
    text: str,
    landmark: str | None = None,
    dma_id_hint: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
) -> dict[str, Any]:
    """Run live read-only bilingual NLP + geo resolution preview on a custom citizen report."""
    t0 = time.perf_counter()
    norm = normalize_for_nlp(text)
    lang = detect_language(text)
    intents = extract_intents(norm)
    probs = predict_intent_distribution(text)
    negated_waterlogging = any(neg in norm for neg in _NEGATED_WATERLOGGING)
    geo_ctx = _load_geo_context(conn)
    loc = resolve_report_location(
        geo_ctx,
        text=text,
        landmark=landmark,
        dma_id_hint=dma_id_hint,
        lat=lat,
        lon=lon,
    )
    return {
        "raw_text": text,
        "normalized_text": norm,
        "detected_language": lang,
        "intents": intents,
        "negated_waterlogging": negated_waterlogging,
        "calibrated_probabilities": probs,
        "location": loc,
        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
