"""Owner decision history must survive event churn and preserve outcome revision."""
import json
import os
from datetime import UTC, datetime, timedelta
import pytest

requires_db = pytest.mark.skipif(
    not os.environ.get("RUN_INTEGRATION_TESTS"),
    reason="Requires migrated PostgreSQL",
)


@requires_db
@pytest.mark.asyncio
async def test_decision_and_shared_note_survive_more_than_100_newer_events():
    from app.database import SessionLocal
    from app.models.audit import AuditEvent
    from app.services.audit import record_audit
    from app.services.ai.company_memory import (
        ACTION, DECISION_ACTION, OUTCOME_ACTION, decision_history, read_memory,
    )

    now = datetime.now(UTC)
    async with SessionLocal() as db:
        original = await record_audit(
            db, actor_type="telegram_owner", actor_id="regression-test",
            action=DECISION_ACTION, entity_type="company_decision",
            detail={"key": "durability_test_decision", "decision": "Keep quality first",
                    "reason": "Owner strategy"},
        )
        original.created_at = now - timedelta(days=3)
        await db.flush()

        outcome = await record_audit(
            db, actor_type="telegram_owner", actor_id="regression-test",
            action=OUTCOME_ACTION, entity_type="company_decision",
            detail={"key": "durability_test_decision", "revision": str(original.id),
                    "outcome": "Owner observed improvement"},
        )
        outcome.created_at = now - timedelta(days=2)
        await db.flush()

        note = await record_audit(
            db, actor_type="telegram_owner", actor_id="regression-test",
            action=ACTION, entity_type="company_memory",
            detail={"key": "durability_test_note", "value": "Remember regional service capacity"},
        )
        note.created_at = now - timedelta(days=3)
        await db.flush()

        # Event churn on only one unrelated key used to evict old decisions
        # and forced the notes reader to load every historical note event.
        for i in range(130):
            db.add(AuditEvent(
                actor_type="telegram_owner", actor_id="regression-test",
                action=DECISION_ACTION, entity_type="company_decision",
                detail_json=json.dumps({"key": "durability_noise", "decision": str(i),
                                        "reason": "Test repeated revisions"}),
                created_at=now - timedelta(hours=1) + timedelta(seconds=i),
            ))
            db.add(AuditEvent(
                actor_type="telegram_owner", actor_id="regression-test",
                action=ACTION, entity_type="company_memory",
                detail_json=json.dumps({"key": "durability_noise_note", "value": str(i)}),
                created_at=now - timedelta(hours=1) + timedelta(seconds=i),
            ))
        await db.flush()
        decisions = await decision_history(db, key_filter="durability_test_decision")
        assert decisions["durability_test_decision"]["decision"] == "Keep quality first"
        assert decisions["durability_test_decision"]["owner_reported_outcome"] == "Owner observed improvement"
        shared = await read_memory(db)
        assert shared["owner_notes"]["durability_test_note"] == "Remember regional service capacity"
        assert shared["owner_notes"]["durability_noise_note"] == "129"
        await db.rollback()


@requires_db
@pytest.mark.asyncio
async def test_new_decision_revision_does_not_inherit_old_revision_outcome():
    from app.database import SessionLocal
    from app.services.audit import record_audit
    from app.services.ai.company_memory import DECISION_ACTION, OUTCOME_ACTION, decision_history
    async with SessionLocal() as db:
        now = datetime.now(UTC)
        old = await record_audit(
            db, actor_type="telegram_owner", actor_id="regression-test",
            action=DECISION_ACTION, entity_type="company_decision",
            detail={"key": "revision_isolation_test", "decision": "Old plan", "reason": "Old reasons"},
        )
        old.created_at = now - timedelta(seconds=3)
        await db.flush()
        previous_outcome = await record_audit(
            db, actor_type="telegram_owner", actor_id="regression-test",
            action=OUTCOME_ACTION, entity_type="company_decision",
            detail={"key": "revision_isolation_test", "revision": str(old.id),
                    "outcome": "Old result"},
        )
        previous_outcome.created_at = now - timedelta(seconds=2)
        await db.flush()
        fresh = await record_audit(
            db, actor_type="telegram_owner", actor_id="regression-test",
            action=DECISION_ACTION, entity_type="company_decision",
            detail={"key": "revision_isolation_test", "decision": "New plan", "reason": "New reasons"},
        )
        fresh.created_at = now - timedelta(seconds=1)
        await db.flush()
        current = await decision_history(db, key_filter="revision_isolation_test")
        assert current["revision_isolation_test"]["revision"] == str(fresh.id)
        assert current["revision_isolation_test"]["owner_reported_outcome"] is None
        await db.rollback()
