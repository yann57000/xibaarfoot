"""Détection des sujets qui buzzent : un même joueur / club / sujet repris par plusieurs médias en peu de temps."""
import datetime as dt
import re
import unicodedata
from collections import defaultdict

STOP = set("""le la les un une des du de d l au aux et ou en sur pour par avec sans dans chez son sa ses leur leurs ce cet cette ces qui que quoi
dont il elle ils elles on nous vous je tu est sont a ont fait faire va vont plus moins tres pas ne n se s y mais car donc or ni comme apres avant
contre entre lors face fin debut deja encore toujours tout tous toute toutes nouveau nouvelle grand grande gros premier premiere derniere dernier
officiel officielle video photos photo exclusif urgent direct live breaking mercato senegal senegalais senegalaise senegalaises senegalais lions lion
football match matchs equipe club clubs saison but buts victoire defaite nul ligue coupe journee j1 j2 can cdm fsf caf fifa afrique africain
dakar janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre lundi mardi mercredi jeudi vendredi samedi dimanche
voici quand comment pourquoi selon annonce reaction reagit sort sortie retour arrivee depart joueur joueurs entraineur coach selectionneur""".split())


def _n(s):
    return unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode()


def _cands(title):
    """Noms propres probables : suites de mots à majuscule (1 à 3 mots)."""
    words = re.findall(r"[A-ZÀ-Ý][\wÀ-ÿ'’-]+(?:\s+(?:[A-ZÀ-Ý][\wÀ-ÿ'’-]+))*", title)
    out = set()
    for w in words:
        parts = [p for p in w.split() if _n(p).lower().strip("'’") not in STOP and len(p) > 2]
        if not parts:
            continue
        for k in range(len(parts)):
            for L in (1, 2, 3):
                g = " ".join(parts[k:k + L])
                if len(g) >= 4 and len(g.split()) == L and not (L == 1 and _n(g).lower() in ("foot", "generation", "sport", "sports", "real", "united", "city", "stade", "racing", "union")):
                    out.add(g)
    return out


def detect(store, now, hours=12, min_src=3, top=6):
    since = now - dt.timedelta(hours=hours)
    agg = defaultdict(lambda: {"src": set(), "items": []})
    for n in store:
        if n.get("src") == "XIBAARFOOT" or n.get("cat") in ("Beach soccer",):
            continue
        try:
            d = dt.datetime.fromisoformat(n["date"])
        except Exception:
            continue
        if d < since:
            continue
        for c in _cands(n["title"]):
            k = _n(c).lower()
            agg[k]["src"].add(n["src"])
            agg[k]["items"].append(n)
            agg[k].setdefault("label", c)
    res = []
    for k, v in agg.items():
        ns = len(v["src"])
        if ns < min_src:
            continue
        rec = sum(1 for n in v["items"] if dt.datetime.fromisoformat(n["date"]) > now - dt.timedelta(hours=3))
        score = ns * 2 + rec + len(v["items"]) * 0.5 + len(k.split()) * 0.8
        res.append({"key": k, "label": v["label"], "sources": ns, "count": len(v["items"]), "recent": rec, "score": round(score, 1),
                    "items": sorted(v["items"], key=lambda x: x["date"], reverse=True)[:5]})
    res.sort(key=lambda x: -x["score"])
    out, used = [], []
    for r in res:                      # pas de doublon (« Sadio » et « Sadio Mané »)
        if any(r["key"] in u or u in r["key"] for u in used):
            continue
        if any(set(i["url"] for i in r["items"]) <= set(i["url"] for i in o["items"]) for o in out):
            continue
        used.append(r["key"])
        out.append(r)
        if len(out) >= top:
            break
    return out


def full_label(t):
    """« Nicolas » -> « Nicolas Jackson » quand au moins la moitié des titres donnent le nom complet."""
    if " " in t["label"]:
        return t["label"]
    seen = defaultdict(int)
    for i in t["items"]:
        for c in {c for c in _cands(i["title"]) if len(c.split()) == 2 and t["key"] in _n(c).lower().split()}:
            seen[c] += 1
        for c in set(re.findall(r"\b[A-ZÀ-Ý][\wÀ-ÿ'’-]+ d[eu] [A-ZÀ-Ý][\wÀ-ÿ'’-]+", i["title"])):      # « Stade de Mbour »
            if t["key"] in _n(c).lower().split():
                seen[c] += 1
    best = max(seen, key=seen.get, default=None)
    return best if best and seen[best] * 2 >= len(t["items"]) else t["label"]


def _flat(s):
    return " " + re.sub(r"[^a-z0-9]+", " ", _n(s or "").lower()).strip() + " "


def distinct(trends, lead=None, une=None, une_src=0, top=4):
    """Un sujet = une seule ligne : on écarte ce que raconte déjà l'article maison ou une ligne du dessus."""
    used, urls, out = [], set(), []
    if lead:
        t = _flat(lead["title"])
        used = [_flat(p) for p in lead.get("players", [])[:1]] + [_flat(x["key"]) for x in trends if _flat(x["key"]) in t]
    free = lambda title: not any(u in _flat(title) for u in used)
    for t in trends:
        k = _flat(t["key"])
        if any(k in u or u in k for u in used):
            continue
        it = next((i for i in t["items"] if i["url"] not in urls and free(i["title"])), None)
        if not it:
            continue
        out.append({"label": full_label(t), "url": it["url"], "title": it["title"], "sources": t["sources"]})
        used.append(k)
        urls.add(it["url"])
        if len(out) >= top:
            break
    if une and len(out) < top and une["url"] not in urls and free(une["title"]):      # gros titre du jour, s'il apporte autre chose
        out.append({"label": "À la une", "url": une["url"], "title": une["title"], "sources": une_src})
    return out


def block(rows, e, lead=""):
    """Bloc unique « Ça buzz » : l'article maison en tête, puis les autres sujets du moment (numérotés seulement s'il y en a plusieurs)."""
    if not rows and not lead:
        return ""
    num = len(rows) > 1
    li = "".join(
        f'<li><a href="{e(r["url"])}" target="_blank" rel="noopener">' + (f'<u>{k + 1}</u>' if num else "")
        + f'<span class="bzt"><b>{e(r["label"])}</b><span>{e(r["title"])}</span></span><i>🔥 {r["sources"]} médias</i></a></li>'
        for k, r in enumerate(rows))
    head = '<div class="bzh"><h2>🔥 Ça buzz</h2><a href="buzz.html">📡 Buzz-o-mètre ›</a></div>'
    return f'<section class="buzz">{head}{lead}{f"<ul class=bzl>{li}</ul>" if li else ""}</section>'
