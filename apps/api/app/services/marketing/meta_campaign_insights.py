"""Read-only, date-scoped Meta campaign insights.

Only platform metrics are reported here; they are not proof of real SurfaceCoat
bookings, collected revenue or profit. Pagination uses Meta's cursor only;
untrusted 'next' URLs are never followed.
"""
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from app.config import get_settings

API_VERSION = "v25.0"
D = Decimal
MAX_PAGES = 5
ALLOWED_WINDOWS = {7: "last_7d", 30: "last_30d"}


def _nonnegative_decimal(value: Any) -> Decimal:
    try:
        result = D(str(value))
        return result if result.is_finite() and result >= 0 else D("0")
    except (TypeError, ValueError, InvalidOperation):
        return D("0")


def _clean_row(row: dict) -> dict:
    spend = _nonnegative_decimal(row.get("spend"))
    impressions = int(_nonnegative_decimal(row.get("impressions")))
    clicks = int(_nonnegative_decimal(row.get("clicks")))
    return {
        "campaign_id": str(row.get("campaign_id") or ""),
        "campaign_name": str(row.get("campaign_name") or "")[:200],
        "spend_account_currency": str(spend),
        "impressions": impressions,
        "clicks": clicks,
        "click_through_rate_percent": str((D(clicks) / D(impressions) * 100).quantize(D(".01"))) if impressions else None,
        "cost_per_click_gbp": str((spend / D(clicks)).quantize(D(".01"))) if clicks else None,
        "date_start": row.get("date_start"),
        "date_stop": row.get("date_stop"),
        "status": "platform_reported_not_crm_verified",
    }


async def fetch_meta_campaign_insights(*, days: int = 7) -> dict:
    if days not in ALLOWED_WINDOWS:
        return {"ok": False, "reason": "Only 7-day and 30-day periods are supported", "campaigns": []}
    settings = get_settings()
    token = settings.meta_access_token
    account = settings.meta_ad_account_id
    if not token or not account:
        return {"ok": False, "reason": "Meta ad account or access token is not connected", "campaigns": [],
                "source": "meta_not_connected", "window_days": days}

    act = str(account) if str(account).startswith("act_") else f"act_{account}"
    if not act[4:].isdigit():
        return {"ok": False, "reason": "Meta ad account ID must contain only digits", "campaigns": []}
    url = f"https://graph.facebook.com/{API_VERSION}/{act}/insights"
    params: dict[str, str] = {
        "level": "campaign",
        "fields": "campaign_id,campaign_name,spend,impressions,clicks,date_start,date_stop",
        "date_preset": ALLOWED_WINDOWS[days],
        "limit": "100",
    }
    results: list[dict] = []
    seen: set[str] = set()
    has_more = False
    currency = None
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            account_resp = await client.get(
                f"https://graph.facebook.com/{API_VERSION}/{act}",
                params={"fields": "currency"}, headers={"Authorization": f"Bearer {token}"}
            )
            account_resp.raise_for_status()
            account_data = account_resp.json()
            currency = account_data.get("currency") if isinstance(account_data, dict) else None
            if not isinstance(currency, str) or len(currency) != 3 or not currency.isalpha():
                raise ValueError("Meta account currency could not be verified")
            currency = currency.upper()
            for page in range(MAX_PAGES):
                resp = await client.get(url, params=params, headers={"Authorization": f"Bearer {token}"})
                resp.raise_for_status()
                payload = resp.json()
                if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                    raise ValueError("Malformed Meta insight response")
                for raw in payload["data"]:
                    if not isinstance(raw, dict):
                        continue
                    cleaned = _clean_row(raw)
                    campaign_id = cleaned["campaign_id"]
                    if campaign_id and campaign_id not in seen:
                        seen.add(campaign_id)
                        results.append(cleaned)
                cursor = ((payload.get("paging") or {}).get("cursors") or {}).get("after")
                has_more = bool((payload.get("paging") or {}).get("next"))
                if not has_more or not isinstance(cursor, str) or not cursor:
                    break
                params["after"] = cursor
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        return {"ok": False, "reason": "Meta campaign insights could not be verified; check token permissions and API version",
                "campaigns": [], "source": "meta_error", "window_days": days}
    total_spend = sum((_nonnegative_decimal(c["spend_account_currency"]) for c in results), D("0"))
    return {
        "ok": True, "source": "live_meta_marketing_api", "api_version": API_VERSION,
        "window_days": days, "fetched_at": datetime.now(UTC).isoformat(),
        "campaigns": results, "account_currency": currency,
        "total_spend_account_currency": str(total_spend),
        "total_spend_gbp": str(total_spend) if currency == "GBP" else None,
        "possibly_truncated": has_more,
        "warning": "Meta reports spend in the ad account currency, impressions and clicks. Lead-to-paid-job attribution and advertising profit require verified linked CRM and invoices. Metrics are not simulated.",
    }
