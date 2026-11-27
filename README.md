# Masar Makkah Taxi — editable website

The existing website design, ten published page addresses, images and WhatsApp enquiry form are preserved. Content now lives in editable files, with Pages CMS providing the editing dashboard and Cloudflare Pages building the public site from GitHub.

**Start with SETUP.html.** This is a GitHub source package, not a ZIP to upload directly to the existing Cloudflare project.

## Cloudflare build settings

| Setting | Value |
| --- | --- |
| Project type | Pages, connected to GitHub |
| Suggested new project name | masar-makkah-cms |
| Production branch | main |
| Framework preset | None |
| Build command | `python3 -m pip install -r requirements.txt && python3 tools/build.py` |
| Build output directory | `dist` |
| Root directory | Leave blank |

The `.python-version` file pins Python. The four Python package versions are pinned in `requirements.txt`. No Node installation, database, API token, or custom CMS server is needed for this approach.

## Editor

Open https://app.pagescms.org, sign in with GitHub, install its GitHub App for this repository, and choose the `main` branch. `.pages.yml` already defines the editor; do not replace it with a starter configuration.

- **Site settings & WhatsApp:** Saudi number, branding, shared banner, extra menu links and redirects.
- **Homepage:** text, photos, three benefits, three steps and checklist.
- **Frequently asked questions:** add, edit, reorder and remove questions.
- **Routes overview:** introduction and additional itinerary information.
- **Transfer routes:** create and edit routes; choose photo, pickup, destination, display order, content and SEO fields.
- **Pages & articles:** create pages using the shared page template; edit About, Privacy and Booking terms.
- **Contact page:** contact introduction and preparation instructions.

The editor manages content within the existing templates. It is not a Shopify theme editor, a WordPress plugin host, or a full drag-and-drop layout builder. Layout and some standard form/interface labels remain in templates and JavaScript.

## Daily workflow

Save content in Pages CMS on `main`. It creates a GitHub commit. Cloudflare starts a build and publishes it if checks pass. Changes are not instant: confirm a successful deployment before checking the live page. A failed build leaves the last successful deployment live.

Add a route by creating a **Transfer routes** entry, completing the fields and switching on **Publish this page**. Published routes appear on the homepage, route list and sitemap automatically. New pickup/destination names are added to the homepage form.

Add an ordinary page or article under **Pages & articles**. Use a short URL slug such as `umrah-transfer-tips`. Publish it before adding a link under **Site settings → Extra menu links**, or linking to it from another page. This template does not include a separate blog archive.

Leave the WhatsApp number blank until the Saudi SIM is ready. Enter the real number as `9665` followed by eight digits, with no spaces or `+`. All WhatsApp buttons then use that number. Sending an enquiry is not a confirmed booking.

## SEO and page addresses

Editing and publishing content does not reset SEO. Keep existing URLs stable, retain useful content, and maintain internal links. No platform or template guarantees rankings.

Existing page addresses are protected by `content/protected-urls.json`. Removing one without a redirect stops the build. If a route genuinely must move, change its slug and then add the old/new paths under **Site settings → Moved-page redirects**. Both paths must end with `/`. Save the redirect as the next change; the intermediate failed build leaves the previous site live. Update internal links to the new path. New pages should also keep stable slugs; when they become important published URLs, a developer can add them to the protected list.

Deleting CMS entries is disabled to reduce accidental loss; use the publishing toggle for drafts. The safety checks will stop removal of protected pages or pages that still have internal links.

## Local development

Requires Python 3.10 or newer; the deployment is pinned to 3.12.12.

```bash
python3 -m pip install -r requirements.txt
python3 tools/build.py
python3 tools/test_build.py
```

`public/` contains source assets and HTTP headers. `templates/` contains Jinja layouts. `content/` contains CMS-editable JSON. Build output is written to `dist/` only after validation. Do not edit generated `dist/` files: the next build replaces them. `.build/` is temporary staging.

The build checks missing local links/images, duplicate IDs, page headings, metadata, structured data, duplicate or reserved page paths, invalid WhatsApp numbers and removal of protected URLs. The tests exercise edits, new routes/pages, drafts, redirects and failure handling. External links and factual/business claims still need human review.

## Status at delivery

Prepared and tested locally; not connected to a GitHub account, Pages CMS account or new Cloudflare project yet. Your current live project has not been changed. The complete account connection and publish cycle must be verified after setup. The WhatsApp number is intentionally blank. Images remain illustrations; replace them with authorized real photos when available.

## Official instructions

- Pages CMS: https://pagescms.org/docs/quick-start/
- Cloudflare Git integration: https://developers.cloudflare.com/pages/get-started/git-integration/
- Build configuration: https://developers.cloudflare.com/pages/configuration/build-configuration/
- Direct Upload limitation: https://developers.cloudflare.com/pages/get-started/direct-upload/
- Custom domains: https://developers.cloudflare.com/pages/configuration/custom-domains/
