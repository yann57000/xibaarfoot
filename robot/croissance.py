"""Pages « croissance » de XibaarFoot (inspirées de la stratégie de Livefoot) :

- une fiche par international sénégalais (internationaux/<joueur>.html) + l'annuaire lions-teranga.html
- une page Mercato dédiée (mercato.html)
- une rubrique Histoire avec des articles intemporels (histoire.html, histoire/<article>.html)
- de quoi faire revenir les lecteurs : appli à installer sur l'écran d'accueil,
  bouton « source préférée » Google, liens vers les rubriques sur toutes les pages

Tout est généré automatiquement à chaque passage du robot (build.py appelle pages()).
"""
import datetime as dt
import json
import os
import re

GA = ('<script>{let c=null;try{c=localStorage.getItem("xf_consent")}catch(e){}if(c==="yes"){window.dataLayer=window.dataLayer||[];'
      'window.gtag=function(){dataLayer.push(arguments)};gtag("js",new Date());gtag("config","G-DK4P33PS21");'
      'const s=document.createElement("script");s.async=true;s.src="https://www.googletagmanager.com/gtag/js?id=G-DK4P33PS21";'
      'document.head.appendChild(s)}}</script>')
PREF = "https://www.google.com/preferences/source?q=xibaarfoot.live"
WA = "https://whatsapp.com/channel/0029VbECsEC9MF8tq3mf8q0O"
MERCATO_WORDS = ["mercato", "transfert", "recrue", "signe a", "signe au", "signe pour", "signature", "en pret", "prete ",
                 "dans le viseur", "courtise", "piste", "s'engage", "prolonge son contrat", "prolongation de contrat",
                 "clause liberatoire", "offre de", "fin de contrat"]

CSS = """body{margin:0;background:#f4f5f1;color:#13201a;font:16px/1.6 Inter,system-ui,sans-serif}a{color:#00592a}
header{background:#00592a;padding:14px 16px 18px}header .in{max-width:760px;margin:0 auto}
header .lg{color:#fff;text-decoration:none;font:800 24px 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em}header .lg span{color:#fdef42}
header p{margin:10px 0 0;color:#cfe8d6;font:800 11px Inter,sans-serif;letter-spacing:.1em;text-transform:uppercase}
header h1{margin:2px 0 0;color:#fff;font:800 30px/1.1 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em}
header .sub{margin:6px 0 0;color:#fdef42;font:600 15px Inter,sans-serif;letter-spacing:0;text-transform:none}
.rub{display:flex;gap:8px;overflow-x:auto;max-width:760px;margin:12px auto 0;padding:0 0 2px;scrollbar-width:none}
.rub a{flex:none;color:#fff;background:#ffffff1f;border-radius:99px;padding:5px 12px;font:600 13px Inter,sans-serif;text-decoration:none}
.rub a.on{background:#fdef42;color:#13201a}
main{max-width:760px;margin:0 auto;padding:4px 16px 40px}%NEWS%
h2{font:800 22px/1.2 'Inter Tight',Inter,sans-serif;margin:30px 0 10px}
.note{font-size:13px;color:#4b5a52;margin-top:22px}.back{display:inline-block;margin:12px 16px 0 0;font-weight:700}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:10px;list-style:none;padding:0;margin:14px 0 0}
.grid a{display:block;background:#fff;border-radius:14px;padding:13px 15px;text-decoration:none;color:#13201a;box-shadow:0 1px 2px #0000000d;height:100%;box-sizing:border-box}
.grid a:hover{outline:2px solid #00853f}.grid b{display:block;font-size:16px}.grid span{display:block;font-size:13px;color:#4b5a52}
.grid i{display:inline-block;margin-top:6px;font:700 11px Inter,sans-serif;font-style:normal;color:#00853f;text-transform:uppercase;letter-spacing:.04em}
.art{background:#fff;border-radius:16px;padding:6px 20px 18px;box-shadow:0 1px 2px #0000000d;margin-top:16px}
.art h2{font-size:21px}.art p,.art li{font-size:16.5px}.art table{border-collapse:collapse;width:100%;font-size:15px;margin:8px 0}
.art td,.art th{border-bottom:1px solid #eef0ec;padding:7px 6px;text-align:left;vertical-align:top}.art th{font-size:12px;text-transform:uppercase;color:#4b5a52}
.lead{font-size:18px!important;font-weight:500}.meta{font-size:13px;color:#4b5a52;margin:14px 0 0}
.follow{background:#13201a;color:#fff;border-radius:16px;padding:16px 18px;margin-top:30px}
.follow b{display:block;font:800 18px 'Inter Tight',Inter,sans-serif}.follow p{margin:4px 0 10px;color:#cfe8d6;font-size:14px}
.follow .bt{display:flex;flex-wrap:wrap;gap:8px}.follow a,.follow button{border:0;cursor:pointer;border-radius:99px;padding:8px 14px;font:700 14px Inter,sans-serif;text-decoration:none}
.follow .wa{background:#25d366;color:#08311a}.follow .gg{background:#fff;color:#13201a}.follow .ins{background:#fdef42;color:#13201a}"""


def shell(B, depth, active, title, desc, canon, kicker, h1, body, sub="", head_extra="", og_type="article"):
    """Gabarit commun des pages croissance."""
    up = "../" * depth
    e = B.e
    rub = "".join(f'<a{" class=on" if fn == active else ""} href="{up}{fn}">{lab}</a>' for fn, lab in RUBRIQUES)
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{B.SITE}{canon}">
<meta name="robots" content="index,follow,max-image-preview:large"><meta name="theme-color" content="#00592a">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:type" content="{og_type}">
<link rel="icon" href="{up}mark.svg"><link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Inter+Tight:wght@800&display=swap" rel="stylesheet">
<style>{CSS.replace("%NEWS%", B.NEWS_CSS)}</style>{head_extra}</head>
<body><header><div class="in"><a class="lg" href="{up}./">Xibaar<span>Foot</span></a><p>{e(kicker)}</p><h1>{h1}</h1>{f'<p class="sub">{sub}</p>' if sub else ''}</div>
<nav class="rub" aria-label="Rubriques">{rub}</nav></header>
<main>{body}{follow_box()}<a class="back" href="{up}./">← Toute l'actu du foot sénégalais</a></main>
{GA}</body></html>"""


RUBRIQUES = [("./", "Actu"), ("lions-teranga.html", "Les Lions"), ("mercato.html", "Mercato"),
             ("senegalais-europe.html", "Sénégalais d'Europe"), ("ligue1-actu.html", "Ligue 1"),
             ("clubs.html", "Clubs"), ("histoire.html", "Histoire")]


def follow_box():
    """Encadré « suivre XibaarFoot » : c'est lui qui transforme un visiteur Google en lecteur fidèle."""
    return (f'<div class="follow"><b>Ne rate plus aucune info des Lions</b><p>Reçois l\'essentiel sur WhatsApp, '
            f'ou ajoute XibaarFoot à tes sources Google pour le voir en premier dans « À la une ».</p><div class="bt">'
            f'<a class="wa" href="{WA}" target="_blank" rel="noopener">Chaîne WhatsApp</a>'
            f'<a href="https://www.tiktok.com/@xibaarfoot" target="_blank" rel="noopener" style="background:#010101;color:#fff">TikTok</a>'
            f'<a class="gg" href="{PREF}" target="_blank" rel="noopener">★ Source préférée sur Google</a>'
            f'<button class="ins" type="button" data-xf-install hidden>Installer l\'appli</button></div></div>')


def to_items(B, rows):
    """Lignes de players.json (Google Actualités) -> format des articles du site."""
    out = []
    for r in rows:
        # [jour, heure, titre, source, rubrique, url, date iso (16 car.)]
        try:
            d = dt.datetime.fromisoformat(r[6]).replace(tzinfo=dt.timezone.utc) if len(r[6]) <= 16 else dt.datetime.fromisoformat(r[6])
        except ValueError:
            continue
        title, src = r[2], r[3]
        m = re.match(r"(.*\S)\s+[-–|]\s+([^-–|]{2,40}|[\w.-]{2,30})$", title)
        if m:
            title, src = m.group(1), (src if src not in ("WEB", "") else m.group(2).strip().upper())
        out.append({"title": title, "src": src, "url": r[5], "date": d.isoformat()})
    return out


def merge(items):
    seen, out = set(), []
    for n in sorted(items, key=lambda x: x["date"], reverse=True):
        k1, k2 = n["url"], re.sub(r"\W+", "", n["title"].lower())[:70]
        if k1 in seen or k2 in seen:
            continue
        seen.update((k1, k2))
        out.append(n)
    return out


# ---------------------------------------------------------------- fiches des internationaux
def player_keys(B, p):
    keys = {B.norm(p["n"])}
    keys.add(B.norm(p["n"].replace("Idrissa Gana Gueye", "Idrissa Gueye")))
    for a in p["a"]:
        a = B.norm(a).strip()
        if " " in a or len(a) >= 7:      # alias courts (« sima », « diao »…) : trop ambigus seuls
            keys.add(a)
    return keys


HOMO = re.compile(r"guide religieux|gamou|magal\b|marabout|khalife|influenceu|depute|assemblee nationale|\bboeufs?\b|imam\b|avocat|rappeu|chanteu|lutteu")
JUGE = re.compile(r"condamne|coupable|prison|tribunal|escroquerie|arrete par|garde a vue|meurtre|viol\b|drogue")
FOOT = re.compile(r"foot|match|\bbuts?\b|buteur|ligue|\bcan\b|lions?\b|coupe|mondial|club|transfert|mercato|joueur|attaquant|defenseur|milieu|gardien|coach|entraineur|international|selection|premier league|liga|serie a|bundesliga|goal|league")


def homonyme(B, title, club=""):
    """Article sur une autre personne du même nom (guide religieux, influenceur, justice…) : jamais sur la fiche d'un joueur."""
    t = B.norm(title)
    if HOMO.search(t):
        return True
    return bool(JUGE.search(t)) and not FOOT.search(t) and not (club and B.norm(club) in t)


def lion_pages(B, store, pnews):
    pages, cards = {}, []
    dirx = B.PLAYERS_DIR
    for p in dirx:
        name, sl = p["n"], B.pslug(p["n"])
        club = B.CLUBS.get(name) or p["c"]
        keys = player_keys(B, p)
        arts = [n for n in store if any(k in B.norm(n["title"]) for k in keys)]
        arts = [n for n in merge(arts + to_items(B, (pnews or {}).get(name, []))) if not homonyme(B, n["title"], club)][:40]
        if not arts:
            continue
        mer = [n for n in arts if B.has(B.norm(n["title"]), MERCATO_WORDS)][:6]
        recent = sum(1 for n in arts if dt.datetime.fromisoformat(n["date"]) >= B.NOW - dt.timedelta(days=7))
        cards.append((name, sl, club, recent, len(arts)))
        first, _, last = name.partition(" ")
        desc = (f"{name}{f' ({club})' if club else ''} : toute l'actu de l'international sénégalais, ses matchs, ses buts, "
                f"son mercato et ses performances avec les Lions. Mise à jour automatique.")
        pages[sl] = (name, club, recent, arts, mer, desc, first, last)
    # coéquipiers : liens croisés entre fiches (maillage interne, comme les pages clubs de Livefoot)
    out = {}
    ok = {c[1] for c in cards}
    order = [c[1] for c in sorted(cards, key=lambda c: -c[3])]
    for sl, (name, club, recent, arts, mer, desc, first, last) in pages.items():
        e = B.e
        others = [x for x in order if x != sl][:10]
        nm = {c[1]: c for c in cards}
        mates = "".join(f'<li><a href="{x}.html"><b>{e(nm[x][0])}</b><span>{e(nm[x][2] or "—")}</span></a></li>' for x in others)
        lead = f"{name} est un footballeur professionnel sénégalais" + (f", qui joue à {club}." if club else ".")
        body = (f'<p class="lead">{e(lead)}</p><p class="meta">{len(arts)} articles · {recent} cette semaine · mis à jour {e(B.day_label(B.NOW))} à {B.NOW.astimezone(B.PARIS):%H:%M}</p>'
                + (f'<h2>Son mercato</h2><ul class="nl">' + "".join(
                    f'<li><time>{dt.datetime.fromisoformat(n["date"]).day} {B.MOIS[dt.datetime.fromisoformat(n["date"]).month - 1]}</time>'
                    f'<div><a href="{e(n["url"])}" target="_blank" rel="noopener">{e(n["title"])}</a><small>{e(n["src"])}</small></div></li>' for n in mer) + "</ul>" if mer else "")
                + f'<h2>Toute son actu</h2>{B.news_list(arts)}'
                + f'<h2>Les autres Lions</h2><ul class="grid">{mates}</ul>'
                + '<a class="back" href="../lions-teranga.html">← Tous les Lions</a>')
        ld = {"@context": "https://schema.org", "@type": "ProfilePage", "dateModified": B.NOW.isoformat(),
              "mainEntity": {"@type": "Person", "name": name, "nationality": "Sénégal", "jobTitle": "Footballeur professionnel",
                             **({"memberOf": {"@type": "SportsTeam", "name": club}} if club else {})}}
        out[sl] = shell(B, 1, "lions-teranga.html", f"{name} : actu, matchs et mercato | XibaarFoot", desc,
                        f"internationaux/{sl}.html", "Fiche joueur · Lions de la Teranga", e(name),
                        body, sub=e(club) if club else "", head_extra=f'<script type="application/ld+json">{B.js(ld)}</script>', og_type="profile")
    # annuaire
    e = B.e
    grid = "".join(f'<li><a href="internationaux/{sl}.html"><b>{e(n)}</b><span>{e(c or "—")}</span>'
                   f'<i>{r} article{"s" if r > 1 else ""} cette semaine</i></a></li>'
                   for n, sl, c, r, t in sorted(cards, key=lambda c: (-c[3], c[0])))
    idx = shell(B, 0, "lions-teranga.html", "Les Lions de la Teranga : fiches et actu de chaque joueur | XibaarFoot",
                "Toute l'actu de chaque international sénégalais : Sadio Mané, Nicolas Jackson, Ismaïla Sarr, Pape Matar Sarr… Une fiche par joueur, mise à jour automatiquement.",
                "lions-teranga.html", f"{len(cards)} joueurs suivis", "Les Lions de la Teranga",
                '<p class="meta">Classés selon le nombre d\'articles parus cette semaine. Clique sur un joueur pour voir toute son actu.</p>'
                f'<ul class="grid">{grid}</ul>', og_type="website")
    return out, idx


# ---------------------------------------------------------------- mercato
def mercato_page(B, store, pnews):
    items = [n for n in B.cat_items(store, "Mercato")]
    cutoff = B.NOW - dt.timedelta(days=B.SHOW_DAYS)
    for n in store:
        if n["cat"] != "Mercato" and B.has(B.norm(n["title"]), MERCATO_WORDS) and dt.datetime.fromisoformat(n["date"]) >= cutoff:
            items.append(n)
    for rows in (pnews or {}).values():
        for n in to_items(B, rows):
            if B.has(B.norm(n["title"]), MERCATO_WORDS) and dt.datetime.fromisoformat(n["date"]) >= cutoff:
                items.append(n)
    items = merge(items)[:200]
    return shell(B, 0, "mercato.html", "Mercato : les transferts des Sénégalais en direct | XibaarFoot",
                 "Mercato des Lions et des joueurs sénégalais : rumeurs, pistes, transferts officiels et prolongations. Mis à jour automatiquement toutes les 10 minutes.",
                 "mercato.html", f"{len(items)} infos · 14 derniers jours", "Mercato des Sénégalais",
                 B.news_list(items) + '<p class="note">Infos reprises des médias sportifs. Une rumeur n\'est pas un transfert officiel.</p>', og_type="website")


# ---------------------------------------------------------------- histoire (contenus intemporels)
PUB = "2026-12-03"
HISTOIRE = [
    {
        "slug": "palmares-lions-senegal",
        "title": "Palmarès des Lions du Sénégal : tous les titres et toutes les finales",
        "h1": "Le palmarès des Lions du Sénégal",
        "desc": "Deux CAN (2021 et 2025), un CHAN, des finales perdues en 2002 et 2019, un quart de finale de Coupe du monde : tout le palmarès de l'équipe du Sénégal.",
        "body": """<p class="lead">Longtemps, le Sénégal a été « la meilleure équipe d'Afrique sans trophée ». Les années 2020 ont tout changé : deux Coupes d'Afrique des nations en quatre ans, et des sélections de jeunes qui gagnent aussi.</p>
<h2>Coupe d'Afrique des nations</h2>
<table><tr><th>Édition</th><th>Résultat</th><th>Détail</th></tr>
<tr><td><b>CAN 2025</b> (Maroc)</td><td><b>Vainqueur</b></td><td>Finale le 18 janvier 2026 à Rabat : Sénégal 1-0 Maroc après prolongation, but de Pape Gueye (94e). Titre retiré par le jury d'appel de la CAF en mars 2026, puis rendu au Sénégal par le TAS le 24 novembre 2026.</td></tr>
<tr><td><b>CAN 2021</b> (Cameroun)</td><td><b>Vainqueur</b></td><td>Finale le 6 février 2022 à Yaoundé contre l'Égypte : 0-0, 4 tirs au but à 2. Sadio Mané transforme le tir au but de la victoire.</td></tr>
<tr><td>CAN 2023 (Côte d'Ivoire)</td><td>Huitièmes</td><td>Éliminé aux tirs au but par le pays hôte, futur vainqueur.</td></tr>
<tr><td>CAN 2019 (Égypte)</td><td>Finaliste</td><td>Battu 1-0 par l'Algérie en finale au Caire.</td></tr>
<tr><td>CAN 2002 (Mali)</td><td>Finaliste</td><td>Battu par le Cameroun aux tirs au but (0-0) en finale à Bamako.</td></tr>
</table>
<h2>Coupe du monde</h2>
<p>Quatre participations : 2002, 2018, 2022 et 2026. Meilleur résultat : <b>quart de finale en 2002</b>, pour la toute première participation. Les Lions ont aussi atteint les huitièmes en 2022 et les seizièmes de finale en 2026. <a href="lions-coupe-du-monde.html">Tout le parcours des Lions en Coupe du monde</a>.</p>
<h2>Les autres titres</h2>
<ul><li><b>CHAN 2022</b> (joué en Algérie début 2023) : vainqueur face à l'Algérie aux tirs au but. Le CHAN est réservé aux joueurs des championnats locaux, une vitrine pour la Ligue 1 sénégalaise.</li>
<li><b>2023, l'année de tous les records chez les jeunes</b> : le Sénégal remporte la CAN des moins de 20 ans et la CAN des moins de 17 ans.</li>
<li><b>Beach soccer</b> : les Lions de la plage dominent l'Afrique depuis des années et comptent plusieurs titres continentaux.</li></ul>
<h2>Les sélectionneurs des titres</h2>
<p><b>Aliou Cissé</b>, capitaine de l'épopée 2002, est le sélectionneur du premier sacre continental en 2022. <b>Pape Thiaw</b>, son ancien adjoint, lui succède et remporte la CAN 2025.</p>""",
    },
    {
        "slug": "lions-coupe-du-monde",
        "title": "Le Sénégal en Coupe du monde : 2002, 2018, 2022, 2026, tous les matchs",
        "h1": "Les Lions en Coupe du monde",
        "desc": "France 2002, le but en or contre la Suède, l'élimination au fair-play en 2018, les huitièmes au Qatar, le Mondial 2026 : tous les matchs du Sénégal en Coupe du monde.",
        "body": """<p class="lead">Quatre Coupes du monde, et à chaque fois une histoire. Voici tous les matchs des Lions de la Teranga au Mondial, de la Corée du Sud à Seattle.</p>
<h2>2002 (Corée du Sud et Japon) : l'épopée</h2>
<p>Pour sa première Coupe du monde, le Sénégal de Bruno Metsu ouvre le tournoi contre la France, championne du monde et d'Europe en titre. Papa Bouba Diop marque l'unique but du match : le monde découvre les Lions.</p>
<table><tr><th>Tour</th><th>Match</th><th>Buteurs sénégalais</th></tr>
<tr><td>Groupe</td><td>France 0-1 Sénégal</td><td>Papa Bouba Diop</td></tr>
<tr><td>Groupe</td><td>Danemark 1-1 Sénégal</td><td>Salif Diao</td></tr>
<tr><td>Groupe</td><td>Sénégal 3-3 Uruguay</td><td>Khalilou Fadiga (pen.), Papa Bouba Diop (2)</td></tr>
<tr><td>Huitièmes</td><td>Suède 1-2 Sénégal (but en or)</td><td>Henri Camara (2)</td></tr>
<tr><td>Quarts</td><td>Sénégal 0-1 Turquie (but en or)</td><td>—</td></tr></table>
<p>Seul le Cameroun (1990) avait atteint les quarts avant le Sénégal parmi les nations africaines. Henri Camara entre dans la légende avec son doublé contre la Suède, dont le but en or en prolongation.</p>
<h2>2018 (Russie) : éliminés au fair-play</h2>
<table><tr><th>Match</th><th>Score</th></tr><tr><td>Pologne – Sénégal</td><td>1-2</td></tr><tr><td>Japon – Sénégal</td><td>2-2</td></tr><tr><td>Sénégal – Colombie</td><td>0-1</td></tr></table>
<p>À égalité parfaite avec le Japon (points, différence de buts, buts marqués, confrontation directe), le Sénégal est éliminé parce qu'il a reçu plus de cartons jaunes. Une première dans l'histoire de la Coupe du monde.</p>
<h2>2022 (Qatar) : retour en huitièmes, sans Mané</h2>
<table><tr><th>Tour</th><th>Match</th><th>Score</th></tr><tr><td>Groupe</td><td>Sénégal – Pays-Bas</td><td>0-2</td></tr><tr><td>Groupe</td><td>Qatar – Sénégal</td><td>1-3</td></tr><tr><td>Groupe</td><td>Équateur – Sénégal</td><td>1-2</td></tr><tr><td>Huitièmes</td><td>Angleterre – Sénégal</td><td>3-0</td></tr></table>
<p>Privés de Sadio Mané, blessé juste avant le tournoi, les champions d'Afrique se qualifient grâce au but décisif de leur capitaine Kalidou Koulibaly contre l'Équateur.</p>
<h2>2026 (États-Unis, Mexique, Canada) : la remontée puis la désillusion</h2>
<table><tr><th>Tour</th><th>Match</th><th>Score</th></tr><tr><td>Groupe</td><td>France – Sénégal</td><td>3-1</td></tr><tr><td>Groupe</td><td>Norvège – Sénégal</td><td>3-2</td></tr><tr><td>Groupe</td><td>Sénégal – Irak</td><td>5-0</td></tr><tr><td>Seizièmes</td><td>Sénégal – Belgique (a.p.)</td><td>2-3</td></tr></table>
<p>Après deux défaites, les Lions de Pape Thiaw écrasent l'Irak 5-0 et passent parmi les meilleurs troisièmes. En seizièmes à Seattle, ils mènent 2-0 face à la Belgique jusqu'en fin de match avant d'être renversés en prolongation.</p>
<h2>Le Sénégal au Mondial en chiffres</h2>
<p>Papa Bouba Diop reste le meilleur buteur des Lions en Coupe du monde, avec trois buts, tous inscrits en 2002. Lire aussi : <a href="legendes-lions-teranga.html">les légendes des Lions</a>.</p>""",
    },
    {
        "slug": "finale-can-2025-senegal-maroc",
        "title": "Finale CAN 2025 Sénégal-Maroc : du terrain au TAS, le récit complet",
        "h1": "Finale de la CAN 2025 : le récit complet",
        "desc": "Le but de Pape Gueye, la sortie du terrain, le titre retiré par la CAF puis rendu par le TAS : toute l'histoire de la finale Sénégal-Maroc de la CAN 2025.",
        "body": """<p class="lead">Dix mois de bataille pour un trophée gagné sur le terrain. Voici, dans l'ordre, tout ce qui s'est passé autour de la finale Sénégal-Maroc de la CAN 2025.</p>
<h2>18 janvier 2026 : une finale hors norme</h2>
<p>Au stade Prince Moulay Abdellah de Rabat, le Sénégal affronte le Maroc, pays hôte. Le match est fermé et tendu. En fin de temps réglementaire, un but sénégalais est refusé, puis l'arbitre accorde un penalty au Maroc. Pour protester, les joueurs sénégalais quittent la pelouse pendant de longues minutes sur consigne de leur sélectionneur, Pape Thiaw.</p>
<p>Le jeu reprend, le penalty de Brahim Díaz ne fait pas mouche et la finale part en prolongation. À la 94e minute, <b>Pape Gueye</b> envoie une frappe en pleine lucarne : <b>Sénégal 1-0 Maroc</b>. Les Lions décrochent la deuxième étoile, quatre ans après le titre de 2022.</p>
<h2>28 janvier : la réclamation marocaine rejetée</h2>
<p>Le jury disciplinaire de la CAF rejette la réclamation de la fédération marocaine et se contente de sanctions individuelles, notamment contre Pape Thiaw, Ismaïla Sarr et Iliman Ndiaye.</p>
<h2>17 mars : le titre retiré au Sénégal</h2>
<p>Saisi en appel par le Maroc, le jury d'appel de la CAF annule la première décision. Il estime que la sortie du terrain tombe sous le coup des articles 82 et 84 du règlement de la CAN, déclare le Sénégal forfait et donne la victoire au Maroc sur tapis vert (3-0). Colère à Dakar : la fédération et le gouvernement dénoncent une décision injuste.</p>
<h2>25 mars : le Sénégal saisit le TAS</h2>
<p>La Fédération sénégalaise de football fait appel devant le Tribunal arbitral du sport, à Lausanne, et demande à être déclarée vainqueur de la CAN.</p>
<h2>24 novembre 2026 : le TAS rend le titre au Sénégal</h2>
<p>À l'unanimité, le TAS annule la décision du jury d'appel de la CAF. Le résultat du terrain est rétabli : <b>le Sénégal est champion d'Afrique 2025</b>. Côté marocain, un recours devant le Tribunal fédéral suisse reste possible.</p>
<h2>Ce qu'il faut retenir</h2>
<ul><li>Score final sur le terrain : Sénégal 1-0 Maroc (a.p.), but de Pape Gueye (94e).</li>
<li>Deuxième CAN de l'histoire du Sénégal, après celle de 2021 jouée en 2022.</li>
<li>Prochain rendez-vous : la CAN 2027 au Kenya, en Ouganda et en Tanzanie.</li></ul>
<p>Lire aussi : <a href="palmares-lions-senegal.html">le palmarès complet des Lions</a>.</p>""",
    },
    {
        "slug": "legendes-lions-teranga",
        "title": "Les légendes des Lions de la Teranga et notre onze de légende",
        "h1": "Les légendes des Lions",
        "desc": "Jules Bocandé, El Hadji Diouf, Henri Camara, Papa Bouba Diop, Sadio Mané, Kalidou Koulibaly, Édouard Mendy… Les plus grands joueurs de l'histoire du Sénégal et notre onze de légende.",
        "body": """<p class="lead">Avant les étoiles de 2022 et 2025, il y a eu Bocandé, la génération 2002, puis l'ère Mané. Portraits des joueurs qui ont fait l'histoire des Lions, et le onze de légende de la rédaction.</p>
<h2>Les pionniers</h2>
<p><b>Jules Bocandé</b> est la première grande star du foot sénégalais. Attaquant puissant, il termine meilleur buteur du championnat de France en 1986 avec le FC Metz (23 buts), une première pour un Sénégalais. Il dispute trois CAN (1986, 1990, 1992) et compte 20 buts en 73 sélections ; il nous a quittés en 2012. <b>Roger Mendy</b>, passé par l'AS Monaco, est le patron de la défense des Lions dans les années 1980 et 1990.</p>
<h2>La génération 2002</h2>
<p><b>El Hadji Diouf</b>, Ballon d'or africain en 2001 et 2002, est le visage de l'épopée coréenne (70 sélections, 24 buts) ; Pelé l'a fait entrer dans le FIFA 100 en 2004. <b>Khalilou Fadiga</b> en est le meneur de jeu. <b>Papa Bouba Diop</b> marque le but historique contre la France et reste le meilleur buteur des Lions en Coupe du monde ; il nous a quittés en 2020, à 42 ans. <b>Henri Camara</b> offre la qualification pour les quarts avec un doublé contre la Suède, et a longtemps été le meilleur buteur de l'histoire de la sélection. Le capitaine s'appelle <b>Aliou Cissé</b> : vingt ans plus tard, il gagnera la CAN comme sélectionneur. Dans les buts, <b>Tony Sylva</b> ; en défense, <b>Lamine Diatta</b> et <b>Ferdinand Coly</b>.</p>
<h2>L'ère Mané</h2>
<p><b>Sadio Mané</b> est devenu en juin 2022 le meilleur buteur de l'histoire des Lions, avec un triplé contre le Bénin. Ballon d'or africain en 2019 et 2022, il marque le tir au but du premier sacre en 2022, puis le but de la demi-finale contre l'Égypte à la CAN 2025, la deuxième étoile. Meilleur passeur de l'histoire de la CAN, il prend sa retraite internationale en juillet 2026, après la Coupe du monde, avec 56 buts en 135 sélections. <b>Kalidou Koulibaly</b>, capitaine et roc de la défense, soulève la CAN 2021 et mène les Lions pendant la CAN 2025, dont il manque la finale sur suspension. <b>Édouard Mendy</b> remporte la Ligue des champions 2021 avec Chelsea et le titre de meilleur gardien FIFA la même année, puis garde les cages lors de la finale gagnée de la CAN 2025, où il arrête la panenka de Brahim Díaz. <b>Idrissa Gana Gueye</b> est l'infatigable moteur du milieu pendant plus d'une décennie.</p>
<h2>Notre onze de légende</h2>
<table><tr><th>Poste</th><th>Joueurs</th></tr>
<tr><td>Gardien</td><td>Édouard Mendy</td></tr>
<tr><td>Défense</td><td>Ferdinand Coly, Roger Mendy, Kalidou Koulibaly, Lamine Diatta</td></tr>
<tr><td>Milieu</td><td>Papa Bouba Diop, Idrissa Gana Gueye, Khalilou Fadiga</td></tr>
<tr><td>Attaque</td><td>El Hadji Diouf, Jules Bocandé, Sadio Mané</td></tr>
<tr><td>Banc</td><td>Tony Sylva, Aliou Cissé, Salif Diao, Henri Camara, Mamadou Niang, Pape Gueye</td></tr></table>
<p>Un onze forcément subjectif : dis-nous le tien sur notre chaîne WhatsApp. Lire aussi : <a href="lions-coupe-du-monde.html">les Lions en Coupe du monde</a>.</p>""",
    },
]


def histoire_pages(B):
    e = B.e
    out = {}
    for a in HISTOIRE:
        others = "".join(f'<li><a href="{o["slug"]}.html"><b>{e(o["h1"])}</b><span>{e(o["desc"][:90])}…</span></a></li>'
                         for o in HISTOIRE if o is not a)
        ld = {"@context": "https://schema.org", "@type": "Article", "headline": a["title"], "description": a["desc"],
              "datePublished": PUB, "dateModified": PUB, "inLanguage": "fr",
              "author": {"@type": "Organization", "name": "XibaarFoot", "url": B.SITE},
              "publisher": {"@type": "Organization", "name": "XibaarFoot", "logo": {"@type": "ImageObject", "url": B.SITE + "icon-512.png"}},
              "image": B.SITE + "og.png", "mainEntityOfPage": f"{B.SITE}histoire/{a['slug']}.html"}
        body = (f'<article class="art">{a["body"]}<p class="meta">Par la rédaction XibaarFoot</p></article>'
                f'<h2>À lire aussi</h2><ul class="grid">{others}</ul><a class="back" href="../histoire.html">← Toute la rubrique Histoire</a>')
        out[a["slug"]] = shell(B, 1, "histoire.html", f"{a['title']} | XibaarFoot", a["desc"], f"histoire/{a['slug']}.html",
                               "Histoire des Lions", e(a["h1"]), body, head_extra=f'<script type="application/ld+json">{B.js(ld)}</script>')
    grid = "".join(f'<li><a href="histoire/{a["slug"]}.html"><b>{e(a["h1"])}</b><span>{e(a["desc"])}</span></a></li>' for a in HISTOIRE)
    idx = shell(B, 0, "histoire.html", "Histoire du foot sénégalais : palmarès, légendes, Coupe du monde | XibaarFoot",
                "Palmarès des Lions, finale de la CAN 2025, épopée de 2002, légendes de la sélection : toute l'histoire du football sénégalais.",
                "histoire.html", "Les grands récits", "Histoire des Lions", f'<ul class="grid">{grid}</ul>', og_type="website")
    return out, idx


# ---------------------------------------------------------------- appli (écran d'accueil)
MANIFEST = """{"name":"XibaarFoot","short_name":"XibaarFoot","description":"Tout le foot sénégalais au même endroit",
"lang":"fr","start_url":"/?src=app","scope":"/","display":"standalone","background_color":"#00592a","theme_color":"#00592a",
"icons":[{"src":"/icon-192.png","sizes":"192x192","type":"image/png"},{"src":"/icon-512.png","sizes":"512x512","type":"image/png"},
{"src":"/icon-512.png","sizes":"512x512","type":"image/png","purpose":"maskable"}]}"""

# service worker minimal : nécessaire pour que Chrome propose « Installer l'appli » ; il ne met rien en cache
SW = "self.addEventListener('install',()=>self.skipWaiting());self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));self.addEventListener('fetch',()=>{});\n"

HEAD_TAGS = ('<link rel="manifest" href="/manifest.webmanifest"><link rel="apple-touch-icon" href="/icon-192.png">'
             '<meta name="apple-mobile-web-app-title" content="XibaarFoot">')
INSTALL_JS = ("<script>(function(){if('serviceWorker'in navigator)navigator.serviceWorker.register('/sw.js').catch(function(){});"
              "var d=null;window.addEventListener('beforeinstallprompt',function(e){e.preventDefault();d=e;"
              "document.querySelectorAll('[data-xf-install]').forEach(function(b){b.hidden=false})});"
              "document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('[data-xf-install]');if(!b||!d)return;"
              "d.prompt();d.userChoice.finally(function(){d=null;b.hidden=true})})})();</script>")


def icons(out_dir, font_dir):
    """Icônes de l'appli (192 et 512 px), dessinées avec Pillow si disponible."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return
    for size in (192, 512):
        im = Image.new("RGB", (size, size), "#00592a")
        d = ImageDraw.Draw(im)
        pad = size * 0.16
        d.rounded_rectangle([pad, pad, size - pad, size - pad * 1.25], radius=size * 0.12, fill="#fdef42")
        try:
            f = ImageFont.truetype(os.path.join(font_dir, "InterDisplay-Black.otf"), int(size * 0.3))
        except OSError:
            f = ImageFont.load_default()
        d.text((size / 2, size * 0.47), "XF", font=f, fill="#00592a", anchor="mm")
        im.save(os.path.join(out_dir, f"icon-{size}.png"))


def pwa_files(out_dir, font_dir):
    with open(os.path.join(out_dir, "manifest.webmanifest"), "w", encoding="utf-8") as f:
        f.write(MANIFEST)
    with open(os.path.join(out_dir, "sw.js"), "w") as f:
        f.write(SW)
    icons(out_dir, font_dir)


def finish(h):
    """Appliqué à toutes les pages publiques : appli installable + bouton d'installation."""
    if "noindex" in h or 'rel="manifest"' in h:
        return h
    ad = (MONEY.get("adsense") or "").strip()
    if ad and "adsbygoogle" not in h:      # annonces automatiques Google AdSense
        h = h.replace("</head>", f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ad}" crossorigin="anonymous"></script></head>', 1)
    h = h.replace("</head>", HEAD_TAGS + "</head>", 1)
    return h.replace("</body>", INSTALL_JS + "</body>", 1) if "</body>" in h else h


# ---------------------------------------------------------------- revenus (activés depuis robot/monetize.json)
def _money():
    try:
        return json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "monetize.json"), encoding="utf-8"))
    except Exception:
        return {}


MONEY = _money()


def pub_page(B, store):
    m = MONEY
    week = [n for n in store if n.get("seen", n["date"]) >= (B.NOW - dt.timedelta(days=7)).isoformat()]
    srcs = len({n["src"] for n in store})
    au = m.get("audience", {})
    aud = "".join(f"<li><b>{B.e(v)}</b> {lab}</li>" for k, lab in (("visites_mois", "visites par mois"), ("instagram", "abonnés Instagram"),
                  ("facebook", "abonnés Facebook"), ("whatsapp", "abonnés à la chaîne WhatsApp")) for v in [au.get(k)] if v)
    mail = m.get("contact", "xibaarfoot@gmail.com")
    body = f"""<p class="lead">XibaarFoot est le fil d'actualité du football sénégalais : Lions, Ligue 1, Sénégalais d'Europe, mercato. Le site se met à jour tout seul toutes les 10 minutes, et nos comptes publient chaque jour sur Facebook, Instagram et WhatsApp.</p>
<h2>Le site en chiffres</h2>
<ul><li><b>{len(week)}</b> infos publiées ces 7 derniers jours</li><li><b>{srcs}</b> médias suivis en continu</li><li>Scores, classements et buteurs de la Ligue 1</li><li>Une fiche pour chaque Lion et chaque club de l'élite</li>{aud}</ul>
<h2>Nos formats</h2>
<table><tr><th>Format</th><th>Ce que vous obtenez</th></tr>
<tr><td><b>Bandeau des scores « présenté par »</b></td><td>Votre nom et votre lien sur le bandeau des matchs, en haut de toutes les pages, pendant un mois.</td></tr>
<tr><td><b>Publication sponsorisée</b></td><td>Une affiche à vos couleurs publiée sur Facebook et Instagram, avec votre lien.</td></tr>
<tr><td><b>Page partenaire</b></td><td>Une page dédiée à votre offre sur le site, clairement signalée comme partenariat.</td></tr>
<tr><td><b>Pack week-end de Ligue 1</b></td><td>Votre marque associée aux résultats et au classement du week-end, sur le site et les réseaux.</td></tr></table>
<p>Tarifs sur demande, selon la durée et la période (CAN, mercato, journées de Ligue 1).</p>
<h2>Nous contacter</h2>
<p>Écrivez-nous à <a href="mailto:{B.e(mail)}?subject=Publicité%20XibaarFoot">{B.e(mail)}</a> ou par message privé sur <a href="https://www.instagram.com/xibaarfoot/" target="_blank" rel="noopener">Instagram</a>.</p>
<p class="note">Les contenus sponsorisés sont toujours signalés comme tels. Pas de publicité pour les jeux d'argent auprès des mineurs.</p>"""
    return shell(B, 0, "publicite.html", "Publicité et partenariats | XibaarFoot",
                 "Faites connaître votre marque auprès des passionnés de football sénégalais : bandeau des scores, publications sponsorisées, pages partenaires.",
                 "publicite.html", "Annonceurs", "Annoncer sur XibaarFoot", body, og_type="website")


def pages(B, store, pnews):
    """Toutes les pages croissance : {chemin relatif: html}."""
    out = {"publicite.html": pub_page(B, store)}
    lp, lidx = lion_pages(B, store, pnews)
    out["lions-teranga.html"] = lidx
    for sl, h in lp.items():
        out[f"internationaux/{sl}.html"] = h
    out["mercato.html"] = mercato_page(B, store, pnews)
    hp, hidx = histoire_pages(B)
    out["histoire.html"] = hidx
    for sl, h in hp.items():
        out[f"histoire/{sl}.html"] = h
    return out
