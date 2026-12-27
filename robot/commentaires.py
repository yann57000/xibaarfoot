"""Liste quotidienne « à commenter » : idées de commentaires (info + débat) à poster à la main depuis @xibaarfoot
sous les posts des gros comptes de foot sénégalais. Page cachée (noindex, hors sitemap)."""
import datetime as dt
import hashlib
import html
import json
import os
import re

SLUG = "outils/a-commenter-x7k2.html"
SKIP_CATS = {"Beach soccer", "Féminin"}


def _n(s):
    import unicodedata
    return re.sub(r"[^a-z0-9 ]", " ", unicodedata.normalize("NFD", s.lower()).encode("ascii", "ignore").decode())


def _pick(key, opts):
    return opts[int(hashlib.md5(key.encode()).hexdigest(), 16) % len(opts)]


def _rank(i):
    return f"{i}{'er' if i == 1 else 'e'}"


def idea(n, tab, scor):
    t = n["title"]
    nt = f" {_n(t)} "
    pos = {r[0]: (i + 1, r) for i, r in enumerate(tab)}
    # 1) buteur de Ligue 1 cité
    for i, (pl, club, g) in enumerate(scor[:15]):
        last = _n(pl).split()[-1]
        if len(last) > 3 and f" {_n(pl)} " in nt or (len(last) > 4 and f" {last} " in nt and _n(club).split()[0] in nt):
            return _pick(t, [
                f"{g} buts en {tab[0][1] if tab else '?'} journées, {_rank(i + 1)} buteur de Ligue 1 avec {club}. Franchement, il mérite d'être appelé chez les Lions locaux. Qui n'est pas d'accord ? 👇",
                f"Déjà {g} buts cette saison pour {pl}. Le championnat local est sous-coté : avec ces stats en Europe, on parlerait de lui partout. Vous le voyez partir quand ?",
                f"{pl}, {g} buts, {_rank(i + 1)} au classement des buteurs. Il fait mieux que pas mal d'attaquants pros. Il est où le problème pour qu'il ne parte pas en Europe ?"]), "Buteur de Ligue 1"
    # 2) club de Ligue 1 cité
    for club, (rk, r) in pos.items():
        k = _n(club).replace("fc", "").replace("as ", "").replace("us ", "").strip()
        if len(k) > 3 and f" {k} " in nt:
            j, pts = r[1], r[2]
            top = next((s for s in scor if s[1] == club), None)
            st = f" {top[0]} en est déjà à {top[2]} buts." if top else ""
            if rk <= 3:
                q = _pick(t, ["Vrai candidat au titre ou feu de paille ?", "Je les vois champions cette saison. Qui ose dire le contraire ?", "Ils peuvent tenir ce rythme jusqu'au bout ? J'ai des doutes 👀"])
            elif rk >= len(tab) - 2:
                q = _pick(t, ["À ce rythme, c'est la descente. Il faut tout changer maintenant ou c'est trop tard ?", "Le problème c'est l'effectif ou le staff ? Soyez honnêtes 👇", "Qui les voit se sauver ? Moi je n'y crois plus."])
            else:
                q = _pick(t, ["Ils valent beaucoup mieux que ce classement, non ?", "Ventre mou ou outsider pour le podium ? Débat ouvert 👇", "Il leur manque quoi pour jouer le haut de tableau ?"])
            return f"{club} est {_rank(rk)} avec {pts} pts après {j} journées.{st} {q}", "Club de Ligue 1"
    c = n.get("cat", "")
    if c == "Mercato":
        return _pick(t, [
            "Bonne destination sur le papier… mais est-ce que ce ne serait pas mieux de passer par un championnat intermédiaire pour jouer tout de suite ? Vous en pensez quoi ?",
            "Trop de jeunes Sénégalais signent dans des gros clubs et finissent sur le banc. Pour moi, le temps de jeu doit passer avant le prestige. D'accord ou pas ?",
            "Si ça se fait, c'est un vrai pari. Il va s'imposer ou on en reparle dans six mois ? 👇"]), "Mercato"
    if c == "Lions":
        return _pick(t, [
            "Le débat est lancé : faut-il donner plus de place aux jeunes chez les Lions, quitte à bousculer certains cadres ? 👇",
            "On parle beaucoup des stars, mais les joueurs du championnat local méritent aussi leur chance en sélection. Qui serait votre premier appelé ?",
            "Honnêtement, ce choix ne fait pas l'unanimité. Vous auriez fait quoi à la place du sélectionneur ?"]), "Lions"
    if c == "Sénégalais d'Europe":
        return _pick(t, [
            "Avec ce niveau en club, il doit être titulaire chez les Lions. Ou pas encore selon vous ?",
            "Il est clairement sous-estimé au pays. Qui le met dans son onze idéal du Sénégal ? 👇",
            "Belle perf, mais la vraie question : est-ce qu'il doit changer de club pour passer un cap ?"]), "Sénégalais d'Europe"
    if c == "Jeunes":
        return _pick(t, [
            "Encore une pépite qui va partir en Europe… Ce serait pas mieux qu'il fasse une vraie saison en Ligue 1 sénégalaise d'abord ? 👇",
            "Le foot sénégalais produit des talents à la chaîne. Le problème, c'est qu'on les perd trop tôt. D'accord ?",
            "On en reparle dans 3 ans : future star ou pas ? Je prends les paris 👀"]), "Jeunes"
    if c == "CAF & Afrique":
        return _pick(t, ["Le Sénégal reste la référence en Afrique ou le Maroc est passé devant ? Soyez honnêtes 👇",
                         "Les clubs sénégalais devraient briller en compétitions africaines avec ce vivier. Pourquoi ça bloque ?"]), "CAF & Afrique"
    return _pick(t, ["Vous en pensez quoi ? Moi je ne suis pas convaincu 👇", "Gros débat en perspective… Pour ou contre ?"]), c or "Foot"


def page(store, sc, now):
    tab, scor = (sc or {}).get("table") or [], (sc or {}).get("scorers") or []
    since = now - dt.timedelta(hours=30)
    seen, rows = set(), []
    buzz, tk, per = {}, {}, {}
    try:
        import trends
        for t in trends.detect(list(store), now):
            for it in t["items"]:
                if it["url"] not in buzz:
                    buzz[it["url"]] = t["sources"]
                    tk[it["url"]] = t["key"]
    except Exception:
        pass
    for n in sorted(store, key=lambda x: (buzz.get(x["url"], 0), x["date"]), reverse=True):
        try:
            if dt.datetime.fromisoformat(n["date"]) < since:
                continue
        except Exception:
            continue
        if n.get("cat") in SKIP_CATS or n.get("src") == "XIBAARFOOT":
            continue
        k = _n(n["title"])[:40]
        if k in seen:
            continue
        if n["url"] in tk:
            per[tk[n["url"]]] = per.get(tk[n["url"]], 0) + 1
            if per[tk[n["url"]]] > 2:
                continue
        seen.add(k)
        txt, kind = idea(n, tab, scor)
        rows.append((n, txt, kind))
        if len(rows) >= 12:
            break
    e = html.escape
    items = "".join(
        f'<li><div class="m">{"🔥 " + str(buzz[n["url"]]) + " médias · " if buzz.get(n["url"]) else ""}<b>{e(n["src"])}</b> · {e(kind)}</div><a href="{e(n["url"])}" target="_blank" rel="noopener">{e(n["title"])}</a>'
        f'<p class="c" id="c{i}">{e(txt)}</p><button onclick="navigator.clipboard.writeText(document.getElementById(\'c{i}\').innerText);this.textContent=\'Copié ✓\'">Copier le commentaire</button></li>'
        for i, (n, txt, kind) in enumerate(rows))
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>À commenter aujourd'hui</title>
<style>body{{margin:0;background:#f4f5f1;color:#13201a;font:16px/1.5 system-ui,sans-serif}}main{{max-width:680px;margin:0 auto;padding:18px}}
h1{{font-size:26px;margin:6px 0}}.i{{font-size:14px;color:#4b5a52}}ul{{list-style:none;padding:0}}li{{background:#fff;border-radius:14px;padding:14px;margin:12px 0}}
.m{{font-size:12px;color:#00853f;text-transform:uppercase;letter-spacing:.05em}}li a{{font-weight:700;color:#13201a;text-decoration:none}}
.c{{background:#fffbd6;border-left:4px solid #fdef42;padding:10px 12px;border-radius:8px;margin:10px 0}}button{{background:#00592a;color:#fff;border:0;border-radius:10px;padding:10px 14px;font-weight:700;width:100%}}</style></head>
<body><main><h1>📝 À commenter aujourd'hui</h1>
<p class="i">Mise à jour {now:%d/%m à %H:%M}. Trouve le post correspondant sur le compte Instagram du média (Wiwsport, Senego, Dsports…), de la FSF ou du club, copie le commentaire, adapte-le si besoin, et poste-le depuis @xibaarfoot.
Conseil : 5 à 8 commentaires par jour maximum, jamais le même texte deux fois, et réponds aux gens qui te répondent.</p>
<ul>{items or '<li>Rien de neuf pour l’instant.</li>'}</ul></main></body></html>"""
