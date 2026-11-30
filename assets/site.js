const menu = document.querySelector(".menu-toggle");
const siteHeader = document.querySelector(".site-header");
const headerBooking = document.querySelector(".header-booking");
function fitHeader() {
  if (!siteHeader || !headerBooking) return;
  siteHeader.classList.remove("booking-in-menu");
  if (innerWidth > 900) return;
  const available = siteHeader.clientWidth - 32 - 44 - 20;
  const needed = 150 + headerBooking.scrollWidth;
  if (needed > available) siteHeader.classList.add("booking-in-menu");
}
fitHeader();
addEventListener("resize", fitHeader);
if (headerBooking)
  new MutationObserver(fitHeader).observe(headerBooking, {
    childList: true,
    characterData: true,
    subtree: true,
  });
menu?.addEventListener("click", () => {
  const open = menu.getAttribute("aria-expanded") === "true";
  menu.setAttribute("aria-expanded", String(!open));
  menu.setAttribute("aria-label", open ? "Otwórz menu" : "Zamknij menu");
  document.querySelector("#site-nav").classList.toggle("open", !open);
});
const tabs = [...document.querySelectorAll("[data-price]")];
function show(id) {
  tabs.forEach((t) => {
    const active = t.dataset.price === id;
    t.setAttribute("aria-pressed", String(active));
    document.getElementById(t.dataset.price).hidden = !active;
  });
}
if (tabs.length) {
  show(location.hash === "#mezczyzni" ? "mezczyzni" : "kobiety");
  tabs.forEach((t) =>
    t.addEventListener("click", () => {
      show(t.dataset.price);
      history.replaceState(null, "", "#" + t.dataset.price);
    }),
  );
}
const dialog = document.querySelector("#lightbox");
document.querySelectorAll("[data-image]").forEach((b) =>
  b.addEventListener("click", () => {
    dialog.querySelector("img").src = b.dataset.image;
    dialog.showModal();
  }),
);
dialog?.querySelector("button").addEventListener("click", () => dialog.close());
dialog?.addEventListener("click", (e) => {
  if (e.target === dialog) dialog.close();
});
const form = document.querySelector("#booking");
if (form) {
  const d = new Date();
  form.elements.date.min = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    document.querySelector("#form-status").textContent =
      "Zgłoszenie nie zostało wysłane. Skontaktuj się telefonicznie: +48 501 833 129.";
  });
}
