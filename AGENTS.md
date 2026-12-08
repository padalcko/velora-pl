# VELORA project rules

- The public site is Polish only (`lang="pl"`). Do not add language variants or unnecessary hreflang.
- Blog listing cards must NEVER contain images, covers, thumbnails, or other photographs. This applies to every blog card, including newly added articles. Article body images and social metadata images are separate from listing cards.
- Keep the VELORA palette, typography, shared header/footer, and mobile-first layout. Do not duplicate header navigation in the footer.
- Use the shared logo asset in header and footer. Protect VELORA and Raccoon SEO Studio with `translate="no"` and `notranslate`.
- Keep the Raccoon SEO Studio credit and its working external link on every page.
- Keep HTML, CSS, and JavaScript readable with two-space indentation. Use Prettier; never minify source HTML or format vendor/binary/SVG files.
- Published HTML `<main>` content is the source for Markdown, sitemap, llms files, and AI catalog. Run `python3 scripts/build-site.py` after adding or changing a content page, then `python3 scripts/build-site.py --check` once.
- Every published content page needs a Markdown counterpart and unique title, description, H1, canonical, robots, OG, Twitter, and relevant JSON-LD. Keep one stable VELORA `@id` and consistent NAP from `scripts/site-config.json`.
- Use factual, cautious Polish content for SEO, GEO, and AEO. Do not invent business details, staff qualifications, equipment specifications, outcomes, dates, ratings, or social links.
- Keep `sitemap.xml`, `llms.txt`, `llms-full.txt`, and `ai-catalog.json` synchronized with canonical HTML. Never add Markdown to the sitemap.
- Avoid broad audits and repeated successful checks. Do not commit, push, or deploy without an explicit user request.
