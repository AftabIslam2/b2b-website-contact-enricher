"""Apify Actor entrypoint for B2B Website Contact, Email & Social Enricher."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
from apify import Actor

from src.enricher import DEFAULT_HEADERS, enrich_website

CHARGE_EVENT_NAME = "site-enriched"


async def main() -> None:
    """Run the B2B Website Contact Enricher Actor."""
    async with Actor:
        actor_input = await Actor.get_input() or {}

        raw_urls: list[str] = actor_input.get("urls") or []
        if not raw_urls:
            raise ValueError("Input 'urls' must contain at least one website URL.")

        max_pages: int = int(actor_input.get("maxPagesPerSite", 5))
        include_social: bool = bool(actor_input.get("includeSocialLinks", True))
        include_phones: bool = bool(actor_input.get("includePhones", True))
        include_tech: bool = bool(actor_input.get("includeTechSignals", True))
        max_concurrency: int = max(1, int(actor_input.get("maxConcurrency", 5)))
        timeout_sec: float = float(actor_input.get("requestTimeoutSec", 15))

        proxy_url: str | None = None
        proxy_input = actor_input.get("proxyConfiguration") or {}
        if proxy_input.get("useApifyProxy") or proxy_input.get("proxyUrls"):
            proxy_config = await Actor.create_proxy_configuration(
                actor_proxy_input=proxy_input
            )
            if proxy_config:
                proxy_url = await proxy_config.new_url()

        semaphore = asyncio.Semaphore(max_concurrency)
        budget_exhausted = False
        total_pushed = 0

        async with httpx.AsyncClient(
            headers=DEFAULT_HEADERS,
            proxy=proxy_url,
            timeout=httpx.Timeout(timeout_sec, connect=10.0),
        ) as client:

            async def process_url(raw_url: str) -> None:
                nonlocal budget_exhausted, total_pushed
                if budget_exhausted:
                    return

                async with semaphore:
                    if budget_exhausted:
                        return
                    try:
                        result = await enrich_website(
                            client,
                            raw_url,
                            max_pages=max_pages,
                            include_social=include_social,
                            include_phones=include_phones,
                            include_tech=include_tech,
                            logger=Actor.log,
                        )
                    except ValueError as exc:
                        Actor.log.warning("Skipping invalid URL %r: %s", raw_url, exc)
                        return

                    charge_result = await Actor.push_data(
                        [result],
                        charged_event_name=CHARGE_EVENT_NAME,
                    )
                    total_pushed += 1

                    if getattr(charge_result, "event_charge_limit_reached", False):
                        Actor.log.info(
                            "Max cost limit reached after %d websites. Stopping early.",
                            total_pushed,
                        )
                        budget_exhausted = True

            await asyncio.gather(*(process_url(url) for url in raw_urls))

        Actor.log.info("Enrichment complete. Total websites processed: %d", total_pushed)


if __name__ == "__main__":
    asyncio.run(main())
