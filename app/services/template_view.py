"""Shared helpers to serialize templates with nested resources and effects."""
from __future__ import annotations

import sqlite3

from app.dal import effect_dal, resource_dal, template_dal
from app.models.effect import EffectRead
from app.models.resource import ResourceRead
from app.models.template import TemplateRead


def effects_read(conn: sqlite3.Connection, kind: str, fk_id: int) -> list[dict]:
    """Load applied effects (camelCase) for a template or resource."""
    table = "tblTemplateEffects" if kind == "template" else "tblResourceEffects"
    if not template_dal.table_exists(conn, table):
        return []
    return [
        EffectRead.model_validate(row).model_dump(by_alias=True)
        for row in effect_dal.list_by(conn, kind, fk_id)
    ]


def resource_read(conn: sqlite3.Connection, row: dict) -> ResourceRead:
    resource = ResourceRead.model_validate(row)
    resource.effects = effects_read(conn, "resource", row["id"])
    return resource


def template_read(conn: sqlite3.Connection, row: dict) -> dict:
    """Serialize a ``tblTemplate`` row with nested ``resources`` and ``effects``."""
    resources = [
        resource_read(conn, r) for r in resource_dal.list_by_template(conn, row["id"])
    ]
    template = TemplateRead.model_validate(row)
    template.resources = resources
    template.effects = effects_read(conn, "template", row["id"])
    return template.model_dump(by_alias=True)
