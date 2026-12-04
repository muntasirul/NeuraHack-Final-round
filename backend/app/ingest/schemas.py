from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from app.config import DATA_PACK_DIR


@dataclass(frozen=True)
class FieldSpec:
    """Derived schema field metadata for CSV coercion and strict validation."""

    name: str
    types: tuple[str, ...]
    nullable: bool
    is_datetime: bool
    primary_type: str | None


@dataclass(frozen=True)
class EntitySchema:
    """Compiled JSON schema and field specs for an ingest entity."""

    title: str
    raw: dict[str, Any]
    validator: Draft202012Validator
    required: tuple[str, ...]
    fields: dict[str, FieldSpec]


_SCHEMA_CACHE: dict[Path, dict[str, EntitySchema]] = {}


def _parse_field_spec(name: str, prop: dict[str, Any]) -> FieldSpec:
    raw_type = prop.get("type")
    if isinstance(raw_type, list):
        types = tuple(str(t) for t in raw_type)
    elif isinstance(raw_type, str):
        types = (raw_type,)
    else:
        types = ()

    nullable = "null" in types
    non_null = [t for t in types if t != "null"]
    primary_type = non_null[0] if non_null else None
    is_datetime = prop.get("format") == "date-time"
    return FieldSpec(
        name=name,
        types=types,
        nullable=nullable,
        is_datetime=is_datetime,
        primary_type=primary_type,
    )


def load_schemas(schemas_dir: Path | None = None) -> dict[str, EntitySchema]:
    """Load and compile all JSON schemas from Data_Pack/schemas."""
    target_dir = (schemas_dir or (DATA_PACK_DIR / "schemas")).resolve()
    cached = _SCHEMA_CACHE.get(target_dir)
    if cached is not None:
        return cached

    loaded: dict[str, EntitySchema] = {}
    for schema_path in sorted(target_dir.glob("*.schema.json")):
        with schema_path.open("r", encoding="utf-8") as fh:
            raw = json.load(fh)
        title = str(raw.get("title") or schema_path.name.split(".")[0])
        props = raw.get("properties", {})
        fields = {
            fname: _parse_field_spec(fname, fprop)
            for fname, fprop in props.items()
        }
        required = tuple(raw.get("required", []))
        validator = Draft202012Validator(raw)
        loaded[title] = EntitySchema(
            title=title,
            raw=raw,
            validator=validator,
            required=required,
            fields=fields,
        )

    _SCHEMA_CACHE[target_dir] = loaded
    return loaded


def get_entity_schema(
    entity: str, schemas_dir: Path | None = None
) -> EntitySchema:
    """Return the compiled EntitySchema for a given schema title."""
    schemas = load_schemas(schemas_dir)
    if entity not in schemas:
        raise KeyError(f"Unknown schema entity: {entity}")
    return schemas[entity]
