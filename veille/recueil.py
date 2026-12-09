#!/usr/bin/env python3
"""Veille technologique automatisée — Rayane AKPO (BTS SIO SLAM).

Deux étapes, sans aucune dépendance (Python 3.9+ standard) :
  python veille/recueil.py collecte   # lit les flux RSS/Atom -> veille/data/AAAA-Sxx.json
  python veille/recueil.py page       # regénère veille/index.html à partir des JSON
  python veille/recueil.py            # les deux

Le JSON de la semaine garde un champ "avis" et "confiance" vides que je complète
à la main : la machine collecte, moi j'analyse.
"""
import datetime as dt
import email.utils
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ICI = Path(__file__).resolve().parent
DATA = ICI / "data"
UA = "veille-bts-sio/1.0 (+https://rayanerakpo-blip.github.io/)"
NS = {"a": "http://www.w3.org/2005/Atom"}


def lire_date(txt):
    if not txt:
        return None
    txt = txt.strip()
    try:
        d = email.utils.parsedate_to_datetime(txt)  # RSS (RFC 822)
    except (TypeError, ValueError):
        try:
            d = dt.datetime.fromisoformat(txt.replace("Z", "+00:00"))  # Atom (ISO 8601)
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d


def nettoyer(txt, n=260):
    txt = re.sub(r"<[^>]+>", " ", html.unescape(txt or ""))
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt if len(txt) <= n else txt[: n - 1].rsplit(" ", 1)[0] + "…"


def lire_flux(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        racine = ET.fromstring(r.read())
    items = []
    for it in racine.iter("item"):  # RSS 2.0
        items.append({
            "titre": nettoyer(it.findtext("title"), 200),
            "lien": (it.findtext("link") or "").strip(),
            "date": lire_date(it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date")),
            "resume": nettoyer(it.findtext("description")),
        })
    for e in racine.iter("{http://www.w3.org/2005/Atom}entry"):  # Atom
        lien = e.find("a:link[@rel='alternate']", NS)
        if lien is None:
            lien = e.find("a:link", NS)
        items.append({
            "titre": nettoyer(e.findtext("a:title", "", NS), 200),
            "lien": lien.get("href") if lien is not None else "",
            "date": lire_date(e.findtext("a:published", None, NS) or e.findtext("a:updated", None, NS)),
            "resume": nettoyer(e.findtext("a:summary", "", NS) or e.findtext("a:content", "", NS)),
        })
    return items


def semaine(d):
    a, s, _ = d.isocalendar()
    return f"{a}-S{s:02d}"


def deja_vus():
    vus = set()
    for f in DATA.glob("*.json"):
        for t in json.loads(f.read_text("utf-8"))["themes"]:
            vus.update(a["lien"] for a in t["articles"])
    return vus


def collecte():
    conf = json.loads((ICI / "feeds.json").read_text("utf-8"))
    maint = dt.datetime.now(dt.timezone.utc)
    limite = maint - dt.timedelta(days=conf["jours"])
    vus = deja_vus()
    sortie = {"semaine": semaine(maint), "genere_le": maint.isoformat(timespec="minutes"),
              "mode": "automatique", "themes": [], "erreurs": []}
    for th in conf["themes"]:
        mots = [m.lower() for m in th.get("mots_cles", [])]
        trouves = []
        for fl in th["flux"]:
            try:
                items = lire_flux(fl["url"])
            except Exception as exc:  # un flux en panne ne bloque pas les autres
                sortie["erreurs"].append(f"{fl['nom']} : {exc}")
                continue
            for it in items:
                if not it["lien"] or it["lien"] in vus or not it["date"] or it["date"] < limite:
                    continue
                texte = (it["titre"] + " " + it["resume"]).lower()
                if mots and not any(m in texte for m in mots):
                    continue
                trouves.append({**it, "source": fl["nom"], "date": it["date"].date().isoformat(),
                                "avis": "", "confiance": ""})
                vus.add(it["lien"])
        trouves.sort(key=lambda a: a["date"], reverse=True)
        sortie["themes"].append({"id": th["id"], "titre": th["titre"], "pourquoi": th["pourquoi"],
                                 "articles": trouves[: conf["max_par_theme"]]})
    DATA.mkdir(exist_ok=True)
    fichier = DATA / f"{sortie['semaine']}.json"
    if fichier.exists():  # on garde mes avis déjà écrits
        ancien = json.loads(fichier.read_text("utf-8"))
        avis = {a["lien"]: a for t in ancien["themes"] for a in t["articles"]}
        for t in sortie["themes"]:
            t["articles"] = [avis.get(a["lien"], a) for a in t["articles"]]
            liens = {a["lien"] for a in t["articles"]}
            t["articles"] += [a for ta in ancien["themes"] if ta["id"] == t["id"]
                              for a in ta["articles"] if a["lien"] not in liens]
    fichier.write_text(json.dumps(sortie, ensure_ascii=False, indent=2), "utf-8")
    n = sum(len(t["articles"]) for t in sortie["themes"])
    print(f"{fichier.name} : {n} articles, {len(sortie['erreurs'])} flux en erreur")


def e(x):
    return html.escape(str(x or ""), quote=True)


def page():
    semaines = sorted((json.loads(f.read_text("utf-8")) for f in DATA.glob("*.json")),
                      key=lambda s: s["semaine"], reverse=True)
    blocs = []
    for i, s in enumerate(semaines):
        total = sum(len(t["articles"]) for t in s["themes"])
        themes = []
        for t in s["themes"]:
            if not t["articles"]:
                continue
            arts = "".join(
                f'<li><a href="{e(a["lien"])}" target="_blank" rel="noopener">{e(a["titre"])}</a>'
                f'<span class="meta">{e(a["source"])} · {e(a["date"])}'
                + (f' · confiance : {e(a["confiance"])}' if a.get("confiance") else "") + "</span>"
                + (f'<p>{e(a["resume"])}</p>' if a.get("resume") else "")
                + (f'<p class="avis"><strong>Mon analyse :</strong> {e(a["avis"])}</p>' if a.get("avis") else "")
                + "</li>" for a in t["articles"])
            themes.append(f'<section class="theme"><h3>{e(t["titre"])}</h3>'
                          f'<p class="pourquoi">{e(t["pourquoi"])}</p><ul>{arts}</ul></section>')
        quand = s["genere_le"][:10]
        blocs.append(f'<details{" open" if i == 0 else ""}><summary>Semaine {e(s["semaine"])}'
                     f' <span>{total} articles · recueil du {e(quand)}</span></summary>'
                     + "".join(themes) + "</details>")
    maj = semaines[0]["genere_le"][:10] if semaines else "—"
    (ICI / "index.html").write_text(GABARIT.format(maj=e(maj), nb=len(semaines),
                                                   contenu="\n".join(blocs) or "<p>Aucun recueil.</p>"), "utf-8")
    print(f"veille/index.html : {len(semaines)} semaine(s)")


GABARIT = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Veille technologique — Rayane AKPO</title>
<meta name="description" content="Recueil automatique hebdomadaire : tests automatisés, Spring/React, RGPD, Green IT.">
<style>
:root{{--bg:#04060f;--panel:#0a1024;--red:#c81e22;--text:#f5f7ff;--soft:#c3cbe4;--muted:#94a0c0;--line:rgba(255,255,255,.12);--link:#9fc0ff;--gold:#e9c46a;--panel-2:#0d1633;--red-bright:#ff5b60;--line-strong:rgba(255,255,255,.28);--radius:6px;--shadow:0 24px 60px rgba(0,0,0,.45);}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--text);font:16px/1.6 "Segoe UI",system-ui,Arial,sans-serif}}
main{{max-width:900px;margin:0 auto;padding:40px 20px 80px}}a{{color:var(--link)}}
.eyebrow{{color:var(--red);text-transform:uppercase;letter-spacing:.12em;font-size:.8rem;margin:0}}
h1{{margin:.2em 0 .3em;font-size:2rem}}.lead{{color:var(--soft);margin:0 0 28px}}
details{{background:var(--panel);border:1px solid var(--line);border-radius:6px;margin:0 0 14px;padding:0 18px}}
summary{{cursor:pointer;padding:14px 0;font-weight:700}}summary span{{color:var(--muted);font-weight:400;margin-left:8px}}
.theme h3{{margin:12px 0 2px;color:var(--gold)}}.pourquoi{{color:var(--muted);margin:0 0 6px;font-size:.92rem}}
ul{{list-style:none;padding:0;margin:0 0 14px}}li{{border-top:1px solid var(--line);padding:10px 0}}
.meta{{display:block;color:var(--muted);font-size:.85rem}}li p{{margin:4px 0 0;color:var(--soft);font-size:.93rem}}
.avis{{border-left:3px solid var(--red);padding-left:10px}}
.methode{{color:var(--muted);font-size:.9rem;border-top:1px solid var(--line);margin-top:30px;padding-top:14px}}
.sr-only{{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);border:0}}
.pied{{color:var(--muted);font-size:.85rem;margin-top:24px;display:flex;gap:16px;flex-wrap:wrap}}
</style>
<link rel="stylesheet" href="../assets/css/consent.css?v=2">
</head><body><main>
<p class="eyebrow">C6 — Organiser son développement professionnel</p>
<h1>Veille technologique</h1>
<p class="lead">Recueil automatique chaque lundi depuis des flux RSS officiels. J'ajoute ensuite mon analyse et un niveau de confiance. Dernière mise à jour : {maj} · {nb} semaine(s). <a href="../#veille">← Retour au portfolio</a></p>
{contenu}
<p class="methode">Méthode : un script Python (bibliothèque standard) lit les flux, garde les 7 derniers jours, filtre par mots-clés, retire les doublons et date chaque article. GitHub Actions le lance chaque lundi à 7 h et publie cette page. Sources : dépôts GitHub de Playwright et Cypress, blog Selenium, Spring, React, CNIL, CERT-FR, GreenIT.fr.</p>
<p class="pied"><a href="../mentions-legales.html">Mentions légales et confidentialité</a><button type="button" class="link-btn" data-consent-open>Gérer les cookies</button></p>
</main>
<script src="../assets/js/consent.js?v=2"></script>
</body></html>
"""

if __name__ == "__main__":
    etape = sys.argv[1] if len(sys.argv) > 1 else "tout"
    if etape in ("collecte", "tout"):
        collecte()
    if etape in ("page", "tout"):
        page()
