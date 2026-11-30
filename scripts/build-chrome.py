"""Update the shared, readable header and footer in the static pages."""

from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "scripts/site-config.json").read_text())
PHONE_LINK = "tel:+" + re.sub(r"\D", "", CONFIG["telephone"])
PAGES = sorted(ROOT.rglob("index.html"))
NAV = (
    ("Strona główna", "index.html"),
    ("Cennik", "cennik/index.html"),
    ("Technologia", "technologia/index.html"),
    ("Blog", "blog/index.html"),
    ("Kontakt", "kontakt/index.html"),
)


def replace_block(source, tag, markup):
    pattern = rf"(?P<indent>[ \t]*)<{tag}\b[^>]*>.*?</{tag}>"

    def insert(match):
        indent = match.group("indent")
        return indent + markup.replace("\n", "\n" + indent)

    source, count = re.subn(pattern, insert, source, count=1, flags=re.S)
    if count != 1:
        raise ValueError(f"Expected one {tag} element")
    return source


def render(page):
    prefix = "../" * (len(page.relative_to(ROOT).parts) - 1)
    home = prefix + "index.html"
    contact = prefix + "kontakt/index.html"
    logo = (
        f'<img src="{prefix}assets/logo.svg" alt="VELORA Laser &amp; Skin Studio" '
        'width="211" height="50" />'
    )
    current_page = (
        "blog/index.html"
        if page.parent.parent == ROOT / "blog"
        else page.relative_to(ROOT).as_posix()
    )
    links = "\n".join(
        "    "
        + f'<a href="{prefix}{path}"'
        + (' aria-current="page"' if current_page == path else "")
        + f">{label}</a>"
        for label, path in NAV
    )
    header = "\n".join(
        (
            '<header class="site-header">',
            f'  <a class="brand notranslate" translate="no" href="{home}">',
            f"    {logo}",
            "  </a>",
            '  <nav id="site-nav" aria-label="Nawigacja główna">',
            links,
            f'    <a class="mobile-menu-booking" href="{contact}">Umów wizytę</a>',
            "  </nav>",
            f'  <a class="header-phone" href="{PHONE_LINK}">{CONFIG["telephone"]}</a>',
            f'  <a class="button header-booking" href="{contact}">Umów wizytę</a>',
            '  <button aria-expanded="false" aria-controls="site-nav" '
            'aria-label="Otwórz menu" class="menu-toggle" type="button">☰</button>',
            "</header>",
        )
    )
    footer = "\n".join(
        (
            '<footer class="site-footer">',
            '  <div class="footer-main">',
            '    <div class="brand notranslate" translate="no">',
            f"      {logo}",
            "    </div>",
            f'    <div class="footer-contact">{CONFIG["streetAddress"]}, '
            f'{CONFIG["postalCode"]} {CONFIG["addressLocality"]}<br />'
            f'<a href="{PHONE_LINK}">{CONFIG["telephone"]}</a><br />'
            f'{CONFIG["bookingNotice"]}</div>',
            "  </div>",
            '  <div class="footer-bottom">',
            '    <span>© 2026 VELORA Laser &amp; Skin Studio.</span>',
            "    <span>",
            "      Projekt i realizacja:",
            '      <a class="notranslate" translate="no" '
            'href="https://raccoon-studio.com.ua/" target="_blank" '
            'rel="noopener noreferrer">Raccoon SEO Studio</a>',
            "    </span>",
            "  </div>",
            "</footer>",
        )
    )
    source = page.read_text()
    source = replace_block(source, "header", header)
    source = replace_block(source, "footer", footer)
    page.write_text(source)


for page in PAGES:
    render(page)
print(f"Updated shared header and footer on {len(PAGES)} pages")
