"""L'essentiel en une phrase en haut des pages clés (visiteurs, Google, assistants IA), flux RSS et plan de site « actualités »."""
import datetime as dt
import email.utils
import html
import os
import re

e = lambda s: html.escape(str(s), quote=True)
TXT = lambda h: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()
BOX = '<p class="xf-lead" style="background:#fff;border-radius:12px;padding:12px 14px;margin:0 0 14px;font-size:16px;line-height:1.5">{}</p>'


def rd(out, rel):
    p = os.path.join(out, rel)
    return open(p, encoding="utf-8").read() if os.path.exists(p) else ""


def put(out, rel, text, anchor="<main>"):
    h = rd(out, rel)
    if h and text and anchor in h and "xf-lead" not in h:
        with open(os.path.join(out, rel), "w", encoding="utf-8") as f:
            f.write(h.replace(anchor, anchor + BOX.format(e(text)), 1))


def rows(h):
    m = re.search(r"<table.*?</table>", h, re.S)
    return [[TXT(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.S)] for r in re.findall(r"<tr.*?</tr>", m.group(0), re.S)][1:] if m else []


def build(B, out, sc):
    day = f"{B.NOW.day} {B.MOIS_L[B.NOW.month - 1] if hasattr(B, 'MOIS_L') else ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'][B.NOW.month - 1]} {B.NOW.year}"
    for lg in ("1", "2"):
        nom = f"Ligue {lg} sénégalaise"
        h = rd(out, f"ligue{lg}-classement.html")
        t = [r for r in rows(h) if len(r) >= 5]
        if len(t) > 5:
            j = re.search(r"Après la (\d+\w*) journée", h)
            txt = (f"Au {day}, {t[0][1]} est en tête de la {nom} avec {t[0][-1]} points" + (f" après la {j.group(1)} journée" if j else "")
                   + f", devant {t[1][1]} ({t[1][-1]} points) et {t[2][1]} ({t[2][-1]} points). {t[-1][1]} est dernier avec {t[-1][-1]} points.")
            put(out, f"ligue{lg}-classement.html", txt)
            put(out, f"ligue{lg}.html", txt)
        b = [r for r in rows(rd(out, f"ligue{lg}-buteurs.html")) if len(r) >= 3 and r[-1].isdigit()]
        if b:
            top = [r for r in b if r[-1] == b[0][-1]]
            hb = rd(out, f"ligue{lg}-buteurs.html")
            nm = []
            for tr in re.findall(r"<tr.*?</tr>", hb, re.S)[1:len(top) + 1]:
                m = re.search(r'class="tn">(.*?)</td>', tr, re.S)
                p = [TXT(x) for x in re.findall(r">([^<>]+)<", ">" + m.group(1) + "<")] if m else []
                p = [x for x in p if x]
                nm.append(f"{p[0]} ({p[1]})" if len(p) > 1 else (p[0] if p else ""))
            nm = [x for x in nm if x]
            if nm:
                w = nm[0] if len(nm) == 1 else ", ".join(nm[:-1]) + " et " + nm[-1]
                put(out, f"ligue{lg}-buteurs.html", f"Au {day}, {w} {'est le meilleur buteur' if len(nm) == 1 else 'sont les meilleurs buteurs'} de la {nom} avec {b[0][-1]} buts.")
    d = os.path.join(out, "joueurs")
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        h = rd(out, "joueurs/" + f)
        t = re.search(r"<title>(.*?) \((.*?)\) : fiche joueur Ligue 1", h)
        st = {TXT(k): TXT(v) for v, k in re.findall(r"<div><b>(.*?)</b><span>(.*?)</span></div>", h)}
        n = next((v for k, v in st.items() if k in ("buts", "but")), "")
        if not t or not n.isdigit():
            continue
        name, club = html.unescape(t.group(1)), html.unescape(t.group(2))
        rk = st.get("buteurs L1", "")
        g = re.search(r"(\d+\w* journée) · contre ([^·<]+?) ·", TXT(h[h.find("Ses buts cette saison"):])) if "Ses buts cette saison" in h else None
        x = f"{name} joue à {club}, en Ligue 1 sénégalaise. Il a marqué {n} but{'s' if int(n) > 1 else ''} cette saison"
        x += (f", ce qui en fait le {rk} buteur du championnat" if rk and rk != "1er" else ", meilleur total du championnat" if rk == "1er" else "") + "."
        x += f" Son dernier but : contre {g.group(2).strip()}, lors de la {g.group(1)}." if g else ""
        m = re.search(r'<div class="st">.*?</div></div>', h, re.S)
        if m:
            put(out, "joueurs/" + f, x, m.group(0))
    c = rd(out, "clubs.html")
    k = re.findall(r"(Ligue 1|Ligue 2|National 1)\s+(\d+) clubs", TXT(c))
    if k:
        put(out, "clubs.html", f"XibaarFoot suit {sum(int(b) for _, b in k)} clubs du Sénégal : " + ", ".join(f"{b} en {a}" for a, b in k) + ". Chaque fiche donne le classement, les résultats et l'actu du club.")
    # ---- flux RSS et plan de site « actualités » : uniquement les articles de la rédaction
    arts = sorted(B.articles_load(), key=lambda a: a["date"], reverse=True)
    items = "".join(f'<item><title>{e(a["title"])}</title><link>{B.SITE}articles/{a["slug"]}.html</link><guid>{B.SITE}articles/{a["slug"]}.html</guid>'
                    f'<pubDate>{email.utils.format_datetime(dt.datetime.fromisoformat(a["date"]))}</pubDate><description>{e(a.get("chapo", ""))}</description>'
                    + (f'<enclosure url="{B.SITE}articles/{a["img"]}.jpg" type="image/jpeg" length="0"/>' if a.get("img") else "") + "</item>" for a in arts[:30])
    with open(os.path.join(out, "feed.xml"), "w", encoding="utf-8") as f:
        f.write(f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>XibaarFoot</title><link>{B.SITE}</link><description>Les articles de XibaarFoot sur le football sénégalais</description><language>fr</language>{items}</channel></rss>')
    lim = B.NOW - dt.timedelta(days=2)
    nw = "".join(f'<url><loc>{B.SITE}articles/{a["slug"]}.html</loc><news:news><news:publication><news:name>XibaarFoot</news:name><news:language>fr</news:language></news:publication>'
                 f'<news:publication_date>{a["date"]}</news:publication_date><news:title>{e(a["title"])}</news:title></news:news></url>' for a in arts if dt.datetime.fromisoformat(a["date"]) >= lim)
    with open(os.path.join(out, "news-sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">{nw}</urlset>')
    p = os.path.join(out, "index.html")
    h = rd(out, "index.html")
    with open(p, "w", encoding="utf-8") as f:
        f.write(h.replace("</head>", f'<link rel="alternate" type="application/rss+xml" title="XibaarFoot" href="{B.SITE}feed.xml"></head>', 1))
