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
                if len(g) >= 4 and len(g.split()) == L and not (L == 1 and _n(g).lower() in ("foot", "generation", "sport", "sports", "real", "united", "city")):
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


def block(trends, e):
    if not trends:
        return ""
    li = "".join(
        f'<li><a href="{e(t["items"][0]["url"])}" target="_blank" rel="noopener"><b>{e(t["label"])}</b>'
        f'<span>{e(t["items"][0]["title"])}</span><i>🔥 {t["sources"]} médias en parlent</i></a></li>' for t in trends[:5])
    return f'<section class="buzz"><h2>🔥 Ça buzz en ce moment</h2><ol>{li}</ol></section>'
