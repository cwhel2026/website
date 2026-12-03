"""Read-only public register lookup; never submit filings."""

import os
import re
from datetime import date

import httpx


def parse_register_dates(payload: dict) -> dict:
    def parse(value):
        return date.fromisoformat(value) if value else None

    return {
        "annual_accounts": parse((payload.get("accounts") or {}).get("next_due")),
        "confirmation_statement": parse(
            (payload.get("confirmation_statement") or {}).get("next_due")
        ),
    }


async def fetch_company(number: str) -> dict:
    number = number.strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{8}", number):
        raise ValueError("Enter a valid eight-character Companies House number.")
    key = os.environ.get("COMPANIES_HOUSE_API_KEY")
    if not key:
        raise RuntimeError("Companies House API key is not configured.")
    async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
        response = await client.get(
            f"https://api.company-information.service.gov.uk/company/{number}",
            auth=(key, ""),
        )
        response.raise_for_status()
        payload = response.json()
    if payload.get("company_number") != number:
        raise ValueError("Companies House returned a different company number.")
    return payload
