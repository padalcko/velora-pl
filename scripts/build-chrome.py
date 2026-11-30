"""Update the shared header and footer in the static pages."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
PAGES = sorted(ROOT.rglob("index.html"))
NAV = (("Strona główna", "index.html"), ("Cennik", "cennik/index.html"),
       ("Technologia", "technologia/index.html"), ("Blog", "blog/index.html"),
       ("Kontakt", "kontakt/index.html"))


def render(page):
    prefix = "../" * (len(page.relative_to(ROOT).parts) - 1)
    home = prefix + "index.html"
    contact = prefix + "kontakt/index.html"
    logo = f'<img src="{prefix}assets/logo.svg" alt="VELORA Laser &amp; Skin Studio" width="211" height="50"/>'
    links = "".join(
        f'<a href="{prefix}{path}"' +
        (' aria-current="page"' if page == ROOT / path else '') +
        f'>{label}</a>' for label, path in NAV
    )
    header = (
        '<header class="site-header">'
        f'<a class="brand notranslate" translate="no" href="{home}">{logo}</a>'
        f'<nav id="site-nav" aria-label="Nawigacja główna">{links}'
        f'<a class="mobile-menu-booking" href="{contact}">Umów wizytę</a></nav>'
        '<a class="header-phone" href="tel:+48501833129">+48 501 833 129</a>'
        f'<a class="button header-booking" href="{contact}">Umów wizytę</a>'
        '<button aria-expanded="false" aria-controls="site-nav" aria-label="Otwórz menu" class="menu-toggle" type="button">☰</button>'
        '</header>'
    )
    footer = (
        '<footer class="site-footer">'
        f'<div class="footer-main"><div class="brand notranslate" translate="no">{logo}</div>'
        '<div class="footer-contact">Jurija Gagarina 66, 54-620 Wrocław<br/>'
        '<a href="tel:+48501833129">+48 501 833 129</a><br/>'
        'Wizyty po wcześniejszym umówieniu.</div></div>'
        '<div class="footer-bottom"><span>© 2026 VELORA Laser &amp; Skin Studio.</span>'
        '<span>Projekt i realizacja: <a class="notranslate" translate="no" '
        'href="https://raccoon-studio.com.ua/" target="_blank" '
        'rel="noopener noreferrer">Raccoon SEO Studio</a></span></div>'
        '</footer>'
    )
    source = page.read_text()
    source, header_count = re.subn(r'<header class="site-header">.*?</header>', header, source, count=1, flags=re.S)
    source, footer_count = re.subn(r'<footer>.*?</footer>', footer, source, count=1, flags=re.S)
    if (header_count, footer_count) != (1, 1):
        raise ValueError(f"Expected one header and footer in {page}")
    page.write_text(source)


for page in PAGES:
    render(page)
print(f"Updated shared header and footer on {len(PAGES)} pages")
