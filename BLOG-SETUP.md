# Add Travel Guides to your existing website

This update adds a blog at `/blog/`, an article template at `/blog/your-url-slug/`, a Travel guides menu/footer link, and two Pages CMS editor sections. It uses the same GitHub repository and Cloudflare build settings as your current site.

## Install the update once

1. Sign in to the GitHub account you already use. Its email can be different from your ChatGPT email.
2. Open https://github.com/masarmakkahtaxi/masar-makkah-taxi on branch `main`.
3. Extract **Masar-Travel-Guides-Update.zip** on your computer.
4. Choose **Add file → Upload files**. Drag the extracted contents into the repository root, keeping the supplied folder structure. Upload the files, not the ZIP itself or an extra outer folder. Include `.pages.yml`.
5. Commit the changes to `main`. The update contains only changed/new files; it does not include or replace your existing homepage, contact, FAQs, routes, business settings or WhatsApp number.
6. Wait for a successful Cloudflare deployment. Refresh Pages CMS; **Travel guides overview** and **Blog / Travel guides** should appear.
7. Open your website's `/blog/` page. It starts with an empty state until you publish the first guide. The empty archive is marked `noindex` and omitted from the sitemap; these restrictions are removed automatically when a guide is published.

No new hosting, database, domain, paid theme or build command is needed. This update assumes your existing GitHub → Cloudflare publishing connection is working. If saving in Pages CMS does not start a Cloudflare deployment, finish that connection first.

## Publish your first guide

1. In Pages CMS, open **Blog / Travel guides**.
2. Open the included **What to share before booking your Umrah transfer** draft, or create a new entry.
3. Enter the title, short introduction, SEO title, SEO description and article body. Set a short URL slug such as `jeddah-airport-pickup-guide`.
4. Set the actual publication date. Leave **Last updated** blank until a meaningful later revision. Future scheduling is not included.
5. Optionally select a cover image and add its description/caption. The included airport image is an AI illustration and is labelled as such.
6. Choose relevant transfers under **Related transfer routes**. Only select published routes.
7. Review the content, turn on **Publish this guide**, and save. Confirm the Cloudflare deployment succeeds.

The new guide appears automatically in the blog listing and sitemap. The listing shows nine articles per page and adds pagination as needed. No ZIP uploads are needed for future articles.

## What the article template includes

- Clear title, introduction, publication date and optional meaningful update date.
- Optional real author byline; otherwise the business is shown as the author/publisher.
- Reading-time estimate, cover image and caption.
- Formatted text, headings, lists, images and links.
- Automatic desktop table of contents from article headings.
- Links to related transfer routes and other published guides.
- Article and breadcrumb structured data, canonical URL and social sharing metadata.
- Sitemap entries using the article's actual update/publication date.

The publishing toggle keeps drafts off the public website and sitemap. Your repository is publicly readable, so an unpublished draft remains visible to someone browsing its source on GitHub. Do not put private passenger details or confidential material into an article draft.

## Useful first topics

These are editorial ideas, not claims of measured keyword volume:

1. Jeddah Airport to Makkah: how to arrange your pickup.
2. Makkah to Madinah: planning a hotel-to-hotel transfer.
3. Travelling for Umrah with children: transfer preparation checklist.
4. How to describe your luggage when booking a private transfer.
5. Planning an airport departure from your Makkah hotel.

Use your driver's real experience, original photos and specific answers to passenger questions. Do not invent travel times, fares, credentials or firsthand experiences. Link each guide naturally to its relevant transfer page. Check official sources before publishing changeable claims about visas, permits, airport rules or transport schedules.

Useful original content can support organic discovery, but adding a blog or structured data does not guarantee Google rankings or AI recommendations. Keep each guide accurate and useful rather than publishing many near-duplicate pages.

Keep published slugs stable. If you must change one, add its old path and new live path under Site settings → Moved-page redirects. Do not change the date merely to make an old guide appear fresh.

## Verification

Local checks cover existing pages, draft exclusion, new articles, metadata, structured data, internal links, related routes, pagination, dates and unpublishing. Account publishing is verified only after the update is committed and Cloudflare reports a successful deployment.

Official references:
- https://developers.google.com/search/docs/fundamentals/creating-helpful-content
- https://developers.google.com/search/docs/appearance/structured-data/article
- https://pagescms.org/docs/configuration/fields/reference/
