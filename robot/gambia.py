"""Rubrique Gambie, en anglais : /gambia/ (actus, championnat, Scorpions, joueurs à l'étranger, derby Sénégal-Gambie)."""
import datetime as dt
import html
import json
import os
import re
import time
import unicodedata
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
D = json.load(open(os.path.join(HERE, "gambia.json"), encoding="utf-8"))
GFF = "https://gambiaff.org/gff-division-one-men/"
GN = "https://news.google.com/rss/search?q={}&hl=en-GB&gl=GB&ceid=GB:en"
QUERIES = ["Gambia football when:14d", "Gambia Scorpions football when:21d", "GFF Division One League Gambia when:21d", "Gambia \"1st Division\" football when:21d",
           "Gambian footballer when:14d", "Gambia AFCON 2027 when:21d", "Gambia women football Queen Scorpions when:30d", "Gambia U20 OR U17 OR U15 football when:30d",
           "GFF Kemo Ceesay when:30d", "\"Medina United\" OR \"Real de Banjul\" OR \"Fortune FC\" Gambia when:21d", "\"Brikama United\" OR \"Hawks FC\" OR \"BST Galaxy\" Gambia when:21d",
           "\"Gambia Ports Authority\" football when:30d", "Gambia 2nd Division league football when:21d", "Gambia nawettan football when:30d",
           "site:thepoint.gm football when:21d", "site:voicegambia.com football when:21d", "site:standard.gm football when:21d", "site:foroyaa.net football when:21d",
           "site:gambiaff.org when:30d", "site:kerrfatou.com football when:21d", "site:askanwi.com football when:21d", "site:gambiana.com football when:21d"]
FEEDS = [("GFF", "https://gambiaff.org/feed/")]
LOCAL = re.compile(r"the point|thepoint|voice ?gambia|the voice|standard\b.*gambia|standard\.gm|foroyaa|gambiaff|^gff$|kerr fatou|askanwi|fatu network|gambiana|alkamba|gambiaj", re.I)
FOOT = re.compile(r"\b(football|footballers?|soccer|league|division|goals?|scor\w+|striker|midfielder|defender|goalkeeper|winger|coach|fc|cup|fifa|caf|afcon|gff|qualif\w+|transfer|squad|"
                  r"scorpions?|friendly|u-?1[57]|u-?20|nawettan|matchday|fixtures?|derby|hat-?trick|champions?|loan|signs?|debut|utd|united|premier|stadium|tournament|tourney|players?|academy|minifootball)\b", re.I)
NOT = re.compile(r"\b(prediction|odds|betting|tips|live ?score|livestream|basketball|volleyball|wrestling|cricket|athletics|beach soccer betting|election|parliament|minister of (justice|finance)|court|rock band|"
                 r"covid|police|drugs?|murder|budget|h2h stats)\b", re.I)
WOMEN = re.compile(r"\b(women\w*|girls?|ladies|queen scorpions?|female|u-?1[57]|u-?20|u-?23|youth|young scorpions|schools?)\b", re.I)
NAT = re.compile(r"\b(scorpions?|mckinstry|national team|afcon|world cup|gambia (v|vs|beat|draw|lose|face|squad|name)|qualifiers?)\b", re.I)
LEAGUE = re.compile(r"\b(division|1st div\w*|2nd div\w*|super cup|ff cup|baluwo|nawettan|league title|gff (league|1st))\b", re.I)
BAD = re.compile(r"forza|footboom|dazn|scorebat|besoccer|jadwal|footballreport|bet club|elbotola|beritajejaring|懂球|flashscore|sofascore|fotmob|soccerway|aiscore|livescore|betexplorer|futbol24|\bbets?\b|betting|oddspedia|tribuna\.com", re.I)
CATS = [("s", "Scorpions"), ("l", "Local league"), ("p", "Players abroad"), ("w", "Women & youth"), ("o", "Other")]
TEAMS = [t[0] for t in D["teams"]]
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DAY = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
FLAG = {"Gambia": "🇬🇲", "Ivory Coast": "🇨🇮", "Ghana": "🇬🇭", "Somalia": "🇸🇴", "Senegal": "🇸🇳"}
e = lambda s: html.escape(str(s if s is not None else ""), quote=True)


gd = lambda x: f"{x:+d}" if x else "0"


def norm(s):
    return "".join(c for c in unicodedata.normalize("NFD", (s or "").lower().replace("ł", "l")) if unicodedata.category(c) != "Mn")


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", norm(s)).strip("-")


def day(iso, year=False):
    d = dt.date.fromisoformat(iso[:10])
    return f"{DAY[d.weekday()]} {d.day} {MON[d.month - 1]}" + (f" {d.year}" if year else "")


# ------------------------------------------------------------------ joueurs cités dans un titre
P_RX = []
for _p in D["players"]:
    _a = [_p["n"]] + {"Yankuba Minteh": ["Minteh"], "Musa Barrow": [], "Alieu Fadera": ["Fadera"], "Muhammed Badamosi": ["Badamosi", "Mohamed Badamosi"], "Adama Sidibeh": ["Sidibeh"],
                      "Sheriff Sinyan": ["Sinyan"], "Alasana Yirajang": ["Yirajang"], "Baboucarr Gaye": ["Babucarr Gaye"], "Musa Juwara": ["Juwara"], "Alassana Jatta": ["Alasana Jatta", "Alassane Jatta"]}.get(_p["n"], [])
    P_RX.append((_p["n"], re.compile(r"\b(" + "|".join(re.escape(norm(x)) for x in _a) + r")\b")))


def players_in(t):
    t = norm(t)
    return [n for n, rx in P_RX if rx.search(t)]


def keep(n):
    t, s = n["t"], n["s"]
    if len(re.findall(r"\w{2,}", t)) < 3 or NOT.search(t) or BAD.search(s) or re.search(r"archives? -|page \d+ of|standings (in|&)|live stream|h2h|gina \w* ?bass", t, re.I):
        return False
    pl = players_in(t)
    if pl and ("Yankuba Minteh" in pl or FOOT.search(t) or LOCAL.search(s) or re.search(r"gambia", t, re.I)):
        return True
    local = bool(LOCAL.search(s))
    gam = bool(re.search(r"\bgambia", t, re.I))
    team = any(re.search(rf"\b{re.escape(x)}\b", t, re.I) for x in ("Real de Banjul", "Brikama", "BST Galaxy", "Medina U", "Colley Stars", "Kanifing", "Wallidan", "Banjul"))
    return bool(FOOT.search(t)) and (local or gam or team)


def cat(n):
    t = n["t"]
    if WOMEN.search(t):
        return "w"
    if LEAGUE.search(t) or any(re.search(rf"\b{re.escape(x)}", t) for x in TEAMS + ["Fortune F", "Hawks F", "Falcons F"] if x not in ("Hart", "Hawks", "Falcons", "Fortune", "TMT")):
        return "l"
    if NAT.search(t):
        return "s"
    if players_in(t) or re.search(r"\b(joins?|signs?|transfer|loan|debut|abroad|promotion at|goalkeeper|portsmouth|gillingham|sweden|italy|norway|denmark|germany|championship)\b", t, re.I):
        return "p"
    return "o"


def news(B, path, offline):
    st = B.load(path, [])
    if not offline:
        jobs = [(None, GN.format(urllib.parse.quote(q))) for q in QUERIES]
        hr = B.NOW.hour * 6 + B.NOW.minute // 10
        jobs = [jobs[(hr * 7 + i) % len(jobs)] for i in range(7)]   # à tour de rôle : Google refuse les rafales
        # quelques joueurs à chaque passage, à tour de rôle
        for i in range(2):
            p = D["players"][(hr * 2 + i) % len(D["players"])]
            jobs.append((None, GN.format(urllib.parse.quote(f'"{p["n"]}" when:21d'))))
        jobs += FEEDS
        seen = {n["u"] for n in st} | {re.sub(r"\W+", "", n["t"].lower())[:70] for n in st}
        ok = add = 0
        for src, url in jobs:
            time.sleep(1.5)
            try:
                items = B.parse_feed(B.fetch(url))
                ok += 1
            except Exception as ex:
                print("   gambie flux :", url[:80], str(ex)[:60])
                continue
            for t, l, d in items:
                s = src
                if not s:
                    m = re.match(r"(.*\S)\s+[-–]\s+([^–]{2,60}?)$", t)
                    if not m:
                        continue
                    t, s = m.group(1), m.group(2).strip()
                t = re.sub(r"\s*[-|–]\s*(The Point|The Voice Gambia|The Standard Newspaper.*|THE GFF|Foroyaa.*)$", "", t).strip()
                k = re.sub(r"\W+", "", t.lower())[:70]
                n = {"t": t, "u": l, "s": s, "d": (d or B.NOW).isoformat()}
                if l in seen or k in seen or not keep(n):
                    continue
                seen |= {l, k}
                st.append(n)
                add += 1
        print(f"   gambie : {ok}/{len(jobs)} flux, {add} nouvelles, {len(st)} en stock")
    lim = (B.NOW - dt.timedelta(days=45)).isoformat()
    st = sorted((n for n in st if lim < n["d"] <= (B.NOW + dt.timedelta(hours=1)).isoformat() and keep(n)), key=lambda n: n["d"], reverse=True)[:500]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=0)
    return st


# ------------------------------------------------------------------ championnat : page officielle de la fédération
def team(s):
    k = re.sub(r"\b(fc|fa|football club|academy)\b", " ", norm(s))
    k = re.sub(r"[^a-z0-9]+", " ", k).strip()
    for t in TEAMS:
        if k == norm(t):
            return t
    return {"gambia dutch lions": "Gambian Dutch Lions", "banjul hawks": "Hawks", "gpa": "Gambia Ports Authority", "gambia ports": "Gambia Ports Authority", "real banjul": "Real de Banjul",
            "rhino": "Team Rhino", "falcons gambia": "Falcons", "brikama utd": "Brikama United", "medina utd": "Medina United"}.get(k)


def scrape(raw, team=team):
    """Classement, résultats et calendrier lus dans le texte de la page (indépendant de la mise en page exacte)."""
    h = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
    h = re.sub(r"<(script|style|noscript|svg)\b.*?</\1>", " ", h, flags=re.S | re.I)
    table = []
    for tr in re.findall(r"<tr\b.*?</tr>", h, re.S | re.I):
        c = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip() for x in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", tr, re.S | re.I)]
        i = next((i for i, x in enumerate(c) if team(x)), None)
        if i is None:
            continue
        nums = [int(x.replace("−", "-").replace("+", "")) for x in c[i + 1:] if re.fullmatch(r"[+\-−]?\d+", x)]
        if len(nums) >= 8 and team(c[i]) not in [r["t"] for r in table]:
            table.append(dict(zip(("t", "p", "w", "d", "l", "gf", "ga", "gd", "pts"), [team(c[i])] + nums[:8])))
    tk = [re.sub(r"\s+", " ", html.unescape(x)).strip() for x in re.sub(r"<[^>]+>", "\n", h).split("\n")]
    tk = [x for x in tk if x]
    res, fix, date, mw = [], [], None, None
    i = 0
    while i < len(tk):
        x = tk[i]
        m = re.search(r"Match ?week\s*(\d+)", x, re.I)
        if m:
            mw = int(m.group(1))
        m = re.search(r"\b(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (20\d\d)", x)
        if m:
            date = dt.date(int(m.group(3)), MON.index(m.group(2)) + 1, int(m.group(1))).isoformat()
        a = team(x)
        if a and date:
            j = next((j for j in range(i + 1, min(i + 8, len(tk))) if team(tk[j])), None)
            if j:
                mid = " ".join(tk[i + 1:j])
                s = re.fullmatch(r"(\d{1,2}) ?[-–] ?(\d{1,2})", tk[i + 1])
                pl = next((B_.title().replace("'S", "'s").replace("Mfc", "MFC").replace("Sk ", "SK ").replace("Osff", "OSFF") for B_ in tk[i + 2:j] if re.search(r"[A-Z]{3}", B_)), "")
                t = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", mid)
                b = team(tk[j])
                if s:
                    res.append(dict(j=mw, d=date, h=a, a=b, hs=int(s.group(1)), **{"as": int(s.group(2))}, v=pl))
                    i = j
                elif re.search(r"\bvs?\b", mid, re.I) or t:
                    fix.append(dict(j=mw, d=date, t=t.group(0) if t else "", h=a, a=b, v=pl))
                    i = j
        i += 1
    return {"table": table, "results": res, "fixtures": fix, "tokens": tk}


def nice(s):
    """« SUWO KONO FC » -> « Suwo Kono » (les sigles restent en majuscules)."""
    s = re.sub(r"\s+", " ", re.sub(r"\b(FC|FA|F\.C\.)\b", " ", s.upper().replace("’", "'"))).strip()
    w = " ".join(x if x in ("ASM", "RS", "TMT", "AJ", "BST", "GAF", "BI", "GPA") else x.title().replace("'S", "'s") for x in s.split())
    return {"Menmar-Banjul Utd": "Menmar-Banjul United", "Red Scorpion": "Red Scorpions", "Police": "Gambia Police", "Prison": "Gambia Prisons"}.get(w, w)


def other_league(B, key, url, path, offline):
    """2e division et championnats féminins : les noms des clubs sont lus dans le tableau de la fédération."""
    old = B.load(path, {}).get(key) or D["others"][key]
    if offline:
        return old
    try:
        raw = B.fetch(url)
        h = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
        names = {}
        for tr in re.findall(r"<tr\b.*?</tr>", h, re.S | re.I):
            c = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip() for x in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", tr, re.S | re.I)]
            if sum(bool(re.fullmatch(r"[+\-−]?\d+", x)) for x in c) >= 8:
                n = next((x for x in c if re.search(r"[A-Za-z]{2}", x)), "")
                if n:
                    names[n.upper()] = nice(n)
        x = scrape(raw, lambda t: names.get(t.upper()))
        print(f"   gambie {key} : {len(x['table'])} équipes, {len(x['results'])} résultats, {len(x['fixtures'])} matchs à venir")
        if len(x["table"]) < 6:
            return old
        done = {(m["h"], m["a"]) for m in x["results"]}
        return {"ts": B.NOW.isoformat(), "table": x["table"], "results": sorted(x["results"], key=lambda m: (m["d"], m["h"]), reverse=True)[:80],
                "fixtures": sorted((m for m in x["fixtures"] if (m["h"], m["a"]) not in done), key=lambda m: (m["d"], m["t"], m["h"]))}
    except Exception as ex:
        print(f"   gambie {key} :", ex)
        return old


def season(L):
    ds = [m["d"] for m in L["results"] + L["fixtures"]]
    if not ds:
        return ""
    y, m = int(max(ds)[:4]), int(max(ds)[5:7])
    y -= m < 9
    return f"{y}/{(y + 1) % 100:02d}"


def compute(res):
    T = {t: dict(t=t, p=0, w=0, d=0, l=0, gf=0, ga=0, gd=0, pts=0) for t in TEAMS}
    for m in res:
        for t, x, y in ((m["h"], m["hs"], m["as"]), (m["a"], m["as"], m["hs"])):
            r = T[t]
            r["p"] += 1; r["gf"] += x; r["ga"] += y; r["gd"] = r["gf"] - r["ga"]
            r["w"] += x > y; r["d"] += x == y; r["l"] += x < y; r["pts"] = 3 * r["w"] + r["d"]
    return sorted(T.values(), key=lambda r: (-r["pts"], -r["gd"], -r["gf"], r["t"]))


def league(B, path, offline):
    old = B.load(path, {})
    res = {(m["h"], m["a"]): m for m in D["results"]}
    fix = {(m["h"], m["a"]): m for m in D["fixtures"]}
    for m in old.get("results", []):
        res[(m["h"], m["a"])] = {**res.get((m["h"], m["a"]), {}), **m}
    for m in old.get("fixtures", []):
        fix[(m["h"], m["a"])] = {**fix.get((m["h"], m["a"]), {}), **m}
    table, ts = old.get("table") or [], old.get("ts")
    if not offline:
        try:
            s = scrape(B.fetch(GFF))
            print(f"   gambie championnat : {len(s['table'])} équipes, {len(s['results'])} résultats, {len(s['fixtures'])} matchs à venir")
            if os.environ.get("GAMBIA_DEBUG") or len(s["table"]) < 16 or not s["results"] or not s["fixtures"]:
                print("   gambie page :", " ¦ ".join(s["tokens"])[:6000])
            if len(s["table"]) >= 14:
                table, ts = s["table"], B.NOW.isoformat()
            for m in s["results"]:
                if m["d"] >= "2026-12-01":
                    res[(m["h"], m["a"])] = {**res.get((m["h"], m["a"]), {}), **m}
            if len(s["fixtures"]) >= 20:         # calendrier officiel complet : il remplace l'ancien (matchs reportés)
                fix = {}
            for m in s["fixtures"]:
                fix[(m["h"], m["a"])] = {**fix.get((m["h"], m["a"]), {}), **{k: v for k, v in m.items() if v}}
        except Exception as ex:
            print("   gambie championnat :", ex)
    fix = {k: v for k, v in fix.items() if k not in res}
    ref = {(m["d"], frozenset((m["h"], m["a"]))): (m["h"], m["a"]) for m in D["results"]}      # même match saisi dans les deux sens : un seul gardé
    if not offline and "s" in locals():
        ref.update({(m["d"], frozenset((m["h"], m["a"]))): (m["h"], m["a"]) for m in s["results"]})
    res = {k: m for k, m in res.items() if ref.get((m["d"], frozenset(k)), k) == k}
    R = sorted(res.values(), key=lambda m: (m["d"], m["h"]), reverse=True)
    F = sorted(fix.values(), key=lambda m: (m["d"], m.get("t", ""), m["h"]))
    calc = compute(R)
    if len(table) < 14:                  # le classement officiel de la fédération passe toujours en premier
        table = calc
    out = {"ts": ts, "table": table, "results": R, "fixtures": F}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=0)
    return out


# ------------------------------------------------------------------ mise en page
CSS = """:root{--g:#0b6b3a;--r:#c8102e;--b:#0c1c8c;--ink:#13201a;--mu:#55635b;--ln:#e2e7df}*{box-sizing:border-box;min-width:0}body{margin:0;background:#f5f6f2;color:var(--ink);font:16px/1.55 Inter,system-ui,sans-serif}a{color:var(--b)}
header{background:#00592a;color:#fff}.w{max-width:860px;margin:0 auto;padding:0 16px}.top{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:12px 0}
header .logo{white-space:nowrap}.logo{font:800 25px/1 'Barlow Condensed',Inter,sans-serif;color:#fff;text-decoration:none}.logo b{color:#fdef42}.logo i{font:600 13px Inter,sans-serif;margin-left:8px;background:#ffffff22;padding:4px 9px;border-radius:12px;vertical-align:3px;white-space:nowrap}
.fr{color:#fff;font:600 13px Inter,sans-serif;text-decoration:none;border:1px solid #ffffff66;border-radius:16px;padding:7px 11px;white-space:nowrap}
nav{display:flex;gap:8px;overflow-x:auto;padding:0 0 12px;scrollbar-width:none}nav a{flex:none;color:#fff;text-decoration:none;font-weight:600;font-size:15px;border:1.5px solid #ffffff55;border-radius:20px;padding:7px 14px}nav a.on{background:#fff;color:#00592a}
.lg{display:flex;border:1px solid #ffffff66;border-radius:18px;overflow:hidden;font:700 13px/34px Inter,sans-serif;white-space:nowrap}.lg a,.lg b{padding:0 11px;color:#fff;text-decoration:none}.lg b{background:#fff;color:#00592a}.fl{height:8px;background:linear-gradient(var(--r) 0 30%,#fff 30% 36%,var(--b) 36% 64%,#fff 64% 70%,var(--g) 70%)}main.w{padding-top:18px;padding-bottom:40px}h1{font:800 34px/1.08 'Barlow Condensed',Inter,sans-serif;margin:0 0 6px}h2{font:800 24px/1.15 'Barlow Condensed',Inter,sans-serif;margin:30px 0 10px}h3{font-size:14px;color:var(--mu);margin:18px 0 6px}
.sub{color:var(--mu);margin:0 0 14px}.box{background:#fff;border:1px solid var(--ln);border-radius:14px;overflow:hidden}.pad{padding:14px 16px}.hot{background:#13201a;color:#fff;border-radius:14px;padding:14px 16px;margin:0 0 14px}.hot b{color:#fdef42}.hot p{margin:4px 0 0}
table{width:100%;border-collapse:collapse;font-size:15px}td,th{padding:9px 6px;text-align:center;border-bottom:1px solid var(--ln);font-variant-numeric:tabular-nums}tr:last-child td{border:0}th{font-size:12px;color:var(--mu)}td:nth-child(2),th:nth-child(2){text-align:left;font-weight:600}td:first-child,th:first-child{padding-left:12px;color:var(--mu)}td:last-child{font-weight:800;padding-right:12px}tr.q td:first-child{box-shadow:inset 4px 0 var(--g)}tr.d td:first-child{box-shadow:inset 4px 0 var(--r)}tr.me{background:#eef6ea}
.m{display:grid;grid-template-columns:1fr auto 1fr;gap:10px;align-items:center;padding:11px 14px;border-bottom:1px solid var(--ln);font-weight:600}.m:last-child{border:0}.m>:nth-child(3){text-align:right}.m .s{font-weight:800;background:#13201a;color:#fff;border-radius:8px;padding:3px 9px;white-space:nowrap}.m .s.n{background:#e9ede6;color:var(--ink)}.m small{grid-column:1/-1;font-weight:400;color:var(--mu);font-size:13px}
ul.nl{list-style:none;margin:0;padding:0}ul.nl li{background:#fff;border:1px solid var(--ln);border-radius:12px;padding:11px 14px;margin:0 0 8px}ul.nl a{color:var(--ink);text-decoration:none;font-weight:600;display:block}ul.nl small{color:var(--mu)}
.ch{display:flex;gap:8px;overflow-x:auto;margin:0 0 12px;scrollbar-width:none}.ch a{text-decoration:none;line-height:20px}.ch button,.ch a{flex:none;border:1.5px solid var(--ln);background:#fff;color:var(--ink);border-radius:20px;padding:8px 14px;font:600 14px Inter,sans-serif;min-height:40px}.ch button.on,.ch a.on{background:#00592a;color:#fff;border-color:#00592a}
.gr{display:grid;grid-template-columns:repeat(auto-fill,minmax(158px,1fr));gap:10px}.c{background:#fff;border:1px solid var(--ln);border-radius:14px;padding:12px;text-decoration:none;color:var(--ink)}.c b{display:block;line-height:1.2}.c span{display:block;font-size:13px;color:var(--mu);margin-top:3px}.more{display:inline-block;margin:10px 0 0;font-weight:700}
.kp{display:grid;grid-template-columns:repeat(3,1fr);text-align:center}.kp div{padding:14px 6px}.kp b{display:block;font:800 30px/1 'Barlow Condensed',Inter,sans-serif}.kp span{font-size:13px;color:var(--mu)}footer{border-top:1px solid var(--ln);color:var(--mu);font-size:13px;padding:18px 0 34px}"""
SUBS = [("league.html", "First Division"), ("division-two.html", "Second Division"), ("women.html", "Women: Division One"), ("women-division-two.html", "Women: Division Two")]
OTHERS = [("d2", "https://gambiaff.org/gff-division-two-men/", "division-two.html", "Second Division", "Gambia Second Division", 2),
          ("w1", "https://gambiaff.org/gff-womens-division-one/", "women.html", "Women's League Division One", "Gambia Women's League", 1),
          ("w2", "https://gambiaff.org/gff-womens-division-two/", "women-division-two.html", "Women's League Division Two", "Gambia Women's Division Two", 2)]
NAVS = [("index.html", "News"), ("league.html", "Leagues"), ("scorpions.html", "Scorpions"), ("players.html", "Players abroad"), ("senegal-v-gambia.html", "Senegal v Gambia")]
COOKIE = {"XibaarFoot mesure son audience (Google Analytics) pour améliorer le site. Tu acceptes ?": "XibaarFoot measures its audience (Google Analytics) to improve the site. Do you accept?", ">Refuser<": ">Decline<", ">Accepter<": ">Accept<", 'aria-label="Statistiques"': 'aria-label="Statistics"'}


def page(B, rel, title, desc, body, name, ld=None):
    up = "../" * rel.count("/")
    url = f"{B.SITE}gambia/" + ("" if rel == "index.html" else rel)
    nav = "".join(f'<a href="{up}{u if u != "index.html" else "./" if not up else ""}"{" class=on" if u == rel or (u == "league.html" and rel in [x for x, _ in SUBS]) or (up and u == "players.html") else ""}>{t}</a>' for u, t in NAVS)
    ck = B.COOKIE_BOX
    for a, b in COOKIE.items():
        ck = ck.replace(a, b)
    crumbs = [("XibaarFoot", B.SITE), ("Gambia", f"{B.SITE}gambia/")] + ([(name, url)] if rel != "index.html" else [])
    lds = [{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(crumbs)]}] + ([{"@context": "https://schema.org", **ld}] if ld else [])
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}</title><meta name="description" content="{e(desc)}"><meta name="robots" content="index,follow,max-image-preview:large"><link rel="canonical" href="{url}">
<meta property="og:type" content="website"><meta property="og:site_name" content="XibaarFoot"><meta property="og:locale" content="en_GB"><meta property="og:url" content="{url}"><meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:image" content="{B.SITE}og.png"><meta name="twitter:card" content="summary_large_image"><meta name="theme-color" content="#00592a"><link rel="icon" href="{up}../mark.svg">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@800&family=Inter:wght@400;600;700;800&display=swap" rel="stylesheet"><style>{CSS}</style>{"".join('<script type="application/ld+json">' + B.js(x) + "</script>" for x in lds)}</head><body>
<header><div class="w"><div class="top"><a class="logo" href="{up or './'}">Xibaar<b>Foot</b><i>Gambia</i></a><span class="lg"><a href="{up}../" hreflang="fr" aria-label="XibaarFoot Sénégal, en français">🇸🇳 FR</a><b aria-current="true">🇬🇲 EN</b></span></div><nav aria-label="Sections">{nav}</nav></div><div class="fl"></div></header>
<main class="w">{body}</main><footer><div class="w">XibaarFoot Gambia · Headlines link to the original publisher. League data: Gambia Football Federation and Gambian press. Qualifiers: Wikipedia. Times in GMT.</div></footer>{ck}</body></html>"""


def nlist(B, items, limit=40, cats=False):
    if not items:
        return '<p class="sub">No recent story.</p>'
    out, last = [], None
    for n in items[:limit]:
        d = dt.datetime.fromisoformat(n["d"]).astimezone(dt.timezone.utc)
        lab = "Today" if d.date() == B.NOW.date() else "Yesterday" if d.date() == B.NOW.date() - dt.timedelta(days=1) else day(d.isoformat())
        if lab != last:
            out.append(("</ul>" if last else "") + f'<h3>{lab}</h3><ul class="nl">')
            last = lab
        out.append(f'<li data-c="{cat(n)}"><a href="{e(n["u"])}" target="_blank" rel="noopener">{e(n["t"])}</a><small>{e(n["s"])} · {d:%H:%M}</small></li>')
    return "".join(out) + "</ul>"


def subs(rel):
    return '<div class="ch">' + "".join(f'<a class="{"on" if u == rel else ""}" href="{u}">{t}</a>' for u, t in SUBS) + "</div>"


def ltable(L, limit=None, top=1):
    rows = "".join(f'<tr class="{"q" if i < top else ""}"><td>{i + 1}</td><td>{e(r["t"])}</td><td>{r["p"]}</td><td>{r["w"]}</td><td>{r["d"]}</td><td>{r["l"]}</td><td>{gd(r["gd"])}</td><td>{r["pts"]}</td></tr>'
                   for i, r in enumerate(L["table"][:limit]))
    return f'<div class="box"><table><tr><th>#</th><th>Team</th><th>P</th><th>W</th><th>D</th><th>L</th><th>GD</th><th>Pts</th></tr>{rows}</table></div>'


def rmatch(m):
    g = " / ".join(x for x in (m.get("hg"), m.get("ag")) if x)
    return f'<div class="m"><span>{e(m["h"])}</span><span class="s">{m["hs"]} – {m["as"]}</span><span>{e(m["a"])}</span><small>{day(m["d"])}{" · " + e(m["v"]) if m.get("v") else ""}{" · " + e(g) if g else ""}</small></div>'


def fmatch(m):
    return f'<div class="m"><span>{e(m["h"])}</span><span class="s n">{e(m.get("t") or "–")}</span><span>{e(m["a"])}</span><small>{day(m["d"])}{" · " + e(m["v"]) if m.get("v") else ""}{" · Matchweek " + str(m["j"]) if m.get("j") else ""}</small></div>'


def group(B, path, offline):
    """Groupe de qualification de la Gambie, lu sur le dépôt CanFoot (dernière copie gardée si le réseau échoue)."""
    if not offline:
        try:
            import journees
            for g, v in json.loads(B.fetch(journees.QUALS_URL).decode("utf-8")).get("groups", {}).items():
                if any(r["team"] == "Gambia" for r in v["table"]):
                    with open(path, "w", encoding="utf-8") as f:
                        json.dump([g, v], f, ensure_ascii=False)
        except Exception as ex:
            print("   gambie éliminatoires :", ex)
    return B.load(path, [None, None])


def gtable(v):
    return ('<div class="box"><table><tr><th>#</th><th>Team</th><th>P</th><th>W</th><th>D</th><th>L</th><th>GD</th><th>Pts</th></tr>' + "".join(
        f'<tr class="{"q " if i < 2 else ""}{"me" if r["team"] == "Gambia" else ""}"><td>{i + 1}</td><td>{FLAG.get(r["team"], "")} {e(r["team"])}</td><td>{r["pld"]}</td><td>{r["w"]}</td><td>{r["d"]}</td><td>{r["l"]}</td><td>{gd(r["gd"])}</td><td>{r["pts"]}</td></tr>'
        for i, r in enumerate(v["table"])) + "</table></div>")


def need(v):
    """Ce qu'il faut à la Gambie : calculé, jamais écrit à la main."""
    me = next(r for r in v["table"] if r["team"] == "Gambia")
    left = 6 - me["pld"]
    if me.get("q"):
        return "<b>Qualified!</b><p>The Scorpions will play at AFCON 2027 in Kenya, Tanzania and Uganda.</p>"
    if me.get("e") or left <= 0:
        return ""
    # total qui garantit la 2e place : dépasser le maximum possible de tous les rivaux sauf le premier
    for x in range(0, 3 * left + 1):
        if x in (3 * left - 1,):
            continue
        ok = True
        for combo in ([(a, b) for a in (0, 1, 3) for b in (0, 1, 3)] if left == 2 else [(a,) for a in (0, 1, 3)]):
            if sum(combo) != x:
                continue
            ms = sorted((m for m in v["matches"] if m["hs"] is None and "Gambia" in (m["home"], m["away"])), key=lambda m: m["date"])
            if len(ms) != left:
                return ""
            over = 0
            for r in v["table"]:
                if r["team"] == "Gambia":
                    continue
                mx = r["pts"] + 3 * (6 - r["pld"])
                for m, pt in zip(ms, combo):
                    if r["team"] in (m["home"], m["away"]):
                        mx -= {3: 3, 1: 2, 0: 0}[pt]
                over += mx >= me["pts"] + x
            ok &= over < 2
        if ok:
            pos = v["table"].index(me) + 1
            return (f"<b>{x} point{'s' if x != 1 else ''} from {left} game{'s' if left > 1 else ''} and The Gambia are at AFCON 2027</b>"
                    f"<p>The Scorpions are {('top', 'second', 'third', 'bottom')[pos - 1]} on {me['pts']} points. The top two go through.</p>")
    return ""


def build(B, out, data, offline=False):
    N = news(B, os.path.join(data, "gambia_news.json"), offline)
    L = league(B, os.path.join(data, "gambia_league.json"), offline)
    gname, G = group(B, os.path.join(data, "gambia_quals.json"), offline)
    today = B.NOW.date().isoformat()
    F = [m for m in L["fixtures"] if m["d"] >= today]
    P = {}
    # ---- accueil
    hot = f'<div class="hot">{need(G)}<a class="more" style="color:#fff" href="scorpions.html">Group {gname}: table and fixtures →</a></div>' if G and need(G) else ""
    pres = [c for c in CATS if any(cat(n) == c[0] for n in N[:120])]
    chips = '<div class="ch" id="ch"><button class="on" data-c="">All</button>' + "".join(f'<button data-c="{k}">{e(t)}</button>' for k, t in pres) + "</div>"
    js = """<script>{const b=document.querySelectorAll("#ch button");b.forEach(x=>x.onclick=()=>{b.forEach(y=>y.classList.toggle("on",y===x));document.querySelectorAll("#nl li").forEach(l=>l.hidden=!!x.dataset.c&&l.dataset.c!==x.dataset.c);document.querySelectorAll("#nl ul").forEach(u=>{const v=[...u.children].some(l=>!l.hidden);u.hidden=!v;u.previousElementSibling.hidden=!v})})}</script>"""
    lead = L["table"][0] if L["table"] else None
    P["index.html"] = page(B, "index.html", "Gambia football news: Scorpions, league, players abroad", "All Gambian football news in one place: the Scorpions and AFCON 2027 qualifying, the GFF First Division table and results, and Gambian players abroad.",
        f'<h1>Gambian football, all in one place</h1><p class="sub">Scorpions, GFF First Division and players abroad, updated around the clock.</p>{hot}'
        + (f'<h2>First Division: next matches</h2><div class="box">{"".join(fmatch(m) for m in F[:4])}</div><a class="more" href="league.html">Table, results and fixtures →</a>' if F else (f'<h2>First Division: latest results</h2><div class="box">{"".join(rmatch(m) for m in L["results"][:4])}</div><a class="more" href="league.html">Table, results and fixtures →</a>' if L["results"] else ""))
        + f'<h2>Latest news</h2>{chips}<div id="nl">{nlist(B, N, 120)}</div>{js}', "Gambia")
    # ---- championnat
    ln = [n for n in N if cat(n) == "l"]
    P["league.html"] = page(B, "league.html", "Gambia First Division table 2026/27, results, fixtures", "GFF First Division League 2026/27: live table, results, fixtures, all 16 clubs, past champions and league news.",
        f'{subs("league.html")}<h1>GFF First Division 2026/27</h1><p class="sub">Table, results and fixtures of the Gambian league. 16 clubs.{" " + e(lead["t"]) + " lead with " + str(lead["pts"]) + " points." if lead else ""}</p>{ltable(L)}'
        + (f'<h2>Next matches</h2><div class="box">{"".join(fmatch(m) for m in F[:16])}</div>' if F else "") + f'<h2>Results</h2><div class="box">{"".join(rmatch(m) for m in L["results"][:40])}</div>'
        + f'<h2>League news</h2>{nlist(B, ln, 30)}'
        + '<h2>Most titles</h2><div class="box"><table><tr><th></th><th>Club</th><th>Titles</th></tr>' + "".join(f"<tr><td></td><td>{e(a)}</td><td>{b}{' each' if ',' in a else ''}</td></tr>" for a, b in D["titles"]) + "</table></div>"
        + '<h2>Recent champions</h2><div class="box"><table><tr><th></th><th>Champions</th><th>Season</th></tr>' + "".join(f"<tr><td></td><td>{e(b)}</td><td>{e(a)}</td></tr>" for a, b in D["champions"]) + '</table></div><p class="sub" style="margin-top:8px">Champions list: Wikipedia.</p>', "First Division")
    # ---- 2e division et championnats féminins
    op = os.path.join(data, "gambia_others.json")
    OL = {k: other_league(B, k, u, op, offline) for k, u, *_ in OTHERS}
    with open(op, "w", encoding="utf-8") as f:
        json.dump(OL, f, ensure_ascii=False, indent=0)
    for k, _, rel, short, seo, top in OTHERS:
        O, sea = OL[k], season(OL[k])
        T = [x for x in O["table"] if x["p"] or not any(y["p"] > 3 for y in O["table"])]       # club retiré : pas de ligne à zéro
        fx = [m for m in O["fixtures"] if m["d"] >= today]
        over = not fx and O["results"] and max(m["d"] for m in O["results"]) < (B.NOW.date() - dt.timedelta(days=45)).isoformat()
        ld_ = T[0] if T else None
        note = (f"Final {sea} table: {ld_['t']} finished top with {ld_['pts']} points. The new season's table will appear here as soon as the federation publishes it." if over
                else f"{len(T)} clubs. {ld_['t']} lead with {ld_['pts']} points.") if ld_ else ""
        if k == "d2":
            on = [n for n in N if re.search(r"2nd div|second div|division (two|2)|promotion|" + "|".join(re.escape(x["t"]) for x in T), n["t"], re.I)]
            extra = '<p class="sub" style="margin-top:14px">The top two of 2025/26, Colley Stars and Kanifing East, now play in the First Division.</p>'
        else:
            on = [n for n in N if re.search(r"\b(women\w*|ladies|female|queen scorpions?|berewuleng|red scorpions?)\b", n["t"], re.I)]
            extra = ('<h2>Most titles</h2><div class="box"><table><tr><th></th><th>Club</th><th>Titles</th></tr>' + "".join(f"<tr><td></td><td>{a}</td><td>{b}</td></tr>" for a, b in
                     (("Red Scorpions", 10), ("Gambia Police (formerly Interior)", 6), ("Company Ten", 6), ("Berewuleng", 2))) + '</table></div><p class="sub" style="margin-top:8px">Titles since 2000, up to 2026. Source: RSSSF.</p>') if k == "w1" else ""
        P[rel] = page(B, rel, f"{seo} table {sea}, results, fixtures", f"GFF {short} {sea}: full table, results{', fixtures' if fx else ''} and news from Gambian football.",
            f'{subs(rel)}<h1>GFF {short} {sea}</h1><p class="sub">{e(note)}</p>{ltable({"table": T}, None, top)}' + (f'<h2>Next matches</h2><div class="box">{"".join(fmatch(m) for m in fx[:18])}</div>' if fx else "")
            + (f'<h2>Results</h2><div class="box">{"".join(rmatch(m) for m in O["results"][:36])}</div>' if O["results"] else "") + f'<h2>News</h2>{nlist(B, on, 25)}{extra}', short)
    # ---- Scorpions
    sn = [n for n in N if cat(n) == "s"]
    qual = ""
    if G:
        ms = sorted((m for m in G["matches"] if "Gambia" in (m["home"], m["away"])), key=lambda m: m["date"])
        done = [m for m in ms if m["hs"] is not None][::-1]
        nx = [m for m in ms if m["hs"] is None]
        row = lambda m: rmatch({"h": m["home"], "a": m["away"], "hs": m["hs"], "as": m["as"], "d": m["date"], "v": m.get("venue"), "hg": ", ".join(m.get("hg") or []), "ag": ", ".join(m.get("ag") or [])})
        gt = lambda m: "" if m["date"][11:16] == "00:00" else m["date"][11:16]
        sc = [s for s in G.get("scorers", []) if s["team"] == "Gambia"]
        qual = (f'<h2>AFCON 2027 qualifying: Group {gname}</h2>{gtable(G)}' + (f'<h2>Next matches</h2><div class="box">{"".join(fmatch({"h": m["home"], "a": m["away"], "d": m["date"], "t": gt(m)}) for m in nx)}</div>' if nx else "")
                + f'<h2>Results</h2><div class="box">{"".join(row(m) for m in done)}</div>'
                + ('<h2>Gambia scorers</h2><div class="box"><table><tr><th></th><th>Player</th><th>Goals</th></tr>' + "".join(f'<tr><td></td><td>{e(s["name"])}</td><td>{s["goals"]}</td></tr>' for s in sc) + "</table></div>" if sc else ""))
    P["scorpions.html"] = page(B, "scorpions.html", "Gambia Scorpions: AFCON 2027 table, fixtures, squad news", "The Gambia national team: AFCON 2027 qualifying table, results, next fixtures, scorers and the latest Scorpions news.",
        f'<h1>The Scorpions</h1><p class="sub">The Gambia national team, coached by Johnny McKinstry. AFCON quarter-finalists on their debut, in 2021.</p>{"<div class=hot>" + need(G) + "</div>" if G and need(G) else ""}{qual}<h2>Scorpions news</h2>{nlist(B, sn, 30)}', "Scorpions",
        {"@type": "SportsTeam", "name": "Gambia national football team", "alternateName": "The Scorpions", "sport": "Football"})
    # ---- joueurs
    goals = {norm(s["name"]): s["goals"] for s in (G or {}).get("scorers", []) if s["team"] == "Gambia"}
    by = {p["n"]: [n for n in N if p["n"] in players_in(n["t"])] for p in D["players"]}
    card = lambda p, pre="": f'<a class="c" href="{pre}{slug(p["n"])}.html"><b>{e(p["n"])}</b><span>{e(p["club"])}</span><span>{e(p["country"])} · {e(p["pos"].split(",")[0])}</span></a>'
    pos = lambda k: [p for p in D["players"] if re.search(k, p["pos"])]
    pn = [n for n in N if players_in(n["t"])]
    P["players.html"] = page(B, "players.html", "Gambian players abroad: clubs and latest news", "Every Gambian international playing abroad: Minteh, Barrow, Colley, Fadera and more. Club, position and latest news for each player.",
        f'<h1>Gambian players abroad</h1><p class="sub">{len(D["players"])} players called up in 2026. Tap a name for the profile and news.</p>'
        + "".join(f'<h2>{t}</h2><div class="gr">{"".join(card(p, "players/") for p in pos(k))}</div>' for t, k in (("Forwards", "Forward|Winger"), ("Midfielders", "Midfielder"), ("Defenders", "Defender"), ("Goalkeepers", "Goalkeeper")))
        + f'<h2>Latest</h2>{nlist(B, pn, 40)}<p class="sub">Clubs as listed in the September and November 2026 call-ups.</p>', "Players abroad")
    for p in D["players"]:
        r = [f'<tr><td></td><td>Club</td><td>{e(p["club"])}, {e(p["country"])}</td></tr>', f'<tr><td></td><td>Position</td><td>{e(p["pos"])}</td></tr>']
        if p.get("born"):
            b = dt.date.fromisoformat(p["born"])
            t = B.NOW.date()
            r.append(f'<tr><td></td><td>Born</td><td>{b.day} {MON[b.month - 1]} {b.year} ({t.year - b.year - ((t.month, t.day) < (b.month, b.day))})</td></tr>')
        if goals.get(norm(p["n"])):
            r.append(f'<tr><td></td><td>AFCON 2027 qualifying goals</td><td>{goals[norm(p["n"])]}</td></tr>')
        same = [q for q in D["players"] if q["top"] and q is not p][:6]
        rel = f'players/{slug(p["n"])}.html'
        P[rel] = page(B, rel, f'{p["n"]}: club, profile and latest news', f'{p["n"]}, Gambian {p["pos"].split(",")[0].lower()} at {p["club"]} ({p["country"]}): profile and latest news.',
            f'<h1>{e(p["n"])}</h1><p class="sub">🇬🇲 {e(p["pos"])} · {e(p["club"])}</p>' + (f'<p>{e(p["note"])}</p>' if p.get("note") else "") + f'<div class="box"><table>{"".join(r)}</table></div><h2>Latest news</h2>{nlist(B, by[p["n"]], 30)}<h2>More players</h2><div class="gr">{"".join(card(q) for q in same)}</div>',
            p["n"], {"@type": "Person", "name": p["n"], "jobTitle": "Footballer", "nationality": "Gambian", "affiliation": {"@type": "SportsTeam", "name": p["club"]}})
    # ---- derby
    h = [dict(d=d, h="Senegal" if x == "S" else "Gambia", a="Gambia" if x == "S" else "Senegal", hs=int(a), v=c, **{"as": int(b)}) for d, x, a, b, c in D["h2h"]]
    sw = sum(1 for m in h if (m["hs"] - m["as"]) * (1 if m["h"] == "Senegal" else -1) > 0)
    dr = sum(1 for m in h if m["hs"] == m["as"])
    hm = "".join(f'<div class="m"><span>{FLAG[m["h"]]} {m["h"]}</span><span class="s">{m["hs"]} – {m["as"]}</span><span>{FLAG[m["a"]]} {m["a"]}</span><small>{day(m["d"], True)} · {e(m["v"])}</small></div>' for m in h[::-1])
    dn = [n for n in N if re.search(r"senegal", n["t"], re.I)]
    P["senegal-v-gambia.html"] = page(B, "senegal-v-gambia.html", "Senegal v Gambia: head-to-head record and all results", f"Senegal v Gambia, the Senegambian derby: {len(h)} matches since 1980, {sw} Senegal wins, {dr} draws. Every result.",
        f'<h1>Senegal v Gambia</h1><p class="sub">The Senegambian derby: every result on record since 1980.</p><div class="box kp"><div><b>{sw}</b><span>Senegal wins</span></div><div><b>{dr}</b><span>Draws</span></div><div><b>{len(h) - sw - dr}</b><span>Gambia wins</span></div></div>'
        f'<p>The Gambia are still chasing a first win over their neighbours, but {dr} of the {len(h)} matches ended level. The last meeting was a friendly in March 2026, won 3-1 by Senegal.</p><h2>All results</h2><div class="box">{hm}</div>' + (f'<h2>News</h2>{nlist(B, dn, 15)}' if dn else "") + '<p class="sub" style="margin-top:8px">Source: 11v11. Matches before 1980 are not included.</p>', "Senegal v Gambia")
    for rel, x in P.items():
        fp = os.path.join(out, "gambia", rel)
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "w", encoding="utf-8") as f:
            f.write(x)
    sm = os.path.join(out, "sitemap.xml")
    with open(sm, encoding="utf-8") as f:
        s = f.read()
    add = "".join(f"  <url><loc>{B.SITE}gambia/{'' if r == 'index.html' else r}</loc><lastmod>{today}</lastmod><changefreq>{'hourly' if r == 'index.html' else 'daily'}</changefreq><priority>{'0.6' if '/' in r else '0.8'}</priority></url>\n" for r in P)
    with open(sm, "w", encoding="utf-8") as f:
        f.write(s.replace("</urlset>", add + "</urlset>"))
    return len(P)
