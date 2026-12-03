"""Read-only Telegram navigation; keyboard buttons send ordinary owner commands."""
from app.services.assistant_tools import tool_jobs_today, tool_jobs_next_week, tool_pending_approvals, tool_quotations_awaiting
from app.services.business_director import director_signals


def command_keyboard():
    return {"keyboard": [[{"text": "/briefing"}, {"text": "/today"}],
        [{"text": "/diary"}, {"text": "/quotes"}],
        [{"text": "/finance"}, {"text": "/approvals"}],
        [{"text": "/weather"}, {"text": "/director"}]],
        "resize_keyboard": True, "is_persistent": True}


def utf16_length(value):
    return len(value.encode("utf-16-le")) // 2


def readable_report(heading, data, limit=3900):
    lines = [f"🟡 SURFACECOAT | {heading}", ""]
    def append(value, depth=0):
        if depth > 4:
            lines.append("  " * depth + "Further detail in dashboard")
        elif isinstance(value, dict):
            for key, item in value.items():
                label = str(key).replace("_", " ").capitalize()
                if isinstance(item, (dict, list)):
                    lines.append("  " * depth + label + ":")
                    append(item, depth + 1)
                else:
                    lines.append("  " * depth + f"• {label}: {item if item is not None else 'unknown'}")
        elif isinstance(value, list):
            if not value:
                lines.append("  " * depth + "None recorded")
            for item in value[:15]:
                append(item, depth)
                if isinstance(item, dict):
                    lines.append("")
            if len(value) > 15:
                lines.append("Additional records in dashboard")
        else:
            lines.append("  " * depth + "• " + str(value))
    append(data)
    footer = "\n\nRead-only report. No changes made."
    result = ""
    for line in lines:
        candidate = result + line + "\n"
        if utf16_length(candidate + footer + "\nMore detail in dashboard.") > limit:
            return result.rstrip() + "\nMore detail in dashboard." + footer
        result = candidate
    return result.rstrip() + footer


async def owner_briefing(db):
    sections = {}
    for label, handler in (("Today's jobs", tool_jobs_today), ("Upcoming diary", tool_jobs_next_week),
        ("Pending approvals", tool_pending_approvals), ("Quotations", tool_quotations_awaiting),
        ("Business priorities", director_signals)):
        try:
            async with db.begin_nested():
                sections[label] = await handler(db)
        except Exception:
            sections[label] = "Unavailable; check dashboard"
    return sections
