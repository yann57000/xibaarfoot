"""Pages à forte recherche Google, 100 % calculées à partir des données du site :
- journees/ligue1-journee-11.html : programme, résultats, buteurs, tendances de chaque journée de Ligue 1
- prochain-match-senegal.html     : prochain match des Lions, classement du groupe, résultats
Aucune phrase n'affirme autre chose que ce que contiennent les données."""
import datetime as dt
import json
import os
import re
import urllib.request

QUALS_URL = "https://raw.githubusercontent.com/yann57000/canfoot/main/data/quals.json"
FR = {"Senegal": "Sénégal", "Mozambique": "Mozambique", "Sudan": "Soudan", "Ethiopia": "Éthiopie"}
PROCHAIN = "prochain-match-senegal.html"
CSS = """<style>.jl li{background:#fff;border-radius:14px;margin-bottom:8px;box-shadow:0 1px 2px #0000000d}.jl a.m{display:grid;grid-template-columns:1fr auto 1fr;gap:10px;align-items:center;padding:12px 14px 6px;color:#13201a;text-decoration:none;font-weight:700}
.jl a.m b{background:#13201a;color:#fff;border-radius:8px;padding:5px 10px;font-variant-numeric:tabular-nums;white-space:nowrap}.jl a.m b.up{background:#fdef42;color:#00592a}.jl a.m span:last-child{text-align:right}
.jl{list-style:none;padding:0}.jl p{margin:0;padding:0 14px 11px;font-size:13px;color:#4b5a52}.jn{display:flex;flex-wrap:wrap;gap:6px;margin:14px 0}.jn a{background:#fff;border-radius:99px;padding:7px 13px;font-weight:700;font-size:14px;text-decoration:none}.jn a.on{background:#00592a;color:#fff}
.ex{background:#13201a;color:#fff;border-radius:16px;padding:14px 16px;margin:14px 0}.ex small{font:800 11px Inter,sans-serif;letter-spacing:.06em;text-transform:uppercase;color:#fdef42}.ex p{margin:6px 0;font-weight:700;font-size:16px;color:#fff;padding:0}.ex i{font-style:normal;font-size:12.5px;color:#cfe8d6}.ex a{color:#fdef42}
.nx{background:#00592a;color:#fff;border-radius:18px;padding:20px 16px;text-align:center;margin-top:16px}.nx b{display:block;font:800 26px/1.2 'Inter Tight',Inter,sans-serif;margin:4px 0}.nx span{color:#fdef42;font-weight:700}</style>"""


def _j(m):
    x = re.search(r"J(\d+)", m.get("comp", ""))
    return int(x.group(1)) if x else 0


def journee_file(j):
    return f"journees/ligue1-journee-{j}.html"


def _plur(n, s, p=None):
    return f"{n} {s if n < 2 else (p or s + 's')}"


def journee_pages(B, C, sc):
    e, days = B.e, {}
    for m in sc.get("matches") or []:
        if _j(m):
            days.setdefault(_j(m), []).append(m)
    out = {}
    for j, ms in sorted(days.items()):
        ms = sorted(ms, key=lambda m: m["date"])
        d0, d1 = (dt.datetime.fromisoformat(ms[i]["date"]) for i in (0, -1))
        ML = B.MOIS_LONG
        if d0.date() == d1.date():
            per = f"le {d0.day} {ML[d0.month - 1]} {d0.year}"
        elif d0.month == d1.month:
            per = f"du {d0.day} au {d1.day} {ML[d1.month - 1]} {d1.year}"
        else:
            per = f"du {d0.day} {ML[d0.month - 1]} au {d1.day} {ML[d1.month - 1]} {d1.year}"
        res = [(m, B._goals_of(m)) for m in ms]
        done = [(m, g) for m, g in res if g]
        full = len(done) == len(ms)
        lis = ""
        for m, g in res:
            d = dt.datetime.fromisoformat(m["date"])
            mid = f"<b>{g[0]} – {g[1]}</b>" if g else f'<b class="up">{d:%H:%M}</b>'
            sub = f"{B.JCOURT[d.weekday()]} {d.day} {ML[d.month - 1]}"
            gl = [f"{x[2]} {x[0]}" for x in (m.get("goals") or []) if len(x) > 2 and x[2]]
            if g and gl:
                sub = "⚽ " + ", ".join(gl)
            lis += (f'<li><a class="m" href="../matchs/{B.match_slug(m)}.html"><span>{e(m["home"])}</span>{mid}<span>{e(m["away"])}</span></a><p>{e(sub)}</p></li>')
        o = B.ordj(j)
        if done:
            tot = sum(sum(g) for _, g in done)
            hw = sum(g[0] > g[1] for _, g in done)
            aw = sum(g[0] < g[1] for _, g in done)
            nu = len(done) - hw - aw
            big = max(done, key=lambda x: sum(x[1]))
            lead = (f"{_plur(tot, 'but')} en {_plur(len(done), 'match', 'matchs')}, {_plur(hw, 'victoire')} à domicile, {_plur(aw, 'victoire')} à l'extérieur, "
                    f"{_plur(nu, 'match nul', 'matchs nuls')} : le bilan de la {o} de Ligue 1 sénégalaise, jouée {per}.")
            if sum(big[1]) > 0:
                lead += f" Match le plus prolifique : {big[0]['home']} {big[1][0]}-{big[1][1]} {big[0]['away']}."
            if not full:
                lead += f" Il reste {_plur(len(ms) - len(done), 'match', 'matchs')} à jouer."
        else:
            lead = f"La {o} de Ligue 1 sénégalaise se joue {per}. Voici le programme complet, avec les horaires (heure de Dakar)."
            pos = {r[0]: i + 1 for i, r in enumerate(sc.get("table") or [])}
            # l'affiche n'a de sens que pour la prochaine journée (classement du moment)
            if j == min((k for k, l in days.items() if any(not B._goals_of(m) for m in l)), default=0):
                known = [m for m in ms if m["home"] in pos and m["away"] in pos]
                if known:
                    a = min(known, key=lambda m: pos[m["home"]] + pos[m["away"]])
                    n = lambda t: f"{pos[t]}{'er' if pos[t] == 1 else 'e'}"
                    lead += f" L'affiche : {a['home']} ({n(a['home'])}) – {a['away']} ({n(a['away'])})."
        nav = "".join(f'<a{" class=on" if k == j else ""} href="{os.path.basename(journee_file(k))}">J{k}</a>' for k in sorted(days))
        what = "résultats et buteurs" if full else ("résultats et programme" if done else "programme et horaires")
        title = f"Ligue 1 Sénégal, {o} : {what}"
        exb = ""
        try:
            ex = B.journee_exploits(sc, j) if done else []
            if ex:
                exb = (f'<div class="ex"><small>💥 L&#39;exploit de la journée</small><p>{e(B.exploit_txt(ex[0]))}</p>'
                       f'<i>D&#39;après nos chances calculées avant le match. <a href="../ligue1-projections.html">Qui sera champion ? ›</a></i></div>')
        except Exception:
            pass
        body = (CSS + f'<p class="lead">{e(lead)}</p>{exb}<ul class="jl">{lis}</ul>'
                f'<p><a href="../ligue1-classement.html"><b>Voir le classement →</b></a> &nbsp; <a href="../ligue1-buteurs.html"><b>Les buteurs →</b></a></p>'
                f'<h2>Toutes les journées</h2><div class="jn">{nav}</div><p class="meta">Données : Score.sn · mise à jour automatique.</p>')
        out[journee_file(j)] = C.shell(B, 1, "", title, f"{o.capitalize()} de Ligue 1 sénégalaise {per} : {what}, match par match.",
                                       journee_file(j), "Ligue 1 · 2026-2027", e(f"{o.capitalize()} : {what}"), body)
    return out


def get_quals(data, offline):
    """Éliminatoires CAN 2027 lues sur le dépôt CanFoot ; dernière copie gardée si le réseau échoue."""
    p = os.path.join(data, "quals.json")
    if not offline:
        try:
            with urllib.request.urlopen(QUALS_URL, timeout=20) as r:
                q = json.loads(r.read().decode("utf-8"))
            if q.get("groups", {}).get("J", {}).get("table"):
                with open(p, "w", encoding="utf-8") as f:
                    json.dump({"ts": q["ts"], "groups": {"J": q["groups"]["J"]}}, f, ensure_ascii=False)
        except Exception as ex:
            print("   éliminatoires :", ex)
    try:
        return json.load(open(p, encoding="utf-8"))["groups"]["J"]
    except (OSError, ValueError, KeyError):
        return None


def lions_fixtures(g):
    ms = [m for m in g["matches"] if "Senegal" in (m["home"], m["away"]) and m["date"]]
    past = sorted((m for m in ms if m["hs"] is not None), key=lambda m: m["date"])
    fut = sorted((m for m in ms if m["hs"] is None), key=lambda m: m["date"])
    return past, fut


def home_box(B, page, g):
    """Bloc CAN 2027 de l'accueil : classement et matchs lus dans les données au lieu d'être écrits à la main."""
    if not g:
        return page
    _, fut = lions_fixtures(g)
    pld = max(r["pld"] for r in g["table"])
    rows = "".join(f'<tr{" class=\"sn\"" if r["team"] == "Senegal" else ""}><td>{i + 1}. {FR.get(r["team"], r["team"])}</td><td>{r["pld"]}</td>'
                   f'<td>{"+" if r["gd"] > 0 else ("−" if r["gd"] < 0 else "")}{abs(r["gd"])}</td><td>{r["pts"]}</td></tr>' for i, r in enumerate(g["table"]))
    lis = "".join(f'<li>{FR.get(m["home"], m["home"])} – {FR.get(m["away"], m["away"])}</li>' for m in fut) or "<li>Éliminatoires terminées</li>"
    page = re.sub(r"<h3>Groupe J · après \d+ journées?</h3>", f"<h3>Groupe J · après {pld} journées</h3>", page, count=1)
    page = re.sub(r'(<th>Diff\.</th><th>Pts</th></tr></thead><tbody>).*?(</tbody>)', lambda m: m.group(1) + rows + m.group(2), page, count=1, flags=re.S)
    return re.sub(r"<h3>Prochains matchs des Lions[^<]*</h3>\s*<ul>.*?</ul>",
                  lambda m: f'<h3>Prochains matchs des Lions</h3><ul>{lis}</ul><a class="seeall" href="{PROCHAIN}">Prochain match du Sénégal : date et infos →</a>',
                  page, count=1, flags=re.S)


def prochain_page(B, C, g, store):
    if not g:
        return {}
    e, n = B.e, lambda t: FR.get(t, t)
    past, fut = lions_fixtures(g)
    now = B.NOW

    def when(m):
        d = dt.datetime.fromisoformat(m["date"])
        s = f"{B.JLONG[d.weekday()]} {d.day} {B.MOIS_LONG[d.month - 1]} {d.year}"
        return s + (f" à {d:%H:%M} (heure de Dakar)" if d.hour or d.minute else " (date indicative, heure à confirmer)")
    fut = [m for m in fut if dt.datetime.fromisoformat(m["date"]) > now - dt.timedelta(hours=20)]
    if fut:
        m = fut[0]
        ven = m["venue"] or "stade à confirmer"
        box = f'<div class="nx"><span>Éliminatoires CAN 2027 · groupe J</span><b>{e(n(m["home"]))} – {e(n(m["away"]))}</b>{e(when(m))}<br>{e(ven)}</div>'
        r = next(x for x in g["table"] if x["team"] == "Senegal")
        rk = g["table"].index(r) + 1
        lead = (f"Le prochain match officiel du Sénégal est {n(m['home'])} – {n(m['away'])}, {when(m)}, pour les éliminatoires de la CAN 2027. "
                f"Les Lions sont {rk}{'ers' if rk == 1 else 'es'} du groupe J avec {r['pts']} points en {r['pld']} matchs" + (", déjà qualifiés." if r["q"] else "."))
        desc = f"Prochain match du Sénégal : {n(m['home'])} – {n(m['away'])}. Date, heure, classement du groupe J et derniers résultats des Lions."
    else:
        box, lead = "", "Les éliminatoires de la CAN 2027 sont terminées pour le Sénégal. Le calendrier de la phase finale (19 juin – 17 juillet 2027) sera ajouté ici."
        desc = "Prochain match du Sénégal : calendrier des Lions, derniers résultats et classement du groupe J."
    nxt = "".join(f"<li><b>{e(n(m['home']))} – {e(n(m['away']))}</b> · {e(when(m))}</li>" for m in fut)
    rs = "".join(f"<li><b>{e(n(m['home']))} {m['hs']} – {m['as']} {e(n(m['away']))}</b> · {dt.datetime.fromisoformat(m['date']).day} {B.MOIS_LONG[dt.datetime.fromisoformat(m['date']).month - 1]}</li>" for m in reversed(past))
    tb = "".join(f"<tr><td>{i + 1}</td><td>{e(n(r['team']))}</td><td>{r['pld']}</td><td>{r['gd']:+d}</td><td><b>{r['pts']}</b></td></tr>" for i, r in enumerate(g["table"]))
    ac = [x for x in store if x.get("cat") == "Lions"][:12]
    body = (CSS + box + f'<div class="art"><p class="lead">{e(lead)}</p>' + (f"<h2>Calendrier des Lions</h2><ul>{nxt}</ul>" if nxt else "")
            + f"<h2>Classement du groupe J</h2><table><tr><th>#</th><th>Équipe</th><th>J</th><th>Diff</th><th>Pts</th></tr>{tb}</table>"
            + f"<h2>Derniers résultats</h2><ul>{rs}</ul>"
            + '<p class="meta">Éliminatoires uniquement (matchs amicaux non inclus). Source : Wikipédia via <a href="https://canfoot.live/eliminatoires/groupe-j.html">CanFoot</a>.</p></div>'
            + (f"<h2>L'actu des Lions</h2>{B.news_list(ac)}" if ac else ""))
    return {PROCHAIN: C.shell(B, 0, "", "Prochain match du Sénégal : date, heure, calendrier", desc, PROCHAIN, "Les Lions de la Teranga",
                              "Prochain match du Sénégal", body, og_type="website")}
