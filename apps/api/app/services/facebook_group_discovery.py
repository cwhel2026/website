"""Public search discovery only. Search snippets are not verified group rules."""
import os
import re
from urllib.parse import urlsplit
import httpx
from app.services.facebook_scan_budget import reserve_search, finish_search

REGIONS = {
    "West Lancashire": ["Burscough", "Ormskirk", "Skelmersdale", "Aughton", "Bickerstaffe", "Parbold", "Tarleton", "Hesketh Bank", "Rufford", "Scarisbrick", "Banks", "Halsall", "Lathom", "Newburgh", "Appley Bridge", "Holmeswood"],
    "Preston and South Ribble": ["Preston", "Longton", "Penwortham", "Leyland", "Lostock Hall", "Bamber Bridge", "Hutton", "Much Hoole", "Walmer Bridge", "New Longton", "Fulwood", "Grimsargh", "Goosnargh", "Ribbleton"],
    "Fylde and Wyre": ["Blackpool", "Lytham", "St Annes", "Kirkham", "Warton", "Freckleton", "Poulton-le-Fylde", "Thornton-Cleveleys", "Fleetwood", "Garstang", "Great Eccleston"],
    "Chorley": ["Chorley", "Euxton", "Adlington", "Coppull", "Eccleston", "Croston", "Bretherton", "Clayton-le-Woods", "Whittle-le-Woods", "Buckshaw Village"],
    "East Lancashire": ["Blackburn", "Darwen", "Accrington", "Oswaldtwistle", "Rishton", "Great Harwood", "Burnley", "Clitheroe", "Whalley", "Padiham", "Nelson", "Colne", "Rawtenstall", "Haslingden"],
    "Greater Manchester": ["Wigan", "Standish", "Ashton-in-Makerfield", "Leigh", "Atherton", "Bolton", "Horwich", "Westhoughton", "Manchester", "Salford", "Bury", "Rochdale", "Oldham", "Stockport", "Trafford"],
    "Merseyside": ["Liverpool", "Southport", "Formby", "Ainsdale", "Maghull", "Lydiate", "Crosby", "Bootle", "Kirkby", "Prescot", "St Helens", "Rainford", "Newton-le-Willows", "Wirral"],
}
CATEGORIES = {"buy_sell": "buy sell", "community": "community residents", "recommendations": "local recommendations", "business": "local businesses services"}

REGION_CONTEXT = {"West Lancashire": "Lancashire", "Preston and South Ribble": "Lancashire", "Fylde and Wyre": "Lancashire", "Chorley": "Lancashire", "East Lancashire": "Lancashire", "Greater Manchester": "Greater Manchester", "Merseyside": "Merseyside"}
AMBIGUOUS = {"leigh", "banks", "longton", "hutton", "warton", "eccleston", "adlington", "standish", "kirkby", "preston", "newburgh", "nelson", "bury", "trafford", "chorley", "crofton", "rufford", "halsall", "aughton"}

def candidate_rejection(region: str, town: str, title: str, snippet: str) -> str | None:
    combined = title + " " + snippet
    if not re.search(r"\b" + re.escape(town) + r"\b", combined, re.I):
        return "town_missing"
    if re.search(r"\b(?:leigh[ -]on[ -]sea|leigh creek|essex|australia|south australia|new zealand)\b", combined, re.I):
        return "conflicting_location"
    if re.search(r"\b(?:army cadets?|swimmers?|swimming club|football club|rugby club|school alumni|lost pets|gaming clan)\b", title, re.I):
        return "special_interest"
    if not re.search(r"\b(?:community|residents?|local|business(?:es)?|buy|sell|selling|market(?:place)?|recommendations?|noticeboard|news|what.s on|advertis\w*|services|shop|support|village|town|neighbou?rhood)\b", combined, re.I):
        return "relevance_unconfirmed"
    if town.casefold() in AMBIGUOUS:
        anchors = [REGION_CONTEXT[region], region] + [t for t in REGIONS[region] if t != town and t.casefold() not in AMBIGUOUS]
        if not any(re.search(r"\b" + re.escape(a) + r"\b", combined, re.I) for a in anchors):
            return "location_unconfirmed"
    return None

def group_url(value: str) -> str | None:
    p = urlsplit(value)
    if p.scheme != "https" or p.hostname not in {"facebook.com", "www.facebook.com", "m.facebook.com"}:
        return None
    match = re.fullmatch(r"/groups/([A-Za-z0-9_.-]+)/?", p.path)
    if not match or match.group(1).lower() in {"feed", "discover", "search", "create", "joins"}:
        return None
    return "https://www.facebook.com/groups/" + match.group(1).lower()

async def discover(region: str, town: str, category: str) -> dict:
    if town not in REGIONS.get(region, []) or category not in CATEGORIES:
        raise ValueError("Unknown discovery area or category")
    key = os.getenv("BRAVE_SEARCH_API_KEY")
    if not key:
        raise RuntimeError("BRAVE_SEARCH_API_KEY is not configured")
    query = f'site:facebook.com/groups/ "{town}" "{REGION_CONTEXT[region]}" {CATEGORIES[category]}'
    attempt = await reserve_search(region, town, category)
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get("https://api.search.brave.com/res/v1/web/search", params={"q": query, "count": 20, "country": "GB"}, headers={"X-Subscription-Token": key, "Accept": "application/json"})
            response.raise_for_status()
    except Exception:
        await finish_search(attempt, "failed")
        raise
    candidates = {}
    rejected = {}
    for result in response.json().get("web", {}).get("results", []):
        url = group_url(result.get("url", ""))
        title = str(result.get("title", "")).strip()
        snippet = str(result.get("description", ""))
        if not url or not title:
            continue
        reason = candidate_rejection(region, town, title, snippet)
        if reason:
            rejected[reason] = rejected.get(reason, 0) + 1
            continue
        candidates[url] = {"name": title[:255], "facebook_url": url, "area": region, "town": town, "category": category, "source_evidence": f"Public search result: {url}\nQuery: {query}\n{snippet[:2000]}", "notes": "Discovery lead only. Verify location, group membership and all advertising rules manually."}
    await finish_search(attempt, "completed", len(candidates))
    return {"query": query, "groups": list(candidates.values()), "count": len(candidates), "rules_verified": False, "rejected": rejected}
