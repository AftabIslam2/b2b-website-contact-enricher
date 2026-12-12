# B2B Website Contact, Email & Social Enricher

Fast, lightweight Apify Actor that enriches any list of company websites or domains with emails, phone numbers, social media profiles, company metadata, and tech stack signals. Built for lead generation agencies, **Clay**, **n8n**, **Make**, and AI sales workflows.

## Key Features

- **Smart Contact Discovery:** Scans each site's homepage plus prioritized subpages (`/contact`, `/about`, `/team`, `/imprint`, `/support`) automatically.
- **Clean Email Extraction:** Captures `mailto:` and visible emails, filters out image/placeholder junk (`.png`, `example.com`, `sentry.io`, etc.), and ranks domain-matching emails first (`primaryEmail`).
- **Phone Number Extraction:** Extracts `tel:` links and international phone numbers while avoiding date false positives.
- **Social Profile Links:** Extracts clean profile URLs for LinkedIn, X/Twitter, Instagram, Facebook, YouTube, TikTok, and GitHub (ignoring share/intent buttons).
- **Tech Stack Signals:** Detects popular platforms and tools such as Shopify, WordPress, Webflow, HubSpot, Intercom, Zendesk, Klaviyo, Stripe, and Google Tag Manager.
- **High Concurrency & Low Cost:** Runs asynchronously without heavy headless browsers, keeping platform usage minimal.

## Input Example

```json
{
  "urls": [
    "https://apify.com",
    "https://stripe.com"
  ],
  "maxPagesPerSite": 5,
  "includeSocialLinks": true,
  "includePhones": true,
  "includeTechSignals": true,
  "maxConcurrency": 5,
  "requestTimeoutSec": 15,
  "proxyConfiguration": {
    "useApifyProxy": false
  }
}
```

## Output Example

```json
{
  "inputUrl": "https://acmerobotics.io",
  "finalUrl": "https://acmerobotics.io",
  "domain": "acmerobotics.io",
  "status": "ok",
  "companyTitle": "Acme Robotics — Industrial Automation",
  "metaDescription": "Smart warehouse robots built for speed.",
  "language": "en",
  "primaryEmail": "hello@acmerobotics.io",
  "emails": [
    "hello@acmerobotics.io",
    "sales@acmerobotics.io"
  ],
  "emailsCount": 2,
  "primaryPhone": "+1 (415) 555-0199",
  "phones": [
    "+1 (415) 555-0199"
  ],
  "linkedinUrl": "https://www.linkedin.com/company/acme-robotics",
  "twitterUrl": "https://x.com/acmerobotics",
  "instagramUrl": null,
  "facebookUrl": null,
  "socialLinks": {
    "linkedin": ["https://www.linkedin.com/company/acme-robotics"],
    "twitter": ["https://x.com/acmerobotics"],
    "github": ["https://github.com/acmerobotics"]
  },
  "techSignals": [
    "Google Tag Manager",
    "Stripe"
  ],
  "pagesScanned": 3,
  "scannedUrls": [
    "https://acmerobotics.io",
    "https://acmerobotics.io/contact",
    "https://acmerobotics.io/about"
  ]
}
```

## Use Cases

- **B2B Lead Enrichment (Clay / n8n / Make):** Turn raw lists of company domains from Google Maps or directories into actionable emails, phones, and LinkedIn URLs.
- **Cold Outreach & Sales Prospecting:** Find decision-maker contact pages and verify which CMS or marketing tools a prospect already runs.
- **Agency Market Research:** Audit tech stacks and social presence across hundreds of target businesses in seconds.
