"""Core website crawling and B2B contact/social/tech extraction logic."""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import unquote, urljoin, urlparse

from bs4 import BeautifulSoup

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

EMAIL_REGEX = re.compile(
    r"\b[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,15}\b"
)

PHONE_REGEX = re.compile(
    r"(?<!\d)(?:\+\d{1,3}[\s.\-]?)?(?:\(\d{2,4}\)[\s.\-]?|\d{2,4}[\s.\-])\d{3,4}[\s.\-]?\d{3,4}(?!\d)"
)

DATE_LIKE_REGEX = re.compile(r"^\d{4}[-./]\d{1,2}[-./]\d{1,2}$")

BLOCKED_EMAIL_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".webp",
    ".ico",
    ".css",
    ".js",
    ".woff",
    ".woff2",
    ".ttf",
    ".pdf",
    ".mp4",
}

BLOCKED_EMAIL_DOMAINS = {
    "example.com",
    "example.org",
    "example.net",
    "domain.com",
    "email.com",
    "yoursite.com",
    "yourdomain.com",
    "company.com",
    "sentry.io",
    "ingest.sentry.io",
    "wixpress.com",
    "schema.org",
    "w3.org",
    "localhost",
}

PRIORITY_PAGE_KEYWORDS = (
    "contact",
    "get-in-touch",
    "reach-us",
    "support",
    "about",
    "team",
    "company",
    "leadership",
    "imprint",
    "legal",
    "connect",
)

FALLBACK_CONTACT_PATHS = ("/contact", "/contact-us", "/about", "/about-us")

SOCIAL_DOMAINS: dict[str, tuple[str, ...]] = {
    "linkedin": ("linkedin.com",),
    "twitter": ("twitter.com", "x.com"),
    "facebook": ("facebook.com", "fb.com"),
    "instagram": ("instagram.com",),
    "youtube": ("youtube.com", "youtu.be"),
    "tiktok": ("tiktok.com",),
    "github": ("github.com",),
}

SOCIAL_SHARE_BLOCKLIST = (
    "/sharer",
    "/share",
    "/intent/",
    "sharearticle",
    "/plugins/",
    "oauth",
)

TECH_SIGNATURES: dict[str, tuple[str, ...]] = {
    "Shopify": ("cdn.shopify.com", "myshopify.com", "shopify.theme"),
    "WordPress": ("wp-content/", "wp-includes/", "wp-json"),
    "Webflow": ("website-files.com", "webflow.js", "data-wf-site"),
    "Wix": ("static.wixstatic.com", "wixsite.com"),
    "Squarespace": ("squarespace.com", "static1.squarespace.com"),
    "Next.js": ("/_next/static/", "__next_data__"),
    "HubSpot": ("js.hs-scripts.com", "hsforms.net", "hubspot"),
    "Intercom": ("widget.intercom.io", "intercomsettings"),
    "Zendesk": ("static.zdassets.com", "zendesk.com/embeddable"),
    "Crisp": ("client.crisp.chat",),
    "Google Tag Manager": ("googletagmanager.com/gtm.js",),
    "Google Analytics": ("google-analytics.com", "gtag/js"),
    "Meta Pixel": ("connect.facebook.net/en_us/fbevents.js", "fbq("),
    "Klaviyo": ("static.klaviyo.com", "klaviyo.js"),
    "Stripe": ("js.stripe.com",),
}


def normalize_website_url(raw_url: str) -> str:
    """Ensure a URL has an HTTP/HTTPS scheme and valid host."""
    cleaned = raw_url.strip()
    if not cleaned:
        raise ValueError("URL cannot be empty.")

    if not re.match(r"^https?://", cleaned, flags=re.IGNORECASE):
        cleaned = f"https://{cleaned}"

    parsed = urlparse(cleaned)
    if not parsed.netloc or "." not in parsed.netloc:
        raise ValueError(f"Invalid website URL: {raw_url}")

    return f"{parsed.scheme.lower()}://{parsed.netloc}{parsed.path or ''}"


def extract_root_host(url: str) -> str:
    """Return lowercase hostname stripped of leading www."""
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _is_valid_email(email: str) -> bool:
    """Filter out asset filenames, placeholders, and non-routable junk emails."""
    lower = email.lower().strip(".")
    if "@" not in lower or len(lower) > 120:
        return False

    local, domain = lower.rsplit("@", 1)
    if not local or not domain or "." not in domain:
        return False
    if any(lower.endswith(ext) for ext in BLOCKED_EMAIL_EXTENSIONS):
        return False
    if domain in BLOCKED_EMAIL_DOMAINS:
        return False
    if re.match(r"^\d+x\d+$", local):
        return False
    return True


def extract_emails(
    soup: BeautifulSoup,
    visible_text: str,
    site_domain: str,
) -> list[str]:
    """Extract and deduplicate valid emails from mailto links and visible text."""
    candidates: list[str] = []

    for link in soup.find_all("a", href=True):
        href = str(link["href"]).strip()
        if href.lower().startswith("mailto:"):
            addr = unquote(href[7:].split("?", 1)[0]).strip()
            if addr:
                candidates.append(addr)

    candidates.extend(EMAIL_REGEX.findall(visible_text))

    seen: set[str] = set()
    domain_matches: list[str] = []
    other_matches: list[str] = []

    for raw in candidates:
        email = raw.lower().strip(".,;:()[]<>\"'")
        if email in seen or not _is_valid_email(email):
            continue
        seen.add(email)
        email_domain = email.rsplit("@", 1)[1]
        if site_domain and (email_domain == site_domain or email_domain.endswith(f".{site_domain}")):
            domain_matches.append(email)
        else:
            other_matches.append(email)

    return domain_matches + other_matches


def _clean_phone(raw: str) -> str | None:
    """Validate and normalize a candidate phone string."""
    stripped = re.sub(r"\s+", " ", raw).strip(" .,-|/")
    if DATE_LIKE_REGEX.match(stripped):
        return None
    digits = re.sub(r"\D", "", stripped)
    if not (7 <= len(digits) <= 15):
        return None
    if len(set(digits)) == 1:
        return None
    return stripped


def extract_phones(soup: BeautifulSoup, visible_text: str) -> list[str]:
    """Extract and deduplicate phone numbers from tel: links and visible text."""
    candidates: list[str] = []

    for link in soup.find_all("a", href=True):
        href = str(link["href"]).strip()
        if href.lower().startswith("tel:"):
            candidates.append(unquote(href[4:]).strip())

    candidates.extend(PHONE_REGEX.findall(visible_text))

    seen_digits: set[str] = set()
    phones: list[str] = []
    for raw in candidates:
        cleaned = _clean_phone(raw)
        if not cleaned:
            continue
        digit_key = re.sub(r"\D", "", cleaned)
        if digit_key in seen_digits:
            continue
        seen_digits.add(digit_key)
        phones.append(cleaned)

    return phones


def _clean_social_url(href: str) -> str:
    """Strip tracking query parameters and trailing slashes from social URLs."""
    parsed = urlparse(href)
    clean_path = parsed.path.rstrip("/")
    return f"https://{parsed.netloc.lower()}{clean_path}" if clean_path else f"https://{parsed.netloc.lower()}"


def extract_social_links(soup: BeautifulSoup, base_url: str) -> dict[str, list[str]]:
    """Extract categorized social media profile links from anchor tags."""
    found: dict[str, list[str]] = {platform: [] for platform in SOCIAL_DOMAINS}
    seen: set[str] = set()

    for link in soup.find_all("a", href=True):
        raw_href = str(link["href"]).strip()
        if not raw_href or raw_href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue

        absolute = urljoin(base_url, raw_href)
        parsed = urlparse(absolute)
        host = (parsed.hostname or "").lower()
        lower_full = absolute.lower()

        if any(bad in lower_full for bad in SOCIAL_SHARE_BLOCKLIST):
            continue

        for platform, domains in SOCIAL_DOMAINS.items():
            if any(host == d or host.endswith(f".{d}") for d in domains):
                if parsed.path in ("", "/"):
                    continue
                cleaned = _clean_social_url(absolute)
                if cleaned not in seen:
                    seen.add(cleaned)
                    found[platform].append(cleaned)
                break

    return found


def detect_tech_signals(html_text: str, headers: dict[str, str] | None = None) -> list[str]:
    """Detect common CMS, e-commerce, analytics, and support tools."""
    lower_html = html_text.lower()
    header_blob = " ".join(f"{k}:{v}" for k, v in (headers or {}).items()).lower()
    combined = f"{lower_html}\n{header_blob}"

    detected: list[str] = []
    for tech_name, markers in TECH_SIGNATURES.items():
        if any(marker in combined for marker in markers):
            detected.append(tech_name)
    return detected


def discover_priority_links(
    soup: BeautifulSoup,
    base_url: str,
    max_links: int,
) -> list[str]:
    """Discover same-site contact/about/team subpages sorted by relevance."""
    if max_links <= 0:
        return []

    root_host = extract_root_host(base_url)
    scored_links: list[tuple[int, str]] = []
    seen: set[str] = {base_url.rstrip("/")}

    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"]).strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue

        absolute = urljoin(base_url, href)
        parsed = urlparse(absolute)
        if parsed.scheme not in ("http", "https"):
            continue
        if extract_root_host(absolute) != root_host:
            continue

        normalized = f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")
        if normalized in seen:
            continue

        label = anchor.get_text(" ", strip=True).lower()
        path_lower = parsed.path.lower()
        if any(path_lower.endswith(ext) for ext in (".pdf", ".jpg", ".png", ".zip")):
            continue

        score = 0
        for idx, kw in enumerate(PRIORITY_PAGE_KEYWORDS):
            if kw in path_lower or kw in label:
                score = len(PRIORITY_PAGE_KEYWORDS) - idx
                break

        if score > 0:
            seen.add(normalized)
            scored_links.append((score, normalized))

    scored_links.sort(key=lambda item: item[0], reverse=True)
    selected = [url for _, url in scored_links[:max_links]]

    if len(selected) < max_links:
        base_root = f"{urlparse(base_url).scheme}://{urlparse(base_url).netloc}"
        for fallback in FALLBACK_CONTACT_PATHS:
            candidate = f"{base_root}{fallback}"
            if candidate not in seen:
                seen.add(candidate)
                selected.append(candidate)
                if len(selected) >= max_links:
                    break

    return selected


def _extract_page_metadata(soup: BeautifulSoup) -> tuple[str | None, str | None, str | None]:
    """Extract page title, meta description, and HTML language."""
    title = soup.title.get_text(" ", strip=True) if soup.title else None
    meta_desc = None
    desc_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    if desc_tag and desc_tag.get("content"):
        meta_desc = str(desc_tag["content"]).strip()

    html_tag = soup.find("html")
    lang = str(html_tag.get("lang")).strip() if html_tag and html_tag.get("lang") else None
    return title or None, meta_desc or None, lang


def _merge_unique(existing: list[str], additions: list[str]) -> list[str]:
    """Merge two lists while preserving order and uniqueness."""
    seen = set(existing)
    merged = list(existing)
    for item in additions:
        if item not in seen:
            seen.add(item)
            merged.append(item)
    return merged


async def _fetch_html(
    client: Any,
    url: str,
    logger: logging.Logger | None = None,
) -> tuple[str, str, dict[str, str], int] | None:
    """Fetch an HTML page safely, returning (final_url, html, headers, status_code)."""
    try:
        response = await client.get(url, follow_redirects=True)
    except Exception as exc:
        if logger:
            logger.debug("Request error for %s: %s", url, exc)
        return None

    content_type = (response.headers.get("content-type") or "").lower()
    if response.status_code >= 400 or ("html" not in content_type and "text" not in content_type):
        return None

    return (
        str(response.url),
        response.text,
        dict(response.headers),
        response.status_code,
    )


async def enrich_website(
    client: Any,
    raw_url: str,
    *,
    max_pages: int = 5,
    include_social: bool = True,
    include_phones: bool = True,
    include_tech: bool = True,
    logger: logging.Logger | None = None,
) -> dict[str, Any]:
    """Crawl a company website and return structured contact & enrichment data."""
    normalized_url = normalize_website_url(raw_url)
    root_domain = extract_root_host(normalized_url)

    home_res = await _fetch_html(client, normalized_url, logger=logger)
    if not home_res:
        return {
            "inputUrl": raw_url,
            "finalUrl": normalized_url,
            "domain": root_domain,
            "status": "failed",
            "companyTitle": None,
            "metaDescription": None,
            "language": None,
            "primaryEmail": None,
            "emails": [],
            "emailsCount": 0,
            "primaryPhone": None,
            "phones": [],
            "linkedinUrl": None,
            "twitterUrl": None,
            "instagramUrl": None,
            "facebookUrl": None,
            "socialLinks": {},
            "techSignals": [],
            "pagesScanned": 0,
            "scannedUrls": [],
        }

    final_url, home_html, home_headers, _ = home_res
    root_domain = extract_root_host(final_url) or root_domain
    home_soup = BeautifulSoup(home_html, "html.parser")
    home_text = home_soup.get_text(" ", strip=True)

    company_title, meta_description, language = _extract_page_metadata(home_soup)
    emails = extract_emails(home_soup, home_text, root_domain)
    phones = extract_phones(home_soup, home_text) if include_phones else []
    socials = extract_social_links(home_soup, final_url) if include_social else {}
    tech_signals = detect_tech_signals(home_html, home_headers) if include_tech else []
    scanned_urls = [final_url]

    subpages = discover_priority_links(
        home_soup,
        final_url,
        max_links=max(0, max_pages - 1),
    )

    for sub_url in subpages:
        sub_res = await _fetch_html(client, sub_url, logger=logger)
        if not sub_res:
            continue
        sub_final_url, sub_html, sub_headers, _ = sub_res
        if sub_final_url in scanned_urls:
            continue
        scanned_urls.append(sub_final_url)

        sub_soup = BeautifulSoup(sub_html, "html.parser")
        sub_text = sub_soup.get_text(" ", strip=True)

        emails = _merge_unique(emails, extract_emails(sub_soup, sub_text, root_domain))
        if include_phones:
            phones = _merge_unique(phones, extract_phones(sub_soup, sub_text))
        if include_social:
            sub_socials = extract_social_links(sub_soup, sub_final_url)
            for platform, urls in sub_socials.items():
                socials[platform] = _merge_unique(socials.get(platform, []), urls)
        if include_tech:
            tech_signals = _merge_unique(
                tech_signals, detect_tech_signals(sub_html, sub_headers)
            )

    clean_socials = {k: v for k, v in socials.items() if v}

    return {
        "inputUrl": raw_url,
        "finalUrl": final_url,
        "domain": root_domain,
        "status": "ok",
        "companyTitle": company_title,
        "metaDescription": meta_description,
        "language": language,
        "primaryEmail": emails[0] if emails else None,
        "emails": emails,
        "emailsCount": len(emails),
        "primaryPhone": phones[0] if phones else None,
        "phones": phones,
        "linkedinUrl": (clean_socials.get("linkedin") or [None])[0],
        "twitterUrl": (clean_socials.get("twitter") or [None])[0],
        "instagramUrl": (clean_socials.get("instagram") or [None])[0],
        "facebookUrl": (clean_socials.get("facebook") or [None])[0],
        "socialLinks": clean_socials,
        "techSignals": tech_signals,
        "pagesScanned": len(scanned_urls),
        "scannedUrls": scanned_urls,
    }
