"""Google Ads API operations — REST transport with optional dry-run mock."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import httpx

from app.config import get_settings

GOOGLE_ADS_API = "https://googleads.googleapis.com/v26"


@dataclass
class GoogleAdsTransportResult:
    ok: bool
    dry_run: bool
    payload: dict[str, Any]
    message: str | None = None


class GoogleAdsClient:
    def __init__(self, *, dry_run: bool | None = None) -> None:
        self.settings = get_settings()
        self.dry_run = dry_run if dry_run is not None else not bool(self.settings.google_ads_refresh_token)

    async def _headers(self, client: httpx.AsyncClient) -> dict[str, str]:
        settings = self.settings
        if not all((settings.google_ads_client_id, settings.google_ads_client_secret,
                    settings.google_ads_refresh_token, settings.google_ads_developer_token)):
            raise ValueError("Google Ads OAuth credentials incomplete")
        response = await client.post("https://oauth2.googleapis.com/token", data={
            "client_id": settings.google_ads_client_id,
            "client_secret": settings.google_ads_client_secret,
            "refresh_token": settings.google_ads_refresh_token,
            "grant_type": "refresh_token",
        })
        response.raise_for_status()
        token = response.json().get("access_token")
        if not isinstance(token, str) or not token:
            raise ValueError("Google Ads access token missing")
        return {"Authorization": f"Bearer {token}",
                "developer-token": settings.google_ads_developer_token,
                "Content-Type": "application/json"}

    async def _read(self, query: str) -> GoogleAdsTransportResult:
        if self.dry_run:
            return GoogleAdsTransportResult(False, True, {}, "Live Google Ads not configured")
        customer = str(self.settings.google_ads_customer_id or "").replace("-", "")
        if len(customer) != 10 or not customer.isascii() or not customer.isdigit():
            return GoogleAdsTransportResult(False, False, {}, "Valid Google Ads customer ID required")
        try:
            async with httpx.AsyncClient(timeout=45, follow_redirects=False) as client:
                headers = await self._headers(client)
                response = await client.post(f"{GOOGLE_ADS_API}/customers/{customer}/googleAds:searchStream",
                                             headers=headers, json={"query": query})
                response.raise_for_status()
                batches = response.json()
                if not isinstance(batches, list) or any(not isinstance(b, dict) or "error" in b or not isinstance(b.get("results", []), list) for b in batches):
                    raise ValueError("Unexpected response")
                rows = [row for batch in batches for row in batch.get("results", [])]
                return GoogleAdsTransportResult(True, False, {"rows": rows})
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            return GoogleAdsTransportResult(False, False, {}, "Google Ads read failed; verify OAuth, developer token and account access")

    async def search_campaigns(self) -> GoogleAdsTransportResult:
        return await self._read("SELECT customer.currency_code, campaign.id, campaign.name, campaign.status, metrics.cost_micros, metrics.clicks, metrics.impressions, metrics.conversions FROM campaign WHERE segments.date DURING LAST_7_DAYS LIMIT 501")

    async def search_terms(self) -> GoogleAdsTransportResult:
        return await self._read("SELECT customer.currency_code, campaign.id, ad_group.id, search_term_view.search_term, metrics.cost_micros, metrics.clicks, metrics.impressions, metrics.conversions FROM search_term_view WHERE segments.date DURING LAST_7_DAYS ORDER BY metrics.cost_micros DESC LIMIT 501")

    async def create_paused_search_campaign(self, *, name: str, daily_budget_gbp: Decimal) -> GoogleAdsTransportResult:
        if self.dry_run:
            return GoogleAdsTransportResult(
                ok=True,
                dry_run=True,
                payload={"resourceName": f"customers/0/campaigns/sim-{name[:12]}"},
                message="Dry-run campaign create",
            )
        return GoogleAdsTransportResult(
            ok=False,
            dry_run=False,
            payload={},
            message="Live mutate requires google-ads client library batch job — use dry-run until OAuth refresh stored",
        )

    async def pause_all_active(self) -> GoogleAdsTransportResult:
        if self.dry_run:
            return GoogleAdsTransportResult(ok=True, dry_run=True, payload={"paused": 0})
        return GoogleAdsTransportResult(ok=False, dry_run=False, payload={}, message="Implement after OAuth verified")

    async def keyword_ideas(self, *, seeds: list[str], geo_ids: list[str]) -> GoogleAdsTransportResult:
        """Read-only Keyword Planner; explicit geographic scope required."""
        if self.dry_run:
            return GoogleAdsTransportResult(False, True, {}, "Live Google Ads not configured")
        customer = str(self.settings.google_ads_customer_id or "").replace("-", "")
        if len(customer) != 10 or not customer.isascii() or not customer.isdigit():
            return GoogleAdsTransportResult(False, False, {}, "Valid customer ID required")
        if not 1 <= len(seeds) <= 20 or any(not isinstance(x, str) or not x.strip() or len(x) > 80 for x in seeds):
            return GoogleAdsTransportResult(False, False, {}, "Supply 1–20 valid seed keywords")
        if not 1 <= len(geo_ids) <= 10 or any(not isinstance(x, str) or not x.isascii() or not x.isdigit() for x in geo_ids):
            return GoogleAdsTransportResult(False, False, {}, "Supply verified Google geographic criterion IDs")
        try:
            async with httpx.AsyncClient(timeout=45, follow_redirects=False) as client:
                headers = await self._headers(client)
                response = await client.post(f"{GOOGLE_ADS_API}/customers/{customer}:generateKeywordIdeas",
                    headers=headers, json={"language": "languageConstants/1000",
                    "geoTargetConstants": ["geoTargetConstants/" + x for x in geo_ids],
                    "keywordPlanNetwork": "GOOGLE_SEARCH", "includeAdultKeywords": False,
                    "keywordSeed": {"keywords": seeds}, "pageSize": 200})
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict) or not isinstance(payload.get("results", []), list):
                    raise ValueError("Unexpected response")
                return GoogleAdsTransportResult(True, False, {"ideas": payload.get("results", [])[:200],
                    "possibly_truncated": bool(payload.get("nextPageToken")) or len(payload.get("results", [])) > 200,
                    "geo_ids": geo_ids, "basis": "Historical estimates; bids in account currency, not actual CPC or profit"})
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            return GoogleAdsTransportResult(False, False, {}, "Keyword Planner unavailable; verify credentials and access")
