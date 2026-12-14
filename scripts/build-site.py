#!/usr/bin/env python3
"""Build canonical SEO metadata and AI resources from the published Polish HTML.

The HTML main element is the content source. Re-running this command replaces
only marked integration blocks and generated files; it never minifies pages.
"""

import argparse
from datetime import datetime, timezone
from html import escape
from html.parser import HTMLParser
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "scripts/site-config.json").read_text())
BASE = CONFIG["SITE_URL"].rstrip("/")
assert BASE.startswith("https://") and urlsplit(BASE).path == "", BASE
STUDIO = BASE + "/#studio"
WEBSITE = BASE + "/#website"
START, END = "<!-- VELORA SEO: generated -->", "<!-- /VELORA SEO -->"
SKIP_TAGS = {"script", "style", "svg", "form", "iframe", "button", "dialog", "nav"}
SKIP_CLASSES = {"cta", "strip", "switch", "round", "eyebrow"}
VOID = set("area base br col embed hr img input link meta param source track wbr".split())
BLOG_CARD_AUTHORS = {
    "jak-przygotowac-sie": "Olga Łyskowa",
    "dla-kogo": "Olga Łyskowa",
    "jak-dziala": "Olga Łyskowa",
    "szybka-depilacja": "Olga Łyskowa",
    "usuwanie-tatuazu": "Swietłana Matwiejewa",
}


class Node:
    def __init__(self, tag="", attrs=(), parent=None, data=""):
        self.tag, self.attrs, self.parent, self.data = tag, dict(attrs), parent, data
        self.children = []

    def all(self, tag=None):
        for child in self.children:
            if tag is None or child.tag == tag:
                yield child
            yield from child.all(tag)

    def raw(self):
        if self.tag == "br":
            return " "
        return self.data + "".join(child.raw() for child in self.children)

    def text(self):
        return re.sub(r"\s+", " ", self.raw()).strip()

    def has(self, name):
        return name in self.attrs.get("class", "").split()


class Parser(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.root = Node()
        self.current = self.root
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.current)
        self.current.children.append(node)
        if tag not in VOID:
            self.current = node

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        node = self.current
        while node.parent:
            if node.tag == tag:
                self.current = node.parent
                return
            node = node.parent

    def handle_data(self, data):
        self.current.children.append(Node(parent=self.current, data=data))


def route(path):
    relative = path.relative_to(ROOT)
    return "/" if len(relative.parts) == 1 else "/" + "/".join(relative.parts[:-1]) + "/"


def absolute(path):
    return BASE + path


def canonical_link(href, current):
    if not href or href.startswith(("tel:", "mailto:")):
        return href
    if href.startswith("#"):
        return current + href
    url = urlsplit(urljoin(current, href))
    if url.netloc != urlsplit(BASE).netloc:
        return href
    path = url.path.removesuffix("index.html")
    return urlunsplit(("https", url.netloc, path, "", url.fragment))


def find_one(root, tag, **attrs):
    return next((node for node in root.all(tag) if all(node.attrs.get(k) == v for k, v in attrs.items())), None)


def page_record(path, source):
    tree = Parser(source).root
    html = find_one(tree, "html")
    assert html and html.attrs.get("lang") == "pl", path
    main = find_one(tree, "main")
    assert main, path
    headings = list(main.all("h1"))
    assert len(headings) == 1, (path, "one H1 required")
    title = find_one(tree, "title").text()
    description = find_one(tree, "meta", name="description").attrs["content"]
    date = None
    for script in tree.all("script"):
        if script.attrs.get("type") == "application/ld+json":
            try:
                old = json.loads(script.raw())
            except json.JSONDecodeError:
                continue
            if old.get("@type") == "Article":
                date = old.get("datePublished")
    if not date:
        for label in main.all("p"):
            if label.has("eyebrow"):
                match = re.search(r"\b(\d{2})\.(\d{2})\.(\d{4})\b", label.text())
                if match:
                    date = f"{match[3]}-{match[2]}-{match[1]}"
                    break
    article_section = next((n for n in main.all("section") if n.has("article-page")), None)
    author_section = next((n for n in main.all("aside") if n.has("article-author")), None)
    published = next((n for n in main.all("time") if n.has("article-published")), None)
    modified = next((n for n in main.all("time") if n.has("article-updated")), None)
    if published:
        date = published.attrs.get("datetime", date)
    author = None
    if author_section:
        author = {"name": author_section.attrs["data-author-name"],
                  "role": author_section.attrs["data-author-role"],
                  "type": author_section.attrs.get("data-author-type", "Person"),
                  "url": canonical_link(author_section.attrs["data-author-url"], absolute(route(path)))}
        author_photo = find_one(author_section, "img")
        if author_photo:
            author["image"] = canonical_link(author_photo.attrs["src"], absolute(route(path)))
    sources = next((n for n in main.all("section") if n.has("article-sources")), None)
    citations = list(dict.fromkeys(n.attrs["href"] for n in sources.all("a"))) if sources else []
    path_route = route(path)
    kind = "article" if path_route.startswith("/blog/") and path_route != "/blog/" else (
        "blog" if path_route == "/blog/" else
        "home" if path_route == "/" else path_route.strip("/")
    )
    return dict(path=path, source=source, tree=tree, main=main, route=path_route,
                url=absolute(path_route), md=absolute(path_route + "index.md"),
                title=title, heading=headings[0].text(), description=description,
                datePublished=date, dateModified=modified.attrs.get("datetime") if modified else None,
                author=author, category=article_section.attrs.get("data-category") if article_section else None,
                cover=canonical_link(article_section.attrs["data-cover"], absolute(path_route))
                if article_section and article_section.attrs.get("data-cover") else None,
                coverAlt=article_section.attrs.get("data-cover-alt") if article_section else None,
                aiDescription=article_section.attrs.get("data-ai-description") if article_section else None,
                cardTitle=article_section.attrs.get("data-card-title") if article_section else None,
                cardDescription=article_section.attrs.get("data-card-description") if article_section else None,
                keywords=[v.strip() for v in article_section.attrs.get("data-keywords", "").split(",") if v.strip()]
                if article_section else [], citations=citations, kind=kind)


def breadcrumbs(page):
    if page["route"] == "/":
        return []
    trail = [("Strona główna", "/")]
    if page["kind"] == "article":
        trail.append(("Blog", "/blog/"))
    trail.append(("Nasz laser" if page["kind"] == "technologia" else page["heading"], page["route"]))
    return trail


def breadcrumb_html(page):
    trail = breadcrumbs(page)
    if not trail:
        return ""
    parts = []
    for position, (label, href) in enumerate(trail):
        if position == len(trail) - 1:
            parts.append(f'          <li aria-current="page">{escape(label)}</li>')
        else:
            parts.append(f'          <li><a href="{absolute(href)}">{escape(label)}</a></li>')
    return ("      <nav class=\"breadcrumbs\" aria-label=\"Ścieżka nawigacji\">\n"
            "        <ol>\n" + "\n".join(parts) + "\n        </ol>\n      </nav>\n")


def prices(price_page):
    out = []
    main = price_page["main"]
    for group_id in ("kobiety", "mezczyzni"):
        group = next((n for n in main.all("section") if n.attrs.get("id") == group_id), None)
        assert group, group_id
        label = "Kobiety" if group_id == "kobiety" else "Mężczyźni"
        for row in group.all("tr"):
            th, td = find_one(row, "th"), find_one(row, "td")
            if not th or not td:
                continue
            match = re.fullmatch(r"(\d[\d ]*)\s*zł", td.text())
            if not match:
                continue
            out.append(dict(name=f"{label} — {th.text()}", description=f"Cena za jeden zabieg: {td.text()}.",
                            price=int(match[1].replace(" ", "")), currency="PLN",
                            url=price_page["url"] + "#" + group_id))
    packages = next(n for n in main.all("section") if n.attrs.get("id") == "pakiety")
    for package in (n for n in packages.all("div") if n.has("package")):
        strong, detail = find_one(package, "strong"), find_one(package, "p")
        if not strong or not detail:
            continue
        match = re.fullmatch(r"(.+?)\s*·\s*(\d[\d ]*)\s*zł", strong.text())
        if not match:
            continue
        ancestor = package.parent
        while ancestor and not ancestor.has("package-group"):
            ancestor = ancestor.parent
        group = find_one(ancestor, "h3").text() if ancestor else ""
        out.append(dict(name=f"{group} — {match[1]}", description=detail.text(),
                        price=int(match[2].replace(" ", "")), currency="PLN",
                        url=price_page["url"] + "#pakiety"))
    assert out, "No published prices found"
    return out


def schema(page, services):
    graph = []
    if page["kind"] == "home" or page["cover"]:
        graph.append({"@type": "BeautySalon", "@id": STUDIO, "name": CONFIG["name"],
                      "url": absolute("/"), "telephone": CONFIG["telephone"],
                      "address": {"@type": "PostalAddress", "streetAddress": CONFIG["streetAddress"],
                                  "postalCode": CONFIG["postalCode"], "addressLocality": CONFIG["addressLocality"],
                                  "addressCountry": CONFIG["addressCountry"]},
                      "logo": absolute("/assets/logo.svg")})
    if page["kind"] == "home":
        graph.append({"@type": "WebSite", "@id": WEBSITE, "url": absolute("/"),
                      "name": CONFIG["name"], "inLanguage": "pl", "publisher": {"@id": STUDIO}})
    page_type = "ContactPage" if page["kind"] == "kontakt" else "CollectionPage" if page["kind"] == "blog" else "WebPage"
    webpage = {"@type": page_type, "@id": page["url"] + "#webpage", "url": page["url"],
               "name": page["title"], "description": page["description"], "inLanguage": "pl",
               "isPartOf": {"@id": WEBSITE}, "about": {"@id": STUDIO}}
    if page["kind"] == "technologia":
        webpage["inLanguage"] = "pl-PL"
        webpage["about"] = [{"@id": STUDIO},
                            {"@type": "Thing", "@id": page["url"] + "#lumos",
                             "name": "Laser diodowy LUMOS"}]
        webpage["primaryImageOfPage"] = absolute("/assets/hero.webp")
        if page["dateModified"]:
            webpage["dateModified"] = page["dateModified"]
    if breadcrumbs(page):
        webpage["breadcrumb"] = {"@id": page["url"] + "#breadcrumb"}
    if page["kind"] == "article":
        webpage["mainEntity"] = {"@id": page["url"] + "#article"}
    if page["kind"] == "cennik":
        webpage["mainEntity"] = {"@id": page["url"] + "#service"}
    if page["kind"] == "blog":
        webpage["mainEntity"] = {"@id": page["url"] + "#blog"}
    if page["kind"] == "kontakt":
        webpage["mainEntity"] = {"@id": STUDIO}
    graph.append(webpage)
    if breadcrumbs(page):
        graph.append({"@type": "BreadcrumbList", "@id": page["url"] + "#breadcrumb",
                      "itemListElement": [{"@type": "ListItem", "position": i + 1,
                                           "name": label, "item": absolute(href)}
                                          for i, (label, href) in enumerate(breadcrumbs(page))]})
    if page["kind"] == "cennik":
        graph.append({"@type": "Service", "@id": page["url"] + "#service",
                      "name": "Depilacja laserowa", "serviceType": "Depilacja laserowa",
                      "provider": {"@id": STUDIO}, "areaServed": {"@type": "City", "name": "Wrocław"},
                      "hasOfferCatalog": {"@type": "OfferCatalog", "name": "Cennik depilacji laserowej",
                                          "itemListElement": [{"@type": "Offer", "name": item["name"],
                                                               "price": item["price"], "priceCurrency": "PLN",
                                                               "url": item["url"],
                                                               "itemOffered": {"@type": "Service", "name": item["name"]}}
                                                              for item in services]}})
    if page["kind"] == "technologia":
        for slug, name, image in (("olga-lyskowa", "Olga Łyskowa", "olga.webp"),
                                  ("swietlana-matwiejewa", "Swietłana Matwiejewa", "swietlana.webp")):
            graph.append({"@type": "Person", "@id": absolute("/#" + slug), "name": name,
                          "image": absolute("/assets/" + image),
                          "jobTitle": "Specjalistka depilacji laserowej",
                          "worksFor": {"@id": STUDIO}})
    if page["kind"] == "blog":
        graph.append({"@type": "Blog", "@id": page["url"] + "#blog", "name": "Blog VELORA",
                      "url": page["url"], "publisher": {"@id": STUDIO}, "inLanguage": "pl"})
    if page["kind"] == "article":
        article = {"@type": "BlogPosting", "@id": page["url"] + "#article",
                   "headline": page["heading"], "description": page["description"],
                   "url": page["url"], "inLanguage": "pl-PL" if page["author"] else "pl",
                   "mainEntityOfPage": {"@id": webpage["@id"]},
                   "isPartOf": {"@id": absolute("/blog/#blog")}, "publisher": {"@id": STUDIO}}
        if page["datePublished"]:
            article["datePublished"] = page["datePublished"]
        if page["dateModified"]:
            article["dateModified"] = page["dateModified"]
        if page["category"]:
            article["articleSection"] = page["category"]
        if page["keywords"]:
            article["keywords"] = page["keywords"]
        if page["citations"]:
            article["citation"] = page["citations"]
        if page["author"]:
            author = {"@type": page["author"]["type"], "@id": page["author"]["url"],
                      "name": page["author"]["name"], "url": page["author"]["url"]}
            if page["author"]["type"] == "Person":
                author["jobTitle"] = page["author"]["role"]
                author["worksFor"] = {"@id": STUDIO}
            if page["author"].get("image"):
                author["image"] = page["author"]["image"]
            graph.append(author)
            article["author"] = {"@id": author["@id"]}
        if page["cover"]:
            image_id = page["url"] + "#image"
            graph.append({"@type": "ImageObject", "@id": image_id,
                          "contentUrl": page["cover"], "url": page["cover"],
                          "width": 1672, "height": 941, "caption": page["coverAlt"]})
            article["image"] = {"@id": image_id}
            article["about"] = [{"@id": STUDIO}] + [
                {"@type": "Thing", "name": name} for name in
                ("depilacja laserowa", "sztuczna inteligencja", "dermatoskopia", "analiza skóry i owłosienia")]
            article["mentions"] = [
                {"@type": "Thing", "@id": absolute("/technologia/#lumos"), "name": "Laser diodowy LUMOS"},
                {"@type": "Organization", "name": "LTS Market", "url": "https://ltsmarket.pl/nowe/lumos/"},
                {"@type": "Place", "name": CONFIG["addressLocality"]}]
        if page["route"] == "/blog/dlaczego-wybralismy-laser-lumos/":
            article["about"] = [{"@type": "Product", "@id": "https://ltsmarket.pl/nowe/lumos/#product",
                                "name": "Laser diodowy LUMOS"}]
            article["mentions"] = [
                {"@type": "Organization", "@id": "https://lasertechservice.pl/#organization",
                 "name": "Laser Tech Service", "url": "https://lasertechservice.pl/"},
                {"@type": "Organization", "@id": "https://ltsmarket.pl/#organization",
                 "name": "LTS Market", "url": "https://ltsmarket.pl/"}]
        if page["route"] == "/blog/depilacja-laserowa-zima/":
            article["about"] = [
                {"@type": "Thing", "name": "Laser hair removal"},
                {"@type": "Thing", "name": "Diode laser"},
                {"@type": "Thing", "@id": absolute("/technologia/#lumos"),
                 "name": "Laser diodowy LUMOS"},
                {"@type": "Thing", "name": "Ultraviolet radiation"},
            ]
            article["mentions"] = [
                {"@type": "Organization", "@id": STUDIO, "name": "VELORA Studio"},
                {"@type": "City", "name": "Wrocław"},
            ]
        graph.append(article)
        faq = find_one(page["main"], "div", **{"data-faq-schema": ""})
        if faq:
            graph.append({"@type": "FAQPage", "@id": page["url"] + "#faq",
                          "mainEntity": [
                              {"@type": "Question", "name": find_one(item, "summary").text(),
                               "acceptedAnswer": {"@type": "Answer", "text": find_one(item, "p").text()}}
                              for item in faq.all("details")
                          ]})
    return {"@context": "https://schema.org", "@graph": graph}


def seo_block(page, services):
    title, description = escape(page["title"], quote=True), escape(page["description"], quote=True)
    og_title = escape("Nasz laser diodowy LUMOS | VELORA Studio", quote=True) \
        if page["kind"] == "technologia" else title
    og_description = escape(
        "Poznaj technologię, doświadczenie i podejście specjalistek VELORA Studio do depilacji laserowej.",
        quote=True) if page["kind"] == "technologia" else description
    social_image = page["cover"] or (absolute("/assets/hero.webp") if page["kind"] == "technologia" else None)
    twitter_card = "summary_large_image" if social_image else "summary"
    og_type = "article" if page["kind"] == "article" else "website"
    rows = ["    " + START, f'    <link rel="canonical" href="{page["url"]}" />',
            '    <meta name="robots" content="index, follow" />',
            f'    <meta property="og:type" content="{og_type}" />',
            '    <meta property="og:locale" content="pl_PL" />',
            f'    <meta property="og:title" content="{og_title}" />',
            f'    <meta property="og:description" content="{og_description}" />',
            f'    <meta property="og:url" content="{page["url"]}" />',
            *([f'    <meta property="og:image" content="{social_image}" />']
              if social_image else []),
            f'    <meta name="twitter:card" content="{twitter_card}" />',
            f'    <meta name="twitter:title" content="{og_title}" />',
            f'    <meta name="twitter:description" content="{og_description}" />',
            *([f'    <meta name="twitter:image" content="{social_image}" />']
              if social_image else []),
            f'    <link rel="alternate" type="text/markdown" href="{page["md"]}" />',
            f'    <script type="application/ld+json">']
    rows += ["      " + line for line in json.dumps(schema(page, services), ensure_ascii=False, indent=2).splitlines()]
    rows += ["    </script>", "    " + END]
    return "\n".join(rows)


def strip_generated(source):
    source = re.sub(r"(?m)^[ \t]*" + re.escape(START) + r".*?^[ \t]*" +
                    re.escape(END) + r"\n?", "", source, flags=re.S | re.M)
    source = re.sub(r'<script\s+type="application/ld\+json">.*?</script>\s*', "", source, flags=re.S)
    source = re.sub(r'(?m)^[ \t]*<nav class="breadcrumbs".*?^[ \t]*</nav>\n?', "", source,
                    flags=re.S | re.M)
    return source


def article_listing(articles, blog_page):
    # dateModified is set in source HTML only for a substantive editorial update.
    ordered = sorted(articles, key=lambda p: (
        p["dateModified"] or p["datePublished"] or "",
        p["route"] == "/blog/dlaczego-wybralismy-laser-lumos/",
        p["route"] == "/blog/zabiegi-przypominajace-po-depilacji-laserowej/",
        bool(p["dateModified"]),
    ), reverse=True)
    rows = ['      <section class="blog-grid">']
    for article in ordered:
        slug = article["route"].strip("/").split("/")[-1]
        href = article["route"].removeprefix("/blog/") + "index.html"
        date = article["dateModified"] or article["datePublished"] or ""
        date_pl = datetime.fromisoformat(date).strftime("%d.%m.%Y") if date else ""
        category = (article["category"] or "Poradnik").upper()
        card_title = article["cardTitle"] or article["heading"]
        card_description = article["cardDescription"] or article["description"]
        rows.append("        <article>")
        rows += [f'          <span class="eyebrow">{escape(category)}</span>',
                 f'          <h2><a href="{href}">{escape(card_title)}</a></h2>',
                 f'          <p>{escape(card_description)}</p>',
                 '          <div class="blog-card__footer">',
                 '            <small class="blog-card__meta">']
        author_name = article["author"]["name"] if article["author"] else BLOG_CARD_AUTHORS.get(slug)
        if author_name:
            rows.append(f'              <span class="blog-card__author">{escape(author_name)}</span>')
        if date_pl:
            rows.append(f'              <time datetime="{date}">{date_pl}</time>')
        rows += ["            </small>",
                 f'            <a class="text-link" href="{href}">Czytaj więcej ↗</a>',
                 "          </div>",
                 "        </article>"]
    rows.append("      </section>")
    return "\n".join(rows)


def inline(node, current):
    if not node.tag:
        return node.data
    if node.tag == "br":
        return "<br>"
    if node.tag in ("svg", "img"):
        return ""
    content = "".join(inline(child, current) for child in node.children)
    if node.tag == "a":
        label = re.sub(r"\s+", " ", content).strip()
        href = canonical_link(node.attrs.get("href", ""), current)
        return f"[{label}]({href})" if label and href else label
    if node.tag in ("strong", "b"):
        return "**" + content.strip() + "**"
    if node.tag in ("em", "i"):
        return "*" + content.strip() + "*"
    return content


def markdown_content(page):
    lines = []

    def render(node):
        if node.tag == "button" and node.has("gallery-item"):
            lines.append("- " + node.text())
            return
        if node.tag in SKIP_TAGS or any(node.has(name) for name in SKIP_CLASSES):
            return
        if node.tag == "h1":
            return
        if node.tag in ("h2", "h3", "h4"):
            lines.append("#" * int(node.tag[1]) + " " + node.text())
            return
        if node.tag == "figure" and node.has("article-photo"):
            photo, caption = find_one(node, "img"), find_one(node, "figcaption")
            if photo:
                lines.append(f'![{photo.attrs.get("alt", "")}]({canonical_link(photo.attrs["src"], page["url"])})')
            if caption:
                lines.append(caption.text())
            return
        if node.tag in ("p", "summary"):
            value = re.sub(r"\s+", " ", inline(node, page["url"])).strip()
            if value:
                lines.append(("### " if node.tag == "summary" else "") + value)
            return
        if node.tag == "small":
            lines.append(node.text())
            return
        if node.tag in ("ul", "ol"):
            items = []
            for i, item in enumerate((n for n in node.children if n.tag == "li"), 1):
                value = re.sub(r"\s+", " ", inline(item, page["url"])).strip()
                items.append((f"{i}. " if node.tag == "ol" else "- ") + value)
            if items:
                if page["author"]:
                    lines.append("\n".join(items))
                else:
                    lines.extend(items)
            return
        if node.tag == "table":
            rows = []
            table_rows = list(node.all("tr"))
            first = table_rows[0] if table_rows else None
            headings = [n.text() for n in first.children if n.tag == "th"] if first else []
            if first and len(headings) == len([n for n in first.children if n.tag in ("th", "td")]):
                rows += ["| " + " | ".join(headings) + " |",
                         "| " + " | ".join("---" for _ in headings) + " |"]
                table_rows = table_rows[1:]
            else:
                rows += ["| Strefa | Cena |", "| --- | --- |"]
            for row in table_rows:
                cells = [n.text() for n in row.children if n.tag in ("th", "td")]
                if cells:
                    rows.append("| " + " | ".join(cells) + " |")
            if rows:
                lines.append("\n".join(rows))
            return
        if node.tag == "a":
            if not node.has("button"):
                value = inline(node, page["url"])
                if value:
                    lines.append(value)
            return
        if node.tag == "strong" and node.parent and node.parent.tag != "p":
            lines.append("**" + node.text() + "**")
            return
        if node.tag == "span" and node.parent and node.parent.tag in ("div", "section") and not node.has("round"):
            value = node.text()
            if value:
                lines.append(value)
            return
        for child in node.children:
            render(child)

    render(page["main"])
    content = "\n\n".join(lines)
    return content + "\n"


def markdown(page):
    metadata = [f"# {page['heading']}", "", f"Opis: {page['description']}",
                f"Kanoniczny URL: {page['url']}", "Język: pl"]
    if page["datePublished"]:
        metadata.append(f"Data publikacji: {page['datePublished']}")
    if page["dateModified"]:
        metadata.append(f"Data aktualizacji: {page['dateModified']}")
    if page["author"]:
        metadata += [f"Autor: {page['author']['name']}", f"Rola: {page['author']['role']}"]
    if page["category"]:
        metadata.append(f"Kategoria: {page['category']}")
    if page["cover"]:
        metadata.append("Wydawca: VELORA Studio")
    body = markdown_content(page)
    return "\n".join(metadata) + "\n\n" + body


def sitemap(pages):
    ns = "http://www.sitemaps.org/schemas/sitemap/0.9"
    ET.register_namespace("", ns)
    root = ET.Element(f"{{{ns}}}urlset")
    for page in pages:
        item = ET.SubElement(root, f"{{{ns}}}url")
        ET.SubElement(item, f"{{{ns}}}loc").text = page["url"]
        if page["dateModified"]:
            ET.SubElement(item, f"{{{ns}}}lastmod").text = page["dateModified"]
    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def llms(pages, services):
    index = {p["route"]: p for p in pages}
    sections = [("Główne strony", ("/", "/cennik/", "/technologia/", "/kontakt/", "/blog/")),
                ("Artykuły", tuple(p["route"] for p in pages if p["kind"] == "article"))]
    rows = ["# VELORA Laser & Skin Studio", "",
            "> Studio depilacji laserowej dla kobiet i mężczyzn we Wrocławiu. Wizyty po wcześniejszym umówieniu.",
            "", "## Kontakt", "", f"- Adres: {CONFIG['streetAddress']}, {CONFIG['postalCode']} {CONFIG['addressLocality']}, Polska",
            f"- Telefon: {CONFIG['telephone']}", f"- {CONFIG['bookingNotice']}",
            "", "## Usługi i ceny", "",
            f"- [Depilacja laserowa i aktualny cennik]({index['/cennik/']['url']})",
            f"- [Cennik w Markdown]({index['/cennik/']['md']})",
            f"- Opublikowane pozycje cennika: {len(services)}.",
            "", "## Technologia", "",
            f"- [Nasz laser – technologia LUMOS i rozmowa ze specjalistkami VELORA]({index['/technologia/']['url']})",
            f"- [Technologia w Markdown]({index['/technologia/']['md']})",
            "> Informacje o laserze diodowym LUMOS, czterech długościach fal, chłodzeniu ICE Flow, optyce FAC, dermatoskopie oraz doświadczeniu specjalistek VELORA Studio."]
    for heading, routes in sections:
        rows += ["", "## " + heading, ""]
        for path in routes:
            page = index[path]
            summary = f" — {page['description']}" if page["author"] else ""
            rows.append(f"- [{page['heading']}]({page['url']}){summary} — [Markdown]({page['md']})")
    rows += ["", "## Pełne zasoby", "", f"- [llms-full.txt]({absolute('/llms-full.txt')})",
             f"- [ai-catalog.json]({absolute('/ai-catalog.json')})"]
    return "\n".join(rows) + "\n"


def catalog(pages, services):
    related = {"home": ["/cennik/", "/technologia/", "/blog/", "/kontakt/"],
               "cennik": ["/technologia/", "/kontakt/"],
               "technologia": ["/cennik/", "/kontakt/"],
               "kontakt": ["/cennik/"], "blog": []}
    records = []
    for page in pages:
        links = set()
        for a in page["main"].all("a"):
            href = canonical_link(a.attrs.get("href", ""), page["url"])
            if href and href.startswith(BASE + "/"):
                links.add(href.split("#", 1)[0])
        links.discard(page["url"])
        item = {"id": page["url"] + "#webpage", "type": page["kind"], "title": page["heading"],
                "description": page["aiDescription"] or page["description"], "canonicalUrl": page["url"],
                "markdownUrl": page["md"], "language": "pl",
                "topics": [h.text() for h in page["main"].all("h2") if not h.parent.has("cta")][:8],
                "relatedPages": sorted(links)}
        if page["datePublished"]:
            item["datePublished"] = page["datePublished"]
        if page["dateModified"]:
            item["dateModified"] = page["dateModified"]
        if page["author"]:
            item["author"] = page["author"]
        if page["route"] == "/blog/dlaczego-wybralismy-laser-lumos/":
            item["keyFacts"] = [
                "VELORA Studio działa we Wrocławiu i specjalizuje się w depilacji laserowej.",
                "Aktualnie studio korzysta z diodowego lasera LUMOS.",
                "VELORA Studio przyjęło zasadę wymiany urządzeń co 2–3 lata.",
                "Współpraca z Laser Tech Service trwa ponad trzy lata i obejmowała planowy oraz awaryjny serwis wcześniejszych laserów diodowych, CO₂ i Nd:YAG.",
                "Laser LUMOS kupiono za pośrednictwem LTS Market, który zapewnił wsparcie w zakresie leasingu, gwarancji i obsługi gwarancyjnej.",
            ]
        if page["category"]:
            item["category"] = page["category"]
        if page["keywords"]:
            item["keywords"] = page["keywords"]
        if page["citations"]:
            item["sources"] = page["citations"]
        records.append(item)
    return {"schemaVersion": "1.0", "site": BASE, "business": {"name": CONFIG["name"],
            "id": STUDIO, "url": absolute("/"), "address": f"{CONFIG['streetAddress']}, {CONFIG['postalCode']} {CONFIG['addressLocality']}, Polska",
            "telephone": CONFIG["telephone"], "bookingNotice": CONFIG["bookingNotice"]},
            "language": "pl", "lastUpdated": datetime.now(timezone.utc).date().isoformat(),
            "pages": [r for r in records if r["type"] != "article"],
            "articles": [r for r in records if r["type"] == "article"],
            "services": services, "contacts": {"telephone": CONFIG["telephone"],
            "address": f"{CONFIG['streetAddress']}, {CONFIG['postalCode']} {CONFIG['addressLocality']}, Polska",
            "url": absolute("/kontakt/")},
            "resources": {"sitemap": absolute("/sitemap.xml"), "llms": absolute("/llms.txt"),
                          "llmsFull": absolute("/llms-full.txt")}}


def outputs():
    files = sorted(p for p in ROOT.rglob("index.html") if not any(x in p.parts for x in ("node_modules", "dist", "build")))
    sources = {path: strip_generated(path.read_text()) for path in files}
    pages = [page_record(path, source) for path, source in sources.items()]
    route_order = {"/": 0, "/cennik/": 1, "/technologia/": 2, "/kontakt/": 3, "/blog/": 4}
    pages.sort(key=lambda page: (route_order.get(page["route"], 5), page["route"]))
    articles = [p for p in pages if p["kind"] == "article"]
    assert len({p["route"] for p in pages}) == len(pages), "Duplicate routes"
    blog = next(p for p in pages if p["kind"] == "blog")
    sources[blog["path"]] = re.sub(r'(?m)^[ \t]*<section class="blog-grid">.*?^[ \t]*</section>',
                                    article_listing(articles, blog), sources[blog["path"]],
                                    count=1, flags=re.S | re.M)
    pages = [page_record(path, sources[path]) for path in files]
    pages.sort(key=lambda page: (route_order.get(page["route"], 5), page["route"]))
    services = prices(next(p for p in pages if p["kind"] == "cennik"))
    result = {}
    for page in pages:
        source = page["source"]
        source = source.replace("  </head>", seo_block(page, services) + "\n  </head>", 1)
        source = source.replace("<main>\n", "<main>\n" + breadcrumb_html(page), 1)
        result[page["path"]] = source
        generated = page_record(page["path"], source)
        result[page["path"].with_suffix(".md")] = markdown(generated)
    result[ROOT / "sitemap.xml"] = sitemap(pages)
    result[ROOT / "robots.txt"] = ("User-agent: *\nAllow: /\n\n"
                                   "User-agent: OAI-SearchBot\nAllow: /\n\n"
                                   "User-agent: PerplexityBot\nAllow: /\n\n"
                                   f"Sitemap: {absolute('/sitemap.xml')}\n")
    result[ROOT / "llms.txt"] = llms(pages, services)
    result[ROOT / "llms-full.txt"] = "# VELORA Laser & Skin Studio — pełna treść\n\n" + "\n\n---\n\n".join(
        f"Źródło HTML: {p['url']}\n\n" + markdown(p).strip() for p in pages if p["kind"] != "blog") + "\n"
    result[ROOT / "ai-catalog.json"] = json.dumps(catalog(pages, services), ensure_ascii=False, indent=2) + "\n"
    return result, pages, services


def validate(pages, services):
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    sitemap_tree = ET.parse(ROOT / "sitemap.xml")
    sitemap_entries = sitemap_tree.findall("s:url", ns)
    sitemap_urls = [node.find("s:loc", ns).text for node in sitemap_entries]
    sitemap_dates = {node.find("s:loc", ns).text: node.findtext("s:lastmod", namespaces=ns)
                     for node in sitemap_entries}
    expected_urls = [page["url"] for page in pages]
    assert sitemap_urls == expected_urls and len(set(sitemap_urls)) == len(sitemap_urls)
    data = json.loads((ROOT / "ai-catalog.json").read_text())
    records = data["pages"] + data["articles"]
    assert len(records) == len(pages) and len(data["services"]) == len(services)
    assert {r["canonicalUrl"] for r in records} == set(sitemap_urls)
    assert len({r["id"] for r in records}) == len(records)
    assert data["business"]["id"] == STUDIO
    assert data["resources"]["sitemap"] == absolute("/sitemap.xml")
    titles, descriptions = [], []
    for page in pages:
        path = page["path"]
        source = path.read_text()
        tree = Parser(source).root
        assert find_one(tree, "html").attrs.get("lang") == "pl", path
        titles.append(find_one(tree, "title").text())
        descriptions.append(find_one(tree, "meta", name="description").attrs["content"])
        assert len(list(find_one(tree, "main").all("h1"))) == 1, path
        canonical = [n.attrs.get("href") for n in tree.all("link") if n.attrs.get("rel") == "canonical"]
        assert canonical == [page["url"]], (path, canonical)
        assert find_one(tree, "meta", name="robots").attrs["content"] == "index, follow", path
        assert find_one(tree, "meta", property="og:url").attrs["content"] == page["url"], path
        assert find_one(tree, "meta", name="twitter:card"), path
        assert len(list(tree.all("nav"))) >= (2 if breadcrumbs(page) else 1), path
        assert all(n.attrs.get("alt", "").strip() or n.has("velora-interview__avatar")
                   for n in tree.all("img")), path
        assert source.count(CONFIG["telephone"]) >= 2 and CONFIG["streetAddress"] in source, path
        assert 'href="https://raccoon-studio.com.ua/"' in source, path
        schemas = [json.loads(n.raw()) for n in tree.all("script") if n.attrs.get("type") == "application/ld+json"]
        assert len(schemas) == 1 and schemas[0].get("@graph"), path
        assert not {"Review", "AggregateRating", "MedicalBusiness"} & {n.get("@type") for n in schemas[0]["@graph"]}, path
        assert sitemap_dates[page["url"]] == page["dateModified"], path
        md_path = path.with_suffix(".md")
        md = md_path.read_text()
        assert f"Kanoniczny URL: {page['url']}" in md and "Język: pl" in md, md_path
        assert page["heading"] in md and "<header" not in md and "<footer" not in md, md_path
        assert "| --- | --- |" in md if page["kind"] == "cennik" else True
        if page["author"]:
            graph = schemas[0]["@graph"]
            posting = next(n for n in graph if n.get("@type") == "BlogPosting")
            author = next(n for n in graph if n.get("@type") == page["author"]["type"]
                          and n.get("@id") == page["author"]["url"])
            assert posting["author"]["@id"] == author["@id"] == page["author"]["url"]
            assert posting["datePublished"] == page["datePublished"]
            assert posting["dateModified"] == page["dateModified"]
            assert posting.get("citation", []) == page["citations"]
            assert page["author"]["name"] in md and "Data aktualizacji:" in md
            for link in page["main"].all("a"):
                href = link.attrs.get("href", "")
                if href.startswith("../"):
                    target = (path.parent / href.split("#", 1)[0]).resolve()
                    assert target.exists(), (path, href)
    assert len(set(titles)) == len(titles) and len(set(descriptions)) == len(descriptions)
    assert all(record["markdownUrl"].startswith(BASE + "/") and
               (ROOT / urlsplit(record["markdownUrl"]).path.lstrip("/")).exists()
               for record in records)
    all_generated = [ROOT / "llms.txt", ROOT / "llms-full.txt", ROOT / "ai-catalog.json", ROOT / "sitemap.xml"]
    assert all("localhost" not in p.read_text() and "example.com" not in p.read_text() for p in all_generated)
    assert len(re.findall(r'<article>', (ROOT / "blog/index.html").read_text())) == len(data["articles"])
    robots = (ROOT / "robots.txt").read_text()
    assert f"Sitemap: {absolute('/sitemap.xml')}" in robots
    assert "User-agent: OAI-SearchBot" in robots and "User-agent: PerplexityBot" in robots


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="Validate generated files without writing")
    args = cli.parse_args()
    if not args.check:
        subprocess.run([sys.executable, str(ROOT / "scripts/build-chrome.py")], check=True, cwd=ROOT)
    expected, pages, services = outputs()
    stale = [p for p, content in expected.items() if not p.exists() or p.read_text() != content]
    if args.check:
        if stale:
            raise SystemExit("Stale generated files: " + ", ".join(str(p.relative_to(ROOT)) for p in stale))
        validate(pages, services)
    else:
        for path in stale:
            path.write_text(expected[path])
    print(f"{'CHECK' if args.check else 'BUILD'}: {len(pages)} HTML, {len(pages)} Markdown, "
          f"{len(pages)} sitemap URLs, {len(pages)} catalog pages/articles, {len(services)} priced services")


if __name__ == "__main__":
    main()
