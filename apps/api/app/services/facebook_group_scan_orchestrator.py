"""Budget-aware public group discovery. Never treats search excerpts as group rules."""
from datetime import UTC, datetime, timedelta
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.facebook_groups import FacebookGroup
from app.services.facebook_group_discovery import CATEGORIES, REGIONS, discover, group_url
from app.services.facebook_scan_budget import budget_status

# Equal regional coverage.
async def ranked_targets(db: AsyncSession, *, limit: int = 15) -> list[dict]:
    counts = (await db.execute(
        select(FacebookGroup.area, FacebookGroup.town, FacebookGroup.category, func.count())
        .group_by(FacebookGroup.area, FacebookGroup.town, FacebookGroup.category)
    )).all()
    known = {(area, town, category): int(n) for area, town, category, n in counts}
    attempts = (await db.execute(text(
        "SELECT area,town,category,max(started_at) AS last_run FROM facebook_scan_attempts "
        "WHERE status = 'completed' OR started_at >= now() - interval '1 day' GROUP BY area,town,category"
    ))).all()
    last_runs = {(a, t, c): v for a, t, c, v in attempts}
    now = datetime.now(UTC)
    targets = []
    for area in sorted(REGIONS):
        for town in REGIONS[area]:
            for category in CATEGORIES:
                key = (area, town, category)
                last = last_runs.get(key)
                if last is not None and last.tzinfo is None:
                    last = last.replace(tzinfo=UTC)
                age = (now - last).days if last else None
                score = 100 if last is None else min(70, max(0, age or 0))
                targets.append({"area": area, "town": town, "category": category,
                                "known_groups": known.get(key, 0), "last_scan": last.isoformat() if last else None,
                                "priority": score, "due": last is None or now - last >= timedelta(days=30)})
    targets.sort(key=lambda t: (not t["due"], t["last_scan"] or "", t["known_groups"], t["category"], t["town"]))
    queues = {area: [t for t in targets if t["area"] == area] for area in sorted(REGIONS)}
    ordered = []
    while any(queues.values()):
        available = [q for q in queues.values() if q]
        available.sort(key=lambda q: (not q[0]["due"], q[0]["last_scan"] or ""))
        for q in available:
            ordered.append(q.pop(0))
    targets = ordered
    return targets[:limit]

async def scan_and_import(db: AsyncSession, *, max_scans: int = 3) -> dict:
    budget = await budget_status()
    if budget["remaining"] < 1:
        return {"status": "budget_exhausted", "searches": 0, "imported": 0, "budget": budget}
    targets = await ranked_targets(db, limit=40)
    attempts = min(max(0, max_scans), 5, budget["remaining"])
    scanned, added, errors = 0, 0, []
    rejected, regions = {}, {}
    duplicates, uncertain = 0, 0
    searched_targets = []
    for target in [row for row in targets if row["due"]][:attempts]:
        try:
            found = await discover(target["area"], target["town"], target["category"])
            scanned += 1
            searched_targets.append(f"{target['town']} / {target['category']}")
            for reason, count in found.get("rejected", {}).items():
                rejected[reason] = rejected.get(reason, 0) + count
            for candidate in found["groups"]:
                url = group_url(candidate["facebook_url"])
                if url is None:
                    continue
                exists = await db.scalar(select(FacebookGroup.id).where(FacebookGroup.facebook_url == url))
                if exists:
                    duplicates += 1
                    continue
                db.add(FacebookGroup(
                    name=candidate["name"][:255], facebook_url=url,
                    area=candidate["area"], town=candidate["town"], category=candidate["category"],
                    source_evidence=candidate.get("source_evidence"),
                    notes="Discovered through public search. Verify group identity, activity and rules before posting." + (f" Review reason: {candidate['review_reason']}." if candidate.get("review_reason") else ""),
                    status="needs_verification",
                ))
                # Flush to make duplicate checks work inside this transaction.
                await db.flush()
                added += 1
                uncertain += int(bool(candidate.get("review_reason")))
                regions[target["area"]] = regions.get(target["area"], 0) + 1
            await db.commit()
        except Exception as exc:
            await db.rollback()
            # Never leak provider keys or full transport details into responses.
            errors.append({"town": target["town"], "category": target["category"],
                           "error": type(exc).__name__})
    return {"status": "completed" if not errors else "partial", "searches": scanned,
            "imported": added, "duplicates": duplicates, "uncertain": uncertain, "targets": searched_targets, "rejected": rejected, "regions": regions, "errors": errors, "budget": await budget_status()}
