from __future__ import annotations

from pathlib import Path
from typing import Any

from app.ingest.normalize import (
    FIREWALL_FIELDS,
    coerce_null,
    normalize_text,
    parse_flags,
    parse_ts_strict,
)
from app.ingest.schemas import EntitySchema, get_entity_schema


def _map_schema_error(err: Any) -> tuple[str, str]:
    path_parts = list(err.path)
    field = str(path_parts[0]) if path_parts else "_row"
    validator = str(err.validator)

    if validator == "required":
        return field, f"missing_required:{field}"
    if validator == "minimum":
        return field, f"below_minimum:{field}"
    if validator == "enum":
        return field, f"invalid_enum:{field}"
    if validator == "pattern":
        return field, f"invalid_pattern:{field}"
    return field, f"schema:{field}:{validator}"


def validate_row(
    entity: str,
    raw: dict[str, Any],
    known_dmas: set[str] | frozenset[str] | None = None,
    schemas_dir: Path | None = None,
) -> tuple[dict[str, Any] | None, list[str], list[str]]:
    """Validate and normalize one incoming record against its JSON schema and domain rules."""
    schema: EntitySchema = get_entity_schema(entity, schemas_dir=schemas_dir)
    reasons: list[str] = []
    warnings: list[str] = []
    failed_fields: set[str] = set()

    # Step 1: strip whitespace and coerce null tokens on all fields.
    coerced: dict[str, Any] = {}
    for key, val in raw.items():
        if key is None:
            continue
        coerced[key] = coerce_null(val)

    # Step 2: check required fields.
    for req_field in schema.required:
        if coerced.get(req_field) is None:
            reasons.append(f"missing_required:{req_field}")
            failed_fields.add(req_field)

    # Step 3-5: type, timestamp, and flag coercion for declared fields.
    for fname, spec in schema.fields.items():
        if fname in failed_fields:
            continue
        val = coerced.get(fname)
        if val is None:
            continue

        if fname == "data_quality_flags":
            try:
                coerced[fname] = parse_flags(val)
            except ValueError:
                reasons.append("invalid_flags:data_quality_flags")
                failed_fields.add(fname)
            continue

        if spec.is_datetime:
            try:
                coerced[fname] = parse_ts_strict(val)
            except ValueError:
                reasons.append(f"invalid_timestamp:{fname}")
                failed_fields.add(fname)
            continue

        if spec.primary_type == "number":
            if isinstance(val, bool):
                reasons.append(f"invalid_number:{fname}")
                failed_fields.add(fname)
            elif not isinstance(val, (int, float)):
                try:
                    coerced[fname] = float(val)
                except (TypeError, ValueError):
                    reasons.append(f"invalid_number:{fname}")
                    failed_fields.add(fname)
            else:
                coerced[fname] = float(val)
        elif spec.primary_type == "integer":
            if isinstance(val, bool):
                reasons.append(f"invalid_number:{fname}")
                failed_fields.add(fname)
            elif isinstance(val, int):
                pass
            elif isinstance(val, float):
                if val.is_integer():
                    coerced[fname] = int(val)
                else:
                    reasons.append(f"invalid_number:{fname}")
                    failed_fields.add(fname)
            else:
                try:
                    coerced[fname] = int(str(val))
                except (TypeError, ValueError):
                    try:
                        fval = float(str(val))
                        if fval.is_integer():
                            coerced[fname] = int(fval)
                        else:
                            reasons.append(f"invalid_number:{fname}")
                            failed_fields.add(fname)
                    except (TypeError, ValueError):
                        reasons.append(f"invalid_number:{fname}")
                        failed_fields.add(fname)

    # Step 6: run jsonschema Draft 2020-12 validator on fields that passed coercion.
    schema_input: dict[str, Any] = {}
    for fname, spec in schema.fields.items():
        if fname in failed_fields:
            continue
        if fname not in coerced:
            continue
        val = coerced[fname]
        if val is None:
            if fname in schema.required or not spec.nullable:
                continue
        schema_input[fname] = val

    for err in schema.validator.iter_errors(schema_input):
        if err.validator == "required":
            continue
        field, mapped_reason = _map_schema_error(err)
        if field in failed_fields:
            continue
        if mapped_reason not in reasons:
            reasons.append(mapped_reason)

    # Step 7: referential DMA checks.
    if known_dmas is not None:
        if entity != "dma_master" and "dma_id" in coerced:
            dma_val = coerced.get("dma_id")
            if dma_val is not None and dma_val not in known_dmas:
                reasons.append(f"unknown_dma:{dma_val}")

        if entity == "citizen_reports":
            hint = coerced.get("dma_id_hint")
            if hint is not None and hint not in known_dmas:
                coerced["dma_id_hint"] = None
                warnings.append("hint_unknown_dma")

    # Step 8: geographic sanity bounds.
    for lat_key in ("lat", "centroid_lat"):
        lat_val = coerced.get(lat_key)
        if isinstance(lat_val, (int, float)) and not (-90.0 <= lat_val <= 90.0):
            reasons.append(f"impossible_value:{lat_key}")

    for lon_key in ("lon", "centroid_lon"):
        lon_val = coerced.get(lon_key)
        if isinstance(lon_val, (int, float)) and not (-180.0 <= lon_val <= 180.0):
            reasons.append(f"impossible_value:{lon_key}")

    # Step 9: non-fatal physical sanity warning for dma_metrics.
    if entity == "dma_metrics":
        inflow = coerced.get("inflow_kl")
        night_flow = coerced.get("night_flow_kl_h")
        if (
            isinstance(inflow, (int, float))
            and isinstance(night_flow, (int, float))
            and night_flow * 24.0 >= inflow
        ):
            warnings.append("night_flow_exceeds_avg_inflow")

    if reasons:
        return None, reasons, warnings

    # Step 10 & 11: strip firewall fields and apply NFC/whitespace normalization.
    clean: dict[str, Any] = {}
    for key, val in coerced.items():
        if key in FIREWALL_FIELDS:
            continue
        if isinstance(val, str):
            clean[key] = normalize_text(val)
        else:
            clean[key] = val

    return clean, reasons, warnings
