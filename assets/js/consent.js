/* =========================================================
   Consentement cookies et traceurs (lignes directrices CNIL)
   - Rien n'est déposé ni chargé avant le choix.
   - « Tout accepter », « Tout refuser » et « Personnaliser » ont le même poids.
   - Le choix n'est gardé que pour la visite en cours (sessionStorage) : il est redemandé à chaque nouvelle visite.
   - Modifiable à tout moment via un bouton [data-consent-open].
   - Un script optionnel s'écrit <script type="text/plain" data-consent="audience">
     et n'est activé qu'après accord pour sa catégorie.
   ========================================================= */
(() => {
  "use strict";
  const KEY = "rakpo-consent";
  const SCRIPT_SRC = (document.currentScript && document.currentScript.src) || location.href;
  const LEGAL_URL = new URL("../../mentions-legales.html#cookies", SCRIPT_SRC).href;
  const VERSION = 1;
  try { localStorage.removeItem(KEY); } catch (e) { /* ancien stockage 6 mois, effacé */ }
  const CATEGORIES = [
    {
      id: "audience",
      label: "Mesure d'audience",
      desc: "Statistiques anonymes de visite. Aucun outil n'est installé à ce jour : ce réglage ne s'appliquera que si j'en ajoute un."
    }
  ];

  const read = () => {
    try {
      const c = JSON.parse(sessionStorage.getItem(KEY) || "null");
      if (!c || c.v !== VERSION) return null;
      return c;
    } catch (e) { return null; }
  };
  const save = (choices) => {
    const c = { v: VERSION, date: Date.now(), choices };
    try { sessionStorage.setItem(KEY, JSON.stringify(c)); } catch (e) { /* navigation privée : choix valable pour la page */ }
    return c;
  };
  const all = (value) => Object.fromEntries(CATEGORIES.map((cat) => [cat.id, value]));

  const activate = (choices) => {
    document.querySelectorAll('script[type="text/plain"][data-consent]').forEach((old) => {
      if (!choices[old.dataset.consent] || old.dataset.loaded) return;
      const s = document.createElement("script");
      [...old.attributes].forEach((a) => { if (a.name !== "type") s.setAttribute(a.name, a.value); });
      s.text = old.text;
      old.dataset.loaded = "1";
      old.after(s);
    });
  };

  let banner;
  const build = () => {
    banner = document.createElement("section");
    banner.className = "consent";
    banner.setAttribute("role", "dialog");
    banner.setAttribute("aria-labelledby", "consent-title");
    banner.setAttribute("aria-describedby", "consent-desc");
    banner.innerHTML = `
      <h2 id="consent-title" class="consent__title">Cookies et traceurs</h2>
      <p id="consent-desc" class="consent__text">Ce site ne dépose aucun cookie publicitaire et n'utilise aujourd'hui aucun outil de mesure d'audience.
      Seul votre choix est gardé dans votre navigateur, le temps de cette visite. <a href="${LEGAL_URL}">En savoir plus</a></p>
      <form class="consent__panel" hidden>
        <fieldset>
          <legend class="sr-only">Choix par catégorie</legend>
          <label class="consent__row">
            <input type="checkbox" checked disabled>
            <span><strong>Nécessaires</strong> · mémoriser votre choix. Toujours actif.</span>
          </label>
          ${CATEGORIES.map((c) => `
          <label class="consent__row">
            <input type="checkbox" name="${c.id}">
            <span><strong>${c.label}</strong> · ${c.desc}</span>
          </label>`).join("")}
        </fieldset>
      </form>
      <div class="consent__actions">
        <button type="button" class="consent__btn" data-act="refuse">Tout refuser</button>
        <button type="button" class="consent__btn" data-act="custom" aria-expanded="false">Personnaliser</button>
        <button type="button" class="consent__btn" data-act="accept">Tout accepter</button>
      </div>`;
    document.body.appendChild(banner);

    const panel = banner.querySelector(".consent__panel");
    const custom = banner.querySelector('[data-act="custom"]');
    banner.addEventListener("click", (e) => {
      const act = e.target.closest("button")?.dataset.act;
      if (!act) return;
      if (act === "accept") finish(all(true));
      if (act === "refuse") finish(all(false));
      if (act === "custom") {
        if (panel.hidden) {
          panel.hidden = false;
          custom.textContent = "Enregistrer mes choix";
          custom.setAttribute("aria-expanded", "true");
          panel.querySelector("input:not([disabled])")?.focus();
        } else {
          const choices = {};
          CATEGORIES.forEach((c) => { choices[c.id] = panel.elements[c.id].checked; });
          finish(choices);
        }
      }
    });
    banner.addEventListener("keydown", (e) => { if (e.key === "Escape" && read()) close(); });
  };

  let opener = null;
  const open = () => {
    if (!banner) build();
    const c = read();
    const panel = banner.querySelector(".consent__panel");
    CATEGORIES.forEach((cat) => { panel.elements[cat.id].checked = !!(c && c.choices[cat.id]); });
    panel.hidden = true;
    const custom = banner.querySelector('[data-act="custom"]');
    custom.textContent = "Personnaliser";
    custom.setAttribute("aria-expanded", "false");
    banner.hidden = false;
    banner.querySelector(".consent__btn").focus({ preventScroll: true });
  };
  const close = () => {
    if (banner) banner.hidden = true;
    if (opener) { opener.focus(); opener = null; }
  };
  const finish = (choices) => {
    activate(save(choices).choices);
    close();
  };

  document.querySelectorAll("[data-consent-open]").forEach((btn) =>
    btn.addEventListener("click", (e) => { e.preventDefault(); opener = btn; open(); })
  );

  const current = read();
  if (current) activate(current.choices);
  else open();
})();
