"""Owner-authored shared notes, stored as immutable audit events."""
import json
import re
from sqlalchemy import select, text as sql_text, cast, func
from sqlalchemy.dialects.postgresql import JSONB
from app.models.audit import AuditEvent
from app.services.audit import record_audit

ACTION = "company_memory_set"
KEY = r"[a-z][a-z0-9_]{0,39}"


def parse_memory(text):
    match = re.fullmatch(r"(?:/remember |remember that )(" + KEY + r") = (.{1,500})", text.strip(), re.S)
    if match:
        return match[1], match[2].strip()
    match = re.fullmatch(r"(?:/forget |forget note )(" + KEY + r")", text.strip())
    if match:
        return match[1], None
    return None


async def read_memory(db):
    """Fetch the latest 40 *active* owner notes without loading full audit history."""
    key = func.jsonb_extract_path_text(cast(AuditEvent.detail_json, JSONB), "key")
    ranked = (select(
        AuditEvent.id.label("event_id"),
        func.row_number().over(
            partition_by=key,
            order_by=(AuditEvent.created_at.desc(), AuditEvent.id.desc()),
        ).label("revision_number"),
    ).where(AuditEvent.action == ACTION, AuditEvent.actor_type == "telegram_owner").subquery())
    rows = (await db.scalars(
        select(AuditEvent).where(
            AuditEvent.id.in_(select(ranked.c.event_id).where(ranked.c.revision_number == 1)),
            func.jsonb_typeof(cast(AuditEvent.detail_json, JSONB)["value"]) == "string",
        ).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(40)
    )).all()
    notes = {}
    for row in rows:
        try:
            data = json.loads(row.detail_json)
            key_name = data["key"]
            value = data["value"]
            if (not isinstance(key_name, str) or not re.fullmatch(KEY, key_name)
                    or not isinstance(value, str)):
                continue
            notes[key_name] = value
        except (ValueError, KeyError, TypeError):
            continue
    return {"owner_notes": notes, "owner_decisions": await decision_history(db),
            "basis": "Owner-authored context only; no operational settings are changed. Most recent revision per key; up to 40 active notes and 20 latest decision keys."}


DECISION_ACTION = "company_decision_recorded"
OUTCOME_ACTION = "company_decision_outcome"


def parse_decision(text):
    match = re.fullmatch(r"/decision (" + KEY + r") = ([^|\n]{1,300}) \| ([^|\n]{1,500})", text.strip())
    if match and all(part.strip() for part in match.groups()):
        return match[1], match[2].strip(), match[3].strip()
    return None


async def decision_history(db, *, key_filter: str | None = None):
    """Return the latest owner decision for each key, regardless of event volume.

    Outcomes are selected by the exact decision revision. Older revisions'
    outcomes never accidentally overwrite a new decision with the same key.
    Normal assistant context remains limited to the 20 most recent keys.
    """
    if key_filter is not None and not re.fullmatch(KEY, key_filter):
        return {}

    key = func.jsonb_extract_path_text(cast(AuditEvent.detail_json, JSONB), "key")
    ranked = (select(
        AuditEvent.id.label("event_id"),
        func.row_number().over(
            partition_by=key,
            order_by=(AuditEvent.created_at.desc(), AuditEvent.id.desc()),
        ).label("revision_number"),
    ).where(
        AuditEvent.action == DECISION_ACTION,
        AuditEvent.actor_type == "telegram_owner",
        key == key_filter if key_filter is not None else key.is_not(None),
    ).subquery())
    rows = (await db.scalars(
        select(AuditEvent).where(
            AuditEvent.id.in_(select(ranked.c.event_id).where(ranked.c.revision_number == 1))
        ).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(1 if key_filter else 20)
    )).all()
    decisions = {}
    for row in rows:
        try:
            data = json.loads(row.detail_json)
            candidate = data["key"]
            if not isinstance(candidate, str) or not re.fullmatch(KEY, candidate):
                continue
            decision, reason = data["decision"], data["reason"]
            if not isinstance(decision, str) or not isinstance(reason, str):
                continue
            decisions[candidate] = {
                "decision": decision, "reason": reason, "revision": str(row.id),
                "recorded_at": row.created_at.isoformat(),
            }
        except (TypeError, ValueError, KeyError):
            continue
    if not decisions:
        return {}

    revisions = [entry["revision"] for entry in decisions.values()]
    revision = func.jsonb_extract_path_text(cast(AuditEvent.detail_json, JSONB), "revision")
    ranked_outcomes = (select(
        AuditEvent.id.label("event_id"),
        func.row_number().over(
            partition_by=revision,
            order_by=(AuditEvent.created_at.desc(), AuditEvent.id.desc()),
        ).label("revision_number"),
    ).where(
        AuditEvent.action == OUTCOME_ACTION,
        AuditEvent.actor_type == "telegram_owner",
        revision.in_(revisions),
    ).subquery())
    outcome_rows = (await db.scalars(select(AuditEvent).where(
        AuditEvent.id.in_(
            select(ranked_outcomes.c.event_id).where(ranked_outcomes.c.revision_number == 1)
        )
    ))).all()
    outcomes = {}
    for row in outcome_rows:
        try:
            data = json.loads(row.detail_json)
            candidate = data["key"]
            revision_id = data["revision"]
            value = data["outcome"]
            if (isinstance(candidate, str) and candidate in decisions
                    and isinstance(revision_id, str) and isinstance(value, str)
                    and decisions[candidate]["revision"] == revision_id):
                outcomes[candidate] = value
        except (TypeError, ValueError, KeyError):
            continue
    return {key: {**details, "owner_reported_outcome": outcomes.get(key)}
            for key, details in decisions.items()}


async def decision_command(db, chat_id, text):
    if text == "/decisions":
        rows = await decision_history(db)
        return ("Shared decisions (owner recorded):\n" + "\n".join(
            f"{key}: {row['decision']} | Reason: {row['reason']} | Outcome: {row['owner_reported_outcome'] or 'not recorded'}"
            for key, row in rows.items()))[:3900]
    if not text.startswith(("/decision ", "/outcome ")):
        return None
    await db.execute(sql_text("SELECT pg_advisory_xact_lock(52703107)"))
    parsed = parse_decision(text)
    if parsed:
        key, decision, reason = parsed
        await record_audit(db, actor_type="telegram_owner", actor_id=str(chat_id),
            action=DECISION_ACTION, entity_type="company_decision",
            detail={"key": key, "decision": decision, "reason": reason})
        return f"Decision {key} recorded for all departments. No operational settings changed."
    match = re.fullmatch(r"/outcome (" + KEY + r") = (.{1,500})", text.strip())
    if match and match[2].strip():
        rows = await decision_history(db, key_filter=match[1])
        if match[1] not in rows:
            return "No recent decision with that key."
        await record_audit(db, actor_type="telegram_owner", actor_id=str(chat_id),
            action=OUTCOME_ACTION, entity_type="company_decision",
            detail={"key": match[1], "revision": rows[match[1]]["revision"], "outcome": match[2].strip()})
        return "Owner-reported outcome recorded; not independently verified."
    return "Use /decision key = decision | reason or /outcome key = result."


async def memory_command(db, chat_id, text):
    decision = await decision_command(db, chat_id, text)
    if decision is not None:
        return decision
    if text == "/memory":
        notes = (await read_memory(db))["owner_notes"]
        return ("Shared company notes:\n" + "\n".join(f"{k}: {v}" for k, v in notes.items()))[:4096]
    parsed = parse_memory(text)
    if parsed is None:
        if text.startswith(("/remember", "/forget")):
            return "Use /remember key = value or /forget key. Notes are shared with all assistants; do not store secrets."
        return None
    key, value = parsed
    if value == "":
        return "Note cannot be empty."
    await db.execute(sql_text("SELECT pg_advisory_xact_lock(52703106)"))
    active = (await read_memory(db))["owner_notes"]
    if value is not None and key not in active and len(active) >= 40:
        return "Shared memory is full (40 active notes). Update or deactivate an existing note first."
    await record_audit(db, actor_type="telegram_owner", actor_id=str(chat_id), action=ACTION, entity_type="company_memory", detail={"key": key, "value": value})
    return f"Shared note {key} saved." if value is not None else f"Shared note {key} deactivated. Audit history retained."
