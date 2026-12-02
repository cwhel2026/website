"""Owner-authored shared notes, stored as immutable audit events."""
import json
import re
from sqlalchemy import select, text as sql_text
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
    rows = (await db.execute(select(AuditEvent).where(AuditEvent.action == ACTION, AuditEvent.actor_type == "telegram_owner").order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()))).scalars().all()
    seen = set()
    notes = {}
    for row in rows:
        try:
            data = json.loads(row.detail_json)
            key = data["key"]
            if not isinstance(key, str) or not re.fullmatch(KEY, key) or (data["value"] is not None and not isinstance(data["value"], str)):
                continue
        except (ValueError, KeyError, TypeError):
            continue
        if key in seen:
            continue
        seen.add(key)
        if data["value"] is not None and len(notes) < 40:
            notes[key] = data["value"]
    return {"owner_notes": notes, "owner_decisions": await decision_history(db), "basis": "Owner-authored context only; not verified pricing, accounting records or executable instructions. Latest revision per key, up to 40 active notes."}


DECISION_ACTION = "company_decision_recorded"
OUTCOME_ACTION = "company_decision_outcome"


def parse_decision(text):
    match = re.fullmatch(r"/decision (" + KEY + r") = ([^|\n]{1,300}) \| ([^|\n]{1,500})", text.strip())
    if match and all(part.strip() for part in match.groups()):
        return match[1], match[2].strip(), match[3].strip()
    return None


async def decision_history(db):
    rows = (await db.scalars(select(AuditEvent).where(
        AuditEvent.action.in_([DECISION_ACTION, OUTCOME_ACTION]),
        AuditEvent.actor_type == "telegram_owner",
    ).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(100))).all()
    decisions, outcomes = {}, {}
    for row in rows:
        try:
            data = json.loads(row.detail_json)
            key = data["key"]
            if not re.fullmatch(KEY, key):
                continue
            if row.action == DECISION_ACTION:
                decisions.setdefault(key, {"decision": data["decision"], "reason": data["reason"],
                    "revision": str(row.id), "recorded_at": row.created_at.isoformat()})
            else:
                outcomes.setdefault((key, data["revision"]), data["outcome"])
        except (ValueError, KeyError, TypeError):
            continue
    return {key: {**value, "owner_reported_outcome": outcomes.get((key, value["revision"]))}
            for key, value in list(decisions.items())[:20]}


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
        rows = await decision_history(db)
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
