#!/usr/bin/env python3
"""Robot XibaarFoot : lit les flux RSS, garde le foot sénégalais, dédoublonne,
classe par onglet et génère le site statique dans _site/.
Aucune dépendance externe (bibliothèque standard Python uniquement)."""
import datetime as dt
import email.utils
import html
import json
import os
import re
import shutil
import sys
import unicodedata
import urllib.error
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROBOT = os.path.join(ROOT, "robot")
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "_site")
SITE = "https://xibaarfoot.live/"
DOMAIN = "xibaarfoot.live"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36 XibaarFootBot/1.0 (+https://xibaarfoot.live)")
KEEP_DAYS = 60      # historique conservé (et cherchable)
SHOW_DAYS = 14      # articles affichés
MAX_ITEMS = 8000
PAGE_ITEMS = 300    # articles intégrés à la page ; les autres sont dans search.json
NOW = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
if os.environ.get("XF_NOW"):  # pour les tests
    NOW = dt.datetime.fromisoformat(os.environ["XF_NOW"]).replace(tzinfo=dt.timezone.utc)


# ---------------------------------------------------------------- texte
def norm(s):
    s = unicodedata.normalize("NFD", str(s).lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[’`´]", "'", s)


def clean(s):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return re.sub(r"\s+", " ", s).strip()


_RX = {}


def has(x, words):
    """Vrai si un des mots apparaît comme mot entier (début/fin de mot)."""
    # « foot » trouve aussi « football » ; un mot écrit avec une espace finale (« can ») doit être entier.
    key = tuple(words)
    if key not in _RX:
        parts = [re.escape(w.strip()) + (r"(?![a-z0-9])" if w.endswith(" ") else "") for w in words]
        _RX[key] = re.compile(r"(?<![a-z0-9])(" + "|".join(parts) + ")")
    return bool(_RX[key].search(x))


# ---------------------------------------------------------------- mots-clés
LOCAL_CLUBS = ["jaraaf", "diaraf", "teungueth", "tfc", "goree", "casa sport", "guediawaye", "gfc",
               "generation foot", "diambars", "ajel", "ouakam", "linguere", "pikine", "stade de mbour",
               "wallydaan", "wally daan", "essamaye", "hlm", "sacre-coeur", "sacre coeur", "dakar sc",
               "dsc", "sonacos", "guelwaar", "jamono", "port autonome", "ngb", "niary tally", "us gorée",
               "cneps", "amitie fc", "aigles de la medina", "bamba kane", "asfa", "oslo fa", "mbour petite cote", "zone 6", "camberene"]
# Noms propres du beach soccer (titres qui ne disent pas « beach »)
BEACH_NAMES = ["ngalla sylla", "ghannam", "baghayoko"]
# Noms de quartiers qui sont aussi des clubs : seuls, ils ne suffisent pas (lutte, faits divers...)
PLACE_CLUBS = ["guediawaye", "ouakam", "pikine", "hlm", "camberene", "zone 6"]
CLUB_NAMES = [c for c in LOCAL_CLUBS if c not in PLACE_CLUBS] + [
    "guediawaye fc", "as pikine", "us ouakam", "hlm dakar", "as hlm", "asc hlm"]
PLAYERS = ["jackson", "sadio mane", "koulibaly", "ismaila sarr", "mamadou sarr", "pape gueye",
           "pape matar sarr", "idrissa gueye", "gana gueye", "krepin diatta", "abdallah sima",
           "edouard mendy", "nobel mendy", "paul mendy", "iliman ndiaye", "cherif ndiaye", "habib diarra",
           "lamine camara", "yehvann diouf", "malick diouf", "niakhate", "tidiam gomis", "boulaye dia",
           "bamba dieng", "ibrahim mbaye", "assane diao", "pathe mboup", "massire sylla", "ibrahima ba",
           "lamine sy", "adama boiro", "abdou aziz ndiaye", "mbaye diagne", "nampalys mendy",
           "pape abdou cisse", "moussa niakhate", "formose mendy", "antoine mendy", "mory diaw",
           "seny dieng", "alfred gomis", "sadibou sane", "el hadji malick diouf", "modou keba cisse"]
EURO = ["premier league", "liga", "serie a", "bundesliga", "ligue europa", "europa league",
        "ligue des champions", "champions league", "ligue conference", "conference league", "eredivisie",
        "psg", "paris sg", "marseille", "rc lens", "lyon", "monaco", "rennes", "brest", "ogc nice",
        "lille", "auxerre", "toulouse", "nantes", "strasbourg", "metz", "lorient", "nice", "troyes", "estac", "angers", "le havre", "reims", "montpellier", "saint-etienne", "ajaccio", "bastia", "guingamp", "caen", "sochaux", "paris fc", "lens", "grenoble", "dunkerque", "amiens", "laval", "pau", "rodez", "annecy", "red star", "chelsea", "arsenal",
        "liverpool", "manchester", "aston villa", "west ham", "crystal palace", "tottenham", "everton",
        "newcastle", "brighton", "fulham", "wolves", "watford", "hull", "leeds", "sunderland", "barcelone",
        "barca", "real madrid", "atletico", "villarreal", "real sociedad", "seville", "betis", "juventus",
        "inter milan", "ac milan", "naples", "roma", "lazio", "atalanta", "cagliari", "como", "leipzig",
        "bayern", "dortmund", "union berlin", "sporting", "benfica", "porto", "galatasaray", "fenerbahce",
        "besiktas", "midtjylland", "al-nassr", "al nassr", "al-hilal", "al hilal", "al-ahli", "al ahli",
        "angleterre", "espagne", "italie", "allemagne", "europe"]
NONFOOT = ["lutte", "lamb ", "lamb:", "basket", "afrobasket", "nba", " bal ", "road to bal", "handball",
           "volley", "judo", "taekwondo", "athlet", "tennis", "rugby", "cyclisme", "tour du senegal",
           "natation", "gymnast", "mma", "boxe", "karate", "escrime", "golf", "formule 1", " f1 ",
           "lutteur", "arene nationale", "combat royal", "kankourang"]
FOOT = ["foot", "ligue 1", "ligue 2", "ligue des champions", "ligue europa", "conference", "premier league",
        "liga", "serie a", "bundesliga", "can ", "can-", "coupe d'afrique", "caf", "fifa", "mondial",
        "coupe du monde", "mercato", "transfert", "but ", "buteur", "passeur", "penalty", "match", "lions",
        "lionceaux", "lionnes", "lioncelles", "selection", "selectionneur", "vieira", "tas ", "beach soccer",
        "navetane", "lsfp", "fsf", "entraineur", "gardien", "attaquant", "milieu", "defenseur", "stade",
        "derby", "journee", "ballon d'or", "amical", "eliminatoires", "qualif", "championnat", "club",
        "equipe nationale", "international", "sur le banc"]
FOOT_STRONG = ["foot", "football", "footballeur", "ligue 1", "ligue 2", "mercato", "caf", "fifa", "can 2025",
               "can 2027", "beach soccer", "navetane", "lsfp", "fsf", "buteur", "selectionneur", "lions de la teranga",
               "lionceaux", "lionnes", "lioncelles", "ballon d'or", "coupe du monde", "mondial u17", "entraineur",
               "premier league", "ligue des champions", "ligue europa", "bundesliga", "serie a", "liga", "match"]
COUNTRIES = ["australie", "tadjikistan", "cuba", "croatie", "ghana", "malawi", "maroc", "cote d'ivoire", "mali",
             "mozambique", "soudan", "ethiopie", "gambie", "guinee", "mauritanie", "burkina", "cameroun", "nigeria",
             "egypte", "algerie", "tunisie", "kenya", "ouganda", "tanzanie", "angola", "bresil", "france", "espagne"]
SN = ["senegal", "senegalais", "lions", "lionceaux", "lionnes", "lioncelles", "teranga", "dakar", "lsfp",
      "fsf", "navetane", "taniere", "vieira", "saly", "casamance", "thies", "rufisque", "ziguinchor",
      "saint-louis", "kaolack", "mbour", "equipe nationale"]
AFRICA = ["caf ", "can 20", "can ", "coupe d'afrique", "afrique", "africain", "cosafa", "ufoa", "wafu"]
SURNAMES = ["ndiaye", "diallo", "sarr", "gueye", "mendy", "diouf", "diop", "faye", "cisse", "sane", "camara",
            "seck", "fall", "niang", "ndoye", "thiam", "sow", "badji", "diatta", "sagna", "kouyate", "mbaye", "dieng",
            "diagne", "ndour", "sy", "ba", "kane", "toure", "diedhiou", "coly", "sylla", "konate", "goudiaby"]


def relevant(title, sport_source, sn_only=False):
    """sport_source : média 100 % sport. sn_only : média panafricain, on n'y prend que le Sénégal."""
    x = " " + norm(title) + " "
    if has(x, NONFOOT):
        return False
    if sport_source:
        football = has(x, FOOT) or has(x, CLUB_NAMES) or has(x, PLAYERS)
    else:  # site généraliste : il faut un vrai mot de foot
        football = has(x, FOOT_STRONG)
    if not football:
        return False
    if has(x, SN) or has(x, LOCAL_CLUBS) or has(x, PLAYERS) or re.search(r"ligue [12] \(\d", x):
        return True
    # Médias sénégalais 100 % sport : un nom de famille sénégalais suffit (« Bara Sapoko Ndiaye… »)
    if sport_source and not sn_only and has(x, [s + " " for s in SURNAMES]):
        return True
    # Foot africain (CAF, CAN...) : accepté s'il vient d'un média sénégalais 100 % sport
    return sport_source and not sn_only and (has(x, AFRICA) or "beach soccer" in x)


def classify(title):
    x = " " + norm(title) + " "
    if "beach" in x or has(x, BEACH_NAMES):
        return "Beach soccer"
    if re.search(r"\bu ?(15|17|20|23)\b|lionceaux|lioncelles|mondial u|ufoa|cadets|juniors|\bjoj\b|jeunes", x):
        return "Jeunes"
    if re.search(r"lionnes|feminin|\(f\)|feminine|football des femmes", x):
        return "Féminin"
    if has(x, ["mercato", "transfert", "recrue", "dans le viseur", "courtise", "piste"]) \
            or re.search(r"\brejoint (?!le cercle|un cercle|la liste|le club des|le top|l'histoire|le palmares)", x) \
            or re.search(r"\bsigne (a|au|pour|avec|chez|jusqu|son|un contrat|officiellement)\b", x) \
            or re.search(r"prolong\w* (de |son )?contrat", x):
        return "Mercato"
    if (has(x, LOCAL_CLUBS) or has(x, ["ligue 2", "navetane", "lsfp", "coupe du senegal", "ligue 1 senegal",
                                       "ligue 1 sn", "championnat national", "zone "])
            or re.search(r"ligue 1 \(\d+e? ?j", x)) and not has(x, EURO):
        return "Ligue 1 & foot local"
    if "lions en europe" in x or "week-end des lions" in x:
        return "Sénégalais d'Europe"
    if has(x, ["lions", "tas ", "vieira", "equipe nationale", "selection", "taniere", "fsf", "classement fifa",
               "finale de la can", "can 2025", "avec le senegal", "deuxieme etoile"]):
        return "Lions"
    if has(x, ["ligue des champions caf", "coupe de la caf", "caf"]) and not has(x, PLAYERS):
        return "CAF & Afrique"
    if has(x, EURO) or has(x, PLAYERS):
        return "Sénégalais d'Europe"
    if "senegal" in x:
        return "Lions"
    if has(x, AFRICA) or "fifa" in x:
        return "CAF & Afrique"
    return "Ligue 1 & foot local"


# ---------------------------------------------------------------- flux
def fetch(url):
    headers = {"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml, */*"}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=25) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code not in (406, 415):
            raise
        del headers["Accept"]  # certains sites refusent l'en-tête Accept : on réessaie sans
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=25) as r:
            return r.read()


def parse_date(s):
    if not s:
        return None
    s = s.strip()
    try:
        d = email.utils.parsedate_to_datetime(s)
    except (TypeError, ValueError, IndexError):
        d = None
    if d is None:
        try:
            d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d.astimezone(dt.timezone.utc)


DESC = {}   # lien -> chapô fourni par le média dans son flux RSS


def short_desc(raw, title=""):
    """Chapô du média, nettoyé et raccourci (1 à 2 phrases, ~220 caractères) : l'essentiel en 5 secondes."""
    if not raw:
        return ""
    t = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", raw, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(t)))
    t = re.sub(r"(The post|L.article|Cet article) .{0,200}? (appeared first on|est apparu en premier sur) .*$", "", t, flags=re.S | re.I)
    t = re.sub(r"\[(…|\.\.\.|&hellip;)\]|Lire la suite.*$|Read more.*$|Continuer la lecture.*$", "", t, flags=re.I | re.S)
    t = re.sub(r"\s+", " ", t).strip(" -–—|")
    t = re.sub(r"^\(\s*[\w.]+\s*\)\s*[-–—]\s*|^[^-–—]{0,50}\((APS|AFP|AP)\)\s*[-–—]\s*", "", t).strip()
    t = re.sub(r"\s*\.\.\.$", "…", t)
    if len(t) < 40:
        return ""
    nt = re.sub(r"\W+", " ", t.lower()).strip()
    nh = re.sub(r"\W+", " ", (title or "").lower()).strip()
    if nh and (nt.startswith(nh) and len(nt) < len(nh) + 30):
        return ""                                    # simple copie du titre
    if nh and nt.startswith(nh):
        t = t[len(title):].lstrip(" :.-–—")
    out = ""
    for p in re.split(r"(?<=[.!?])\s+", t):
        if out and len(out) + len(p) > 220:
            break
        out = (out + " " + p).strip()
        if len(out) >= 120:
            break
    if len(out) > 240:
        out = out[:230].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return out


def parse_feed(raw):
    """Renvoie [(titre, lien, date)] pour un flux RSS 2.0 ou Atom (et garde le chapô dans DESC)."""
    text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
    text = re.sub(r"^[^<]+", "", text)  # BOM / blancs avant <?xml
    items = []
    try:
        root = ET.fromstring(text.encode("utf-8"))
        for el in root.iter():
            el.tag = el.tag.split("}", 1)[-1]
        for it in root.iter("item"):
            items.append((it.findtext("title"), it.findtext("link"),
                          it.findtext("pubDate") or it.findtext("date")))
            if it.findtext("link"):
                DESC[it.findtext("link").strip()] = it.findtext("description") or ""
        for it in root.iter("entry"):
            link = None
            for l in it.findall("link"):
                if l.get("rel", "alternate") == "alternate":
                    link = l.get("href")
            items.append((it.findtext("title"), link, it.findtext("published") or it.findtext("updated")))
    except ET.ParseError:
        # XML mal formé : extraction tolérante
        for m in re.finditer(r"<item\b.*?</item>", text, re.S):
            b = m.group(0)
            g = lambda t: (re.search(rf"<{t}[^>]*>(.*?)</{t}>", b, re.S) or [None, None])[1]
            t = g("title")
            if t:
                t = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", t, flags=re.S)
            items.append((t, g("link"), g("pubDate")))
            if g("link"):
                DESC[g("link").strip()] = g("description") or ""
    out = []
    for t, l, d in items:
        t, l = clean(t), (l or "").strip()
        if t and l.startswith("http"):
            out.append((t, l, parse_date(d)))
    return out


from zoneinfo import ZoneInfo
PARIS = ZoneInfo("Europe/Paris")
LIVEFOOT_NAMES = {"RMCSPORT.BFMTV": "RMC SPORT", "LEQUIPE": "L'ÉQUIPE", "OUEST FRANCE": "OUEST-FRANCE",
                  "ONZEMONDIAL": "ONZE MONDIAL", "HUFFINGTONPOST": "HUFFPOST", "MIDILIBRE": "MIDI LIBRE",
                  "AFRIK FOOT": "AFRIK-FOOT", "SPORT.LE360": "LE360", "LEFASO": "LEFASO.NET"}


def parse_livefoot(raw):
    """Page Sénégal de Livefoot : [(titre, lien d'origine, date, nom du média d'origine)]."""
    text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
    out = []
    for m in re.finditer(r'<span class="hre">(\d\d):(\d\d)</span>\s*-\s*<h3><a[^>]*?href="(https?://[^"]+)"[^>]*>(.*?)</a></h3>'
                         r'\s*-\s*<span class="source\d*">([^<]+)</span>', text, re.S):
        hh, mm, url, title, src = m.groups()
        # Livefoot affiche l'heure de Paris
        now_paris = NOW.astimezone(PARIS)
        d = now_paris.replace(hour=int(hh), minute=int(mm), second=0)
        if d > now_paris + dt.timedelta(minutes=5):
            d -= dt.timedelta(days=1)  # heure « future » = article de la veille
        d = d.astimezone(dt.timezone.utc)
        src = re.sub(r"^www\.|\.(com|fr|net|org|sn|ma)$", "", src.strip().lower()).upper().replace("-", " ")
        src = LIVEFOOT_NAMES.get(src, src)
        out.append((clean(title), url.strip(), d, src))
    return out


# ---------------------------------------------------------------- dédoublonnage
STOP = set("""les des une pour avec dans sur par aux est sont pas plus face apres avant entre contre
leur leurs ses son sa cette celui elle elles ils nous vous qui que quoi dont tout tous toute toutes
comme mais donc car encore deja tres bien fait faire ete etre avoir sous vers chez lors depuis
ligue journee match mondial finale coupe senegal senegalais lions football deux trois programme samedi
dimanche lundi mardi mercredi jeudi vendredi semaine week video officiel""".split())


def tokens(t):
    return {w[:6] for w in re.findall(r"[a-z0-9]+", norm(t))
            if (len(w) >= 4 or (len(w) == 3 and any(c.isdigit() for c in w))) and w not in STOP}


ENTITIES = LOCAL_CLUBS + PLAYERS + COUNTRIES


def entities(t):
    x = " " + norm(t) + " "
    return {w for w in ENTITIES if re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", x)}


FUSION = False  # False : tous les articles sont affichés, même sur le même sujet (seul un titre identique est écarté)


def is_dup(a, b):
    if not FUSION:
        return re.sub(r"[^a-z0-9]", "", norm(a)) == re.sub(r"[^a-z0-9]", "", norm(b))
    sa, sb = re.search(r"\d+ ?- ?\d+", a), re.search(r"\d+ ?- ?\d+", b)
    if bool(sa) != bool(sb):
        preview = a if not sa else b
        if re.search(r"defie|affiche|programme|choc|avant|ce (samedi|dimanche|soir|week)|aujourd|face a .* ce|j-\d|a suivre|compo",
                     norm(preview)):
            return False  # un avant-match et un résultat ne sont pas des doublons
    ea, eb = entities(a), entities(b)
    if ea and eb and not (ea & eb):
        return False  # deux clubs/joueurs différents : histoires différentes
    ta, tb = tokens(a), tokens(b)
    if ea & eb:
        ent = set().union(*(tokens(w) for w in ea | eb))
        na, nb = ta - ent, tb - ent
        common = len(na & nb)
        if common >= 2 or (common >= 1 and min(len(na), len(nb)) <= 4):
            return True
    if len(ta) < 3 or len(tb) < 3:
        return norm(a) == norm(b)
    inter = len(ta & tb)
    return inter >= 3 and (inter / len(ta | tb) >= 0.4 or inter / min(len(ta), len(tb)) >= 0.6)


# ---------------------------------------------------------------- dates FR
JOURS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
JCOURT = ["Lun.", "Mar.", "Mer.", "Jeu.", "Ven.", "Sam.", "Dim."]


def day_label(d):
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]}"


# ---------------------------------------------------------------- collecte
def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def collect(offline=False):
    feeds = load(os.path.join(ROBOT, "feeds.json"), {"feeds": []})["feeds"]
    store = load(os.path.join(DATA, "news.json"), [])
    known = {n["url"] for n in store}
    status = []
    fresh = []
    for f in feeds:
        name, url, sport = f["name"], f["url"], f.get("sport", True)
        try:
            raw = open(f["file"], "rb").read() if offline and f.get("file") else (None if offline else fetch(url))
            if raw is None:
                continue
            items = parse_livefoot(raw) if f.get("type") == "livefoot" else [x + (name,) for x in parse_feed(raw)]
            kept = 0
            for t, l, d, src in items:
                if l in known or not relevant(t, sport, f.get("sn_only", False)):
                    continue
                d = d or NOW
                if d > NOW + dt.timedelta(hours=1):
                    d = NOW
                if d < NOW - dt.timedelta(days=KEEP_DAYS):
                    continue
                fresh.append({"url": l, "title": t, "src": src, "cat": classify(t),
                              "date": d.isoformat(), "seen": NOW.isoformat()})
                sm = short_desc(DESC.get(l, ""), t)
                if sm:
                    fresh[-1]["sum"] = sm
                known.add(l)
                kept += 1
            status.append({"source": name, "ok": True, "items": len(items), "new": kept})
        except Exception as e:  # une source en panne ne bloque pas les autres
            status.append({"source": name, "ok": False, "error": f"{type(e).__name__}: {e}"[:200]})
    # Posts publics des clubs sur Instagram (récupérés par robot/social.py, qui a la clé Meta)
    cig = load(os.path.join(DATA, "clubs_ig.json"), {})
    for c in cig.get("status", []):
        status.append({"source": f"{c.get('club', '').upper()} (Instagram)", "ok": c.get("ok", False),
                       "items": c.get("items", 0), "new": 0, **({"error": c["error"]} if c.get("error") else {})})
    for it in cig.get("items", []):
        if it["url"] in known:
            continue
        d = min(dt.datetime.fromisoformat(it["date"]), NOW)
        if d < NOW - dt.timedelta(days=KEEP_DAYS):
            continue
        t = it["title"] if norm(it["club"]) in norm(it["title"]) else f"{it['club']} : {it['title']}"
        fresh.append({"url": it["url"], "title": t, "src": it["club"].upper(), "cat": classify(t), "club": True,
                      "date": d.isoformat(), "seen": NOW.isoformat(), **({"sum": it["sum"]} if it.get("sum") else {})})
        known.add(it["url"])
    # Repasse sur tout l'historique : filtres et onglets à jour, puis dédoublonnage.
    # Les articles saisis à la main ("manual") sont gardés tels quels.
    flags = {f["name"]: (f.get("sport", True), f.get("sn_only", False)) for f in feeds}
    kept = []
    for n in sorted(store + fresh, key=lambda n: (not n.get("manual"), n.get("seen", ""), n["date"])):
        if not n.get("sum") and n["url"] in DESC:          # résumé pour les articles déjà connus
            sm = short_desc(DESC[n["url"]], n["title"])
            if sm:
                n["sum"] = sm
        if n.get("club"):              # post officiel d'un club : gardé tel quel (pas de filtre foot)
            n["cat"] = classify(n["title"])
        elif not n.get("manual"):
            sport, sn_only = flags.get(n["src"], (True, False))
            if not relevant(n["title"], sport, sn_only):
                continue
            n["cat"] = classify(n["title"])
            d = dt.datetime.fromisoformat(n["date"])
            if any(abs((dt.datetime.fromisoformat(o["date"]) - d).days) <= 3 and is_dup(o["title"], n["title"])
                   for o in kept):
                continue
        kept.append(n)
    store = kept
    limit = NOW - dt.timedelta(days=KEEP_DAYS)
    store = [n for n in store if dt.datetime.fromisoformat(n["date"]) >= limit]
    store.sort(key=lambda n: n["date"], reverse=True)
    store = store[:MAX_ITEMS]
    return store, status


# ---------------------------------------------------------------- scores Ligue 1 (Score.sn)
SCORESN = "https://www.score.sn/competitions/ligue-1"
SCORESN2 = "https://www.score.sn/competitions/ligue-2"
TEAM_NAMES = {"US GORÉE": "US Gorée", "HLM DE DAKAR": "HLM Dakar", "ASC JARAAF": "Jaraaf", "AJEL": "AJEL Rufisque",
              "GÉNÉRATION FOOT": "Génération Foot", "GUEDIAWAYE FC": "Guédiawaye FC", "DIAMBARS FC": "Diambars",
              "US OUAKAM": "US Ouakam", "ESSAMAYE FC": "Essamaye", "LA LINGUERE": "Linguère", "WALLYDAAN FC": "Wallydaan",
              "AS PIKINE": "AS Pikine", "STADE DE MBOUR": "Stade de Mbour", "TEUNGUETH FC": "Teungueth FC",
              "DAKAR SACRÉ COEUR": "Dakar Sacré-Cœur", "CASA SPORTS": "Casa Sports"}


TEAM_FIX = {"Guelwaars Fc": "Guelwaars FC", "Ucst Port": "UCST Port", "As Bambey": "AS Bambey", "Asc Camberene": "ASC Cambérène",
            "As Douanes": "AS Douanes", "Asc Saloum": "ASC Saloum", "Dakar Fc": "Dakar FC", "Amitie Fc": "Amitié FC", "Asfa": "ASFA",
            "Teranga Sc": "Teranga SC", "Oslo": "Oslo FA", "Duc": "DUC", "Ngb": "NGB", "As Kaffrine": "AS Kaffrine"}


def team(n):
    n = (n or "").strip()
    t = TEAM_NAMES.get(n.upper(), n.title())
    return TEAM_FIX.get(t, t)


def drop_ghosts(matches):
    """Écarte les matchs mal datés par Score.sn : un club ne joue pas deux fois le même jour. Le match à venir de la
    journée la plus lointaine est ignoré tant que sa date n'est pas corrigée (déc. 2026 : Stade de Mbour – Casa Sports,
    J11, daté du jour de la J10, annoncé à tort dans « Demain en Ligue 1 »)."""
    def jr(m):
        x = re.search(r"J(\d+)", m["comp"])
        return int(x.group(1)) if x else None
    first = {}                         # (club, jour) -> plus petite journée ce jour-là
    for m in matches:
        if jr(m) is not None:
            for t in (m["home"], m["away"]):
                k = (t, m["date"][:10])
                first[k] = min(first.get(k, 999), jr(m))
    return [m for m in matches if m["score"] or m["status"] != "scheduled" or jr(m) is None
            or all(first[(t, m["date"][:10])] == jr(m) for t in (m["home"], m["away"]))]


def parse_scoresn(raw, comp="Ligue 1 SN"):
    """Extrait matchs et classement des données intégrées à la page Next.js de Score.sn."""
    text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', text, re.S)
    data = "".join(json.loads('"' + c + '"') for c in chunks)
    dec = json.JSONDecoder()

    def arrays(key):
        for m in re.finditer(r'"%s":\[' % key, data):
            try:
                yield dec.raw_decode(data, m.end() - 1)[0]
            except ValueError:
                pass
    matches = {}
    for arr in arrays("matches"):
        for x in arr:
            if isinstance(x, dict) and "homeTeam" in x and x.get("date"):
                matches[x["id"]] = {"comp": comp + " · " + x.get("stage", "").replace("Journée ", "J"),
                                    "date": f'{x["date"]}T{x.get("time") or "16:30"}',
                                    "home": team(x["homeTeam"]["name"]), "away": team(x["awayTeam"]["name"]),
                                    "status": x.get("status", ""),
                                    "minute": str(next((x[k] for k in ("minute", "elapsed", "currentMinute", "clock") if x.get(k) not in (None, "")), "")),
                                    "goals": [[str(ev.get("time", "")), team(ev.get("team", "")), " ".join(w[:1].upper() + w[1:] for w in str(ev.get("player", "")).split())]
                                              for ev in (x.get("events") or []) if isinstance(ev, dict) and ev.get("type") == "goal" and ev.get("player")],
                                    "score": (f'{x["homeScore"]} – {x["awayScore"]}'
                                              if x.get("homeScore") is not None and x.get("awayScore") is not None else "")}
    table = []
    for arr in arrays("standings"):
        rows = [r for r in arr if isinstance(r, dict) and "points" in r]
        if len(rows) > len(table):
            table = rows
    table = [[team(r["team"]["name"]), r.get("played", 0), r.get("points", 0), r.get("goalDifference", 0)]
             for r in sorted(table, key=lambda r: r.get("rank", 99))]
    if not matches or not table:
        raise ValueError("Score.sn : données introuvables")
    scorers = parse_scorers(data, dec)
    return {"matches": drop_ghosts(list(matches.values())), "table": table, "scorers": scorers, "fetched": NOW.isoformat()}


def parse_scorers(data, dec):
    """Classement des buteurs, s'il est présent dans les données de la page (onglet « Buteurs »)."""
    best = []
    for m in re.finditer(r'"(\w+)":\[\{', data):
        try:
            arr = dec.raw_decode(data, m.end() - 2)[0]
        except ValueError:
            continue
        rows = []
        for x in arr:
            if not isinstance(x, dict):
                continue
            g = next((x[k] for k in ("goals", "goalsCount", "totalGoals", "buts") if isinstance(x.get(k), (int, float))), None)
            if g is None:
                continue
            pl = x.get("player") if isinstance(x.get("player"), dict) else {}
            name = (x.get("playerName") or x.get("name") or pl.get("name")
                    or " ".join(v for v in [pl.get("firstName"), pl.get("lastName")] if v) or "")
            tm = x.get("team") or x.get("club") or pl.get("team") or x.get("teamName") or pl.get("teamName") or ""
            tname = tm.get("name", "") if isinstance(tm, dict) else str(tm)
            if name and isinstance(name, str) and tname:
                nm = " ".join(w[:1].upper() + w[1:] for w in name.strip().split())
                rows.append([nm, team(tname), int(g)])
        if len(rows) > len(best):
            best = rows
    return sorted(best, key=lambda r: -r[2])[:20]


def get_scores(offline=False):
    """Score.sn en direct ; sinon la dernière version enregistrée (data/scores.json)."""
    path = os.path.join(DATA, "scores.json")
    status = {"source": "SCORE.SN (scores)", "ok": False}
    if not offline:
        try:
            s = parse_scoresn(fetch(SCORESN))
            if not s.get("scorers"):
                s["scorers"] = load(path, {}).get("scorers", [])
            with open(path, "w", encoding="utf-8") as f:
                json.dump(s, f, ensure_ascii=False, indent=0)
            status = {"source": "SCORE.SN (scores)", "ok": True, "items": len(s["matches"]), "new": 0}
            return s, status
        except Exception as e:
            status["error"] = f"{type(e).__name__}: {e}"[:200]
    return load(path, {"matches": [], "table": []}), status


def get_scores2(offline=False):
    """Ligue 2 (Score.sn) : seulement pour les pages Ligue 2, pas pour le bandeau de l'accueil."""
    path = os.path.join(DATA, "scores2.json")
    if not offline:
        try:
            s2 = parse_scoresn(fetch(SCORESN2), "Ligue 2 SN")
            if not s2.get("scorers"):
                s2["scorers"] = load(path, {}).get("scorers", [])
            with open(path, "w", encoding="utf-8") as f:
                json.dump(s2, f, ensure_ascii=False, indent=0)
            return s2
        except Exception as ex:
            print("   ERR SCORE.SN Ligue 2", type(ex).__name__, str(ex)[:120])
    return load(path, {"matches": [], "table": []})


# ---------------------------------------------------------------- scores trouvés dans la presse
# Score.sn publie souvent les résultats tard. Les médias sénégalais (Wiwsport, APS, Sunusport…) les donnent
# dans leurs titres et chapôs quelques minutes après le coup de sifflet : on les reprend pour le bandeau.
TEAM_ALIAS = {"Dakar Sacré-Cœur": ["dakar sacre coeur", "sacre coeur", "dsc"], "Génération Foot": ["generation foot", "academiciens de deni"],
              "Guédiawaye FC": ["guediawaye", "gfc"], "AJEL Rufisque": ["ajel"], "HLM Dakar": ["hlm"], "Jaraaf": ["jaraaf", "diaraf"],
              "US Gorée": ["goree"], "Casa Sports": ["casa sport"], "Wallydaan": ["wally daan", "wallydaan"], "Teungueth FC": ["teungueth", "tfc"],
              "Linguère": ["linguere"], "Stade de Mbour": ["stade de mbour", "mbour"], "US Ouakam": ["ouakam", "uso"], "AS Pikine": ["pikine"],
              "Diambars": ["diambars"], "Essamaye": ["essamaye"], "AS Cambérène": ["camberene"], "Sonacos": ["sonacos"], "Jamono Fatick": ["jamono"]}


def _plain(s):
    s = (s or "").replace("œ", "oe").replace("Œ", "Oe")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s)


def _aliases(team):
    al = TEAM_ALIAS.get(team) or [_plain(team).strip()]
    return [a for a in al if a]


def press_scores(scores, store):
    path = os.path.join(DATA, "press_scores.json")
    saved = load(path, {})
    found = 0
    for m in scores.get("matches") or []:
        key = f'{m["date"][:10]}|{m["home"]}|{m["away"]}'
        if m.get("score"):
            saved.pop(key, None)
            continue
        if key in saved:
            m.update(saved[key])
            continue
        try:
            ko = dt.datetime.fromisoformat(m["date"]).replace(tzinfo=dt.timezone.utc)
        except ValueError:
            continue
        if not (NOW - dt.timedelta(hours=40) <= ko <= NOW - dt.timedelta(minutes=40)):
            continue
        ah, aa = _aliases(m["home"]), _aliases(m["away"])
        for n in store:
            try:
                seen = dt.datetime.fromisoformat(n.get("seen") or n["date"])
            except ValueError:
                continue
            if seen.tzinfo is None:
                seen = seen.replace(tzinfo=dt.timezone.utc)
            if not (ko + dt.timedelta(minutes=40) <= seen <= ko + dt.timedelta(hours=40)):
                continue
            text = n["title"] + " . " + short_desc(DESC.get(n["url"], ""), "") + " . " + (n.get("sum") or "")
            for seg in re.split(r"[.;\n•|]", text):
                p = " " + _plain(seg) + " "
                sc_ = re.search(r"\b(\d{1,2})\s*[-–:]\s*(\d{1,2})\b", seg)
                if not sc_:
                    continue
                ih = min((p.find(" " + a + " ") for a in ah if " " + a + " " in p), default=-1)
                ia = min((p.find(" " + a + " ") for a in aa if " " + a + " " in p), default=-1)
                if ih < 0 or ia < 0:
                    continue
                x, y = int(sc_.group(1)), int(sc_.group(2))
                if x > 9 or y > 9:
                    continue
                hs, as_ = (x, y) if ih < ia else (y, x)
                half = "mi-temps" in p or "mi temps" in p or "pause" in p
                res = {"score": f"{hs} – {as_}", "status": "live" if half else "completed", "press": n["src"]}
                m.update(res)
                if not half:
                    saved[key] = res
                found += 1
                break
            if m.get("score"):
                break
    with open(path, "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in saved.items() if k[:10] >= (NOW - dt.timedelta(days=10)).date().isoformat()}, f, ensure_ascii=False, indent=0)
    if found:
        print(f"   presse : {found} score(s) repris des médias")
    return {"source": "PRESSE (scores du jour)", "ok": True, "items": found, "new": found}


# ---------------------------------------------------------------- à la une
TOPICS = ["tas ", "can 2025", "can 2027", "beach soccer", "mondial u17", "ballon d'or"]


# « Buzz » : un nom de star ou un mot de polémique dans le titre fait monter l'info en tête des posts
# (constat déc. 2026 : « Vieira snobe Mané » = 124 vues, les autres posts 0 à 39).
BUZZ_STARS = [" mane", "mendy", "iliman", "jackson", "koulibaly", "vieira", "hakimi", "pape gueye", "gana gueye",
              "thiaw", "drogba", "el hadji diouf", "salah", "osimhen", "pape matar sarr", "ismaila sarr", "kalidou"]
BUZZ_WORDS = ["polemique", "snobe", "snob", "clash", "colere", "tacle", "repond", "injustice", "scandale", "conteste",
              "critique", "recadre", "boycott", "vole", "coup de gueule", "sanction", "denonce", "enquete", "limog",
              "fiasco", "choc", "zappe", "ecarte", "pique", "humili", "furieux", "accuse", "revele", "verdict"]


def buzz(title):
    x = " " + norm(title) + " "
    return 3 * any(s in x for s in BUZZ_STARS) + 3 * any(w in x for w in BUZZ_WORDS)


def headline(store):
    """Sujet le plus repris par des sources différentes sur les 12 dernières heures (min. 3)."""
    recent = [n for n in store if dt.datetime.fromisoformat(n["date"]) >= NOW - dt.timedelta(hours=12)]
    srcs = {}
    for n in recent:
        x = " " + norm(n["title"]) + " "
        keys = entities(n["title"]) | {k.strip() for k in TOPICS if k in x}
        for k in keys - set(COUNTRIES):
            srcs.setdefault(k, set()).add(n["src"])
    if not srcs:
        return None, 0
    best = max(srcs, key=lambda k: len(srcs[k]))
    if len(srcs[best]) < 3:
        return None, 0
    hits = [n for n in recent if best in entities(n["title"]) or best in " " + norm(n["title"]) + " "]
    pick = sorted(hits, key=lambda n: (len(n["title"]) > 90, -buzz(n["title"]), -dt.datetime.fromisoformat(n["date"]).timestamp()))[0]
    return pick, len(srcs[best])



# ---------------------------------------------------------------- les Lions de la semaine
# Lion de la semaine : choisi automatiquement chaque lundi parmi les Sénégalais d'Europe,
# d'après les articles de la semaine précédente qui parlent de performances.
# Lion local : désigné à la main dans robot/lions_manual.json (d'après l'équipe type LSFP).
LION_PERF = [("quintuple", 6), ("quadruple", 5), ("triple", 4), ("double", 3), ("homme du match", 3),
             ("equipe type", 3), ("elu", 2), ("buteur", 2), ("passe decisive", 2), ("decisif", 2),
             ("historique", 2), ("brille", 2), ("marque", 1), ("inscrit", 1), ("but", 1), ("sauve", 1)]
LION_GOALS = [("quintuple", 5), ("quadruple", 4), ("triple", 3), ("double", 2)]
LION_BAD = ["blesse", "blessure", "forfait", "suspendu", "ecarte", "critique", "deces", "deuil"]


def lion_week_start():
    d = NOW.date() - dt.timedelta(days=NOW.weekday())
    return dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc)


def lion_hits(p, title):
    x = " " + norm(title) + " "
    keys = [norm(p["n"])] + [norm(a) for a in p.get("a", [])]
    return any(re.search(r"(?<![a-z0-9])" + re.escape(k) + r"(?![a-z0-9])", x) for k in keys)


def lion_bio(name, offline):
    """Fiche Wikidata : naissance, lieu, poste, parcours en club (une requête par semaine)."""
    if offline:
        return {}
    q = """SELECT ?birth ?placeLabel ?posLabel ?team ?teamLabel ?start ?end ?nat ?height ?tm ?footLabel ?lgLabel ?ctyLabel WHERE {
  { ?p rdfs:label "%s"@fr } UNION { ?p rdfs:label "%s"@en }
  ?p wdt:P27 wd:Q1041 ; wdt:P106 wd:Q937857 .
  OPTIONAL { ?p wdt:P569 ?birth } OPTIONAL { ?p wdt:P19 ?place } OPTIONAL { ?p wdt:P413 ?pos }
  OPTIONAL { ?p wdt:P2048 ?height } OPTIONAL { ?p wdt:P2446 ?tm } OPTIONAL { ?p wdt:P552 ?foot }
  OPTIONAL { ?p p:P54 ?st . ?st ps:P54 ?team . OPTIONAL { ?st pq:P580 ?start } OPTIONAL { ?st pq:P582 ?end }
             OPTIONAL { ?team wdt:P118 ?lg } OPTIONAL { ?team wdt:P17 ?cty }
             BIND(EXISTS { ?team wdt:P31/wdt:P279* wd:Q6979593 } AS ?nat) }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "fr,en". }
}""" % (name, name)
    url = "https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(q)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA + " xibaarfoot.live", "Accept": "application/sparql-results+json"})
        with urllib.request.urlopen(req, timeout=40) as r:
            rows = json.load(r)["results"]["bindings"]
    except Exception:
        return {}
    out, clubs, leagues = {}, {}, {}
    for r in rows:
        v = lambda k: r.get(k, {}).get("value", "")
        if v("birth") and "birth" not in out:
            out["birth"] = v("birth")[:10]
            out["year"] = v("birth")[:4]
        if v("placeLabel") and not re.fullmatch(r"Q\d+", v("placeLabel")) and "place" not in out:
            out["place"] = v("placeLabel")
        if v("height") and "height" not in out:
            try:
                h = float(v("height"))
                out["height"] = f"{h:.2f} m".replace(".", ",") if h < 3 else f"{h/100:.2f} m".replace(".", ",")
            except ValueError:
                pass
        if v("tm") and "tm" not in out:
            out["tm"] = v("tm")
        ft = v("footLabel").lower()
        if "foot" not in out and ("droit" in ft or "right" in ft):
            out["foot"] = "droit"
        elif "foot" not in out and ("gauch" in ft or "left" in ft):
            out["foot"] = "gauche"
        elif "foot" not in out and ("ambidex" in ft):
            out["foot"] = "les deux pieds"
        pos = v("posLabel")
        if pos and not re.fullmatch(r"Q\d+", pos) and "pos" not in out:
            out["pos"] = pos[:1].upper() + pos[1:]
        t = v("teamLabel")
        lg, cty = v("lgLabel"), v("ctyLabel")
        if t and lg and not re.search(r"(?i)coupe|cup|pokal|copa|coppa|ta[cç]a|trophy|troph", lg) and not re.fullmatch(r"Q\d+", lg):
            ok = not re.search(r"(?i)u-?\d\d|r[ée]serve|youth|jeunes|amateur|national 2|national 3|regionalliga", lg)
            if ok and t not in leagues:
                leagues[t] = (lg, cty if not re.fullmatch(r"Q\d+", cty) else "")
        t = v("teamLabel")
        if t and not re.fullmatch(r"Q\d+", t) and v("nat") != "true":
            a, b = v("start")[:4], v("end")[:4]
            old = clubs.get(t)
            if not old or (a and (not old[0] or a < old[0])):
                clubs[t] = (a, b or (old[1] if old else ""))
    out["leagues"] = {t: list(v) for t, v in leagues.items()}
    car = sorted(((a, b, t) for t, (a, b) in clubs.items() if a), key=lambda x: x[0])
    if car:
        out["career"] = [[t, a, b] for a, b, t in car][-8:]
    return out


def lions_of_week(store, offline, sc=None):
    path = os.path.join(DATA, "lions.json")
    cur = load(path, {})
    start = lion_week_start()
    key = start.date().isoformat()
    manual = load(os.path.join(ROBOT, "lions_manual.json"), {})
    # Pas deux semaines de suite le même Lion d'Europe : la presse reparle d'un gros exploit
    # plusieurs jours après, et il serait compté une deuxième fois (ex. quintuplé de Sima).
    prev_key = (start - dt.timedelta(days=7)).date().isoformat()
    prev_eu = next((a["l"].get("n") for a in load(os.path.join(DATA, "lions_archive.json"), [])
                    if a.get("week") == prev_key and a.get("kind") == "eu"), None)
    if (manual.get("europe") or {}).get("week") not in (None, "", key):
        manual["europe"] = {}      # choix manuel d'une autre semaine : on repasse en automatique
    forced_n = (manual.get("europe") or {}).get("n")
    if (cur.get("week") != key or (forced_n and forced_n != cur.get("europe", {}).get("n"))
            or (not forced_n and prev_eu and cur.get("europe", {}).get("n") == prev_eu and not cur.get("europe", {}).get("alone"))):
        lo, hi = start - dt.timedelta(days=7), start
        week = [n for n in store if lo <= dt.datetime.fromisoformat(n["date"]) < hi]
        best, best_prev = None, None
        for p in PLAYERS_DIR:
            arts = [n for n in week if lion_hits(p, n["title"])]
            if not arts:
                continue
            score, goals, srcs, top, tops = 0, 0, set(), None, []
            for n in arts:
                x = " " + norm(n["title"]) + " "
                if any(b in x for b in LION_BAD):
                    continue
                w = sum(v for k, v in LION_PERF if re.search(r"(?<![a-z])" + k + r"s?(?![a-z])", x))
                g = max([v for k, v in LION_GOALS if k in x] + [0])
                goals = max(goals, g)
                score += w
                srcs.add(n["src"])
                lead = any(k in x[:32] for k in [norm(p["n"])] + [norm(a) for a in p.get("a", [])])
                r = w + (3 if lead else 0) - (2 if re.search(r"\b(comme|ces|apres|avant)\b", x[:12]) else 0)
                if w and (top is None or r > top[0] or (r == top[0] and len(n["title"]) < len(top[1]["title"]))):
                    top = (r, n)
                if w:
                    tops.append((r, n))
            score += 2 * len(srcs)
            is_prev = p["n"] == prev_eu
            ref = best_prev if is_prev else best
            if top and (ref is None or score > ref["score"]):
                seen, heads = set(), []
                for _, n in sorted(tops, key=lambda t: -t[0]):
                    if n["src"] in seen:
                        continue
                    seen.add(n["src"])
                    heads.append({"t": n["title"], "s": n["src"], "u": n["url"], "d": n["date"][:10]})
                cand = {"score": score, "p": p, "goals": goals, "arts": len(arts), "srcs": len(srcs), "top": top[1], "heads": heads[:6]}
                if is_prev:
                    best_prev = cand
                else:
                    best = cand
        alone = best is None and best_prev is not None
        best = best or best_prev     # le Lion de la semaine passée seulement s'il n'y a personne d'autre
        europe = None
        forced = manual.get("europe") or {}
        if forced.get("n"):
            europe = {"n": forced["n"], "c": forced.get("c", ""), "goals": forced.get("goals", 0), "arts": forced.get("arts", 0),
                      "srcs": forced.get("srcs", 0), "title": forced.get("txt", ""), "url": forced.get("url", ""), "src": forced.get("src", ""),
                      **({"heads": forced["heads"]} if forced.get("heads") else {})}
        elif best:
            p = best["p"]
            europe = {"n": p["n"], "c": p["c"] or CLUBS.get(p["n"], ""), "goals": best["goals"], "arts": best["arts"],
                      "srcs": best["srcs"], "title": best["top"]["title"], "url": best["top"]["url"], "src": best["top"]["src"],
                      "heads": best["heads"]}
            if alone:
                europe["alone"] = True
        if europe:
            europe.update(lion_bio(europe["n"], offline))
        cur = {"week": key, "europe": europe or {}}
        if europe and not offline:
            lion_archive_put(key, "eu", europe)
        if not offline:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(cur, f, ensure_ascii=False, indent=1)
    loc = manual.get("local") if manual.get("local", {}).get("week") == key else None
    if not loc:
        old_loc = cur.get("local") if (cur.get("local") or {}).get("week") == key else None
        loc = (auto_local(sc or {}, start) if (not old_loc or old_loc.get("auto")) and (sc or {}).get("matches") else None) or old_loc
        if loc and not offline and cur.get("local") != loc:
            cur["local"] = loc
            with open(path, "w", encoding="utf-8") as f:
                json.dump(cur, f, ensure_ascii=False, indent=1)
    if loc and not offline:
        lion_archive_put(key, "loc", loc)
    for kind_, l_ in (("eu", cur.get("europe")), ("loc", loc)):
        if l_ and l_.get("n"):
            try:
                lion_gen_card(l_, kind_)
            except Exception as ex:
                print("   carte Lion :", ex)
    return cur.get("europe") or None, loc


def auto_local(sc, start):
    """Lion local automatique : le joueur de Ligue 1 qui a marqué le plus de buts la semaine passée
    (départage : buts sur la saison, puis buts décisifs). Uniquement des faits Score.sn."""
    lo, hi = start - dt.timedelta(days=7), start
    ms = [m for m in sc.get("matches") or [] if m.get("score") and lo.date().isoformat() <= m["date"][:10] < hi.date().isoformat()]
    wk = {}
    for m in ms:
        for g in m.get("goals") or []:
            if len(g) > 2 and g[2]:
                w = wk.setdefault(g[2], {"c": g[1], "g": 0, "m": m})
                w["g"] += 1
    if not wk:
        return None
    pls = l1_players(sc)
    scor = sc.get("scorers") or []
    rank = {r[0]: (i + 1, r[2]) for i, r in enumerate(scor)}
    season = lambda n: rank.get(n, (0, len(pls.get(n, {}).get("goals", []))))[1]
    n = max(wk, key=lambda x: (wk[x]["g"], season(x)))
    w = wk[n]
    m = w["m"]
    sg = [int(t.strip()) for t in m["score"].split("–")]
    me, op = (sg[0], sg[1]) if m["home"] == w["c"] else (sg[1], sg[0])
    opp = m["away"] if m["home"] == w["c"] else m["home"]
    where = "à domicile contre" if m["home"] == w["c"] else "sur la pelouse de"
    res = "victoire" if me > op else ("match nul" if me == op else "défaite")
    jm = re.search(r"J(\d+)", m["comp"])
    jt = ordj(int(jm.group(1))) if jm else "dernière journée"
    g = w["g"]
    tot = season(n)
    # Classement réel des buteurs (égalités comprises)
    allg = {r[0]: r[2] for r in scor} or {x: len(v.get("goals", [])) for x, v in pls.items()}
    pos_ = 1 + sum(1 for x, v in allg.items() if v > tot) if tot else 0
    ties = [x for x, v in allg.items() if v == tot and x != n] if tot else []
    gw = "un " + GOAL_WORD[min(g, 5)] if g >= 2 else "un but"
    ph = [f"Il a marqué {gw} {where} {opp} ({m['home']} {m['score'].replace(' ', '')} {m['away']}, {res}) lors de la {jt}."]
    top_ = [x for x in wk if wk[x]["g"] == g]
    if len(top_) == 1 and g >= 2:
        ph.append(f"Personne n'a marqué autant que lui cette semaine en Ligue 1 sénégalaise.")
    elif len(top_) > 1:
        ph.append(f"{len(top_)} joueurs ont marqué {'un but' if g == 1 else f'{g} buts'} cette semaine : "
                  "c'est lui qui compte le plus de buts sur la saison.")
    if tot:
        if pos_ == 1:
            ph.append(f"Avec {tot} buts en championnat, il est en tête du classement des buteurs"
                      + (f", à égalité avec {' et '.join(ties[:2])}." if ties else "."))
        else:
            ph.append(f"Il compte {tot} buts en championnat ({pos_}e{' ex aequo' if ties else ''} au classement des buteurs).")
    tab = sc.get("table") or []
    tpos = next((i + 1 for i, r in enumerate(tab) if r[0] == w["c"]), 0)
    if tpos:
        r = tab[tpos - 1]
        ph.append(f"Son club, {w['c']}, est {tpos}{'er' if tpos == 1 else 'e'} du championnat avec {r[2]} points en {r[1]} matchs.")
    stats = [[str(g), "but" + ("s" if g > 1 else "") + " cette semaine"]]
    if pos_:
        stats.append([f"{pos_}{'er' if pos_ == 1 else 'e'}" + (" ex aequo" if ties else ""), "au classement des buteurs"])
    if tot:
        stats.append([str(tot), "buts en Ligue 1"])
    sgoals = [{"j": j, "t": f"{mm['home']} {mm['score'].replace(' ', '')} {mm['away']}", "min": mn, "d": mm["date"][:10],
               "url": f"matchs/{match_slug(mm)}.html"} for j, mm, mn in pls.get(n, {}).get("goals", []) if mm.get("score")]
    return {"week": start.date().isoformat(), "n": n, "c": w["c"], "pos": "", "stats": stats[:3], "txt": " ".join(ph),
            "goals": g, "lg": "Ligue 1, Sénégal", "auto": True, "url": f"matchs/{match_slug(m)}.html",
            "url_t": f"Fiche du match : {m['home']} {m['score'].replace(' ', '')} {m['away']} ({jt})",
            "season": sgoals, "plink": f"joueurs/{pslug(n)}.html" if n in pls else ""}


def lion_slug(week, l):
    return week + "-" + re.sub(r"[^a-z0-9]+", "-", norm(l["n"])).strip("-")


def lion_archive_put(week, kind, l):
    path = os.path.join(DATA, "lions_archive.json")
    arc = load(path, [])
    arc = [a for a in arc if not (a["week"] == week and a["kind"] == kind)]
    arc.append({"week": week, "kind": kind, "l": l})
    arc.sort(key=lambda a: (a["week"], a["kind"]), reverse=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(arc, f, ensure_ascii=False, indent=1)


GOAL_WORD = {5: "quintuplé", 4: "quadruplé", 3: "triplé", 2: "doublé"}


def fr_date(iso):
    d = dt.date.fromisoformat(iso[:10])
    return f"{d.day} {MOIS_LONG[d.month - 1]} {d.year}"


MOIS_LONG = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def lion_article(week, kind, l):
    """Article écrit par le robot, uniquement à partir des faits récoltés (pas d'IA, rien d'inventé)."""
    w0 = dt.date.fromisoformat(week)
    if kind == "eu":
        w0 -= dt.timedelta(days=7)
    w1 = w0 + dt.timedelta(days=6)
    per = f"du {w0.day} {MOIS_LONG[w0.month-1]} au {w1.day} {MOIS_LONG[w1.month-1]} {w1.year}"
    name, club = l["n"], l.get("c", "")
    pos = (l.get("pos") or "").lower()
    who = f"l'{pos}" if pos[:1] in "aeiouéè" else (f"le {pos}" if pos else "le joueur")
    ps = []
    if kind == "eu":
        g = l.get("goals") or 0
        if g >= 2:
            ps.append(f"<b>{e(name)}</b> est le Lion de la semaine XibaarFoot, pour la semaine {per}. Auteur d'un {GOAL_WORD[min(g,5)]} avec {e(club)}, {who} sénégalais a signé l'une des plus belles performances des Sénégalais d'Europe sur cette période.")
        else:
            ps.append(f"<b>{e(name)}</b> est le Lion de la semaine XibaarFoot, pour la semaine {per}. {who[:1].upper() + who[1:]} de {e(club)} a été le Sénégalais d'Europe le plus en vue sur cette période.")
    else:
        ps.append(f"<b>{e(name)}</b> est le Lion local de la semaine XibaarFoot, pour la semaine {per}.")
        ps.append(e(l.get("txt", "")))
    bio = []
    if l.get("birth"):
        d = dt.date.fromisoformat(l["birth"])
        age = NOW.date().year - d.year - ((NOW.date().month, NOW.date().day) < (d.month, d.day))
        bio.append(f"Né le {fr_date(l['birth'])}" + (f" à {e(l['place'])}" if l.get("place") else "") + f", {e(name)} a {age} ans.")
    elif l.get("year"):
        bio.append(f"{e(name)} est né en {e(l['year'])}.")
    if pos:
        bio.append(f"Il évolue au poste d'{e(pos)}." if pos[:1] in "aeiouéè" else f"Il évolue au poste de {e(pos)}.")
    if l.get("height"):
        bio.append(f"Taille : {e(l['height'])}.")
    if l.get("foot"):
        bio.append(f"Pied fort : {e(l['foot'])}." if l["foot"] != "les deux pieds" else "Il joue des deux pieds.")
    if club:
        lgx = lion_league(l, kind)
        bio.append(f"Son club actuel : {e(club)}" + (f" ({e(lgx)})." if lgx else "."))
    if l.get("bio"):
        bio.append(e(l["bio"]) + ".")
    car = l.get("career") or []
    return ps, bio, car


def lion_page(week, kind, l, others):
    ps, bio, car = lion_article(week, kind, l)
    title = f"{l['n']}, {'Lion local' if kind == 'loc' else 'Lion'} de la semaine"
    desc = re.sub(r"<[^>]+>", "", ps[0])[:155]
    stats = []
    if kind == "eu":
        if l.get("goals"): stats.append((l["goals"], "buts"))
    else:
        stats = [tuple(x) for x in l.get("stats", [])][:3]
    st = "".join(f"<div><b>{e(v)}</b><span>{e(k)}</span></div>" for v, k in stats)
    heads = "".join(f'<li><a href="{e(h["u"])}" target="_blank" rel="noopener">{e(h["t"])}</a><span>{e(h["s"])} · {fr_date(h["d"])}</span></li>' for h in l.get("heads", []))
    if kind == "loc" and l.get("url"):
        if re.match(r"https?://", l["url"]):
            dom = re.sub(r"^www\.", "", urllib.parse.urlparse(l["url"]).netloc)
            heads = f'<li><a href="{e(l["url"])}" target="_blank" rel="noopener">{e(l.get("url_t") or "Lire l\'article")}</a><span>{e(dom)}</span></li>'
        else:   # page interne (fiche du match) : la page du Lion est dans lions/
            heads = f'<li><a href="../{e(l["url"])}">{e(l.get("url_t") or "Fiche du match")}</a><span>XibaarFoot · résultat, buteurs, presse</span></li>'
    sea = "".join(f'<li><a href="../{e(x["url"])}">{e(x["t"])}</a><span>{ordj(x["j"]) if x.get("j") else ""} · {fr_date(x["d"])}{" · " + e(x["min"]) if x.get("min") else ""}</span></li>'
                  for x in reversed(l.get("season") or []))
    cur_club = norm(l.get("c", ""))
    same = lambda t: cur_club and (norm(t) in cur_club or cur_club in norm(t))
    rows_ = [(t, f"{a} – {b}" if b else (f"depuis {a}" if same(t) else a)) for t, a, b in car]
    if l.get("c") and not any(same(t) for t, _, _ in car):
        rows_.append((l["c"], "aujourd'hui"))
    car_html = "".join(f"<li><b>{e(t)}</b><span>{e(y)}</span></li>" for t, y in rows_)
    arch = "".join(f'<li><a href="{e(o[0])}.html">{e(o[1])}</a><span>{e(o[2])}</span></li>' for o in others)
    first, _, last = l["n"].partition(" ")
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)} | XibaarFoot</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{SITE}lions/{lion_slug(week, l)}.html">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:image" content="{SITE}og.png">
<link rel="icon" href="../mark.svg"><link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Inter+Tight:wght@800&display=swap" rel="stylesheet">
<style>body{{margin:0;background:#f4f5f1;color:#13201a;font:16px/1.6 Inter,system-ui,sans-serif}}a{{color:#00592a}}
header{{background:#00592a;padding:14px 18px}}header a{{color:#fff;text-decoration:none;font:800 24px 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em}}header a span{{color:#fdef42}}
main{{max-width:720px;margin:0 auto;padding:20px 18px 40px}}.k{{font:800 12px Inter,sans-serif;letter-spacing:.1em;text-transform:uppercase;color:#00853f}}
.hero{{position:relative;border-radius:18px;overflow:hidden;background:{'#13201a' if kind == 'loc' else '#00592a'};color:#fff;padding:22px 20px;min-height:170px;display:flex;flex-direction:column;justify-content:flex-end;margin:10px 0 0}}
.hero .big{{position:absolute;right:-6px;bottom:-40px;font:800 200px/1 'Inter Tight',Inter,sans-serif;color:#ffffff14}}
.hero .tg{{position:absolute;top:18px;left:20px;background:#fdef42;color:#00592a;font:800 12px/1 Inter,sans-serif;letter-spacing:.06em;text-transform:uppercase;padding:7px 10px;border-radius:8px}}
.hero.hasph{{min-height:420px}}.ph img{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:50% 20%}}.hasph::after{{content:"";position:absolute;inset:0;background:linear-gradient(#0000 40%,#000c)}}.hasph>*:not(.ph){{position:relative;z-index:1}}.hasph .tg{{position:absolute}}
.il{{position:absolute!important;right:10px;top:12px;font-size:11px;background:#0008;color:#fff;padding:3px 7px;border-radius:6px}}
h1{{position:relative;margin:40px 0 0;font:800 40px/1 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em}}h1 small{{display:block;font-size:20px}}
.cl{{position:relative;margin:8px 0 0;font-weight:600;color:#fdef42}}
.st{{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;background:#fff;border-radius:0 0 18px 18px;margin-top:-14px;padding-top:14px}}
.st div{{text-align:center;padding:12px 6px;border-right:1px solid #e6e9e3}}.st div:last-child{{border:0}}.st b{{display:block;font:800 24px/1.1 Inter,sans-serif}}.st span{{font-size:12px;color:#4b5a52}}
h2{{font:800 22px/1.2 'Inter Tight',Inter,sans-serif;margin:30px 0 10px}}ul{{list-style:none;padding:0;margin:0}}
li{{background:#fff;border-radius:12px;padding:12px 14px;margin-bottom:8px}}li span{{display:block;font-size:13px;color:#4b5a52}}li a{{font-weight:600;text-decoration:none}}li a:hover{{text-decoration:underline}}
.car li{{display:flex;justify-content:space-between;gap:10px;align-items:baseline}}.car li span{{display:inline}}
.tm{{display:inline-block;margin-top:12px;background:#13201a;color:#fff;font-weight:700;text-decoration:none;padding:12px 16px;border-radius:10px}}.tm:hover{{background:#00592a}}
.note{{font-size:13px;color:#4b5a52;margin-top:30px}}.back{{display:inline-block;margin-top:24px;font-weight:700}}</style>
<script type="application/ld+json">{js({"@context": "https://schema.org", "@type": "Article", "headline": title, "datePublished": week, "inLanguage": "fr", "about": {"@type": "Person", "name": l["n"]}, "publisher": {"@type": "Organization", "name": "XibaarFoot", "url": SITE}})}</script>
</head><body><header><a href="../">Xibaar<span>Foot</span></a></header><main>
<div class="k">{'Lion local · Ligue 1 sénégalaise' if kind == 'loc' else 'Lion de la semaine · Sénégalais d’Europe'}</div>
<div class="hero{' hasph' if lion_img(l['n']) else ''}">{f'<picture class="ph"><source srcset="../{lion_img(l["n"])}.webp" type="image/webp"><img src="../{lion_img(l["n"])}.jpg" alt="Illustration de {e(l["n"])}"></picture>' + ('<span class="il">Illustration</span>' if os.path.exists(os.path.join(ROOT, "static", lion_img(l["n"]) + ".webp")) else '') if lion_img(l['n']) else f'<span class="big" aria-hidden="true">{e(l.get("goals") or "")}</span>'}<span class="tg">{'Lion local' if kind == 'loc' else 'Lion de la semaine'}</span>
<h1><small>{e(first)}</small>{e(last)}</h1><p class="cl">{e(' · '.join(x for x in [l.get('c', ''), lion_league(l, kind), l.get('pos', '')] if x))}</p></div>
{f'<div class="st">{st}</div>' if st else ''}
<h2>Pourquoi il est le Lion de la semaine</h2>{''.join(f'<p>{p}</p>' for p in ps)}
{f'<h2>Bio</h2><p>{" ".join(bio)}</p>' if bio else ''}
{f'<h2>Parcours</h2><ul class="car">{car_html}</ul>' if car_html else ''}
{f'<p><a class="tm" href="https://www.transfermarkt.fr/-/profil/spieler/{e(l["tm"])}" target="_blank" rel="noopener">Voir sa fiche Transfermarkt (valeur, contrat, statistiques) →</a></p>' if l.get("tm") else ''}
{f'<h2>Ses buts cette saison</h2><ul>{sea}</ul>' if sea else ''}
{f'<p><a class="tm" href="../{e(l["plink"])}">Sa fiche joueur Ligue 1 (buts, matchs) →</a></p>' if l.get("plink") else ''}
{f'<h2>{"Le match" if kind == "loc" and l.get("url") and not re.match(r"https?://", l["url"]) else "Revue de presse"}</h2><ul>{heads}</ul>' if heads else ''}
{f'<h2>Les autres Lions</h2><ul>{arch}</ul>' if arch else ''}
<p class="note">Article rédigé automatiquement par XibaarFoot à partir {"des résultats officiels de la Ligue 1 (Score.sn)" if kind == "loc" else "des articles de presse cités et de Wikidata"}. Aucune information n'est inventée.</p>
<a class="back" href="../">← Toute l'actu du foot sénégalais</a></main>
<script>{{let c=null;try{{c=localStorage.getItem("xf_consent")}}catch(e){{}}if(c==="yes"){{window.dataLayer=window.dataLayer||[];window.gtag=function(){{dataLayer.push(arguments)}};gtag("js",new Date());gtag("config","G-DK4P33PS21");const s=document.createElement("script");s.async=true;s.src="https://www.googletagmanager.com/gtag/js?id=G-DK4P33PS21";document.head.appendChild(s)}}</script>
</body></html>"""


def lion_pages():
    arc = load(os.path.join(DATA, "lions_archive.json"), [])
    pages = {}
    allp = [(lion_slug(a["week"], a["l"]), a["l"]["n"], ("Lion local · " if a["kind"] == "loc" else "") + "semaine du " + fr_date(a["week"])) for a in arc]
    for a in arc:
        sl = lion_slug(a["week"], a["l"])
        pages[sl] = lion_page(a["week"], a["kind"], a["l"], [o for o in allp if o[0] != sl][:10])
    return pages


# ---------------------------------------------------------------- articles rédigés par XibaarFoot (robot/articles.json)
def articles_load():
    """Un article daté dans le futur reste caché jusqu'à son heure (publication programmée)."""
    out = []
    for a in load(os.path.join(ROBOT, "articles.json"), {}).get("articles", []):
        if not (a.get("slug") and a.get("title")):
            continue
        try:
            if dt.datetime.fromisoformat(a["date"]) > NOW:
                continue
        except Exception:
            pass
        out.append(a)
    return out


def _md(t):
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", e(t))


def _pic(name, alt, cls=""):
    return (f'<picture{f" class={chr(34)}{cls}{chr(34)}" if cls else ""}><source srcset="{name}.webp" type="image/webp">'
            f'<img src="{name}.jpg" alt="{e(alt)}" loading="lazy"></picture>')


def article_page(a, players=()):
    url = f"{SITE}articles/{a['slug']}.html"
    img = a.get("img")
    body = []
    for b in a.get("body", []):
        k = b[0]
        if k == "p":
            body.append(f"<p>{_md(b[1])}</p>")
        elif k == "h2":
            body.append(f"<h2>{e(b[1])}</h2>")
        elif k == "ul":
            body.append("<ul class='li'>" + "".join(f"<li>{_md(x)}</li>" for x in b[1]) + "</ul>")
        elif k == "img":
            body.append(f"<figure>{_pic(b[1], b[2] if len(b) > 2 else a['title'])}"
                        + (f"<figcaption>{e(b[2])}</figcaption>" if len(b) > 2 and b[2] else "") + "</figure>")
    st = "".join(f"<div><b>{e(v)}</b><span>{e(k)}</span></div>" for v, k in a.get("stats", []))
    club = a.get("club", "")
    cl = next((c for c in CLUBS_DIR if club and (norm(c["n"]) == norm(club) or same_club(c["n"], club))), None)
    more = []
    psl = pslug(a["person"]) if a.get("person") else ""
    if psl and psl in players:
        more.append(f'<li><a href="../joueurs/{psl}.html">Fiche joueur : {e(a["person"])}</a><span>Stats, buts de la saison, parcours</span></li>')
    for pn in a.get("players", []):
        if pslug(pn) in players:
            more.append(f'<li><a href="../joueurs/{pslug(pn)}.html">Fiche joueur : {e(pn)}</a><span>Profil, club actuel, parcours</span></li>')
    if cl:
        more.append(f'<li><a href="../{e(cl["u"])}">Fiche du club : {e(cl["n"])}</a><span>Résultats, classement, actu du club</span></li>')
    more.append('<li><a href="../ligue1.html">Ligue 1 sénégalaise</a><span>Scores, classement et buteurs mis à jour automatiquement</span></li>')
    d = a["date"][:10]
    ld = {"@context": "https://schema.org", "@type": "NewsArticle", "headline": a["title"], "description": a.get("chapo", ""),
          "datePublished": a["date"], "dateModified": a.get("updated", a["date"]), "inLanguage": "fr", "mainEntityOfPage": url,
          "author": {"@type": "Organization", "name": "XibaarFoot", "url": SITE},
          "publisher": {"@type": "Organization", "name": "XibaarFoot", "url": SITE, "logo": {"@type": "ImageObject", "url": SITE + "og.png"}}}
    if img:
        ld["image"] = [f"{SITE}articles/{img}.jpg"]
    if a.get("person"):
        ld["about"] = {"@type": "Person", "name": a["person"]}
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(a.get('seo_title') or a['title'])} | XibaarFoot</title><meta name="description" content="{e(a.get('chapo', '')[:158])}"><link rel="canonical" href="{url}">
<meta property="og:type" content="article"><meta property="og:title" content="{e(a.get('seo_title') or a['title'])}"><meta property="og:description" content="{e(a.get('chapo', ''))}">
<meta property="og:url" content="{url}"><meta property="og:image" content="{SITE}{'articles/' + img + '.jpg' if img else 'og.png'}"><meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="../mark.svg"><link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Inter+Tight:wght@800&display=swap" rel="stylesheet">
<style>body{{margin:0;background:#f4f5f1;color:#13201a;font:17px/1.7 Inter,system-ui,sans-serif}}a{{color:#00592a}}
header{{background:#00592a;padding:14px 18px}}header a{{color:#fff;text-decoration:none;font:800 24px 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em}}header a span{{color:#fdef42}}
main{{max-width:720px;margin:0 auto;padding:20px 18px 40px}}.k{{font:800 12px Inter,sans-serif;letter-spacing:.1em;text-transform:uppercase;color:#00853f}}
h1{{font:800 38px/1.08 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em;margin:8px 0 12px}}.ch{{font-size:19px;line-height:1.55;font-weight:600;color:#2c3b33;margin:0 0 14px}}
.meta{{font-size:13px;color:#4b5a52;margin-bottom:16px}}.hero{{margin:0;border-radius:18px 18px 0 0;overflow:hidden;background:#13201a}}.hero img{{display:block;width:100%;max-height:620px;object-fit:cover;object-position:50% 15%}}
.cap{{font-size:13px;color:#4b5a52;margin:6px 2px 0}}.st{{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;background:#13201a;color:#fff;border-radius:0 0 18px 18px}}
.st div{{text-align:center;padding:12px 6px;border-right:1px solid #ffffff22}}.st div:last-child{{border:0}}.st b{{display:block;font:800 26px/1.1 Inter,sans-serif;color:#fdef42}}.st span{{font-size:12px;color:#d6ddd8}}
h2{{font:800 24px/1.2 'Inter Tight',Inter,sans-serif;margin:32px 0 8px}}p{{margin:0 0 14px}}ul.li{{padding-left:20px;margin:0 0 14px}}ul.li li{{margin-bottom:6px}}
figure{{margin:22px 0}}figure img{{display:block;width:100%;border-radius:14px}}figcaption{{font-size:13px;color:#4b5a52;margin-top:6px}}
.more{{list-style:none;padding:0;margin:0}}.more li{{background:#fff;border-radius:12px;padding:12px 14px;margin-bottom:8px}}.more li span{{display:block;font-size:13px;color:#4b5a52}}.more li a{{font-weight:600;text-decoration:none}}
.sh{{display:flex;gap:8px;flex-wrap:wrap;margin:26px 0 0}}.sh a{{background:#13201a;color:#fff;text-decoration:none;font-weight:700;font-size:14px;padding:10px 14px;border-radius:10px}}.sh a.wa{{background:#1f9d55}}
.back{{display:inline-block;margin-top:24px;font-weight:700}}.pl{{display:inline-block;margin:14px 0 4px;background:#fdef42;color:#00592a;font-weight:800;text-decoration:none;padding:11px 15px;border-radius:10px}}</style>
<script type="application/ld+json">{js(ld)}</script>
</head><body><header><a href="../">Xibaar<span>Foot</span></a></header><main>
<div class="k">{e(a.get('kicker', 'Article'))}</div><h1>{e(a['title'])}</h1>
<p class="ch">{e(a.get('chapo', ''))}</p><div class="meta">Par la rédaction XibaarFoot · {fr_date(d)}</div>
{f'<style>{VZ_CSS}.vz{{border-radius:18px;margin:14px 0}}</style>' + visuel(a, "../") if visuel(a) else f'<figure class="hero" style="margin:0{"" if st else ";border-radius:18px"}">{_pic(img, a.get("img_alt", a["title"]))}</figure>' if img and not est_buzz(a) else ''}
{f'<div class="st"{' style="border-radius:18px"' if est_buzz(a) and not visuel(a) else ""}>{st}</div>' if st else ''}
{f'<p class="cap">{e(a.get("img_cap", ""))}{" · Photo : " + e(a["credit"]) if a.get("credit") else ""}</p>' if img and not est_buzz(a) else ''}
{f'<p><a class="pl" href="../joueurs/{psl}.html">Voir sa fiche joueur (stats, buts, parcours) →</a></p>' if psl and psl in players else ''}
{''.join(body)}
<div class="sh"><a class="wa" href="https://wa.me/?text={urllib.parse.quote(a['title'] + ' ' + url)}" target="_blank" rel="noopener">Partager sur WhatsApp</a><a href="https://www.facebook.com/sharer/sharer.php?u={urllib.parse.quote(url)}" target="_blank" rel="noopener">Partager sur Facebook</a><a href="https://www.tiktok.com/@xibaarfoot" target="_blank" rel="noopener" style="background:#010101">Nous suivre sur TikTok</a></div>
<h2>À lire aussi</h2><ul class="more">{''.join(more)}</ul>
<a class="back" href="../">← Toute l'actu du foot sénégalais</a></main>
<script>{{let c=null;try{{c=localStorage.getItem("xf_consent")}}catch(e){{}}if(c==="yes"){{window.dataLayer=window.dataLayer||[];window.gtag=function(){{dataLayer.push(arguments)}};gtag("js",new Date());gtag("config","G-DK4P33PS21");const s=document.createElement("script");s.async=true;s.src="https://www.googletagmanager.com/gtag/js?id=G-DK4P33PS21";document.head.appendChild(s)}}</script>
</body></html>"""



def prono_home(sc):
    """Encart « Pronos de la journée » en haut de l'accueil : 3 affiches en vitrine (le choc, le plus sûr, le plus indécis) et un gros bouton."""
    try:
        proba = l1_proba(sc)
    except Exception:
        return ""
    up = [m for m in sc.get("matches") or [] if not m.get("score") and (m["home"], m["away"]) in proba]
    if not up:
        return ""
    jn = lambda m: int(re.search(r"J(\d+)", m["comp"]).group(1)) if re.search(r"J(\d+)", m["comp"]) else 0
    j = min(jn(m) for m in up)
    ms = sorted((m for m in up if jn(m) == j), key=lambda m: m["date"])
    st = _pr_stats(sc)
    rk = lambda c: st["pos"].get(c, (99, 0))[0]
    choc = min(ms, key=lambda m: rk(m["home"]) + rk(m["away"]))
    sur = max((m for m in ms if m is not choc), key=lambda m: max(proba[(m["home"], m["away"])]), default=None)
    piege = min((m for m in ms if m is not choc and m is not sur), key=lambda m: max(proba[(m["home"], m["away"])]), default=None)
    rows = ""
    for lab, m in (("Le choc", choc), ("Le plus sûr", sur), ("Le piège", piege)):
        if not m:
            continue
        pk = notre_prono(proba[(m["home"], m["away"])])
        rows += (f'<span class="hpr"><span class="hpm"><small>{lab}</small>{e(m["home"])} – {e(m["away"])}</span>'
                 f'<b class="hpk p{pk.lower()}">{pk}</b></span>')
    d = dt.datetime.fromisoformat(ms[0]["date"])
    css = ("<style>.hp{display:block;background:#13201a;color:#fff;border-radius:18px;padding:16px;margin:14px 0 6px;text-decoration:none;position:relative;overflow:hidden}"
           ".hp::before{content:'';position:absolute;left:0;right:0;top:0;height:5px;background:linear-gradient(90deg,#00853f 33.3%,#fdef42 33.3% 66.6%,#e31b23 66.6%)}"
           ".hp .hpk0{display:block;font:800 11px/1.2 Inter,sans-serif;letter-spacing:.08em;text-transform:uppercase;color:#fdef42;margin-top:2px}"
           ".hp .hpt{display:block;font:800 22px/1.15 'Inter Tight',Inter,sans-serif;margin:6px 0 10px}"
           ".hpr{display:flex;align-items:center;gap:10px;background:#ffffff12;border-radius:12px;padding:8px 8px 8px 12px;margin-top:6px}"
           ".hpm{flex:1;min-width:0;font-weight:700;font-size:14.5px;line-height:1.3}.hpm small{display:block;font:800 10px/1.2 Inter,sans-serif;letter-spacing:.06em;text-transform:uppercase;color:#9fb5a8}"
           ".hpk{flex:none;min-width:44px;height:40px;padding:0 6px;box-sizing:border-box;border-radius:10px;background:#fdef42;color:#13201a;display:flex;align-items:center;justify-content:center;font:800 20px 'Inter Tight',Inter,sans-serif}"
           ".hp .hpb{display:block;text-align:center;background:#fdef42;color:#13201a;font:800 15px Inter,sans-serif;border-radius:12px;padding:12px;margin-top:12px}"
           ".hp:hover .hpb{background:#fff4a3}</style>")
    return (f'{css}<a class="hp" href="pronostics.html"><span class="hpk0">🎯 Pronostics Ligue 1 · {ordj(j)}</span>'
            f'<span class="hpt">Nos {len(ms)} pronos de la journée sont en ligne</span>{rows}'
            f'<span class="hpb">Voir tous nos pronos ›</span></a>')


def buzz_block(store, une=None, une_src=0):
    """Bloc unique « Ça buzz » : article maison + sujets repris par plusieurs médias (12 dernières heures) + gros titre, sans doublon."""
    a = une_maison()
    a = a if a and est_buzz(a) else None
    lead = buzz_lead(a) if a else ""
    try:
        import trends
        tr = trends.detect(list(store), NOW)
        with open(os.path.join(DATA, "trends.json"), "w", encoding="utf-8") as f:
            json.dump([{k: v for k, v in t.items() if k != "items"} | {"titles": [i["title"] for i in t["items"]], "urls": [i["url"] for i in t["items"]]}
                       for t in tr], f, ensure_ascii=False, indent=0)
        return trends.block(trends.distinct(tr, a, une, une_src), e, lead)
    except Exception as ex:
        print("   buzz :", ex)
        return f'<section class="buzz"><h2>🔥 Ça buzz</h2>{lead}</section>' if lead else ""


def buzz_lead(a):
    vz = visuel(a).replace('<span class="vz-k">🔥 Ça buzz</span>', "")
    return (f'<style>{VZ_CSS}</style>' if vz else "") + (f'<a class="bz-l{"" if vz else " nv"}" href="articles/{a["slug"]}.html">{vz}<span class="bzk">L\'article XibaarFoot</span>'
                                                         f'<strong>{e(a["title"])}</strong><em>Lire l\'article →</em></a>')


def accroche(t, n=95):
    """Une seule phrase courte pour l'accueil : la question du chapô si elle existe, sinon le début."""
    ph = [p.strip() for p in re.split(r"(?<=[.!?…])\s+", t or "") if p.strip()]
    for p in [p for p in reversed(ph) if p.endswith("?")] + ph[:1]:
        if len(p) <= n:
            return p
    return (t[:n].rsplit(" ", 1)[0].rstrip(" ,;:") + "…") if len(t or "") > n else (t or "")


def est_buzz(a):
    return norm(a.get("kicker", "")).strip().startswith("ca buzz")


def visuel(a, up=""):
    """Affiche illustrée d'un article « buzz » : une scène de stade + le chiffre clé en grand (jamais un pavé de texte).
    Si une illustration du joueur existe (static/lion-<nom>.webp), c'est elle qui est affichée."""
    if not est_buzz(a):
        return ""
    t = norm(a["title"] + " " + a.get("chapo", ""))
    pic = next((f"lion-{pslug(p)}" for p in a.get("players", [])[:1] if os.path.exists(os.path.join(ROOT, "static", f"lion-{pslug(p)}.webp"))), "")
    if not pic:
        sc = next((k for k, w in (("coach", r"\bcoach|entraineur|limoge|selectionneur|banc"), ("but", r"\bbuts?\b|buteur|double|triple|marque"), ("mercato", r"mercato|transfert|offre|signe|\bpret\b|recrue|millions"),
                                 ("joie", r"victoire|qualif|sacre|titre|champion|trophee|bat\b|renverse")) if re.search(w, norm(a["title"]))), None)
        pic = "scenes/" + (sc or ("but" if re.search(r"\bbuts?\b|buteur", t) else "match"))
        if not os.path.exists(os.path.join(ROOT, "static", pic + ".webp")):   # scène retirée : carte sans image
            return ""
    m = re.search(r"(\d+)\s+(buts?|passes|matchs|titres|victoires|points)\b", a["title"] + " " + a.get("chapo", ""), re.I) or re.search(r"(\d+(?:[.,]\d+)?)\s*(M€|M\s?€|millions?|milliards?)", a["title"])
    big = f'<span class="vz-n"><b>{e(m.group(1))}</b><i>{e(m.group(2))}</i></span>' if m else ""
    return (f'<div class="vz{" vz-p" if pic.startswith("lion-") else ""}"><picture><source srcset="{up}{pic}.webp?v=2" type="image/webp"><img src="{up}{pic}.jpg?v=2" alt="{e(a["title"])} (illustration)" width="1200" height="675"></picture>'
            f'<span class="vz-k">🔥 Ça buzz</span>{big}</div>')


VZ_CSS = (".vz{position:relative;overflow:hidden;aspect-ratio:16/10;background:#07301c}.vz picture,.vz img{display:block;width:100%;height:100%;object-fit:cover;object-position:72% 50%}.vz-p{aspect-ratio:4/3.6}.vz-p img{object-position:50% 15%}"
          ".vz-k{position:absolute;top:14px;left:14px;background:#fdef42;color:#00592a;font:800 13px/1 Inter,sans-serif;letter-spacing:.04em;text-transform:uppercase;padding:8px 11px;border-radius:9px}"
          ".vz-n{position:absolute;left:18px;bottom:14px;color:#fff;text-shadow:0 3px 18px #000a;display:flex;flex-direction:column}.vz-n b,.ptr .vz-n b{font:800 clamp(96px,27vw,150px)/.82 'Barlow Condensed','Inter Tight',Inter,sans-serif;color:#fdef42;letter-spacing:-.03em}"
          ".vz-n i{font:800 clamp(26px,7vw,40px)/1 'Barlow Condensed','Inter Tight',Inter,sans-serif;text-transform:uppercase;letter-spacing:.02em;margin-top:8px}")


def une_maison():
    """Dernier article maison de moins de 14 jours, à mettre en avant sur l'accueil."""
    arts = sorted((a for a in articles_load() if not a.get("hors_une")), key=lambda a: a["date"], reverse=True)
    try:
        return arts[0] if arts and dt.datetime.fromisoformat(arts[0]["date"]) >= NOW - dt.timedelta(days=14) else None
    except Exception:
        return None


def portrait_block():
    """Encadré « Portrait de la semaine » en haut de l'accueil. Les articles « Ça buzz » vont dans le bloc du même nom."""
    a = une_maison()
    if not a or est_buzz(a):
        return ""
    u = f"articles/{a['slug']}.html"
    img = a.get("img")
    lab = "Portrait de la semaine" if a.get("kicker", "").lower().startswith("portrait") else "À la une · XibaarFoot"
    pic = (f'<picture><source srcset="articles/{img}.webp" type="image/webp"><img src="articles/{img}.jpg" alt="{e(a.get("img_alt", a["title"]))}" loading="lazy"></picture>'
           if img and not a.get("card_noimg") else "")
    st = " · ".join(f"{v} {k}" for v, k in a.get("stats", [])[:2])
    wide = " ptr-w" if pic and img_wide(img) else ""       # visuel paysage (texte dans l'image) : affiché en entier, jamais recadré
    return (f'<a class="ptr{wide}" href="{u}">{pic}<div class="ptr-t"><span class="ptr-k">⭐ {lab}</span><b>{e(a["title"])}</b>'
            f'<span class="ptr-c">{e(accroche(a.get("chapo", "")))}</span>{f"<span class=ptr-s>{e(st)}</span>" if st else ""}<span class="ptr-go">En savoir plus →</span></div></a>')


def img_wide(img):
    """Vrai si l'image d'article est en paysage (16:9) : elle porte souvent un titre, il ne faut pas la recadrer."""
    try:
        from PIL import Image
        with Image.open(os.path.join(ROOT, "static", "articles", img + ".jpg")) as im:
            return im.width / im.height > 1.4
    except Exception:
        return False


def article_pages(players=()):
    out = {}
    for a in articles_load():
        try:
            out[a["slug"]] = article_page(a, players)
        except Exception as ex:
            print("   article", a.get("slug"), ex)
    return out


def articles_into_store(store):
    """Les articles maison apparaissent dans le fil, comme les autres sources."""
    pub = {f"{SITE}articles/{a['slug']}.html" for a in articles_load()}
    store[:] = [n for n in store if n.get("src") != "XIBAARFOOT" or n["url"] in pub]
    cats = {f"{SITE}articles/{a['slug']}.html": a.get("cat") for a in articles_load()}
    for n in store:                                        # la rubrique choisie dans articles.json prime sur le tri automatique
        if cats.get(n["url"]):
            n["cat"] = cats[n["url"]]
    have = {n["url"] for n in store}
    for a in articles_load():
        u = f"{SITE}articles/{a['slug']}.html"
        if u not in have:
            store.append({"url": u, "title": a["title"], "src": "XIBAARFOOT", "cat": a.get("cat", "Ligue 1 & foot local"),
                          "date": a["date"], "seen": a["date"], "sum": a.get("chapo", "")[:220]})
    store.sort(key=lambda n: n["date"], reverse=True)
    return store


LION_GEN = os.path.join(DATA, "lioncards")   # cartes graphiques automatiques (quand pas d'illustration)


def lion_img(name):
    """Illustration fournie à la main (static/lion-<nom>.webp + .jpg), sinon carte graphique automatique."""
    sl = re.sub(r"[^a-z0-9]+", "-", norm(name)).strip("-")
    if os.path.exists(os.path.join(ROOT, "static", f"lion-{sl}.webp")) or os.path.exists(os.path.join(LION_GEN, f"lion-{sl}.webp")):
        return f"lion-{sl}"
    return ""


def lion_gen_card(l, kind):
    """Carte sans visage : initiales, nom, club, buts. Dessinée une fois puis gardée dans data/lioncards/."""
    sl = re.sub(r"[^a-z0-9]+", "-", norm(l["n"])).strip("-")
    if os.path.exists(os.path.join(ROOT, "static", f"lion-{sl}.webp")) or os.path.exists(os.path.join(LION_GEN, f"lion-{sl}.webp")):
        return
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return
    F = lambda w, n: ImageFont.truetype(os.path.join(ROBOT, "fonts", w), n)
    W = 900
    G, Y, R, DK = (0, 89, 42), (253, 239, 66), (227, 27, 35), (19, 32, 26)
    im = Image.new("RGB", (W, W), G)
    d = ImageDraw.Draw(im)
    for i, c in enumerate(((0, 133, 63), Y, R)):
        d.rectangle((i * W // 3, 0, (i + 1) * W // 3, 16), fill=c)
    d.ellipse((W / 2 - 290, 90, W / 2 + 290, 670), fill=(4, 99, 50))
    words = [w for w in re.split(r"[\s-]+", l["n"]) if w]
    ini = (words[0][0] + (words[-1][0] if len(words) > 1 else "")).upper()
    fb = F("InterDisplay-Black.otf", 300)
    d.text((W / 2, 370), ini, font=fb, fill=Y, anchor="mm")
    # motif discret : rayures diagonales en bas (le nom et le club sont affichés par la page par-dessus)
    for k in range(-W, W, 60):
        d.line((k, W, k + 300, W - 300), fill=(3, 80, 38), width=14)
    os.makedirs(LION_GEN, exist_ok=True)
    im.save(os.path.join(LION_GEN, f"lion-{sl}.webp"), quality=85)
    im.save(os.path.join(LION_GEN, f"lion-{sl}.jpg"), quality=85)


CLUB_LEAGUE = {
    "RC Lens": "Ligue 1, France", "AS Monaco": "Ligue 1, France", "Lyon": "Ligue 1, France", "OGC Nice": "Ligue 1, France",
    "Lorient": "Ligue 1, France", "Aston Villa": "Premier League, Angleterre", "Crystal Palace": "Premier League, Angleterre",
    "Manchester City": "Premier League, Angleterre", "Sunderland": "Premier League, Angleterre", "Brentford": "Premier League, Angleterre",
    "Watford": "Championship, Angleterre", "Juventus": "Serie A, Italie", "Lazio": "Serie A, Italie",
    "Villarreal": "LaLiga, Espagne", "Rayo Vallecano": "LaLiga, Espagne", "Bayern Munich": "Bundesliga, Allemagne",
    "Nuremberg": "2. Bundesliga, Allemagne", "Galatasaray": "Süper Lig, Turquie", "Anderlecht": "Pro League, Belgique",
    "PAOK": "Super League, Grèce", "Étoile rouge de Belgrade": "SuperLiga, Serbie", "Al-Nassr": "Saudi Pro League, Arabie saoudite",
    "Al-Hilal": "Saudi Pro League, Arabie saoudite", "Al-Ittihad": "Saudi Pro League, Arabie saoudite", "Al-Shabab": "Saudi Pro League, Arabie saoudite",
}


def lion_league(l, kind):
    """« Ligue 1, France » : division et pays du club actuel."""
    if kind == "loc":
        return l.get("lg") or "Ligue 1, Sénégal"
    if l.get("lg"):
        return l["lg"]
    if l.get("c") in CLUB_LEAGUE:
        return CLUB_LEAGUE[l["c"]]
    club = norm(l.get("c", ""))
    for t, (lg, cty) in (l.get("leagues") or {}).items():
        nt = norm(t)
        if club and (nt in club or club in nt or club.replace("rc ", "") in nt):
            return ", ".join(x for x in [lg, cty] if x)
    return ""


def lion_card(l, kind):
    """Carte compacte : vignette, nom, club et chiffre clé ; tout le reste est sur la page du Lion."""
    first, _, last = l["n"].partition(" ")
    im = lion_img(l["n"])
    if kind == "eu":
        g = l.get("goals") or 0
        key = f"{GOAL_WORD[min(g, 5)].capitalize()} · {g} buts" if g >= 2 else ""
        tag, cls, href = "Lion de la semaine", "lion", f"lions/{e(lion_slug(lion_week_start().date().isoformat(), l))}.html"
    else:
        st = l.get("stats") or []
        key = f"{st[0][0]} {st[0][1]}" if st else ""
        tag, cls, href = "Lion local · Ligue 1", "lion loc", f"lions/{e(lion_slug(lion_week_start().date().isoformat(), l))}.html"
    thumb = (f'<picture class="th"><source srcset="{im}.webp" type="image/webp"><img src="{im}.jpg" alt="" loading="lazy"></picture>' if im
             else f'<span class="th" aria-hidden="true">{e(l.get("goals") or first[:1])}</span>')
    meta = " · ".join(x for x in [l.get("c", ""), lion_league(l, kind)] if x)
    return (f'<a class="{cls}" href="{href}">{thumb}<span class="lw"><span class="tg">{tag}</span>'
            f'<b>{e(l["n"])}</b><span class="cl">{e(meta)}</span>'
            + (f'<span class="kk">{e(key)}</span>' if key else "")
            + '</span><span class="ar" aria-hidden="true">›</span></a>')



# ---------------------------------------------------------------- rendu
def e(s):
    return html.escape(str(s), quote=True)


def js(o):
    return json.dumps(o, ensure_ascii=False).replace("</", "<\\/")


CATS = ["Tout", "Lions", "Sénégalais d'Europe", "Ligue 1 & foot local", "Mercato",
        "Jeunes", "Féminin", "Beach soccer", "CAF & Afrique", "CAN 2027"]


def render(store, sc=None, ldw=(None, None)):
    manual = load(os.path.join(ROBOT, "manual.json"), {})
    sc = sc or {"matches": [], "table": []}
    shown = [n for n in store if dt.datetime.fromisoformat(n["date"]) >= NOW - dt.timedelta(days=SHOW_DAYS)][:PAGE_ITEMS]
    news, days = [], []
    for n in shown:
        d = dt.datetime.fromisoformat(n["date"])
        lab = day_label(d)
        if lab not in days:
            days.append(lab)
        t = "" if n.get("notime") else d.strftime("%H:%M")
        news.append([lab, t, n["title"], n["src"], n["cat"], n["url"], n["date"][:16], n.get("sum", "")])

    # scores : à venir (jusqu'à 3 h après le coup d'envoi) et résultats des 8 derniers jours
    rows, aff = [], None
    auto = sc.get("matches", [])
    manual_m = [m for m in manual.get("matches", []) if not (auto and m["comp"].startswith("Ligue 1 SN"))]
    for m in sorted(auto + manual_m, key=lambda m: m["date"]):
        d = dt.datetime.fromisoformat(m["date"]).replace(tzinfo=dt.timezone.utc)
        if m.get("status") == "scheduled" and d > NOW + dt.timedelta(days=8):
            continue
        live = m.get("status") not in (None, "", "scheduled", "completed", "finished", "postponed", "cancelled") \
            or (not m.get("status") and False)
        played = bool(m.get("score")) and not live
        if played and d < NOW - dt.timedelta(days=3):
            continue
        if not played and not live and d < NOW - dt.timedelta(hours=3):
            continue
        when = (f"{JCOURT[d.weekday()]} {d.day} {MOIS[d.month - 1]} · {d:%H:%M}" if not played
                else f"{d.day} {MOIS[d.month - 1]}")
        if live:
            when = "EN DIRECT"
        rows.append((not played, d, m, when))
        if not played:
            rank = {r[0]: i for i, r in enumerate(sc.get("table", []))}
            weight = -1000 if m.get("affiche") else rank.get(m["home"], 20) + rank.get(m["away"], 20)
            if aff is None or weight < aff[2]:
                aff = (m, when, weight)
    # ordre : résultats des dernières 48 h, puis matchs à venir, puis résultats plus anciens
    def order(r):
        upcoming, d = r[0], r[1]
        if r[3] == "EN DIRECT":
            return (-1, 0)
        if not upcoming and d >= NOW - dt.timedelta(hours=48):
            return (0, -d.timestamp())
        return (1, d.timestamp()) if upcoming else (2, -d.timestamp())
    rows.sort(key=order)
    proba = l1_proba(sc)

    def tile(m, w):
        sc_ = [x.strip() for x in (m.get("score") or "").split("–")] if m.get("score") else ["", ""]
        if len(sc_) != 2:
            sc_ = ["", ""]
        win = (sc_[0] > sc_[1]) - (sc_[0] < sc_[1]) if sc_[0].isdigit() and sc_[1].isdigit() and int(sc_[0]) != int(sc_[1]) else 0
        if sc_[0].isdigit() and sc_[1].isdigit():
            win = (int(sc_[0]) > int(sc_[1])) - (int(sc_[0]) < int(sc_[1]))
        comp = m["comp"].replace("Ligue 1 SN · ", "Ligue 1 · ")
        pr = None   # estimations : seulement sur la page Calendrier, pas dans le bandeau de l'accueil
        if pr:
            sc_ = [f"{pr[0]} %", f"{pr[2]} %"]
        return (f'<div class="m{" lv" if w == "EN DIRECT" else ""}{" hp" if pr else ""}" data-h="{e(m["home"])}" data-a="{e(m["away"])}" data-d="{e(m["date"])}"><div class="c"><span>{e(comp)}</span>'
                + (f'<span class="live">{e(w)}</span>' if w == "EN DIRECT" else f'<span>{e(w)}</span>') + '</div>'
                f'<div class="r{" w" if win > 0 else ""}"><span>{e(m["home"])}</span><b>{e(sc_[0])}</b></div>'
                f'<div class="r{" w" if win < 0 else ""}"><span>{e(m["away"])}</span><b>{e(sc_[1])}</b></div>'
                + (f'<div class="pn">Nul {pr[1]} % · estimation XibaarFoot</div>' if pr else "") + '</div>')
    scores = "".join(tile(m, w) for _, _, m, w in rows)
    if proba:
        scores = '<a class="m mall" href="pronostics.html"><span>🎯 Pronostics</span><span>Notre prono pour chaque match</span><b>Voir nos pronos →</b></a>' + scores
    if sc.get("matches"):
        scores += '<a class="m mall" href="ligue1.html"><span>Programme complet</span><span>Résultats · Classement · Buteurs</span><b>Voir la Ligue 1 →</b></a>'
    affiche = (f'<p class="af">{e(aff[0]["comp"])} · {e(aff[1])}</p><div class="teams"><b>{e(aff[0]["home"])}</b>'
               f'<span class="vs">VS</span><b>{e(aff[0]["away"])}</b></div>') if aff else ""
    trows = sc.get("table") or [r + [""] for r in manual.get("table", [])]
    table = "".join(f'<tr><td>{i + 1}. <a class="clk" href="clubs/{pslug(r[0])}.html">{e(r[0])}</a></td><td>{r[1]}</td><td>{r[2]}</td></tr>' for i, r in enumerate(trows))
    jmax = max((r[1] for r in trows), default=0)
    table_title = (f"Après la {jmax}e journée · source Score.sn" if sc.get("table")
                   else manual.get("table_title", ""))

    euro = [n for n in shown if n["cat"] == "Sénégalais d'Europe"][:4]
    lions = "".join(
        f'<a class="eun" href="{e(n["url"])}" target="_blank" rel="noopener"><div class="lm">{e(n["title"])}</div>'
        f'<div class="meta"><span class="src">{e(n["src"])}</span><span>{e(day_label(dt.datetime.fromisoformat(n["date"])))}</span></div></a>'
        for n in euro) or '<p class="note">Pas de nouvelles cette semaine.</p>'

    # "hors_accueil" dans articles.json : absent de l'accueil, visible seulement dans sa rubrique
    hors = [f"{SITE}articles/{a['slug']}.html" for a in articles_load() if a.get("hors_accueil")]
    feed, day = "", ""
    for i, (d, t, h, s, c, u, *rest) in enumerate([n for n in news if n[5] not in hors][:30]):
        sm = rest[1] if len(rest) > 1 else ""
        if d != day:
            day = d
            feed += f'<h2 class="day">{e(d)}</h2>'
        feed += (f'<article class="item"><time>{e(t) if t else "·"}</time><div><h3><a href="{e(u)}" target="_blank" '
                 f'rel="noopener">{e(h)}</a></h3><div class="meta"><span class="src">{e(s)}</span>'
                 f'<span class="tag">{e(c)}</span></div></div></article>')

    upd = f"mis à jour {JCOURT[NOW.weekday()].lower()} {NOW.day} {MOIS[NOW.month - 1]} à {NOW:%H:%M}"
    srcs = sorted({n["src"] for n in shown}, key=lambda s: -sum(1 for n in shown if n["src"] == s))
    cats = "".join(f'<button type="button" data-c="{e(c)}" aria-pressed="{"true" if c == "Tout" else "false"}">{e(c)}</button>'
                   for c in CATS)
    fl = f'data-c="{e("Ligue 1 & foot local")}"'
    i = cats.find(fl)
    if i >= 0:                             # bouton « Pronos L1 » juste après la rubrique Ligue 1 & foot local
        j = cats.find("</button>", i) + len("</button>")
        cats = cats[:j] + '<a href="pronostics.html" style="flex:none;height:40px;padding:0 16px;border-radius:20px;background:#fdef42;color:#13201a;font:800 15px/40px Inter,sans-serif;text-decoration:none;white-space:nowrap">🎯 Pronos L1</a>' + cats[j:]
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Organization", "@id": SITE + "#org", "name": "XibaarFoot", "url": SITE, "logo": SITE + "og.png",
         "description": "Média en ligne consacré au football sénégalais : Lions, Ligue 1 sénégalaise, joueurs sénégalais à l'étranger.",
         "sameAs": ["https://www.instagram.com/xibaarfoot/", "https://www.tiktok.com/@xibaarfoot"]},
        {"@type": "WebSite", "@id": SITE + "#site", "name": "XibaarFoot", "url": SITE, "inLanguage": "fr", "publisher": {"@id": SITE + "#org"},
         "description": "Agrégateur d'actualité du football sénégalais : Lions, Ligue 1 sénégalaise, Sénégalais d'Europe, mercato."},
        {"@type": "CollectionPage", "name": "Le fil du foot sénégalais", "url": SITE, "inLanguage": "fr",
         "isPartOf": {"@id": SITE + "#site"}, "dateModified": NOW.isoformat(),
         "mainEntity": {"@type": "ItemList", "itemListElement": [
             {"@type": "ListItem", "position": i + 1, "url": n[5], "name": n[2]} for i, n in enumerate(news[:20])]}}]}
    data = {"CATS": CATS, "HORS": hors, "NEWS": news, "PLAYERS": [{**p, "c": p["c"] or ("" if p["n"] in CLUB_DISTRUST else CLUBS.get(p["n"], ""))} for p in PLAYERS_DIR], "LIONS": [], "CLUBS": CLUBS_DIR, "L1LEAD": (sc.get("table") or [[""]])[0][0], "LLOC": lion_card(ldw[1], "loc") if ldw and ldw[1] else "", "DAYS": days, "COUNT": upd, "UPD": NOW.isoformat()}
    cdays = max(0, (dt.date(2027, 6, 19) - NOW.date()).days)

    page = open(os.path.join(ROBOT, "template.html"), encoding="utf-8").read()
    une, nsrc = headline(store)
    eu, loc = ldw
    cards = (lion_card(eu, "eu") if eu else "") + (lion_card(loc, "loc") if loc else "")
    lds = {"LDS_M": "", "LDS_D": ""}
    if cards:
        lds = {"LDS_M": f'<section class="lds lds-m" aria-label="Les Lions de la semaine"><div class="lrow">{cards}</div></section>',
               "LDS_D": f'<section class="box lds lds-d" aria-label="Les Lions de la semaine"><h2>Les Lions de la semaine</h2>{cards}</section>'}
    # vendredi, samedi, dimanche : l'affiche du week-end remplace les Lions de la semaine
    week_aff = ""
    if NOW.weekday() >= 4:
        mon = (NOW + dt.timedelta(days=7 - NOW.weekday())).replace(hour=23, minute=59)
        rank = {r[0]: i + 1 for i, r in enumerate(sc.get("table") or [])}
        cand = [m for m in sc.get("matches") or [] if not m.get("score")
                and NOW - dt.timedelta(hours=2) <= dt.datetime.fromisoformat(m["date"]).replace(tzinfo=dt.timezone.utc) <= mon]
        if cand:
            m = min(cand, key=lambda m: (0 if m.get("affiche") else 1, rank.get(m["home"], 20) + rank.get(m["away"], 20)))
            d = dt.datetime.fromisoformat(m["date"])
            pr = None   # pas d'estimations sur l'accueil (seulement page Calendrier)
            jn = re.search(r"J(\d+)", m["comp"])
            rk = lambda t: f'<small>{rank[t]}{"er" if rank[t] == 1 else "e"} · {next(r[2] for r in sc["table"] if r[0] == t)} pts</small>' if t in rank else ""
            bar = (f'<div class="wpb"><span style="flex:{max(pr[0], 14)}">{pr[0]} %</span><span style="flex:{max(pr[1], 14)}">Nul {pr[1]} %</span>'
                   f'<span style="flex:{max(pr[2], 14)}">{pr[2]} %</span></div>') if pr else ""
            week_aff = (f'<a class="waff" href="ligue1.html{"#j" + jn.group(1) if jn else ""}"><span class="wk">L\'affiche du week-end · Ligue 1</span>'
                        f'<span class="wt"><span class="wh"><b>{e(m["home"])}</b>{rk(m["home"])}</span><span class="wv">VS</span>'
                        f'<span class="wh wa2"><b>{e(m["away"])}</b>{rk(m["away"])}</span></span>'
                        f'<span class="wd">{JOURS[d.weekday()]} {d.day} {MOIS_LONG[d.month - 1]} · {d:%H:%M}{" · " + ordj(int(jn.group(1))) if jn else ""}</span>{bar}'
                        f'<span class="wg">Programme de la journée ›</span></a>')
    if week_aff:
        lds = {"LDS_M": f'<section class="lds lds-m" aria-label="L\'affiche du week-end">{week_aff}</section>',
               "LDS_D": f'<section class="lds lds-d" aria-label="L\'affiche du week-end">{week_aff}</section>'}
        affiche = ""
    sdir = os.path.join(ROOT, "static")
    banners = sorted(f[:-5] for f in os.listdir(sdir) if re.fullmatch(r"banner(-\d+)?\.webp", f)
                     and os.path.exists(os.path.join(sdir, f[:-5] + "-m.webp")))
    rep = {**lds, "PORTRAIT": portrait_block(), "BUZZ": buzz_block(store, une, nsrc), "PRONO": "", "BANNERS": json.dumps(banners or ["banner"]), "SITE": SITE, "JSONLD": js(ld), "CATS": cats, "SCORES": scores, "LIONS": lions, "FEED": feed,
           "COUNT": e(f"{len(news)} articles · {upd}"), "AFFICHE": affiche, "CDAYS": cdays, "TABLE": table,
           "TABLE_TITLE": e(table_title), "SOURCES": e(", ".join(srcs)), "DATA": js(data),
           "HIDE_SCORES": "" if scores else "hidden", "HIDE_AFFICHE": "" if affiche else "hidden", "SPONSOR": sponsor_html()}
    for k, v in rep.items():
        page = page.replace(f"%%{k}%%", str(v))
    assert "%%" not in page, "placeholder restant"
    return page, len(news)


CLUBS = {}
CLUBS_DIR = []   # [{n, l, u, a}] pour la recherche (rempli dans main)
CLUB_DISTRUST = {"Amara Diouf", "Mbaye Diagne", "Alfred Gomis"}   # fiches Wikidata périmées
PLAYERS_DIR = [
    {"n": "Nicolas Jackson", "c": "Aston Villa", "p": "", "a": ["jackson"]},
    {"n": "Sadio Mané", "c": "Al-Nassr", "p": "", "a": ["mane", "sadio"]},
    {"n": "Ismaïla Sarr", "c": "Crystal Palace", "p": "", "a": ["ismaila", "isma"]},
    {"n": "Iliman Ndiaye", "c": "Manchester City", "p": "", "a": ["iliman"]},
    {"n": "Kalidou Koulibaly", "c": "Al-Hilal", "p": "", "a": ["koulibaly", "kalidou"]},
    {"n": "Édouard Mendy", "c": "Al-Ahli", "p": "", "a": ["edouard mendy", "edou"]},
    {"n": "Idrissa Gana Gueye", "c": "Al-Diriyah", "p": "", "a": ["gana", "idrissa gueye"]},
    {"n": "Pape Matar Sarr", "c": "Juventus", "p": "", "a": ["pape matar"]},
    {"n": "Lamine Camara", "c": "AS Monaco", "p": "", "a": ["lamine camara"]},
    {"n": "Habib Diarra", "c": "Sunderland", "p": "", "a": ["habib diarra"]},
    {"n": "Krépin Diatta", "c": "Watford", "p": "", "a": ["diatta", "krepin"]},
    {"n": "Abdou Diallo", "c": "Abha", "p": "", "a": ["abdou diallo"]},
    {"n": "Moussa Niakhaté", "c": "Lyon", "p": "", "a": ["niakhate"]},
    {"n": "Formose Mendy", "c": "Lorient", "p": "", "a": ["formose"]},
    {"n": "Antoine Mendy", "c": "OGC Nice", "p": "", "a": ["antoine mendy"]},
    {"n": "El Hadji Malick Diouf", "c": "Brentford", "p": "", "a": ["malick diouf", "el hadji malick"]},
    {"n": "Ismail Jakobs", "c": "Galatasaray", "p": "", "a": ["jakobs"]},
    {"n": "Moussa Ndiaye", "c": "Anderlecht", "p": "", "a": ["moussa ndiaye"]},
    {"n": "Abdoulaye Seck", "c": "Al-Faisaly", "p": "", "a": ["abdoulaye seck"]},
    {"n": "Mory Diaw", "c": "Al-Shabab", "p": "", "a": ["mory diaw"]},
    {"n": "Yehvann Diouf", "c": "OGC Nice", "p": "", "a": ["yehvann"]},
    {"n": "Seny Dieng", "c": "", "p": "", "a": ["seny dieng"]},
    {"n": "Pape Gueye", "c": "Villarreal", "p": "", "a": ["pape alassane", "pape gueye"]},
    {"n": "Pathé Ciss", "c": "Rayo Vallecano", "p": "", "a": ["pathe ciss"]},
    {"n": "Nampalys Mendy", "c": "FC Metz", "p": "", "a": ["nampalys"]},
    {"n": "Cheikhou Kouyaté", "c": "Staff des Lions", "p": "", "a": ["kouyate", "cheikhou"]},
    {"n": "Dion Lopy", "c": "Al-Ittihad", "p": "", "a": ["lopy"]},
    {"n": "Boulaye Dia", "c": "Rennes", "p": "", "a": ["boulaye"]},
    {"n": "Habib Diallo", "c": "Le Mans", "p": "", "a": ["habib diallo"]},
    {"n": "Bamba Dieng", "c": "Étoile rouge de Belgrade", "p": "", "a": ["bamba dieng"]},
    {"n": "Chérif Ndiaye", "c": "PAOK", "p": "", "a": ["cherif ndiaye"]},
    {"n": "Abdallah Sima", "c": "RC Lens", "p": "", "a": ["sima"]},
    {"n": "Assane Diao", "c": "Como", "p": "", "a": ["diao"]},
    {"n": "Amara Diouf", "c": "", "p": "", "a": ["amara diouf"]},
    {"n": "Mamadou Sarr", "c": "Real Sociedad", "p": "", "a": ["mamadou sarr"]},
    {"n": "Pathé Mboup", "c": "Stade Brestois", "p": "", "a": ["mboup"]},
    {"n": "Paul Mendy", "c": "Cagliari", "p": "", "a": ["paul mendy"]},
    {"n": "Tidiam Gomis", "c": "RB Leipzig", "p": "", "a": ["gomis"]},
    {"n": "Bara Sapoko Ndiaye", "c": "Bayern Munich", "p": "", "a": ["sapoko"]},
    {"n": "Lamine Sy", "c": "AJ Auxerre", "p": "", "a": ["lamine sy"]},
    {"n": "Adama Boiro", "c": "West Ham", "p": "", "a": ["boiro"]},
    {"n": "Abdou Aziz Ndiaye", "c": "Midtjylland", "p": "", "a": ["aziz ndiaye"]},
    {"n": "Ibrahim Mbaye", "c": "Aston Villa", "p": "", "a": ["ibrahim mbaye"]},
    {"n": "Nobel Mendy", "c": "Hull City", "p": "", "a": ["nobel"]},
    {"n": "Massiré Sylla", "c": "", "p": "", "a": ["massire"]},
    {"n": "Ibrahima Ba", "c": "Sporting CP", "p": "", "a": ["ibrahima ba"]},
    {"n": "Mbaye Diagne", "c": "", "p": "", "a": ["mbaye diagne"]},
    {"n": "Pape Abdou Cissé", "c": "", "p": "", "a": ["pape abdou cisse"]},
    {"n": "Alfred Gomis", "c": "", "p": "", "a": ["alfred gomis"]},
    {"n": "Mikayil Faye", "c": "Nuremberg", "p": "", "a": ["mikayil"]},
    {"n": "Pape Moussa Fall", "c": "FC Metz", "p": "", "a": ["pape moussa fall", "moussa fall"]},
    {"n": "Sidy Barhama Ndiaye", "c": "", "p": "", "a": ["barhama"]},
    {"n": "Pape Daouda Diong", "c": "", "p": "", "a": ["diong"]},
]


def search_index(store):
    out = []
    for n in store:
        d = dt.datetime.fromisoformat(n["date"])
        out.append([day_label(d), "" if n.get("notime") else d.strftime("%H:%M"), n["title"], n["src"], n["cat"], n["url"], n["date"][:16]])
    return out


# ---------------------------------------------------------------- clubs actuels (Wikidata)
CLUB_TTL_H = 24


def short_club(name):
    s = re.sub(r"(?i)\b(football club|club de f[uú]tbol|futbol kul[uü]b[uü]|sporting club|f\.?c\.?|s\.?c\.?|s\.?f\.?c\.?|a\.?f\.?c\.?|calcio|s\.?p\.?a\.?)\b\.?", "", name)
    s = re.sub(r"\s{2,}", " ", s).strip(" .-")
    return {"Stade rennais": "Stade Rennais", "Olympique lyonnais": "Lyon", "Betis Balompié": "Real Betis"}.get(s, s) or name


def club_lookup(offline):
    """Club actuel de chaque joueur d'après Wikidata (prêts compris), rafraîchi une fois par jour."""
    path = os.path.join(DATA, "clubs.json")
    try:
        cache = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    fresh = cache.get("ts") and NOW - dt.datetime.fromisoformat(cache["ts"]) < dt.timedelta(hours=CLUB_TTL_H)
    if offline or fresh:
        return cache.get("clubs", {})
    names = " ".join('"%s"@fr "%s"@en' % (p["n"], p["n"]) for p in PLAYERS_DIR)
    alias = " ".join('"%s"@fr' % a for p in PLAYERS_DIR for a in [p["n"].replace("Idrissa Gana Gueye", "Idrissa Gueye")])
    q = """SELECT ?name ?teamLabel ?start WHERE {
  VALUES ?name { %s %s }
  { ?p rdfs:label ?name } UNION { ?p skos:altLabel ?name }
  ?p wdt:P27 wd:Q1041 ; wdt:P106 wd:Q937857 ; p:P54 ?st .
  ?st ps:P54 ?team . FILTER NOT EXISTS { ?st pq:P582 ?end }
  OPTIONAL { ?st pq:P580 ?start }
  FILTER NOT EXISTS { ?team wdt:P31/wdt:P279* wd:Q6979593 }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "fr,en". }
}""" % (names, alias)
    url = "https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(q)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA + " xibaarfoot.live", "Accept": "application/sparql-results+json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            rows = json.load(r)["results"]["bindings"]
    except Exception as ex:
        print("   clubs Wikidata :", ex)
        return cache.get("clubs", {})
    best = {}
    for b in rows:
        nm = b["name"]["value"].replace("Idrissa Gueye", "Idrissa Gana Gueye")
        team = b["teamLabel"]["value"]
        if re.match(r"Q\d+$", team) or re.search(r"(?i)s[ée]n[ée]gal|national|olympique du s", team):
            continue
        start = b.get("start", {}).get("value", "")
        if not start:          # passage sans date : souvent un ancien club jamais clôturé, on l'ignore
            continue
        if nm not in best or start > best[nm][1]:
            best[nm] = (short_club(team), start)
    clubs = {k: v[0] for k, v in best.items()}
    if clubs:
        cache = {"ts": NOW.isoformat(), "clubs": clubs, "since": {k: v[1][:10] for k, v in best.items()}}
        os.makedirs(DATA, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=0)
    return clubs or cache.get("clubs", {})


def merge_clubs(wd):
    """Club affiché : la liste des joueurs (vérifiée à la main) fait foi. Wikidata ne la remplace que pour
    un transfert de la saison en cours (date d'arrivée depuis le 1er juillet), car il garde souvent d'anciens clubs."""
    try:
        since = json.load(open(os.path.join(DATA, "clubs.json"), encoding="utf-8")).get("since", {})
    except (OSError, ValueError):
        since = {}
    season = f"{NOW.year if NOW.month >= 7 else NOW.year - 1}-07-01"
    out = {}
    for p in PLAYERS_DIR:
        n, w = p["n"], wd.get(p["n"])
        recent = w and since.get(n, "") >= season
        out[n] = w if (recent or (w and not p["c"] and since.get(n))) else p["c"]
    return {k: v for k, v in out.items() if v}


# ---------------------------------------------------------------- actus par joueur (Google Actualités)
PN_PER_RUN = 8      # joueurs interrogés à chaque passage (rotation : ~1 h pour faire le tour)
PN_KEEP = 25


def player_news(offline):
    """Pour chaque joueur de l'annuaire, ses derniers articles trouvés sur Google Actualités."""
    path = os.path.join(DATA, "players_news.json")
    try:
        pn = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        pn = {}
    if not offline:
        todo = sorted(PLAYERS_DIR, key=lambda p: pn.get(p["n"], {}).get("ts", ""))[:PN_PER_RUN]
        for p in todo:
            q = urllib.parse.quote(f'"{p["n"]}"')
            url = f"https://news.google.com/rss/search?q={q}&hl=fr&gl=FR&ceid=FR:fr"
            entry = pn.setdefault(p["n"], {"items": []})
            entry["ts"] = NOW.isoformat()
            try:
                raw = fetch(url)
            except Exception:
                continue
            seen = {i[3] for i in entry["items"]}
            for title, link, d in parse_feed(raw):
                if not d or link in seen:
                    continue
                src = ""
                m = re.match(r"(.*\S)\s+-\s+([^-]{2,40})$", title)
                if m:
                    title, src = m.group(1), m.group(2).strip()
                entry["items"].append([d.isoformat(), title, src.upper() or "WEB", link])
    cutoff = NOW - dt.timedelta(days=KEEP_DAYS)
    for e in pn.values():
        e["items"] = sorted((i for i in e["items"] if dt.datetime.fromisoformat(i[0]) >= cutoff),
                            key=lambda i: i[0], reverse=True)[:PN_KEEP]
    os.makedirs(DATA, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(pn, f, ensure_ascii=False, separators=(",", ":"))
    out = {}
    for name, e in pn.items():
        rows = []
        for d, title, src, url in e["items"]:
            d = dt.datetime.fromisoformat(d)
            rows.append([day_label(d), d.strftime("%H:%M"), title, src, "Sur le web", url, d.isoformat()[:16]])
        if rows:
            out[name] = rows
    return out


# ---------------------------------------------------------------- messages WhatsApp prêts à copier
WA_BLOCKS = []
WA_PAGE = "wa-x7k2q9.html"          # page privée (non listée, noindex)
CAT_EMOJI = {"Lions": "🦁", "Sénégalais d'Europe": "🌍", "Ligue 1 & foot local": "🇸🇳", "Mercato": "🔁",
             "Jeunes": "🌱", "Féminin": "👩", "Beach soccer": "🏖️", "CAF & Afrique": "🌍"}
CAT_W = {"Lions": 5, "Sénégalais d'Europe": 4, "Mercato": 4, "Ligue 1 & foot local": 3, "Jeunes": 2,
         "Beach soccer": 2, "Féminin": 2, "CAF & Afrique": 1}
GOAL_RE = re.compile(r"(?i)buteur|marque|doubl[ée]|tripl[ée]|quintupl|pass(e|eur) d[ée]cisi|d[ée]cisif|but ")


def _last_journee(sc):
    js = [int(m_.group(1)) for m in (sc or {}).get("matches", []) if m.get("score")
          for m_ in [re.search(r"J(\d+)", m.get("comp", ""))] if m_]
    return max(js) if js else 0


def evening_block(now_d, store, sc):
    """Format du soir selon le jour, pour varier les publications."""
    wd = now_d.weekday()
    if wd == 0:
        return lions_block(now_d)
    j = _last_journee(sc)
    jt = f"après la {ordj(j)}" if j else ""
    if wd == 1:
        tab = (sc or {}).get("table") or []
        if len(tab) >= 6:
            lines = [f"{i + 1}. {r[0]} · {r[2]} pts" for i, r in enumerate(tab[:8])]
            return ("🌙 Le classement", "Mardi soir (21 h – 22 h)",
                    f"🌙 *Le classement de la Ligue 1* {jt} 🇸🇳\n\n" + "\n".join(lines) + "\n\n👉 Tout le fil : xibaarfoot.live")
    if wd == 2:
        scor = (sc or {}).get("scorers") or []
        if len(scor) >= 5:
            lines = [f"{1 + sum(1 for x in scor if x[2] > r[2])}. {r[0]} ({r[1]}) · {r[2]} but{'s' if r[2] > 1 else ''}" for r in scor[:8]]
            return ("🌙 Les buteurs", "Mercredi soir (21 h – 22 h)",
                    f"🌙 *Les meilleurs buteurs de la Ligue 1* {jt} 🇸🇳\n\n" + "\n".join(lines) + "\n\n👉 Tout le fil : xibaarfoot.live")
    if wd in (3, 4):
        cat = "Sénégalais d'Europe" if wd == 3 else "Mercato"
        pool = [n for n in store if n["cat"] == cat and dt.datetime.fromisoformat(n["date"]) >= now_d - dt.timedelta(days=3)
                and len(n["title"]) <= 110]
        if wd == 4:     # vrais transferts seulement (pas la politique FIFA/CAF rangée en « Mercato »)
            pool = [n for n in pool if re.search(r"(?i)transf|signe|signature|rejoint|recrue|prêt|contrat|départ|arriv|piste|offre|mercato|prolong", n["title"])
                    and not re.search(r"(?i)fifa|caf |pr[ée]siden|[ée]lection|campagne", n["title"])]
        names = lambda t: {norm(x) for x in re.findall(r"[A-ZÉÈ][\wéèëïô'-]+ [A-ZÉÈ][\wéèëïô'-]+", t)}
        pick, used, nused = [], set(), set()
        for n in sorted(pool, key=lambda n: buzz(n["title"]) + (2 if GOAL_RE.search(n["title"]) else 0), reverse=True):
            ks = entities(n["title"]) - set(COUNTRIES)
            nm = names(n["title"])
            if (ks & used) or (nm & nused) or any(is_dup(o["title"], n["title"]) for o in pick):
                continue
            used |= ks
            nused |= nm
            pick.append(n)
            if len(pick) == 4:
                break
        if len(pick) >= 3:
            em, name = ("🌍", "Nos Lions en Europe") if wd == 3 else ("🔁", "Mercato")
            lines = "\n".join(f"{em} {n['title']}" for n in pick)
            return (f"🌙 {name}", "Soir (21 h – 22 h)", f"🌙 *{name}* 🇸🇳\n\n{lines}\n\n👉 Tout le fil : xibaarfoot.live")
    return None


def lions_block(now_d):
    """Post du lundi soir : Lion de la semaine (Europe) et Lion local."""
    l = load(os.path.join(DATA, "lions.json"), {})
    if l.get("week") != now_d.date().isoformat():
        return None
    eu, loc = l.get("europe") or {}, l.get("local") or {}
    lines = []
    if eu.get("n"):
        lines.append(f"🦁 {eu['n']} ({eu.get('c', '')}), Lion de la semaine".replace(" ()", ""))
        hs = [h["t"] for h in eu.get("heads") or [] if len(h["t"]) >= 40] or ([eu["title"]] if eu.get("title") else [])
        if hs:
            lines.append("🦁 " + min(hs, key=len))
    if loc.get("n"):
        lines.append(f"🇸🇳 {loc['n']} ({loc.get('c', '')}), Lion local de la semaine".replace(" ()", ""))
        st = [f"{v} {k}" for v, k in (loc.get("stats") or [])[1:]][::-1]
        if st:
            t = ", ".join(st)
            lines.append("🇸🇳 " + t[:1].upper() + t[1:])
    if len(lines) < 2:
        return None
    return ("🌙 Les Lions de la semaine", "À publier le lundi soir (21 h – 22 h)",
            "🌙 *Les Lions de la semaine* 🇸🇳\n\n" + "\n".join(lines) + "\n\n👉 Tout le fil : xibaarfoot.live")


def wa_page(store, sc):
    now_d = NOW
    recent = [n for n in store if dt.datetime.fromisoformat(n["date"]) >= now_d - dt.timedelta(hours=20)]
    # popularité d'un sujet = nb de médias différents qui en parlent
    srcs = {}
    for n in recent:
        for k in entities(n["title"]) - set(COUNTRIES):
            srcs.setdefault(k, set()).add(n["src"])
    def score(n):
        pop = max([len(srcs.get(k, ())) for k in entities(n["title"])] or [1])
        return pop * 2 + CAT_W.get(n["cat"], 1) + buzz(n["title"])
    top, used = [], set()
    for n in sorted(recent, key=score, reverse=True):
        ks = entities(n["title"]) - set(COUNTRIES)
        if ks & used or len(n["title"]) > 120:
            continue
        used |= ks
        top.append(n)
        if len(top) == 5:
            break
    jour = f"{JOURS[now_d.weekday()].lower()} {now_d.day} {MOIS[now_d.month - 1]}"
    blocks = []
    if top:
        lines = "\n".join(f"{CAT_EMOJI.get(n['cat'], '⚽')} {n['title']}" for n in top)
        blocks.append(("☀️ Le réveil", "À publier le matin (8 h – 9 h)",
                       f"☀️ *Le réveil XibaarFoot* · {jour}\n\n{lines}\n\n👉 Tout le fil : xibaarfoot.live"))
    une, nsrc = headline(store)
    if une:
        blocks.append(("🔥 À la une", "À publier en milieu de journée (13 h – 14 h)",
                       f"🔥 *À LA UNE*\n\n{une['title']}\n\n📰 {nsrc} médias en parlent\n👉 xibaarfoot.live"))
    res = []
    for m in sorted((sc or {}).get("matches", []), key=lambda m: m["date"]):
        d = dt.datetime.fromisoformat(m["date"]).replace(tzinfo=dt.timezone.utc)
        # seulement les matchs du jour (heure de Dakar = UTC) : ceux de la veille ont déjà eu leur post
        if m.get("score") and m.get("status") in ("completed", "finished", None, "") and d.date() == now_d.date() and d <= now_d:
            res.append(f"• {m['home']} {m['score']} {m['away']}")
    goals, gused = [], set()
    for n in recent:
        ks = entities(n["title"]) - set(COUNTRIES)
        if n["cat"] == "Sénégalais d'Europe" and GOAL_RE.search(n["title"]) and not ks & gused and len(n["title"]) <= 110:
            gused |= ks
            goals.append(n)
        if len(goals) == 4:
            break
    if res or goals:
        txt = "🌙 *Les résultats du jour* 🇸🇳\n"
        if res:
            txt += "\n🏆 *Ligue 1 sénégalaise*\n" + "\n".join(res) + "\n"
        if goals:
            txt += "\n🌍 *Nos Lions en Europe*\n" + "\n".join(f"⚽ {n['title']}" for n in goals) + "\n"
        txt += "\n👉 xibaarfoot.live"
        blocks.append(("🌙 Les résultats", "À publier le soir (21 h – 22 h)", txt))
    elif evening_block(now_d, store, sc):
        # soirs sans match : un format différent chaque jour (lundi Lions, mardi classement, mercredi buteurs,
        # jeudi Lions d'Europe, vendredi mercato) ; à défaut, « Le point du soir »
        blocks.append(evening_block(now_d, store, sc))
    else:
        # jour sans match : « Le point du soir », seulement des articles parus depuis la fin de matinée (pas de redite du réveil)
        cut = now_d.replace(hour=10, minute=0, second=0, microsecond=0)
        if now_d < cut:
            cut -= dt.timedelta(days=1)
        ev, eused = [], set()
        for n in sorted((n for n in recent if dt.datetime.fromisoformat(n["date"]) >= cut and (not une or n["title"] != une["title"])), key=score, reverse=True):
            ks = entities(n["title"]) - set(COUNTRIES)
            if ks & eused or len(n["title"]) > 120:
                continue
            eused |= ks
            ev.append(n)
            if len(ev) == 4:
                break
        if len(ev) >= 2:
            lines = "\n".join(f"{CAT_EMOJI.get(n['cat'], '⚽')} {n['title']}" for n in ev)
            blocks.append(("🌙 Le point du soir", "À publier le soir (21 h – 22 h), les jours sans match",
                           f"🌙 *Le point du soir* 🇸🇳\n\n{lines}\n\n👉 Tout le fil : xibaarfoot.live"))
    flash = [n for n in store if n["cat"] == "Lions" and dt.datetime.fromisoformat(n["date"]) >= now_d - dt.timedelta(hours=3)][:1]
    if flash:
        blocks.append(("⚡ Flash Lions", "Seulement si c'est une grosse info (liste, blessure, sélectionneur…)",
                       f"⚡ *FLASH LIONS*\n\n{flash[0]['title']}\n\n👉 xibaarfoot.live"))
    global WA_BLOCKS
    WA_BLOCKS = blocks
    cards = "".join(
        f'<section><h2>{e(t)}</h2><p class="when">{e(w)}</p><pre id="m{i}">{e(x.replace(chr(8203), ""))}</pre>'
        f'<button onclick="cp({i},this)">Copier</button></section>' for i, (t, w, x) in enumerate(blocks))
    return f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>Messages WhatsApp · XibaarFoot</title>
<style>body{{margin:0;background:#f3f5ef;font:16px/1.45 -apple-system,Inter,sans-serif;color:#13201a}}header{{background:#00592a;color:#fff;padding:16px}}
header b{{font-size:20px}}header small{{display:block;opacity:.8;margin-top:4px}}main{{padding:12px;max-width:640px;margin:auto}}
section{{background:#fff;border-radius:14px;padding:14px;margin:12px 0;box-shadow:0 1px 3px #0001}}h2{{margin:0;font-size:18px}}.when{{margin:2px 0 10px;color:#5d6b62;font-size:14px}}
pre{{white-space:pre-wrap;font:15px/1.45 -apple-system,Inter,sans-serif;background:#e7f6ec;border-radius:10px;padding:12px;margin:0 0 10px}}
button{{width:100%;border:0;border-radius:22px;background:#25d366;color:#fff;font:700 16px Inter,sans-serif;padding:12px;cursor:pointer}}button.ok{{background:#00592a}}
.empty{{color:#5d6b62}}</style></head><body><header><b>Messages WhatsApp du jour</b><small>Mis à jour automatiquement · {NOW:%d/%m à %H:%M} (Dakar)</small></header>
<main>{cards or '<p class="empty">Pas encore assez d’actu aujourd’hui, reviens un peu plus tard.</p>'}
<p class="empty">Copie un message, ouvre la chaîne XibaarFoot dans WhatsApp, colle et envoie. 2 à 3 messages par jour suffisent.</p></main>
<script>function cp(i,b){{const t=document.getElementById("m"+i).innerText;(navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject()).then(()=>{{b.textContent="Copié ✓";b.className="ok";setTimeout(()=>{{b.textContent="Copier";b.className=""}},2000)}}).catch(()=>{{const r=document.createRange();r.selectNodeContents(document.getElementById("m"+i));getSelection().removeAllRanges();getSelection().addRange(r);b.textContent="Texte sélectionné : Copier"}})}}</script>
</body></html>"""


NEWS_CSS = (".dl{font:800 13px Inter,sans-serif;letter-spacing:.06em;text-transform:uppercase;color:#00853f;margin:22px 0 6px}"
            ".nl{list-style:none;margin:0;padding:0;background:#fff;border-radius:14px;box-shadow:0 1px 2px #0000000d}"
            ".nl li{display:grid;grid-template-columns:44px 1fr;gap:10px;padding:12px 14px;border-top:1px solid #eef0ec}.nl li:first-child{border-top:0}"
            ".nl time{font-weight:700;color:#4b5a52;font-size:13px;padding-top:2px;font-variant-numeric:tabular-nums}"
            ".nl a{color:#13201a;text-decoration:none;font-weight:600;line-height:1.35}.nl a:hover{text-decoration:underline;text-decoration-color:#00853f}"
            ".nl small{display:block;margin-top:3px;font-size:12px;font-weight:700;color:#00853f;text-transform:uppercase;letter-spacing:.03em}")


def news_list(items):
    """Articles groupés par jour (titre, heure, source)."""
    out, day = "", None
    for n in items:
        d = dt.datetime.fromisoformat(n["date"])
        lab = day_label(d)
        if lab != day:
            out += ("</ul>" if day else "") + f'<h2 class="dl">{e(lab)}</h2><ul class="nl">'
            day = lab
        t = "" if n.get("notime") else d.strftime("%H:%M")
        out += (f'<li><time>{e(t) or "·"}</time><div><a href="{e(n["url"])}" target="_blank" rel="noopener">{e(n["title"])}</a>'
                f'<small>{e(n["src"])}</small></div></li>')
    return (out + "</ul>") if day else '<p>Pas d&#39;article pour le moment.</p>'


def cat_items(store, cat):
    return [n for n in store if n["cat"] == cat and dt.datetime.fromisoformat(n["date"]) >= NOW - dt.timedelta(days=SHOW_DAYS)]


def europe_page(store):
    items = cat_items(store, "Sénégalais d'Europe")
    desc = "Toute l'actu des footballeurs sénégalais qui jouent en Europe : buts, matchs, transferts, mise à jour automatiquement."
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sénégalais d'Europe : l'actu des Lions expatriés | XibaarFoot</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{SITE}senegalais-europe.html"><link rel="icon" href="mark.svg">
<meta property="og:title" content="Sénégalais d'Europe | XibaarFoot"><meta property="og:description" content="{e(desc)}"><meta property="og:image" content="{SITE}og.png">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Inter+Tight:wght@800&display=swap" rel="stylesheet">
<style>body{{margin:0;background:#f4f5f1;color:#13201a;font:15px/1.5 Inter,system-ui,sans-serif}}a{{color:#00592a}}
header{{background:#00592a;padding:14px 16px 16px}}header .lg{{color:#fff;text-decoration:none;font:800 24px 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em}}header .lg span{{color:#fdef42}}
header p{{margin:10px 0 0;color:#cfe8d6;font:800 11px Inter,sans-serif;letter-spacing:.1em;text-transform:uppercase}}header h1{{margin:2px 0 0;color:#fff;font:800 28px/1.1 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em}}
.in{{max-width:760px;margin:0 auto}}main{{max-width:760px;margin:0 auto;padding:0 16px 40px}}{NEWS_CSS}
.note{{font-size:13px;color:#4b5a52;margin-top:22px}}.back{{display:inline-block;margin-top:12px;font-weight:700}}</style></head>
<body><header><div class="in"><a class="lg" href="./">Xibaar<span>Foot</span></a><p>{len(items)} articles · 14 derniers jours</p><h1>Sénégalais d'Europe</h1></div></header>
<main>{news_list(items)}<p class="note">Articles repris des médias sportifs, mise à jour automatique toutes les 10 minutes.</p><a class="back" href="./">← Toute l'actu du foot sénégalais</a></main>
<script>{{let c=null;try{{c=localStorage.getItem("xf_consent")}}catch(e){{}}if(c==="yes"){{window.dataLayer=window.dataLayer||[];window.gtag=function(){{dataLayer.push(arguments)}};gtag("js",new Date());gtag("config","G-DK4P33PS21");const s=document.createElement("script");s.async=true;s.src="https://www.googletagmanager.com/gtag/js?id=G-DK4P33PS21";document.head.appendChild(s)}}}}</script>
</body></html>"""



# ---------------------------------------------------------------- estimations 1 N 2 (Ligue 1 sénégalaise)
# Saison 2025-2026 (classement final, 30 matchs) : point de départ du modèle. [buts pour, buts contre]
PRIOR_SEASON = {"Teungueth FC": (21, 6), "AJEL Rufisque": (27, 19), "Génération Foot": (37, 22), "US Gorée": (29, 14),
                "Wallydaan": (29, 24), "US Ouakam": (23, 16), "Jaraaf": (21, 16), "Casa Sports": (29, 20), "AS Pikine": (22, 19),
                "Stade de Mbour": (18, 21), "HLM Dakar": (18, 26), "Dakar Sacré-Cœur": (24, 37), "Guédiawaye FC": (29, 34),
                "Linguère": (22, 36)}
PRIOR_GAMES = 30
PRIOR_PROMOTED = (0.85, 1.15)   # promus (Diambars, Essamaye) : un peu sous la moyenne
K_PRIOR = 6.0      # la saison passée « vaut » 6 matchs : elle compte beaucoup en début de saison, peu ensuite
K_VENUE = 8.0      # lissage domicile / extérieur vers le niveau global de l'équipe
HALF_LIFE = 45.0   # forme récente : un match d'il y a 45 jours compte moitié moins
DC_RHO = -0.05     # correction Dixon-Coles des petits scores (0-0, 1-0, 0-1, 1-1)


def _team_ratings(sc):
    import math
    played = []
    for m in sc.get("matches") or []:
        x = [t.strip() for t in (m.get("score") or "").split("–")]
        if len(x) == 2 and x[0].isdigit() and x[1].isdigit():
            d = dt.datetime.fromisoformat(m["date"]).replace(tzinfo=dt.timezone.utc)
            w = 0.5 ** (max((NOW - d).total_seconds() / 86400, 0) / HALF_LIFE)
            played.append((m["home"], m["away"], int(x[0]), int(x[1]), w))
    teams = {r[0] for r in sc.get("table") or []} | {p[0] for p in played} | {p[1] for p in played}
    if not teams:
        return None
    prev_mu = sum(v[0] for v in PRIOR_SEASON.values()) / (len(PRIOR_SEASON) * PRIOR_GAMES)
    sw = sum(p[4] for p in played)
    cur_h = sum(p[2] * p[4] for p in played) / sw if sw else prev_mu * 1.1
    cur_a = sum(p[3] * p[4] for p in played) / sw if sw else prev_mu * 0.9
    # moyennes de la ligue (domicile / extérieur), lissées vers la saison passée
    mh = (cur_h * sw + prev_mu * 1.1 * 10) / (sw + 10)
    ma = (cur_a * sw + prev_mu * 0.9 * 10) / (sw + 10)
    mu = (mh + ma) / 2
    prior = {}
    for t in teams:
        if t in PRIOR_SEASON:
            gf, ga = PRIOR_SEASON[t]
            prior[t] = ((gf / PRIOR_GAMES) / prev_mu, (ga / PRIOR_GAMES) / prev_mu)
        else:
            prior[t] = PRIOR_PROMOTED
    # global : buts pondérés vs buts attendus selon le lieu
    acc = {t: {"gf": 0.0, "ef": 0.0, "ga": 0.0, "ea": 0.0, "H": [0.0, 0.0, 0.0, 0.0], "A": [0.0, 0.0, 0.0, 0.0]} for t in teams}
    for h, a, gh, ga_, w in played:
        acc[h]["gf"] += w * gh; acc[h]["ef"] += w * mh; acc[h]["ga"] += w * ga_; acc[h]["ea"] += w * ma
        acc[a]["gf"] += w * ga_; acc[a]["ef"] += w * ma; acc[a]["ga"] += w * gh; acc[a]["ea"] += w * mh
        H, A = acc[h]["H"], acc[a]["A"]
        H[0] += w * gh; H[1] += w * mh; H[2] += w * ga_; H[3] += w * ma
        A[0] += w * ga_; A[1] += w * ma; A[2] += w * gh; A[3] += w * mh
    R = {}
    for t in teams:
        r, (pa, pd) = acc[t], prior[t]
        att = (r["gf"] + K_PRIOR * pa * mu) / (r["ef"] + K_PRIOR * mu)
        dfn = (r["ga"] + K_PRIOR * pd * mu) / (r["ea"] + K_PRIOR * mu)
        H, A = r["H"], r["A"]
        R[t] = {"att_h": (H[0] + K_VENUE * att * mh) / (H[1] + K_VENUE * mh), "def_h": (H[2] + K_VENUE * dfn * ma) / (H[3] + K_VENUE * ma),
                "att_a": (A[0] + K_VENUE * att * ma) / (A[1] + K_VENUE * ma), "def_a": (A[2] + K_VENUE * dfn * mh) / (A[3] + K_VENUE * mh)}
    return R, mh, ma


def match_probs(R, mh, ma, h, a):
    import math
    rh, ra = R.get(h), R.get(a)
    if not rh or not ra:
        return None
    cl = lambda x: min(max(x, 0.55), 1.8)
    lh = mh * cl(rh["att_h"]) * cl(ra["def_a"])
    la = ma * cl(ra["att_a"]) * cl(rh["def_h"])
    pois = lambda l, k: math.exp(-l) * l ** k / math.factorial(k)

    def tau(i, j):
        if i == 0 and j == 0: return 1 - lh * la * DC_RHO
        if i == 0 and j == 1: return 1 + lh * DC_RHO
        if i == 1 and j == 0: return 1 + la * DC_RHO
        if i == 1 and j == 1: return 1 - DC_RHO
        return 1.0
    p1 = pn = p2 = 0.0
    for i in range(11):
        for j in range(11):
            q = pois(lh, i) * pois(la, j) * tau(i, j)
            if i > j: p1 += q
            elif i == j: pn += q
            else: p2 += q
    tot = p1 + pn + p2
    v = [round(100 * p1 / tot), round(100 * pn / tot)]
    v.append(100 - v[0] - v[1])
    return v


def l1_proba(sc):
    """Poisson + Dixon-Coles : saison passée comme point de départ, forme récente, domicile/extérieur. Gratuit et automatique."""
    rt = _team_ratings(sc)
    if not rt:
        return {}
    R, mh, ma = rt
    out = {}
    for m in sc.get("matches") or []:
        if not m.get("score"):
            v = match_probs(R, mh, ma, m["home"], m["away"])
            if v:
                out[(m["home"], m["away"])] = v
    return out


RELEG = 2        # Ligue 1 sénégalaise : 16 clubs, les 2 derniers descendent


def _lambdas(R, mh, ma, h, a):
    rh, ra = R.get(h), R.get(a)
    if not rh or not ra:
        return None
    cl = lambda x: min(max(x, 0.55), 1.8)
    return mh * cl(rh["att_h"]) * cl(ra["def_a"]), ma * cl(ra["att_a"]) * cl(rh["def_h"])


def l1_projections(sc, n=10000):
    """Fin de saison simulée n fois (Monte-Carlo sur le modèle Poisson) : % titre, podium, relégation, points attendus.
    Graine fixée par l'état du classement : les chiffres ne bougent que quand un résultat tombe."""
    import math
    import random
    table = sc.get("table") or []
    rt = _team_ratings(sc)
    if len(table) < 6 or not rt:
        return None
    R, mh, ma = rt
    teams = [r[0] for r in table]
    pts0 = {r[0]: r[2] for r in table}
    gd0 = {r[0]: (r[3] if isinstance(r[3], int) else 0) for r in table}
    played = {(m["home"], m["away"]) for m in sc.get("matches") or [] if _goals_of(m)}
    rest = [(h, a) for h in teams for a in teams if h != a and (h, a) not in played]
    if not rest:
        return None
    lam = []
    for h, a in rest:
        l = _lambdas(R, mh, ma, h, a)
        if l:
            lam.append((h, a, math.exp(-l[0]), math.exp(-l[1])))
    rnd = random.Random(json.dumps(table, ensure_ascii=False))

    def pois(el):
        k, p = 0, rnd.random()
        while p > el:
            k += 1
            p *= rnd.random()
        return k
    nt = len(teams)
    cnt = {t: {"t": 0, "p": 0, "r": 0, "pts": 0} for t in teams}
    for _ in range(n):
        P, G = dict(pts0), dict(gd0)
        for h, a, eh, ea in lam:
            x, y = pois(eh), pois(ea)
            if x > y:
                P[h] += 3
            elif x < y:
                P[a] += 3
            else:
                P[h] += 1; P[a] += 1
            G[h] += x - y; G[a] += y - x
        order = sorted(teams, key=lambda t: (-P[t], -G[t], rnd.random()))
        for i, t in enumerate(order):
            c = cnt[t]
            c["pts"] += P[t]
            if i == 0: c["t"] += 1
            if i < 3: c["p"] += 1
            if i >= nt - RELEG: c["r"] += 1
    pc = lambda v: round(100 * v / n, 1)
    rows = [{"club": t, "pts": pts0[t], "j": next(r[1] for r in table if r[0] == t), "xpts": round(cnt[t]["pts"] / n),
             "titre": pc(cnt[t]["t"]), "podium": pc(cnt[t]["p"]), "releg": pc(cnt[t]["r"])} for t in teams]
    rows.sort(key=lambda r: (-r["xpts"], -r["titre"], -r["podium"], r["releg"]))
    return {"rows": rows, "n": n, "left": len(rest), "total": nt * (nt - 1)}


def last_complete_journee(sc):
    """Dernière journée de Ligue 1 terminée : tous ses matchs joués, ou presque tous et le dernier date de plus de 24 h (match reporté)."""
    days = {}
    for m in sc.get("matches") or []:
        jm = re.search(r"J(\d+)", m.get("comp", ""))
        if jm:
            days.setdefault(int(jm.group(1)), []).append(m)
    best = None
    for j, ms in days.items():
        done = [m for m in ms if _goals_of(m)]
        last = max(dt.datetime.fromisoformat(m["date"]).replace(tzinfo=dt.timezone.utc) for m in ms)
        if len(done) == len(ms) or (len(done) >= 0.75 * len(ms) and NOW - last > dt.timedelta(hours=24)):
            best = max(best or 0, j)
    return best


def journee_exploits(sc, j, pred=None):
    """Matchs de la journée j dont le résultat avait le moins de chances selon notre estimation d'avant-match (25 % ou moins)."""
    pred = pred if pred is not None else load(os.path.join(DATA, "predictions.json"), {})
    out = []
    for m in sc.get("matches") or []:
        jm = re.search(r"J(\d+)", m.get("comp", ""))
        g = _goals_of(m)
        v = pred.get(f'{m["date"]}|{m["home"]}|{m["away"]}') or {}
        if not jm or int(jm.group(1)) != j or not g or len(v.get("p") or []) != 3:
            continue
        r = 0 if g[0] > g[1] else (1 if g[0] == g[1] else 2)
        out.append({"m": m, "g": g, "r": r, "p": v["p"][r], "pp": v["p"]})
    out.sort(key=lambda x: x["p"])
    return [x for x in out if x["p"] <= 25]


def exploit_txt(x, short=False):
    m, g, r, p, pp = x["m"], x["g"], x["r"], x["p"], x["pp"]
    h, a = m["home"], m["away"]
    score = f"{h} {g[0]}-{g[1]} {a}"
    if r == 1:
        fav, oth = (h, a) if pp[0] >= pp[2] else (a, h)
        if short:
            return f"{oth} accroche {fav} ({g[0]}-{g[1]}), un nul qu'on ne voyait qu'à {p} %"
        return f"{fav} était donné gagnant à {max(pp[0], pp[2])} %, mais {oth} a tenu bon : {score}. Ce nul, notre modèle ne le voyait qu'à {p} %."
    w, l = (h, a) if r == 0 else (a, h)
    if short:
        return f"{w} bat {l} avec seulement {p} % de chances au départ"
    return f"{w} n'avait que {p} % de chances de battre {l}… et l'a fait : {score}."


def proj_snapshot(pj):
    return {r["club"]: [r["titre"], r["releg"]] for r in pj["rows"]}


def proj_baseline(sc, st=None):
    """Dernière photo des projections prise AVANT la dernière journée terminée : (journée, {club: [titre, relégation]})."""
    st = st if st is not None else load(os.path.join(DATA, "projections_auto.json"), {})
    jc = last_complete_journee(sc) or 0
    ks = [int(k) for k in (st.get("hist") or {}) if int(k) < jc]
    return (max(ks), st["hist"][str(max(ks))]) if ks else (None, None)


def proj_moves(pj, prev, mini=3):
    """Plus gros changements depuis la photo précédente : [(club, "titre"|"releg", avant, après)]."""
    out = []
    for r in pj["rows"]:
        b = (prev or {}).get(r["club"])
        if not b:
            continue
        for k, i in (("titre", 0), ("releg", 1)):
            if abs(r[k] - b[i]) >= mini:
                out.append((r["club"], k, b[i], r[k]))
    out.sort(key=lambda x: -abs(x[3] - x[2]))
    seen, res = set(), []
    for x in out:
        if x[0] not in seen:
            seen.add(x[0]); res.append(x)
    return res


PROJ_STATE = os.path.join(DATA, "projections_auto.json")   # journées déjà publiées + publications réseaux en attente
PROJ_CARDS = os.path.join(DATA, "projcards")                # visuels générés (copiés dans _site/social_special/)


def buzz_clubs(sc):
    return [r[0] for r in (sc or {}).get("table") or []] + [c["n"] for c in CLUBS_DIR or []]


def _daytime(t):
    """Publication entre 8 h et 22 h (heure de Dakar = UTC)."""
    if t.hour < 8:
        return t.replace(hour=8, minute=30)
    if t.hour >= 22:
        return (t + dt.timedelta(days=1)).replace(hour=8, minute=30)
    return t


def auto_projections(sc):
    """Après chaque journée terminée : carrousel, story et reel « Qui sera champion ? », programmés pour Facebook / Instagram."""
    import shutil as sh
    st = load(PROJ_STATE, {"done": [], "posts": []})
    j = last_complete_journee(sc)
    if j and j > max(st["done"] or [0]) and sh.which("ffmpeg"):
        pj = l1_projections(sc)
        if pj:
            sys.path.insert(0, ROBOT)
            import projections_visuels as pv
            os.makedirs(PROJ_CARDS, exist_ok=True)
            for f in os.listdir(PROJ_CARDS):       # on ne garde que les deux dernières journées
                mj = re.match(r"projections-j(\d+)-", f)
                if mj and int(mj.group(1)) < j - 1:
                    os.remove(os.path.join(PROJ_CARDS, f))
            ks = [int(k) for k in st.get("hist", {}) if int(k) < j]
            jp = max(ks) if ks else None
            prev = st["hist"][str(jp)] if jp else None
            ex = (journee_exploits(sc, j) or [None])[0]
            files = pv.render(pj, j, PROJ_CARDS, pct_txt, RELEG, prev=prev, jprev=jp, moves=proj_moves(pj, prev) if prev else None,
                              exploit=(exploit_txt(ex), ex["p"]) if ex else None)
            url = SITE + "ligue1-projections.html"
            ig, fb, com = pv.captions(pj, j, url, pct_txt, exploit=exploit_txt(ex, True) if ex else None)
            st.setdefault("hist", {})[str(j)] = proj_snapshot(pj)
            slug = f"projections-j{j}"
            t1 = _daytime((NOW + dt.timedelta(minutes=20)).replace(second=0, microsecond=0))
            t2 = _daytime(t1 + dt.timedelta(hours=3))
            if t2.date() > t1.date():
                t2 = t2.replace(hour=12, minute=30)
            st["posts"] = [p for p in st["posts"] if p["not_before"] >= (NOW - dt.timedelta(days=7)).isoformat()]
            st["posts"] += [
                {"id": f"{slug}-carrousel", "not_before": t1.isoformat(), "wait_url": url,
                 "carousel": [{"image": "social_special/" + os.path.basename(f)} for f in files if re.search(r"-\d\d\.jpg$", f)],
                 "story": f"social_special/{slug}-story.jpg", "ig": ig, "fb": fb, "first_comment": com},
                {"id": f"{slug}-reel", "not_before": t2.isoformat(), "wait_url": url, "reel": f"social_special/{slug}-reel.mp4", "ig": ig}][
                :2 if any(f.endswith(".mp4") for f in files) else 1]
            st["done"] = sorted(set(st["done"]) | {j})
            with open(PROJ_STATE, "w", encoding="utf-8") as f:
                json.dump(st, f, ensure_ascii=False, indent=1)
            print(f"   projections : visuels de la J{j} prêts ({len(files)} fichiers), réseaux à partir de {t1:%d/%m %H:%M}")
    if os.path.isdir(PROJ_CARDS):
        os.makedirs(os.path.join(OUT, "social_special"), exist_ok=True)
        for f in os.listdir(PROJ_CARDS):
            sh.copy(os.path.join(PROJ_CARDS, f), os.path.join(OUT, "social_special", f))


def sur100(v):
    r = round(v)
    return "moins d'1 fois sur 100" if v > 0 and r == 0 else f"{r} fois sur 100"


def pct_txt(v):
    if v >= 99.95:
        return "100 %"
    if v <= 0:
        return "0 %"
    if v < 1:
        return "< 1 %"
    return f"{round(v)} %"


def track_predictions(sc, proba):
    """Garde la dernière estimation avant le coup d'envoi, puis compare au résultat : data/predictions.json."""
    path = os.path.join(DATA, "predictions.json")
    st = load(path, {})
    for m in sc.get("matches") or []:
        k = f'{m["date"]}|{m["home"]}|{m["away"]}'
        d = dt.datetime.fromisoformat(m["date"]).replace(tzinfo=dt.timezone.utc)
        if not m.get("score") and d > NOW and (m["home"], m["away"]) in proba:
            st[k] = {"p": proba[(m["home"], m["away"])]}
        elif m.get("score") and k in st and "r" not in st[k]:
            x = [t.strip() for t in m["score"].split("–")]
            if len(x) == 2 and x[0].isdigit() and x[1].isdigit():
                st[k]["r"] = 0 if int(x[0]) > int(x[1]) else (1 if x[0] == x[1] else 2)
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=0)
    except OSError:
        pass
    done = [v for v in st.values() if "r" in v]
    if not done:
        return None
    fav = sum(1 for v in done if max(range(3), key=lambda i: v["p"][i]) == v["r"])
    return {"n": len(done), "fav": fav}


PJ_CSS = """<style>.pjt{display:block;background:#13201a;color:#fff;border-radius:16px;padding:14px 16px;margin:16px 0 0;text-decoration:none}
.pjt small{display:block;font:800 10.5px/1.2 Inter,sans-serif;letter-spacing:.06em;text-transform:uppercase;color:#fdef42}.pjt b{display:block;font:800 19px/1.25 'Inter Tight',Inter,sans-serif;margin:4px 0 2px}.pjt em{font-style:normal;font-size:13px;color:#cfe8d6}
.pjh{background:#13201a;color:#fff;border-radius:18px;padding:18px 16px;margin-top:16px;position:relative;overflow:hidden}.pjh::before{content:"";position:absolute;left:0;right:0;top:0;height:5px;background:linear-gradient(90deg,#00853f 33.3%,#fdef42 33.3% 66.6%,#e31b23 66.6%)}
.pjh small{display:block;font:800 11px/1.2 Inter,sans-serif;letter-spacing:.08em;text-transform:uppercase;color:#fdef42;margin-top:4px}.pjh b{display:block;font:800 26px/1.15 'Inter Tight',Inter,sans-serif;margin:6px 0}.pjh b span{color:#fdef42}.pjh p{margin:0;color:#cfe8d6;font-size:14px}
.pjk{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-top:10px}.pjk div{background:#fff;border-radius:14px;padding:10px;box-shadow:0 1px 2px #0000000d;min-width:0}.pjk small{display:block;font:800 10px/1.2 Inter,sans-serif;letter-spacing:.05em;text-transform:uppercase;color:#7a867f}.pjk b{display:block;font:800 22px/1.1 'Inter Tight',Inter,sans-serif;color:#00592a;margin:4px 0 2px}.pjk div.rd b{color:#e31b23}.pjk span{display:block;font-size:12.5px;font-weight:700;line-height:1.25;overflow-wrap:anywhere}
.pjl{list-style:none;margin:10px 0 0;padding:0}.pjl li{background:#fff;border:0;border-radius:14px;padding:11px 12px;margin-top:8px;box-shadow:0 1px 2px #0000000d}.pjl li.z{box-shadow:inset 4px 0 0 #e31b23,0 1px 2px #0000000d}
.pjr{display:flex;align-items:center;gap:10px}.pjr i{flex:none;width:24px;font:800 15px Inter,sans-serif;font-style:normal;color:#7a867f;text-align:center}.pjr a{flex:1;min-width:0;font-weight:700;color:#13201a;text-decoration:none}.pjr a:hover{text-decoration:underline}
.pjr em{flex:none;font-style:normal;font-size:12px;color:#4b5a52;text-align:right;line-height:1.2}.pjr em b{display:block;font:800 17px 'Inter Tight',Inter,sans-serif;color:#13201a}
.pjb{display:grid;grid-template-columns:auto 1fr auto;align-items:center;gap:4px 8px;margin:9px 0 0 34px;font-size:11.5px;color:#4b5a52}.pjb s{text-decoration:none;font-weight:700}.pjb u{display:block;height:8px;border-radius:4px;background:#eef0ec;overflow:hidden;text-decoration:none}.pjb u i{display:block;height:100%;border-radius:4px;background:#00853f}.pjb u i.y{background:#e3c400}.pjb u i.r{background:#e31b23}.pjb b{font-variant-numeric:tabular-nums;min-width:42px;text-align:right;color:#13201a}
.pjv{list-style:none;margin:0;padding:0}.pjv li{background:#fff;border:0;border-radius:12px;padding:10px 12px;margin-top:6px;display:flex;justify-content:space-between;gap:10px;align-items:center;box-shadow:0 1px 2px #0000000d}.pjv span{font-size:13px;font-weight:700;text-align:right}.pjv .g span{color:#00853f}.pjv .b span{color:#e31b23}
.pjm{background:#fff;border-radius:14px;padding:12px 14px;margin-top:16px;font-size:13.5px;color:#4b5a52}.pjm b{color:#13201a}.pjm p{margin:6px 0 0}</style>"""


def projections_desc(proj):
    r = proj["rows"]
    fav = max(r, key=lambda x: x["titre"])
    return (f"Qui sera champion de Ligue 1 sénégalaise ? {fav['club']} est titré dans {pct_txt(fav['titre'])} de nos {proj['n']:,} simulations"
            .replace(",", " ") + ". Chances de titre, de podium et de relégation de chaque club, mises à jour après chaque match.")


def projections_body(proj, jmax, bilan, jprev=None, prev=None):
    r = proj["rows"]
    n = f"{proj['n']:,}".replace(",", " ")
    tit = sorted(r, key=lambda x: -x["titre"])
    fav, dau = tit[0], tit[1]
    pod = sorted((x for x in r if x is not fav), key=lambda x: -x["podium"])[0]
    rel = max(r, key=lambda x: x["releg"])
    left = proj["left"]
    if fav["titre"] >= 70:
        mood = f"Le titre lui tend les bras, mais il reste {left} matchs à jouer : qui peut encore le faire trembler ?"
    elif fav["titre"] >= 40:
        mood = f"Favori, oui. Intouchable, non : {dau['club']} est sacré {sur100(dau['titre'])}."
    else:
        mood = "Personne ne se détache : c'est la course au titre la plus ouverte qui soit."
    hero = (f'<div class="pjh"><small>🔮 Après la {ordj(jmax) if jmax else "dernière journée"} : les {left} matchs restants joués {n} fois par ordinateur</small>'
            f'<b><span>{e(fav["club"])}</span> champion {sur100(fav["titre"])}</b><p>{e(mood)}</p></div>')
    keys = (f'<div class="pjk"><div><small>🏆 Favori</small><b>{pct_txt(fav["titre"])}</b><span>{e(fav["club"])}</span></div>'
            f'<div><small>🥉 Podium</small><b>{pct_txt(pod["podium"])}</b><span>{e(pod["club"])}</span></div>'
            f'<div class="rd"><small>⚠️ Plus menacé</small><b>{pct_txt(rel["releg"])}</b><span>{e(rel["club"])}</span></div></div>')
    mv = ""
    if prev:
        ms = proj_moves(proj, prev)[:4]
        if ms:
            lab = {"titre": "titre", "releg": "relégation"}
            good = lambda k, a, b: (b > a) == (k == "titre")
            mv = (f'<h2>Qui monte, qui descend depuis la {ordj(jprev)}</h2><ul class="pjv">'
                  + "".join(f'<li class="{"g" if good(k, a, b) else "b"}"><b>{e(c)}</b><span>{"▲" if b > a else "▼"} {lab[k]} : {round(a)} → {round(b)} fois sur 100</span></li>'
                            for c, k, a, b in ms) + "</ul>")
    li = []
    for i, x in enumerate(r):
        z = i >= len(r) - RELEG
        bar = lambda lab, v, c="": f'<s>{lab}</s><u><i class="{c}" style="width:{min(v, 100):.1f}%"></i></u><b>{pct_txt(v)}</b>'
        li.append(f'<li class="{"z" if z else ""}"><div class="pjr"><i>{i + 1}</i><a href="clubs/{pslug(x["club"])}.html">{e(x["club"])}</a>'
                  f'<em><b>{x["xpts"]} pts</b>projetés (auj. {x["pts"]})</em></div>'
                  f'<div class="pjb">{bar("Titre", x["titre"])}{bar("Podium", x["podium"], "y")}{bar("Relégation", x["releg"], "r")}</div></li>')
    fb = ""
    meth = (f'<div class="pjm"><b>Comment on calcule ?</b><p>Notre modèle estime la force offensive et défensive de chaque club '
            f'(saison passée, forme récente, domicile ou extérieur). Un ordinateur joue ensuite les {left} matchs restants {n} fois, avec la part de hasard du foot. '
            f'Puis on compte combien de fois chaque club termine champion, sur le podium ou dans les {RELEG} derniers (relégation). '
            f'Exemple : {pct_txt(fav["titre"])} pour {e(fav["club"])}, ça veut dire champion {sur100(fav["titre"])}.{fb}</p>'
            f'<p>Ce sont des probabilités, pas des certitudes : le terrain a toujours le dernier mot. Mis à jour après chaque résultat.</p></div>')
    return (PJ_CSS + hero + keys + mv + '<h2>Le classement final projeté</h2><ul class="pjl">' + "".join(li) + "</ul>" + meth
            + '<h2>Et toi, tu vois qui champion ?</h2><p>Dis-le nous sur <a href="https://www.instagram.com/xibaarfoot/">Instagram @xibaarfoot</a> '
              'et reviens après la prochaine journée : les chiffres bougent à chaque match.</p>')


def ordj(j):
    return f"{j}{'re' if j == 1 else 'e'} journée"



# ---------------------------------------------------------------- pronostics (rubrique : estimations XibaarFoot + cotes moyennes des opérateurs au Sénégal)
COTES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cotes.json")

PR_CSS = """<style>.ph{background:#13201a;color:#fff;border-radius:18px;padding:18px 16px;margin-top:16px;position:relative;overflow:hidden}.ph::before{content:"";position:absolute;left:0;right:0;top:0;height:5px;background:linear-gradient(90deg,#00853f 33.3%,#fdef42 33.3% 66.6%,#e31b23 66.6%)}
.ph small{display:block;font:800 11px/1.2 Inter,sans-serif;letter-spacing:.08em;text-transform:uppercase;color:#fdef42;margin-top:4px}.ph b{display:block;font:800 24px/1.15 'Inter Tight',Inter,sans-serif;margin:6px 0}.ph p{margin:0;color:#cfe8d6;font-size:14px}
.pc{background:#fff;border-radius:16px;padding:14px;margin-top:10px;box-shadow:0 1px 2px #0000000d}.pc .tt{display:flex;justify-content:space-between;align-items:center;gap:10px}.pc .tt div{min-width:0;font-weight:700;font-size:15.5px;line-height:1.35}.pc .tt div span{display:block}
.pc .hr{flex:none;text-align:center;background:#eef0ec;border-radius:10px;padding:6px 10px;min-width:64px}.pc .hr b{display:block;font:800 15px/1.2 Inter,sans-serif}.pc .hr span{font-size:11px;color:#4b5a52}
.og{display:grid;grid-template-columns:auto repeat(3,1fr);gap:4px;margin-top:12px;font-variant-numeric:tabular-nums;align-items:stretch}.og>*{padding:7px 6px;border-radius:8px;text-align:center;font-size:13px}.og .h{background:none;font:800 10.5px/1.2 Inter,sans-serif;letter-spacing:.04em;text-transform:uppercase;color:#7a867f;text-align:left;padding-left:0;display:flex;align-items:center}
.og .c{background:#f2f4f0;font-weight:700}.og .c.f{background:#00853f;color:#fff}.og .t{font:800 11px Inter,sans-serif;color:#4b5a52;background:none;padding:2px}.og .m{background:#fff8c4;font-weight:800}.og .x{background:#f6f7f4;color:#9aa59f;font-size:12px}
.pv{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;margin-top:12px;padding-top:10px;border-top:1px dashed #d5dad2;font-size:13px;color:#4b5a52}.pv b{color:#13201a}.pv .pk{background:#13201a;color:#fdef42;font:800 12px Inter,sans-serif;padding:5px 9px;border-radius:8px}.pv .vl{color:#00853f;font-weight:700}.pv .vr{color:#b07d00;font-weight:700}
.pc a.mf{display:block;margin-top:8px;font:700 12.5px Inter,sans-serif;color:#00592a;text-decoration:none;text-align:right}
.pb{list-style:none;margin:10px 0 0;padding:0}.pb li{background:#fff;border:0;border-radius:12px;padding:10px 12px;margin-top:6px;display:flex;justify-content:space-between;gap:10px;align-items:center;box-shadow:0 1px 2px #0000000d;font-size:14px}.pb li span{flex:none;font-size:12.5px;font-weight:700}.pb .ok span{color:#00853f}.pb .ko span{color:#e31b23}
.pw{background:#fff;border-radius:14px;padding:12px 14px;margin-top:18px;font-size:13px;color:#4b5a52}.pw b{color:#13201a}.pw p{margin:6px 0 0}.p18{display:inline-block;background:#e31b23;color:#fff;font:800 12px Inter,sans-serif;padding:3px 7px;border-radius:6px;margin-right:6px}.pp{display:flex;align-items:center;gap:12px;margin-top:12px;border-radius:14px;padding:10px 12px;color:#fff;background:#13201a}.pp.p1,.pp.p1n{background:#00853f}.pp.pn{background:#4b5a52}.pp .pl{flex:none;min-width:56px;height:56px;padding:0 8px;box-sizing:border-box;border-radius:12px;background:#fdef42;color:#13201a;display:flex;align-items:center;justify-content:center;font:800 30px/1 'Inter Tight',Inter,sans-serif}.pp .pt{min-width:0;display:flex;flex-direction:column}.pp small{font:800 10.5px/1.2 Inter,sans-serif;letter-spacing:.08em;text-transform:uppercase;color:#fdef42}.pp b{font:800 19px/1.2 'Inter Tight',Inter,sans-serif;margin:2px 0}.pp em{font-style:normal;font-size:12.5px;color:#e4eae6}.cf{font-style:normal;color:#fdef42;letter-spacing:1px}.cf s{text-decoration:none;color:#ffffff55}.ed{font-size:14px;line-height:1.55;color:#2c3b33;margin:12px 0 0}.ed b{color:#13201a}.mk{font-size:12.5px;color:#4b5a52;margin:8px 0 0}.je{background:#fff;border-radius:16px;padding:12px 14px;margin-top:10px;box-shadow:inset 4px 0 0 #fdef42,0 1px 2px #0000000d;font-size:14px}.je p{margin:4px 0}</style>"""


COTES_TXT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cotes.txt")
# Opérateurs autorisés par la LONASE (communiqué de juillet 2026) : seuls ceux-là entrent dans la moyenne.
OPERATEURS_SN = {"1xbet": "1xBet", "melbet": "Melbet", "linebet": "Linebet", "22bet": "22Bet", "lonase 22bet": "22Bet", "lonase.bet": "Lonase Bet",
                 "lonase bet": "Lonase Bet", "lonasebet": "Lonase Bet", "betclic": "Betclic", "sunubet": "Sunubet", "bwinners": "Bwinners",
                 "mojabet": "Mojabet", "betsama": "Betsama", "lpbet": "LPbet", "lonase way": "Lonase Way"}


def _operateur(nom):
    return OPERATEURS_SN.get(re.sub(r"\s+", " ", str(nom).strip().lower()))


def cotes_load():
    """Cotes 1/N/2 relevées chez les opérateurs agréés au Sénégal : robot/cotes.txt (format simple) + robot/cotes.json.
    Rien n'est inventé : sans relevé, la case reste vide. Un opérateur non agréé est ignoré."""
    out = {}
    for k, v in (load(COTES_PATH, {}).get("matchs") or {}).items():
        for op, c in (v.get("bookmakers") or {}).items():
            if _operateur(op):
                k = "|".join(norm(t) for t in k.split("|")[-2:])
                out.setdefault(k, {"bookmakers": {}, "maj": v.get("maj", "")})["bookmakers"][_operateur(op)] = c
    try:
        lines = open(COTES_TXT, encoding="utf-8").read().splitlines()
    except OSError:
        lines = []
    for ln in lines:                       # « Génération Foot - US Gorée ; 1xBet ; 2.10 3.05 3.60 ; 31/12 »
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        parts = [x.strip() for x in ln.split(";")]
        if len(parts) < 3 or not _operateur(parts[1]):
            continue
        teams = re.split(r"\s+[-–]\s+", parts[0], maxsplit=1)
        try:
            c = [float(x.replace(",", ".")) for x in parts[2].split()]
        except ValueError:
            continue
        if len(teams) != 2 or len(c) != 3:
            continue
        k = f"{norm(teams[0])}|{norm(teams[1])}"
        e_ = out.setdefault(k, {"bookmakers": {}, "maj": ""})
        e_["bookmakers"][_operateur(parts[1])] = c
        if len(parts) > 3 and parts[3]:
            e_["maj"] = parts[3]
    return out


def cote_moyenne(cot, m):
    """Moyenne des cotes 1/N/2 des opérateurs relevés pour ce match (clé « date|domicile|extérieur » ou « domicile|extérieur »)."""
    v = cot.get(f'{norm(m["home"])}|{norm(m["away"])}')   # noms normalisés : accents et majuscules tolérés
    if not v:
        return None
    bk = {k: x for k, x in (v.get("bookmakers") or {}).items() if isinstance(x, list) and len(x) == 3 and all(isinstance(c, (int, float)) and c > 1 for c in x)}
    if not bk:
        return None
    moy = [round(sum(x[i] for x in bk.values()) / len(bk), 2) for i in range(3)]
    return {"moy": moy, "ops": sorted(bk), "maj": v.get("maj", "")}


def score_probable(sc, h, a):
    """Score le plus probable selon le même modèle (Poisson) que les pourcentages."""
    import math
    rt = _team_ratings(sc)
    if not rt:
        return None
    lam = _lambdas(*rt, h, a)
    if not lam:
        return None
    pois = lambda l, k: math.exp(-l) * l ** k / math.factorial(k)
    return max(((i, j) for i in range(6) for j in range(6)), key=lambda s: pois(lam[0], s[0]) * pois(lam[1], s[1]))


def notre_prono(p):
    """Pronostic lisible : l'issue la plus probable, ou une double chance quand aucune ne dépasse 45 %."""
    i = max(range(3), key=lambda k: p[k])
    if p[i] >= 45:
        return ["1", "N", "2"][i]
    return "1N" if p[0] >= p[2] else "N2"


def _pr_stats(sc):
    """Classement, forme et bilans domicile/extérieur tirés des matchs joués (data/scores.json)."""
    table = sc.get("table") or []
    pos = {r[0]: (i + 1, r[2]) for i, r in enumerate(table)}
    form, home, away, h2h = {}, {}, {}, {}
    for m in sorted(sc.get("matches") or [], key=lambda m: m["date"]):
        g = _goals_of(m)
        if not g:
            continue
        h, a = m["home"], m["away"]
        rh = "V" if g[0] > g[1] else ("N" if g[0] == g[1] else "D")
        ra = {"V": "D", "D": "V", "N": "N"}[rh]
        form.setdefault(h, []).append(rh)
        form.setdefault(a, []).append(ra)
        home.setdefault(h, []).append(rh)
        away.setdefault(a, []).append(ra)
        h2h[frozenset((h, a))] = m
    top = {}
    for n, c, b in sc.get("scorers") or []:
        if c not in top or b > top[c][1]:
            top[c] = (n, b)
    return {"pos": pos, "n": len(table), "form": form, "home": home, "away": away, "h2h": h2h, "top": top}


def _serie(f):
    """Série en cours, lisible : (« invaincu », 4) ou (« sans victoire », 3)."""
    if not f:
        return None
    k = 0
    if f[-1] in "VN":
        for r in reversed(f):
            if r == "D":
                break
            k += 1
        allv = all(r == "V" for r in f[-k:])
        return ("victoires", k) if allv and k >= 2 else (("invaincu", k) if k >= 3 else None)
    for r in reversed(f):
        if r == "V":
            break
        k += 1
    return ("sans victoire", k) if k >= 3 else None


def _rang(st, c):
    p = st["pos"].get(c)
    if not p:
        return e(c)
    i, pts = p
    tag = " (leader)" if i == 1 else (" (lanterne rouge)" if i == st["n"] else "")
    return f"{e(c)}, {i}{'er' if i == 1 else 'e'} avec {pts} pts{tag}"


def _bilan(l):
    if not l:
        return ""
    v, n, d = l.count("V"), l.count("N"), l.count("D")
    return f"{v} victoire{'s' if v > 1 else ''}, {n} nul{'s' if n > 1 else ''}, {d} défaite{'s' if d > 1 else ''}"


def prono_edito(st, m, p, sp):
    """Petit édito automatique, construit uniquement à partir des données du site (classement, forme, bilans, buteurs)."""
    h, a = m["home"], m["away"]
    out = [f"<b>{_rang(st, h)}</b> reçoit <b>{_rang(st, a)}</b>."]
    bits = []
    for c in (h, a):
        s = _serie(st["form"].get(c))
        if s:
            t, k = s
            bits.append(f"{e(c)} enchaîne {k} victoires" if t == "victoires" else
                        f"{e(c)} est invaincu depuis {k} matchs" if t == "invaincu" else f"{e(c)} reste sur {k} matchs sans victoire")
    if bits:
        out.append(" ; ".join(bits) + ".")
    bh, ba = _bilan(st["home"].get(h)), _bilan(st["away"].get(a))
    if bh and ba:
        out.append(f"À domicile, {e(h)} compte {bh} ; à l&#39;extérieur, {e(a)} en est à {ba}.")
    x = st["h2h"].get(frozenset((h, a)))
    if x:
        out.append(f"Dernier face-à-face cette saison : {e(x['home'])} {e(x['score'])} {e(x['away'])}.")
    tp = [f"{e(st['top'][c][0])} ({st['top'][c][1]} but{'s' if st['top'][c][1] > 1 else ''})" for c in (h, a) if c in st["top"]]
    if tp:
        out.append("À surveiller : " + " et ".join(tp) + ".")
    pk = notre_prono(p)
    sc_ = f" {sp[0]}-{sp[1]}" if sp else ""
    avis = {"1": f"on voit {e(h)} faire respecter son terrain{(', sur un score de' + sc_) if sp and sp[0] > sp[1] else ''}.",
            "2": f"{e(a)} a les armes pour repartir avec les trois points{(', sur un score de' + sc_) if sp and sp[1] > sp[0] else ''}.",
            "N": "un match fermé, on sent le partage des points.",
            "1N": f"{e(h)} ne devrait pas perdre à domicile, mais la victoire est loin d&#39;être acquise.",
            "N2": f"{e(a)} a de bonnes chances de ne pas perdre, mais la victoire est loin d&#39;être acquise."}[pk]
    out.append(f"<b>Notre avis :</b> {avis}")
    return " ".join(out)


def prono_label(m, pk):
    return {"1": f"Victoire {m['home']}", "2": f"Victoire {m['away']}", "N": "Match nul",
            "1N": f"{m['home']} ou nul", "N2": f"{m['away']} ou nul"}[pk]


def prono_conf(p, pk):
    v = p[0] + p[1] if pk == "1N" else (p[1] + p[2] if pk == "N2" else p["1N2".index(pk)])
    seuil = (75, 65) if len(pk) == 2 else (55, 47)
    return v, (3 if v >= seuil[0] else 2 if v >= seuil[1] else 1)


def journee_edito(st, ms, proba):
    """Chapeau de la journée : le choc, notre coup de sûr, le match piège."""
    ok = [m for m in ms if proba.get((m["home"], m["away"]))]
    if not ok:
        return ""
    rk = lambda c: st["pos"].get(c, (99, 0))[0]
    choc = min(ok, key=lambda m: rk(m["home"]) + rk(m["away"]))
    sur = max(ok, key=lambda m: max(proba[(m["home"], m["away"])]))
    piege = min((m for m in ok if m is not sur), key=lambda m: max(proba[(m["home"], m["away"])]), default=None)
    ps = proba[(sur["home"], sur["away"])]
    pk = notre_prono(ps)
    t = (f"<p><b>Le choc :</b> {e(choc['home'])} – {e(choc['away'])}, entre le {rk(choc['home'])}e et le {rk(choc['away'])}e du classement.</p>"
         f"<p><b>Notre prono le plus sûr :</b> {e(prono_label(sur, pk))} ({e(sur['home'])} – {e(sur['away'])}), {prono_conf(ps, pk)[0]} % de chances selon notre modèle.</p>")
    if piege:
        pp = proba[(piege["home"], piege["away"])]
        t += (f"<p><b>Le match piège :</b> {e(piege['home'])} – {e(piege['away'])}, le plus indécis de la journée "
              f"({pp[0]} % / {pp[1]} % / {pp[2]} %). Tout peut arriver.</p>")
    return f'<div class="je">{t}</div>'


def pronostics_body(sc, proba, days, upcoming, done, bilan):
    cot = cotes_load()
    pred = load(os.path.join(DATA, "predictions.json"), {})
    st = _pr_stats(sc)
    jours = upcoming[:1]          # uniquement la prochaine journée

    def card(m):
        p = proba.get((m["home"], m["away"]))
        if not p:
            return ""
        d = dt.datetime.fromisoformat(m["date"])
        pk = notre_prono(p)
        conf, nb = prono_conf(p, pk)
        sp = score_probable(sc, m["home"], m["away"])
        cm = cote_moyenne(cot, m)
        fav = max(range(3), key=lambda k: p[k])
        band = (f'<div class="pp p{pk.lower()}"><span class="pl">{pk}</span><span class="pt"><small>Notre prono</small><b>{e(prono_label(m, pk))}</b>'
                f'<em>Confiance <i class="cf">{"●" * nb}<s>{"●" * (3 - nb)}</s></i> {conf} %' + (f' · Score : {sp[0]}-{sp[1]}' if sp else "") + '</em></span></div>')
        g = ('<div class="og"><span class="h"></span><span class="t">1</span><span class="t">N</span><span class="t">2</span>'
             '<span class="h">Nos chances</span>' + "".join(f'<span class="c{" f" if k == fav else ""}">{p[k]} %</span>' for k in range(3))
             + (('<span class="h">Cote moy.</span>' + "".join(f'<span class="m">{c:.2f}</span>' for c in cm["moy"])) if cm else "") + '</div>')
        mk = ""
        if cm:
            imp = [1 / c for c in cm["moy"]]
            tot = sum(imp)
            mkp = [round(100 * x / tot) for x in imp]
            ec = p[fav] - mkp[fav]
            mk = (f'<p class="mk">Les opérateurs : {mkp[0]} % · {mkp[1]} % · {mkp[2]} % — '
                  + ("nous y croyons plus qu&#39;eux" if ec >= 5 else "ils y croient plus que nous" if ec <= -5 else "même lecture que nous")
                  + f' · moyenne de {len(cm["ops"])} opérateur{"s" if len(cm["ops"]) > 1 else ""} agréé{"s" if len(cm["ops"]) > 1 else ""} au Sénégal'
                  + (f', relevé du {e(cm["maj"])}' if cm["maj"] else "") + '</p>')
        return (f'<div class="pc"><div class="tt"><div><span>{e(m["home"])}</span><span>{e(m["away"])}</span></div>'
                f'<div class="hr"><b>{d:%H:%M}</b><span>{JCOURT[d.weekday()]} {d.day} {MOIS[d.month - 1]}</span></div></div>'
                f'{band}<p class="ed">{prono_edito(st, m, p, sp)}</p>{g}{mk}'
                f'<a class="mf" href="matchs/{match_slug(m)}.html">Forme, stats et face-à-face ›</a></div>')

    blocs = ""
    for j in jours:
        ms = [m for m in sorted(days[j], key=lambda m: m["date"]) if not m.get("score")]
        l = [c for c in (card(m) for m in ms) if c]
        if l:
            blocs += f'<h2>Pronostics de la {ordj(j)}</h2>' + (journee_edito(st, ms, proba) if j == jours[0] else "") + "".join(l)
    if not blocs:
        blocs = "<p>Les pronostics de la prochaine journée arrivent dès que le calendrier est publié.</p>"

    # dernière journée : le taux de réussite n'est affiché que s'il dépasse 70 %
    der, top = "", ""
    if done:
        j = done[0]
        rows, n_ok = [], 0
        for m in sorted(days[j], key=lambda m: m["date"]):
            v = pred.get(f'{m["date"]}|{m["home"]}|{m["away"]}')
            if not v or "r" not in v:
                continue
            pk = notre_prono(v["p"])
            ok = "1N2"[v["r"]] in pk
            n_ok += ok
            rows.append(f'<li class="{"ok" if ok else "ko"}"><b style="font-weight:600">{e(m["home"])} {e(m["score"])} {e(m["away"])}</b>'
                        f'<span>Prono {pk} {"✓" if ok else "✗"}</span></li>')
        if len(rows) >= 4 and n_ok / len(rows) > 0.7:
            der = f'<h2>{ordj(j)} : {n_ok} pronostics justes sur {len(rows)}</h2><ul class="pb">{"".join(rows)}</ul>'
            top = (f'<p>Sur la {ordj(j)}, nous avons vu juste <b style="display:inline;font-size:inherit;color:#fdef42">'
                   f'{n_ok} fois sur {len(rows)} ({round(100 * n_ok / len(rows))} %)</b>.</p>')
    head = (f'{PR_CSS}<div class="ph"><small>Pronostics Ligue 1 · XibaarFoot</small><b>Notre prono pour chaque match de la journée</b>'
            + (top or '<p>Pour chaque affiche : notre pronostic, le score le plus probable et l&#39;analyse de la rédaction, avec les chiffres du championnat.</p>')
            + '</div>')
    expl = ('<div class="pw"><b>Comment lire ces pronostics ?</b>'
            '<p><b>1</b> = victoire de l&#39;équipe qui reçoit, <b>N</b> = match nul, <b>2</b> = victoire de l&#39;équipe qui se déplace. '
            '<b>1N / N2</b> = double chance, quand aucune issue ne dépasse 45 %.</p>'
            '<p><b>Nos chances</b> : estimation du modèle XibaarFoot (loi de Poisson corrigée Dixon-Coles), nourrie par la saison passée, la forme récente et les résultats à domicile et à l&#39;extérieur. '
            '<b>Confiance</b> : ●●● forte, ●●○ moyenne, ●○○ faible. '
            '<b>Cote moy.</b> : affichée seulement quand nous l&#39;avons relevée, moyenne des opérateurs de paris agréés au Sénégal ; les cotes changent jusqu&#39;au coup d&#39;envoi.</p>'
            '<p><span class="p18">18+</span>Ces pronostics sont une analyse statistique, pas un conseil de pari. Le football reste imprévisible. '
            'Les jeux d&#39;argent sont interdits aux mineurs et peuvent entraîner dépendance et endettement : ne misez jamais plus que ce que vous pouvez vous permettre de perdre.</p></div>')
    return head + blocs + der + expl


def ligue1_pages(sc, store=(), mv=None, lg=1, other=False):
    """Pages par division (ligue1*.html, ligue2*.html) : calendrier & résultats, classement, buteurs (+ actu en Ligue 1)."""
    pre = f"ligue{lg}"
    l1 = lg == 1
    ms = sc.get("matches") or []
    if not ms:
        return {}
    jn = lambda m: int(re.search(r"J(\d+)", m["comp"]).group(1)) if re.search(r"J(\d+)", m["comp"]) else 0
    days = {}
    for m in ms:
        days.setdefault(jn(m), []).append(m)
    played = lambda m: bool(m.get("score"))
    upcoming = sorted(j for j, l in days.items() if any(not played(m) for m in l))
    done = sorted((j for j, l in days.items() if any(played(m) for m in l)), reverse=True)
    nxt = upcoming[0] if upcoming else None

    def dlabel(m):
        d = dt.datetime.fromisoformat(m["date"])
        return f"{JCOURT[d.weekday()]} {d.day} {MOIS[d.month - 1]}"

    proba = l1_proba(sc) if l1 else {}
    bilan = track_predictions(sc, proba) if l1 else None
    try:
        proj = l1_projections(sc) if l1 else None
    except Exception as ex:
        print("   projections :", ex)
        proj = None
    pls = l1_players(sc) if l1 else {}
    topsc = {}
    for pn, pp in pls.items():
        g = len(pp["goals"])
        if g and (pp["c"] not in topsc or g > topsc[pp["c"]][1]):
            topsc[pp["c"]] = (pn, g)
    arc = load(os.path.join(DATA, "lions_archive.json"), [])
    wk = lion_week_start().date().isoformat()
    lion_loc = next((a["l"] for a in arc if a["kind"] == "loc" and a["week"] == wk), None) if l1 else None

    def duel(m):
        h, a = topsc.get(m["home"]), topsc.get(m["away"])
        pc = lambda x, cls="": (f'<a class="dp{cls}" href="joueurs/{pslug(x[0])}.html"><b>{e(x[0])}</b>'
                                f'<span><em>{x[1]}</em> but{"s" if x[1] > 1 else ""}</span></a>')
        lion = ""
        if lion_loc and lion_loc.get("c") in (m["home"], m["away"]):
            lion = f'<div class="dlion">🦁 À suivre : <b>{e(lion_loc["n"])}</b>, Lion local de la semaine</div>'
        if h and a:
            return (f'<div class="du">{lion}<div class="dk">Duel de buteurs</div><div class="dc">{pc(h)}<span class="dv">VS</span>{pc(a, " r")}</div>'
                    f'<div class="dbar"><i style="flex:{h[1]}"></i><i style="flex:{a[1]}"></i></div></div>')
        if h or a:
            return f'<div class="du">{lion}<div class="dk">Joueur à suivre</div><div class="dc one">{pc(h or a)}</div></div>'
        return f'<div class="du">{lion}</div>' if lion else ""

    mlink = lambda m, t: f'<a class="mf" href="matchs/{match_slug(m)}.html">{t} ›</a>' if l1 else ""

    def row(m):
        """Match sur deux lignes (domicile / extérieur), score à droite, buteurs sous chaque équipe."""
        sc_ = [x.strip() for x in (m.get("score") or "").split("–")]
        d = dt.datetime.fromisoformat(m["date"])
        gl = m.get("goals") or []

        def scorers(t):
            by = {}
            for g in gl:
                if g[1] == t and len(g) > 2:
                    by.setdefault(g[2] or "", []).append(g[0])
            out = []
            for n, mins in by.items():
                mm = ", ".join(mins)
                out.append((f'<a class="pl" href="joueurs/{pslug(n)}.html">{e(n)}</a> <i>{e(mm)}</i>' if l1 else f'{e(n)} <i>{e(mm)}</i>') if n else f"<i>{e(mm)}</i>")
            return f'<div class="gs"><b>{e(t)}</b> {" · ".join(out)}</div>' if out else ""

        if played(m) and len(sc_) == 2 and sc_[0].isdigit() and sc_[1].isdigit():
            a, b = int(sc_[0]), int(sc_[1])
            cls = lambda x, y: " w" if x > y else (" l" if x < y else "")
            v = (mv or {}).get((m["home"], m["away"], m["date"])) if l1 else None
            if v and v == JVIDS.get(jn(m)):
                v = None                       # déjà proposée en tête de la journée
            gx = scorers(m["home"]) + scorers(m["away"])
            return (f'<li class="mx"><div class="tm{cls(a, b)}"><span>{e(m["home"])}</span><b>{a}</b></div>'
                    f'<div class="tm{cls(b, a)}"><span>{e(m["away"])}</span><b>{b}</b></div>'
                    + (f'<div class="gx">{gx}</div>' if gx else "")
                    + (yt_pill(v, f'{m["home"]} {a}-{b} {m["away"]}') if v else "") + mlink(m, "Fiche du match") + '</li>')
        pr = proba.get((m["home"], m["away"]))
        bar = (f'<div class="pr" aria-label="Estimation XibaarFoot : victoire {e(m["home"])} {pr[0]} %, nul {pr[1]} %, victoire {e(m["away"])} {pr[2]} %">'
               f'<span class="p1" style="flex:{max(pr[0], 12)}">1 · {pr[0]} %</span><span class="pn" style="flex:{max(pr[1], 12)}">N · {pr[1]} %</span>'
               f'<span class="p2" style="flex:{max(pr[2], 12)}">2 · {pr[2]} %</span></div>') if pr else ""
        return (f'<li class="mx up"><div class="tms"><div class="tm"><span>{e(m["home"])}</span></div>'
                f'<div class="tm"><span>{e(m["away"])}</span></div></div>'
                f'<div class="hr"><b>{d:%H:%M}</b><span>{JCOURT[d.weekday()]} {d.day} {MOIS[d.month - 1]}</span></div>{bar}{duel(m)}{mlink(m, "Pronostic & stats")}</li>')

    def jblock(j, open_=False, title=None):
        l = sorted(days[j], key=lambda m: m["date"])
        jv = JVIDS.get(j) if l1 else None
        return (f'<details{" open" if open_ else ""} id="j{j}"><summary>{e(title or ordj(j))}<span>{e(dlabel(l[0]))}</span></summary>'
                + (f'<div class="jv">{yt_embed(jv, "Tous les buts de la " + ordj(j))}</div>' if jv else "")
                + f'<ul>{"".join(row(m) for m in l)}</ul>' + (f'<a class="mf" style="padding:0 16px 14px" href="journees/ligue1-journee-{j}.html">Page de la {ordj(j)} ›</a>' if l1 and j else "") + '</details>')

    jmax = max((r[1] for r in sc.get("table") or []), default=0)
    scor = sc.get("scorers") or []

    def shell(fn, title, h1, desc, active, body):
        tabs = ([("ligue1-actu.html", "Actu")] if l1 else []) + [(f"{pre}.html", "Calendrier & résultats"), (f"{pre}-classement.html", "Classement")]
        if scor:
            tabs.append((f"{pre}-buteurs.html", "Buteurs"))
        if proj:
            tabs.append(("ligue1-projections.html", "Qui sera champion ?"))
        if l1 and proba:
            tabs.append(("pronostics.html", "Pronostics"))
        suf = active[len(pre):] if active != "ligue1-actu.html" else ".html"
        sw = ('<div class="sw">' + "".join(f'<a href="ligue{k}{suf}"{" aria-current=\"page\"" if k == lg else ""}>Ligue {k}</a>' for k in (1, 2)) + "</div>") if other else ""
        nav = "".join(f'<a href="{u}"{" aria-current=\"page\"" if u == active else ""}>{t}</a>' for u, t in tabs)
        return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)} | XibaarFoot</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{SITE}{fn}"><link rel="icon" href="mark.svg">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Inter+Tight:wght@800&display=swap" rel="stylesheet">
<style>body{{margin:0;background:#f4f5f1;color:#13201a;font:15px/1.5 Inter,system-ui,sans-serif}}a{{color:#00592a}}
header{{background:#00592a;padding:14px 16px 0}}header .lg{{color:#fff;text-decoration:none;font:800 24px 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em}}header .lg span{{color:#fdef42}}
.hd{{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-top:10px}}.sw{{flex:none;display:flex;background:#00000033;border-radius:999px;padding:3px}}.sw a{{color:#cfe8d6;text-decoration:none;font:700 12px Inter,sans-serif;padding:6px 11px;border-radius:999px}}.sw a[aria-current]{{background:#fdef42;color:#00592a}}
header p{{margin:0;color:#cfe8d6;font:800 11px Inter,sans-serif;letter-spacing:.1em;text-transform:uppercase}}header h1{{margin:2px 0 10px;color:#fff;font:800 28px/1.1 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em}}
nav{{display:flex;gap:4px;overflow-x:auto;margin:0 -16px;padding:0 12px;scrollbar-width:none}}nav::-webkit-scrollbar{{display:none}}
nav a{{flex:none;color:#cfe8d6;text-decoration:none;font-weight:700;font-size:14px;padding:10px 10px 12px;border-bottom:3px solid transparent}}nav a[aria-current]{{color:#fff;border-bottom-color:#fdef42}}
.in{{max-width:760px;margin:0 auto}}main{{max-width:760px;margin:0 auto;padding:6px 16px 40px}}
h2{{font:800 20px/1.2 'Inter Tight',Inter,sans-serif;margin:22px 0 10px}}
details{{background:#fff;border-radius:14px;margin-bottom:10px;box-shadow:0 1px 2px #0000000d}}summary{{cursor:pointer;list-style:none;padding:14px 16px;font-weight:700;display:flex;justify-content:space-between;align-items:center;gap:10px}}
summary::-webkit-details-marker{{display:none}}summary span{{font-weight:500;color:#4b5a52;font-size:13px;margin-left:auto}}summary::after{{content:"›";transform:rotate(90deg);color:#9aa59f;font-size:20px;line-height:1}}details[open] summary::after{{transform:rotate(-90deg)}}
ul{{list-style:none;margin:0;padding:0 10px 10px}}li{{padding:12px 0;border-top:1px solid #eef0ec}}li.mx{{background:#f6f7f4;border:0;border-radius:12px;padding:12px 14px;margin-top:8px}}li.mx:first-child{{margin-top:0}}.mx .tm{{display:flex;justify-content:space-between;align-items:center;gap:12px;font-size:15px;color:#13201a}}.mx .tm+.tm{{margin-top:6px}}.mx .tm span{{min-width:0}}.mx .tm b{{flex:none;min-width:30px;height:30px;display:inline-flex;align-items:center;justify-content:center;border-radius:8px;background:#e6e9e3;font:800 16px Inter,sans-serif;font-variant-numeric:tabular-nums}}.mx .tm.w{{font-weight:700}}.mx .tm.w b{{background:#13201a;color:#fff}}.mx .tm.l{{color:#4b5a52}}.mx .gx{{margin-top:10px;padding-top:9px;border-top:1px dashed #d5dad2}}.mx .gs{{font-size:12.5px;line-height:1.55;color:#4b5a52}}.mx .gs+.gs{{margin-top:4px}}.mx .gs>b{{display:block;font-size:11px;letter-spacing:.04em;text-transform:uppercase;color:#13201a}}.mx .gs>b::before{{content:"⚽ ";font-size:10px}}.mx .gs i{{font-style:normal;color:#7a867f;white-space:nowrap}}.mx.up{{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px}}.pr{{flex-basis:100%;display:flex;gap:3px;font:700 11.5px/1 Inter,sans-serif;font-variant-numeric:tabular-nums}}.pr span{{padding:6px 7px;border-radius:6px;white-space:nowrap;text-align:center}}.pr .p1{{background:#00853f;color:#fff}}.pr .pn{{background:#e3e7e1;color:#13201a}}.pr .p2{{background:#13201a;color:#fff}}.prn{{font-size:12.5px;color:#4b5a52;margin:-4px 0 10px}}.du{{flex-basis:100%;background:#fff;border-radius:12px;padding:10px 12px 12px;box-shadow:0 1px 2px #0000000a}}.dk{{font:800 10px/1 Inter,sans-serif;letter-spacing:.08em;text-transform:uppercase;color:#7a867f;text-align:center;margin-bottom:8px}}.dc{{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:10px}}.dc.one{{grid-template-columns:1fr;text-align:center}}.dp{{display:flex;flex-direction:column;min-width:0;text-decoration:none;color:#13201a}}.dp.r{{text-align:right}}.dc.one .dp{{align-items:center}}.dp b{{font-size:13.5px;line-height:1.2;font-weight:700}}.dp:hover b{{text-decoration:underline;text-decoration-color:#00853f}}.dp span{{font-size:12px;color:#7a867f;margin-top:2px}}.dp em{{font-style:normal;font-weight:800;color:#00853f}}.dp.r em{{color:#13201a}}.dv{{font:800 11px Inter,sans-serif;color:#7a867f;letter-spacing:.04em}}.dbar{{display:flex;gap:3px;height:4px;margin-top:10px}}.dbar i{{border-radius:2px;background:#00853f}}.dbar i+i{{background:#13201a}}.dlion{{font-size:12.5px;color:#13201a;background:#fff8c4;border-radius:8px;padding:6px 9px;margin-bottom:10px;text-align:center}}.mx.up .tms{{flex:1;min-width:0}}.hr{{flex:none;text-align:center;background:#eef0ec;border-radius:10px;padding:6px 10px;min-width:64px}}.hr b{{display:block;font:800 15px/1.2 Inter,sans-serif}}.hr span{{font-size:11px;color:#4b5a52}}.mf{{display:block;flex-basis:100%;margin-top:8px;font:700 12.5px Inter,sans-serif;color:#00592a;text-decoration:none;text-align:right}}.mf:hover{{text-decoration:underline}}
table{{width:100%;border-collapse:collapse;background:#fff;border-radius:14px;overflow:hidden;box-shadow:0 1px 2px #0000000d;font-variant-numeric:tabular-nums;margin-top:16px}}
th,td{{padding:10px 8px;text-align:center;border-bottom:1px solid #eef0ec}}th{{font-size:12px;color:#4b5a52;font-weight:600;background:#fafbf8}}td.tn{{text-align:left}}td small{{display:block;color:#4b5a52;font-size:12px}}
tr:nth-child(-n+3) td:first-child{{color:#00853f;font-weight:800}}a.pl{{color:inherit;text-decoration:underline;text-decoration-color:#00853f66;text-underline-offset:3px}}a.pl:hover{{color:#00592a;text-decoration-color:#00853f}}td a.pl{{font-weight:600}}.note{{font-size:13px;color:#4b5a52;margin-top:22px}}.back{{display:inline-block;margin-top:12px;font-weight:700}}
{NEWS_CSS}{VD_CSS}
.llc{{display:flex;align-items:center;gap:12px;background:#13201a;color:#fff;border-radius:16px;padding:10px 14px 10px 10px;margin:18px 0 0;text-decoration:none}}
.llc img{{width:64px;height:64px;border-radius:12px;object-fit:cover;object-position:50% 15%;display:block}}.llc span{{flex:1;min-width:0;display:flex;flex-direction:column}}
.llc small{{font:800 10.5px/1.2 Inter,sans-serif;letter-spacing:.06em;text-transform:uppercase;color:#fdef42}}.llc b{{font:800 20px/1.2 'Inter Tight',Inter,sans-serif}}
.llc em{{font-style:normal;font-size:13px;color:#cfe8d6}}.llc i{{font-style:normal;font-size:26px;color:#fdef42}}
</style></head>
<body><header><div class="in"><a class="lg" href="./">Xibaar<span>Foot</span></a><div class="hd"><p>Sénégal · Ligue {lg} · 2026-2027</p>{sw}</div><h1>{e(h1)}</h1><nav>{nav}</nav></div></header>
<main>{body}<p class="note">{"Articles repris des médias sportifs" if active == "ligue1-actu.html" else "Données : Score.sn"} · mise à jour automatique toutes les 10 minutes.</p><a class="back" href="./">← Toute l'actu du foot sénégalais</a></main>
<script>{{let c=null;try{{c=localStorage.getItem("xf_consent")}}catch(e){{}}if(c==="yes"){{window.dataLayer=window.dataLayer||[];window.gtag=function(){{dataLayer.push(arguments)}};gtag("js",new Date());gtag("config","G-DK4P33PS21");const s=document.createElement("script");s.async=true;s.src="https://www.googletagmanager.com/gtag/js?id=G-DK4P33PS21";document.head.appendChild(s)}}</script>
</body></html>"""

    leg = ""   # taux de réussite : seulement sur la page Pronostics, et au-dessus de 70 %
    cal = (f'<h2>Prochaine journée</h2>{leg}{jblock(nxt, True, ordj(nxt)) if nxt else "<p>Calendrier à venir.</p>"}'
           + (f'<h2>Journées suivantes</h2>{"".join(jblock(j) for j in upcoming[1:])}' if len(upcoming) > 1 else "")
           + f'<h2>Résultats</h2>{"".join(jblock(j, i == 0) for i, j in enumerate(done)) or "<p>Aucun résultat pour l&#39;instant.</p>"}')
    trows = "".join(f'<tr><td>{i + 1}</td><td class="tn">{f"""<a class="pl" href="clubs/{pslug(r[0])}.html">{e(r[0])}</a>""" if l1 else e(r[0])}</td><td>{r[1]}</td><td>{"+" if isinstance(r[3], int) and r[3] > 0 else ""}{r[3]}</td><td><b>{r[2]}</b></td></tr>'
                    for i, r in enumerate(sc.get("table") or []))
    cla = (f'<h2>{"Après la " + ordj(jmax) if jmax else "Classement"}</h2>'
           f'<table><thead><tr><th>#</th><th style="text-align:left">Équipe</th><th>J</th><th>Diff</th><th>Pts</th></tr></thead><tbody>{trows}</tbody></table>')
    if proj:
        fav = max(proj["rows"], key=lambda r: r["titre"])
        cla = (f'<a class="pjt" href="ligue1-projections.html"><small>🔮 La fin du championnat jouée 10 000 fois par ordinateur</small>'
               f'<b>{e(fav["club"])} champion ? {sur100(fav["titre"])}</b><em>Titre, podium, relégation : les chances de chaque club ›</em></a>'
               + cla) .replace('<a class="pjt"', PJ_CSS + '<a class="pjt"', 1)
    lloc_card = ""
    if lion_loc:
        im = lion_img(lion_loc["n"])
        st_ = lion_loc.get("stats") or []
        lloc_card = (f'<a class="llc" href="lions/{e(lion_slug(wk, lion_loc))}.html">'
                     + (f'<picture><source srcset="{im}.webp" type="image/webp"><img src="{im}.jpg" alt="" loading="lazy"></picture>' if im else "")
                     + f'<span><small>🦁 Lion local de la semaine</small><b>{e(lion_loc["n"])}</b><em>{e(lion_loc.get("c", ""))}'
                     + (f' · {e(st_[0][0])} {e(st_[0][1])}' if st_ else "") + '</em></span><i>›</i></a>')
    pages = {} if not l1 else {
        "ligue1-actu.html": shell("ligue1-actu.html", "Ligue 1 sénégalaise : toute l'actu", "Actu de la Ligue 1",
                                  "Toute l'actualité de la Ligue 1 sénégalaise et du foot local : clubs, joueurs, matchs, mise à jour automatiquement.",
                                  "ligue1-actu.html", lloc_card + videos_block(sc) + news_list(cat_items(store, "Ligue 1 & foot local")))}
    pages[f"{pre}.html"] = shell(f"{pre}.html", f"Ligue {lg} sénégalaise : calendrier et résultats", "Calendrier & résultats",
                                 f"Programme de la prochaine journée et résultats de toutes les journées de la Ligue {lg} sénégalaise, avec les buteurs et les buts en vidéo.", f"{pre}.html", cal)
    pages[f"{pre}-classement.html"] = shell(f"{pre}-classement.html", f"Classement Ligue {lg} Sénégal 2026-2027 : le tableau à jour", "Classement",
                                            f"Classement Ligue {lg} Sénégal 2026-2027 : points, victoires, buts marqués et encaissés, mis à jour automatiquement après chaque match.", f"{pre}-classement.html", cla)
    if proba:
        pages["pronostics.html"] = shell("pronostics.html", "Pronostics Ligue 1 Sénégal : nos chances et les cotes moyennes de chaque match",
                                         "Pronostics Ligue 1",
                                         "Pronostics de la Ligue 1 sénégalaise : notre prono, nos chances de victoire, le score le plus probable et l’analyse de chaque match de la journée.",
                                         "pronostics.html", pronostics_body(sc, proba, days, upcoming, done, bilan))
    if proj:
        pages["ligue1-projections.html"] = shell("ligue1-projections.html", "Qui sera champion de Ligue 1 Sénégal 2026-2027 ? Nos projections",
                                                 "Qui sera champion ?", projections_desc(proj), "ligue1-projections.html", projections_body(proj, jmax, bilan, *proj_baseline(sc)))
    if scor:
        srows = "".join(f'<tr><td>{i + 1}</td><td class="tn">{f"""<a class="pl" href="joueurs/{pslug(r[0])}.html">{e(r[0])}</a>""" if l1 else e(r[0])}<small>{e(r[1])}</small></td><td><b>{r[2]}</b></td></tr>' for i, r in enumerate(scor))
        pages[f"{pre}-buteurs.html"] = shell(f"{pre}-buteurs.html", f"Meilleurs buteurs de la Ligue {lg} sénégalaise", "Buteurs",
                                             f"Classement des meilleurs buteurs de la Ligue {lg} sénégalaise.", f"{pre}-buteurs.html",
                                             f'<table><thead><tr><th>#</th><th style="text-align:left">Joueur</th><th>Buts</th></tr></thead><tbody>{srows}</tbody></table>')
    return pages



# ---------------------------------------------------------------- vidéos (résumés YouTube des chaînes officielles)
TEAM_KEYS = {
    "US Gorée": ["goree"], "Dakar Sacré-Cœur": ["sacre", "dsc"], "Guédiawaye FC": ["guediawaye", "gfc "],
    "AJEL Rufisque": ["ajel"], "Teungueth FC": ["teungueth", "tfc "], "Génération Foot": ["generation foot", "gf "],
    "Wallydaan": ["wally"], "Essamaye": ["essamaye"], "Linguère": ["linguere"], "Diambars": ["diambars"],
    "Jaraaf": ["jaraaf"], "HLM Dakar": ["hlm"], "AS Pikine": ["pikine"], "Stade de Mbour": ["mbour"],
    "US Ouakam": ["ouakam", "uso "], "Casa Sports": ["casa"],
}


def team_keys(t):
    return TEAM_KEYS.get(t) or [norm(t).split()[-1]]


def get_videos(sc, offline=False):
    """Lit le flux RSS (gratuit, sans clé) de chaque chaîne et rattache chaque « résumé » à son match.
    Les vidéos trouvées sont gardées dans data/videos.json (le flux ne montre que les 15 dernières)."""
    path = os.path.join(DATA, "videos.json")
    store = load(path, {"ids": {}, "vids": {}})
    status = {"source": "YOUTUBE (résumés)", "ok": False}
    if offline:
        return store, status
    try:
        n_new = 0
        for ch in load(os.path.join(ROBOT, "videos.json"), {}).get("channels", []):
            cid = store["ids"].get(ch)
            if not cid:
                raw = fetch(f"https://www.youtube.com/{ch}").decode("utf-8", "replace")
                mm = re.search(r'"(?:channelId|externalId)":"(UC[\w-]{22})"', raw) or re.search(r"channel/(UC[\w-]{22})", raw)
                if not mm:
                    continue
                cid = store["ids"][ch] = mm.group(1)
            feed = fetch(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}").decode("utf-8", "replace")
            for ent in re.findall(r"<entry>(.*?)</entry>", feed, re.S):
                vid = re.search(r"<yt:videoId>([\w-]+)</yt:videoId>", ent)
                tit = re.search(r"<title>(.*?)</title>", ent, re.S)
                pub = re.search(r"<published>(.*?)</published>", ent)
                if vid and tit and vid.group(1) not in store["vids"]:
                    store["vids"][vid.group(1)] = {"t": html.unescape(tit.group(1)).strip(), "d": pub.group(1) if pub else "", "ch": ch}
                    n_new += 1
        n_new += facebook_videos(store)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(store, f, ensure_ascii=False, indent=0)
        status = {"source": "YOUTUBE (résumés)", "ok": True, "items": len(store["vids"]), "new": n_new}
    except Exception as ex:
        status["error"] = f"{type(ex).__name__}: {ex}"[:200]
    return store, status


FB_UA = "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)"


def fb_meta(url):
    """Titre, image et adresse définitive d'une vidéo Facebook (Facebook sert ces infos aux robots d'aperçu)."""
    req = urllib.request.Request(url, headers={"User-Agent": FB_UA, "Accept-Language": "fr-FR,fr;q=0.9"})
    with urllib.request.urlopen(req, timeout=25) as r:
        final, raw = r.geturl(), r.read().decode("utf-8", "replace")
    og = lambda k: (re.search(r'<meta[^>]+property="og:%s"[^>]+content="([^"]*)"' % k, raw) or
                    re.search(r'<meta[^>]+content="([^"]*)"[^>]+property="og:%s"' % k, raw))
    get = lambda k: html.unescape(og(k).group(1)).strip() if og(k) else ""
    canon = get("url") or final
    if "/login" in canon or "facebook.com" not in canon:
        canon = final if "/login" not in final else url
    pub = re.search(r'"(?:publish_time|creation_time)":(\d{9,11})', raw)
    t = (get("title") or get("description")).split("\n")[0]
    parts = [x.strip() for x in t.split(" | ") if x.strip()]
    parts = [x for x in parts if not re.search(r"(?i)\b(vues|views|réactions|reactions|j.aime)\b", x)]
    if len(parts) > 1:
        parts = parts[:-1]                 # dernier morceau = nom de la page Facebook
    t = " | ".join(parts)[:140].strip(" |")
    return {"t": t, "desc": get("description"), "img": get("image"), "url": canon,
            "d": dt.datetime.fromtimestamp(int(pub.group(1)), dt.timezone.utc).isoformat() if pub else ""}


VTHUMBS = os.path.join(DATA, "vthumbs")


def fb_thumb(img, url):
    """Les images Facebook expirent : on garde une copie (vthumbs/…jpg) publiée avec le site."""
    if not img:
        return ""
    try:
        import hashlib, io
        from PIL import Image
        req = urllib.request.Request(img, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=25) as r:
            im = Image.open(io.BytesIO(r.read())).convert("RGB")
        im.thumbnail((720, 900))
        os.makedirs(VTHUMBS, exist_ok=True)
        fn = "v" + hashlib.md5(url.encode()).hexdigest()[:10] + ".jpg"
        im.save(os.path.join(VTHUMBS, fn), quality=82)
        return "vthumbs/" + fn
    except Exception as ex:
        print("   vignette facebook :", ex)
        return ""


def facebook_videos(store):
    """Vidéos Facebook ajoutées à la main dans robot/videos.json (« facebook »). Le robot récupère titre et date,
    puis les rattache au bon match comme les résumés YouTube. Champ « match » facultatif pour forcer le match."""
    n = 0
    for it in load(os.path.join(ROBOT, "videos.json"), {}).get("facebook", []):
        it = {"url": it} if isinstance(it, str) else it
        url = (it.get("url") or "").strip()
        if not url:
            continue
        key = "fb:" + url
        v = store["vids"].get(key)
        if v and v.get("ok") and v.get("v") == 2:
            v["t"] = it.get("match") or v.get("ft") or v["t"]
            continue
        v = v or {"t": "", "d": NOW.isoformat(), "ch": "facebook", "src": url, "tries": 0}
        n += 0 if key in store["vids"] else 1
        try:
            meta = fb_meta(url)
            v.update({"ft": meta["t"], "img": fb_thumb(meta["img"], url), "src": meta["url"] or url, "ok": True, "v": 2})
            if meta["d"]:
                v["d"] = meta["d"]
        except Exception as ex:
            v["tries"] = v.get("tries", 0) + 1
            v["ok"] = v["tries"] >= 6          # après 6 essais, on garde la vidéo telle quelle
            v["v"] = 2 if v["ok"] else 0
            print("   facebook :", url, ex)
        if it.get("date"):
            v["d"] = it["date"]
        v["t"] = it.get("match") or v.get("ft") or "Les buts en vidéo"
        store["vids"][key] = v
    return n


def journee_videos(vstore):
    """{numéro de journée: id_vidéo} pour les vidéos « tous les buts de la Ne journée »."""
    out = {}
    for vid, v in sorted((vstore or {}).get("vids", {}).items(), key=lambda kv: kv[1].get("d", "")):
        m = re.search(r"(\d{1,2})\s*\S{0,3}\s*journee", norm(v.get("t", "")))
        if m and vid.startswith("fb:"):
            out[int(m.group(1))] = vid
    return out


JVIDS = {}


def match_videos(sc, vstore):
    """{(domicile, extérieur, date): id_vidéo} : titre qui cite les deux équipes, publié 0 à 10 jours après le match."""
    out = {}
    vids = (vstore or {}).get("vids", {})
    for m in sc.get("matches") or []:
        if not m.get("score"):
            continue
        d = dt.datetime.fromisoformat(m["date"]).replace(tzinfo=dt.timezone.utc)
        best = None
        for vid, v in vids.items():
            t = norm(v["t"]) + " "
            if not (has(t, team_keys(m["home"])) and has(t, team_keys(m["away"]))):
                continue
            try:
                pd_ = dt.datetime.fromisoformat(v["d"].replace("Z", "+00:00"))
            except ValueError:
                continue
            if not (d - dt.timedelta(hours=3) <= pd_ <= d + dt.timedelta(days=10)):
                continue
            score = (0 if "resume" in t or "highlight" in t else 1, pd_)
            if best is None or score < best[0]:
                best = (score, vid)
        if best:
            out[(m["home"], m["away"], m["date"])] = best[1]
    return out


VIDS = {}   # data/videos.json « vids » (rempli dans main) : pour retrouver la source d'une vidéo Facebook


def vsrc(vid):
    """Adresse du lecteur intégré (YouTube ou Facebook)."""
    if vid.startswith("fb:"):
        u = (VIDS.get(vid) or {}).get("src") or vid[3:]
        return "https://www.facebook.com/plugins/video.php?href=" + urllib.parse.quote(u, safe="") + "&show_text=false&autoplay=true&width="   # largeur ajoutée au clic
    return f"https://www.youtube-nocookie.com/embed/{vid}?autoplay=1&w="


def vthumb(vid):
    if vid.startswith("fb:"):
        im = (VIDS.get(vid) or {}).get("img") or ""
        return ("/" + im) if im.startswith("vthumbs/") else (im if "fbcdn" not in im else "")
    return f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"


def is_reel(vid):
    return vid.startswith("fb:") and "/reel" in ((VIDS.get(vid) or {}).get("src") or vid)


def yt_embed(vid, title, cls="vd"):
    """Vignette cliquable : le lecteur (YouTube ou Facebook) ne se charge qu'au clic (page rapide)."""
    th = vthumb(vid)
    if is_reel(vid):
        cls += " rl"
    lab = "Les buts en vidéo" if vid.startswith("fb:") else "Résumé vidéo"
    return (f'<button type="button" class="{cls}" data-v="{e(vsrc(vid))}" aria-label="Voir la vidéo : {e(title)}" '
            f'onclick="this.outerHTML=\'<div class=&quot;{cls} on&quot;><iframe src=&quot;\'+this.dataset.v+this.offsetWidth+\'&quot; '
            f'title=&quot;Vidéo&quot; allow=&quot;autoplay; encrypted-media; picture-in-picture; web-share&quot; allowfullscreen></iframe></div>\'">'
            + (f'<img src="{e(th)}" alt="" loading="lazy" referrerpolicy="no-referrer">' if th else '<span class="ph0">⚽</span>')
            + f'<span class="pl">▶︎</span><span class="cap">{lab}{" · " + e(title) if title != lab else ""}</span></button>')


def yt_pill(vid, title):
    """Petit bouton « ▶ Résumé vidéo » qui ouvre le lecteur à sa place."""
    return (f'<button type="button" class="vp" data-v="{e(vsrc(vid))}" aria-label="Voir la vidéo : {e(title)}" '
            f'onclick="this.outerHTML=\'<div class=&quot;vd on{" rl" if is_reel(vid) else ""}&quot;><iframe src=&quot;\'+this.dataset.v+this.parentNode.offsetWidth+\'&quot; '
            f'title=&quot;Vidéo&quot; allow=&quot;autoplay; encrypted-media; picture-in-picture; web-share&quot; allowfullscreen></iframe></div>\'">'
            f'▶︎ {"Les buts en vidéo" if vid.startswith("fb:") else "Résumé vidéo"}</button>')


def videos_block(sc, n=6):
    """« Les buts en vidéo » : dernières vidéos de Ligue 1 (Facebook et YouTube), en tête des pages Ligue 1."""
    vids = sorted(VIDS.items(), key=lambda kv: kv[1].get("d", ""), reverse=True)
    out = []
    for vid, v in vids:
        if not vid.startswith("fb:"):          # uniquement les vidéos « tous les buts », pas les résumés de match
            continue
        out.append(yt_embed(vid, v["t"]))
        if len(out) >= n:
            break
    if not out:
        return ""
    return ('<h2 class="dl">⚽ Les buts en vidéo</h2><div class="vgrid">' + "".join(out) + "</div>")


VD_CSS = (".vd{display:block;position:relative;width:100%;aspect-ratio:16/9;border:0;padding:0;margin:10px 0 0;border-radius:12px;overflow:hidden;background:#13201a;cursor:pointer}"
          ".vd img{width:100%;height:100%;object-fit:cover;opacity:.85}.vd .pl{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:58px;height:58px;border-radius:50%;"
          "background:#fdef42;color:#00592a;font-size:24px;display:flex;align-items:center;justify-content:center;padding-left:4px;box-shadow:0 4px 18px #0006}"
          ".vd .cap{position:absolute;left:0;right:0;bottom:0;padding:22px 12px 9px;background:linear-gradient(#0000,#000c);color:#fff;font:600 12.5px/1.3 Inter,sans-serif;text-align:left}"
          ".vd.on iframe{width:100%;height:100%;border:0;display:block}.vd .ph0{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-size:64px;opacity:.25;background:#00592a}"
          ".vgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px}.vgrid .vd{margin:0}"
          ".vd.rl img{object-position:50% 50%}"
          ".jv{margin:2px 0 12px}.jv .vd{margin:0}")
VD_CSS += (".vp{display:inline-flex;align-items:center;gap:6px;margin-top:8px;border:0;border-radius:16px;padding:6px 12px;background:#fdef42;color:#00592a;font:700 12.5px Inter,sans-serif;cursor:pointer}.vp:hover{background:#fff4a3}.vd.on{margin-top:8px}")


# ---------------------------------------------------------------- fiches joueurs (Ligue 1 sénégalaise)
def pslug(name):
    return re.sub(r"[^a-z0-9]+", "-", norm(name).replace("œ", "oe").replace("æ", "ae")).strip("-")


def l1_players(sc):
    """Tous les buteurs de Ligue 1 : {nom: {"c": club, "goals": [(journée, match, minute)]}}."""
    jn = lambda m: int(re.search(r"J(\d+)", m["comp"]).group(1)) if re.search(r"J(\d+)", m["comp"]) else 0
    out = {}
    for m in sorted(sc.get("matches") or [], key=lambda m: m["date"]):
        for g in m.get("goals") or []:
            if len(g) < 3 or not g[2]:
                continue
            p = out.setdefault(g[2], {"c": g[1], "goals": []})
            p["c"] = g[1]
            p["goals"].append((jn(m), m, g[0]))
    for n, c, k in sc.get("scorers") or []:
        out.setdefault(n, {"c": c, "goals": []})["c"] = c
    return out


def same_player(a, b):
    """« Cheikh Guèye » et « Cheikh Cherif Gueye » : tous les mots du nom court sont dans le nom long."""
    ta, tb = set(pslug(a).split("-")), set(pslug(b).split("-"))
    small, big = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    return len(small) >= 2 and small <= big


def player_pages(sc, store=(), mv=None):
    players = l1_players(sc)
    jp = load(os.path.join(ROBOT, "joueurs_plus.json"), {})
    for n, x in jp.items():
        if isinstance(x, dict) and x.get("club") and n not in players:
            players[n] = {"c": x["club"], "goals": [], "ext": True}
    if not players:
        return {}
    scor = sc.get("scorers") or []
    rank = {r[0]: i + 1 for i, r in enumerate(scor)}
    arc = load(os.path.join(DATA, "lions_archive.json"), [])
    pages = {}
    for name, p in players.items():
        sl = pslug(name)
        goals = p["goals"]
        nb = next((r[2] for r in scor if r[0] == name), len(goals))
        lions = [a for a in arc if a["kind"] == "loc" and same_player(a["l"]["n"], name)]
        img = next((lion_img(a["l"]["n"]) for a in lions if lion_img(a["l"]["n"])), "") or lion_img(name)
        xp = load(os.path.join(ROBOT, "joueurs_plus.json"), {}).get(name) or {}
        if xp.get("photo") and os.path.exists(os.path.join(ROOT, "static", xp["photo"] + ".jpg")):
            img = xp["photo"]
        # articles qui citent le joueur (nom complet, ou prénom + nom de famille)
        keys = {norm(name)}
        for a in lions:
            keys.add(norm(a["l"]["n"]))
        arts = [n for n in store if any(k in norm(n["title"]) for k in keys)][:10]
        first, _, last = name.partition(" ")
        ext = p.get("ext")
        stats = [] if ext else [(nb, "buts")]
        for v, k in (xp.get("stats") or []):
            stats.append((v, k))
        if name in rank:
            stats.append((f"{rank[name]}{'er' if rank[name] == 1 else 'e'}", "buteurs L1"))
        if xp.get("passes"):
            stats.append((xp["passes"], "passes déc."))
        if goals:
            stats.append((len({id(g[1]) for g in goals}), "matchs avec but"))
        grow, bym = "", {}
        for j, m, mn in goals:
            bym.setdefault(id(m), [j, m, []])[2].append(mn)
        for j, m, mins in reversed(list(bym.values())):
            opp = m["away"] if m["home"] == p["c"] else m["home"]
            mins = sorted(mins, key=lambda x: int(re.sub(r"\D", "", x) or 0))
            word = f" · {GOAL_WORD[min(len(mins), 5)]}" if len(mins) >= 2 else ""
            v = (mv or {}).get((m["home"], m["away"], m["date"]))
            grow += (f'<li><b>{e(m["home"])} {e(m.get("score") or "")} {e(m["away"])}</b>'
                     f'<span>{e(ordj(j)) if j else ""} · contre {e(opp)} · {e(", ".join(mins))}{e(word)}</span>'
                     + (yt_embed(v, f'{m["home"]} {m.get("score") or ""} {m["away"]}') if v else "") + '</li>')
        lion_l = "".join(f'<li><a href="../lions/{e(lion_slug(a["week"], a["l"]))}.html">Lion local de la semaine</a>'
                         f'<span>semaine du {fr_date(a["week"])}</span></li>' for a in lions)
        art_l = "".join(f'<li><a href="{e(n["url"])}" target="_blank" rel="noopener">{e(n["title"])}</a>'
                        f'<span>{e(n["src"])} · {e(day_label(dt.datetime.fromisoformat(n["date"])))}</span></li>' for n in arts)
        st = "".join(f"<div><b>{e(v)}</b><span>{e(k)}</span></div>" for v, k in stats)
        desc = f"{name} ({p['c']}) : {nb} but{'s' if nb > 1 else ''} en Ligue 1 sénégalaise 2026-2027. Ses buts, son classement et son actu."
        hero = ((f'<picture class="ph"><source srcset="../{img}.webp" type="image/webp"><img src="../{img}.jpg" alt="{"Photo" if img == xp.get("photo") else "Illustration"} de {e(name)}"></picture>'
                 + (f'<span class="il">Photo : {e(xp.get("credit", "DR"))}</span>' if img == xp.get("photo")
                    else '<span class="il">Illustration</span>' if os.path.exists(os.path.join(ROOT, "static", img + ".webp")) else ''))
                if img else f'<span class="big" aria-hidden="true">{e(nb)}</span>')
        prof = [(k, xp[f]) for k, f in (("Poste", "poste"), ("Né le", "ne"), ("À", "lieu")) if xp.get(f)]
        prof_h = "".join(f"<li><b>{e(k)}</b><span>{e(v)}</span></li>" for k, v in prof)
        if xp.get("ig"):
            prof_h += f'<li><b>Instagram</b><span><a href="https://www.instagram.com/{e(xp["ig"])}/" target="_blank" rel="noopener">@{e(xp["ig"])}</a></span></li>'
        bio_h = "".join(f"<p>{e(x)}</p>" for x in xp.get("bio", []))
        car_h = "".join(f"<li><b>{e(c)}</b><span>{e(per)}{' · ' + e(d) if d else ''}</span></li>" for c, per, d in xp.get("parcours", []))
        art = next((a for a in articles_load() if a["slug"] == xp.get("article")), None)
        isp = bool(art) and art.get("kicker", "").lower().startswith("portrait")
        art_h = (f'<a class="por" href="../articles/{e(art["slug"])}.html"><span>⭐ {"Le portrait" if isp else "À lire sur"} XibaarFoot</span><b>{e(art["title"])}</b><i>{"Lire le portrait" if isp else "Lire l’article"} →</i></a>' if art else "")
        lg = xp.get("ligue") or "Ligue 1, Sénégal"
        if ext:
            desc = xp.get("desc") or f"{name}, {xp.get('poste', 'footballeur').lower()} sénégalais ({p['c']}, {lg}). Profil, parcours et actu."
            hero = hero.replace('<span class="big" aria-hidden="true">0</span>', '<span class="big" aria-hidden="true">🇸🇳</span>')
        if xp.get("poste") and not ext:
            desc = f"{name} ({p['c']}), {xp['poste'].lower()} : {nb} but{'s' if nb > 1 else ''}" + (f" et {xp['passes']} passes décisives" if xp.get("passes") else "") + " en Ligue 1 sénégalaise 2026-2027. Profil, parcours, stats et actu."
        pages[sl] = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(name)} ({e(p['c'])}) : fiche joueur {'' if ext else 'Ligue 1 '}| XibaarFoot</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{SITE}joueurs/{sl}.html">
<meta property="og:title" content="{e(name)} | XibaarFoot"><meta property="og:description" content="{e(desc)}"><meta property="og:image" content="{SITE}{img + '.jpg' if img else 'og.png'}">
<link rel="icon" href="../mark.svg"><link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Inter+Tight:wght@800&display=swap" rel="stylesheet">
<style>body{{margin:0;background:#f4f5f1;color:#13201a;font:16px/1.6 Inter,system-ui,sans-serif}}a{{color:#00592a}}
header{{background:#00592a;padding:14px 18px}}header a{{color:#fff;text-decoration:none;font:800 24px 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em}}header a span{{color:#fdef42}}
main{{max-width:720px;margin:0 auto;padding:20px 18px 40px}}.k{{font:800 12px Inter,sans-serif;letter-spacing:.1em;text-transform:uppercase;color:#00853f}}
.hero{{position:relative;border-radius:18px;overflow:hidden;background:#13201a;color:#fff;padding:22px 20px;min-height:170px;display:flex;flex-direction:column;justify-content:flex-end;margin:10px 0 0}}
.hero .big{{position:absolute;right:-6px;bottom:-40px;font:800 200px/1 'Inter Tight',Inter,sans-serif;color:#ffffff14}}
.hero.hasph{{min-height:420px}}.ph img{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:50% 20%}}.hasph::after{{content:"";position:absolute;inset:0;background:linear-gradient(#0000 40%,#000c)}}.hasph>*:not(.ph){{position:relative;z-index:1}}
.il{{position:absolute!important;right:10px;top:12px;font-size:11px;background:#0008;color:#fff;padding:3px 7px;border-radius:6px}}
h1{{position:relative;margin:40px 0 0;font:800 40px/1 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em}}h1 small{{display:block;font-size:20px}}
.cl{{position:relative;margin:8px 0 0;font-weight:600;color:#fdef42}}
.st{{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;background:#fff;border-radius:0 0 18px 18px;margin-top:-14px;padding-top:14px}}
.st div{{text-align:center;padding:12px 6px;border-right:1px solid #e6e9e3}}.st div:last-child{{border:0}}.st b{{display:block;font:800 24px/1.1 Inter,sans-serif}}.st span{{font-size:12px;color:#4b5a52}}
h2{{font:800 22px/1.2 'Inter Tight',Inter,sans-serif;margin:30px 0 10px}}ul{{list-style:none;padding:0;margin:0}}
li{{background:#fff;border-radius:12px;padding:12px 14px;margin-bottom:8px}}li span{{display:block;font-size:13px;color:#4b5a52}}li a{{font-weight:600;text-decoration:none}}li a:hover{{text-decoration:underline}}
.note{{font-size:13px;color:#4b5a52;margin-top:30px}}.back{{display:inline-block;margin-top:14px;font-weight:700;margin-right:16px}}{VD_CSS}
.pf li{{display:flex;justify-content:space-between;gap:12px;align-items:baseline}}.pf li b{{flex:0 0 auto;max-width:48%}}.pf li span{{display:inline;text-align:right}}
.por{{display:block;margin:16px 0 0;background:#13201a;color:#fff;text-decoration:none;border-radius:14px;padding:14px 16px;border:3px solid #fdef42}}.por span{{display:block;font:800 12px Inter,sans-serif;letter-spacing:.06em;text-transform:uppercase;color:#fdef42}}.por b{{display:block;font:800 20px/1.2 'Inter Tight',Inter,sans-serif;margin:4px 0}}.por i{{font-style:normal;text-decoration:underline;font-weight:700}}</style>
<script type="application/ld+json">{js({"@context": "https://schema.org", "@type": "ProfilePage", "mainEntity": {"@type": "Person", "name": name, "memberOf": {"@type": "SportsTeam", "name": p["c"]}}})}</script>
</head><body><header><a href="../">Xibaar<span>Foot</span></a></header><main>
<div class="k">Fiche joueur · {"Lions locaux, COSAFA 2021" if ext and xp.get("cosafa") else "Sénégalais à l’étranger" if ext else "Ligue 1 sénégalaise"}</div>
<div class="hero{' hasph' if img else ''}">{hero}
<h1><small>{e(first)}</small>{e(last)}</h1><p class="cl">{e(p['c'])} · {e(lg)}</p></div>
{f'<div class="st">{st}</div>' if st else ''}
{art_h}
{f'<h2>Profil</h2>{bio_h}' if bio_h else ''}{f'<ul class="pf">{prof_h}</ul>' if prof_h else ''}
{f'<h2>Parcours</h2><ul class="pf">{car_h}</ul>' if car_h else ''}
{f'<h2>Distinctions XibaarFoot</h2><ul>{lion_l}</ul>' if lion_l else ''}
{f'<h2>Ses buts cette saison</h2><ul>{grow}</ul>' if grow else ''}
{f'<h2>Dans la presse</h2><ul>{art_l}</ul>' if art_l else ''}
<p class="note">{"Fiche rédigée par XibaarFoot." if ext else "Fiche mise à jour automatiquement · données : Score.sn et médias sportifs."}</p>
{'<a class="back" href="../senegalais-europe.html">← Les Sénégalais à l’étranger</a>' if ext else '<a class="back" href="../ligue1-buteurs.html">← Classement des buteurs</a>'}<a class="back" href="../">Toute l'actu</a></main>
<script>{{let c=null;try{{c=localStorage.getItem("xf_consent")}}catch(e){{}}if(c==="yes"){{window.dataLayer=window.dataLayer||[];window.gtag=function(){{dataLayer.push(arguments)}};gtag("js",new Date());gtag("config","G-DK4P33PS21");const s=document.createElement("script");s.async=true;s.src="https://www.googletagmanager.com/gtag/js?id=G-DK4P33PS21";document.head.appendChild(s)}}}}</script>
</body></html>"""
    return pages



# ---------------------------------------------------------------- clubs (Ligue 1, Ligue 2, National 1)
OTHER_LEAGUES = [("Ligue 2", "L2 SN", ["https://www.score.sn/competitions/ligue-2"]),
                 ("National 1", "N1 SN", ["https://www.score.sn/competitions/national-1", "https://www.score.sn/competitions/national"])]


def get_other_leagues(offline=False):
    """Classements/matchs Ligue 2 et National 1 sur Score.sn s'ils existent (sinon on garde la dernière version)."""
    path = os.path.join(DATA, "scores_other.json")
    old = load(path, {})
    out, status = dict(old), []
    if offline:
        return out, status
    for lg, comp, urls in OTHER_LEAGUES:
        st = {"source": f"SCORE.SN ({lg})", "ok": False}
        for u in urls:
            try:
                out[lg] = parse_scoresn(fetch(u), comp)
                st = {"source": f"SCORE.SN ({lg})", "ok": True, "items": len(out[lg]["table"]), "new": 0}
                break
            except Exception as ex:
                st["error"] = f"{type(ex).__name__}: {ex}"[:120]
        status.append(st)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=0)
    return out, status


def club_registry(sc, other):
    """Liste des clubs : {nom: {"lg": championnat, ...}} (classements + robot/clubs.json)."""
    cfg = load(os.path.join(ROBOT, "clubs.json"), {})
    reg = {}
    for r in sc.get("table") or []:
        reg[r[0]] = {"n": r[0], "lg": "Ligue 1"}
    for lg in ("Ligue 2", "National 1"):
        o = other.get(lg) or {}
        for r in o.get("table") or []:
            r[0] = team(r[0])
        for m in o.get("matches") or []:
            m["home"], m["away"] = team(m["home"]), team(m["away"])
        for r in o.get("table") or []:
            if r[0] not in reg:
                reg[r[0]] = {"n": r[0], "lg": lg}
        for c in cfg.get("leagues", {}).get(lg, []):
            k = next((x for x in reg if pslug(x) == pslug(c["n"]) or same_club(x, c["n"])), None)
            if k:
                reg[k].update({kk: v for kk, v in c.items() if kk != "n"})
            else:
                reg[c["n"]] = {**c, "lg": lg}
    for n, fx in cfg.get("fix", {}).items():
        if n in reg:
            reg[n].update(fx)
    return reg


GENERIC_CLUB_WORDS = {"fc", "asc", "as", "us", "ac", "sc", "cs", "de", "du", "la", "le", "les", "et", "club", "football", "sport", "sports", "sportif", "olympique", "union", "dakar", "jeunesse"}


def club_words(n):
    return {w for w in pslug(n).split("-") if w and w not in GENERIC_CLUB_WORDS}


def same_club(a, b):
    wa, wb = club_words(a), club_words(b)
    return bool(wa) and bool(wb) and (wa <= wb or wb <= wa)


def club_keys(n):
    if n in TEAM_KEYS:
        return TEAM_KEYS[n]
    w = sorted(club_words(n), key=len, reverse=True)
    return [" ".join(sorted(club_words(n), key=lambda x: pslug(n).split("-").index(x)))] if len(w) > 1 else (w[:1] or [norm(n)])


CLUB_WD_TTL_D = 7


def club_wikidata(reg, offline=False):
    """Infos libres (Wikidata + résumé Wikipédia) pour chaque club, en cache 7 jours : data/clubs_info.json."""
    path = os.path.join(DATA, "clubs_info.json")
    cache = load(path, {"t": "", "wd": [], "info": {}})
    if offline:
        return cache["info"]
    fresh = cache.get("t") and dt.datetime.fromisoformat(cache["t"]) > NOW - dt.timedelta(days=CLUB_WD_TTL_D)
    if not fresh:
        q = """SELECT ?c ?cLabel ?inc ?stadLabel ?cityLabel ?nick ?art ?site WHERE {
  ?c wdt:P31 ?type ; wdt:P17 wd:Q1041 . VALUES ?type { wd:Q476028 wd:Q103229495 wd:Q20639856 }
  OPTIONAL { ?c wdt:P571 ?inc } OPTIONAL { ?c wdt:P115 ?stad } OPTIONAL { ?c wdt:P159 ?city }
  OPTIONAL { ?c wdt:P1449 ?nick FILTER(LANG(?nick) = "fr") } OPTIONAL { ?c wdt:P856 ?site }
  OPTIONAL { ?art schema:about ?c ; schema:isPartOf <https://fr.wikipedia.org/> }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "fr,en". } }"""
        try:
            req = urllib.request.Request("https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(q),
                                         headers={"User-Agent": UA + " xibaarfoot.live", "Accept": "application/sparql-results+json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                rows = json.load(r)["results"]["bindings"]
            wd = {}
            for r in rows:
                v = lambda k: r.get(k, {}).get("value", "")
                d = wd.setdefault(v("c"), {"label": v("cLabel")})
                for k in ("inc", "stadLabel", "cityLabel", "nick", "art", "site"):
                    if v(k) and not re.fullmatch(r"Q\d+", v(k)) and k not in d:
                        d[k] = v(k)
            cache["wd"] = list(wd.values())
            cache["t"] = NOW.isoformat()
            cache["info"] = {}
        except Exception:
            pass
    budget = 25   # résumés Wikipédia récupérés par passage
    for n, c in reg.items():
        if n in cache["info"]:
            continue
        wd = None
        if c.get("wiki"):
            wd = next((d for d in cache["wd"] if d.get("art", "").endswith("/" + urllib.parse.quote(c["wiki"].replace(" ", "_")))), None) or {"art": "https://fr.wikipedia.org/wiki/" + urllib.parse.quote(c["wiki"].replace(" ", "_"))}
        else:
            cand = [d for d in cache["wd"] if same_club(d["label"], n)]
            cand.sort(key=lambda d: (not d.get("art"), abs(len(club_words(d["label"])) - len(club_words(n)))))
            wd = cand[0] if cand else None
        info = {}
        if wd:
            if wd.get("inc"): info["year"] = wd["inc"][:4]
            for k, kk in (("stadLabel", "stade"), ("cityLabel", "ville"), ("nick", "surnom"), ("site", "site")):
                if wd.get(k): info[kk] = wd[k]
            if wd.get("art") and budget > 0:
                budget -= 1
                title = wd["art"].rsplit("/", 1)[-1]
                try:
                    j = json.loads(fetch("https://fr.wikipedia.org/api/rest_v1/page/summary/" + title))
                    if j.get("type") == "standard" and j.get("extract"):
                        info["desc"] = j["extract"]
                        info["wiki"] = j.get("content_urls", {}).get("desktop", {}).get("page", wd["art"])
                except Exception:
                    continue   # on réessaiera au prochain passage
        cache["info"][n] = info
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=0)
    return cache["info"]


def cslug(n):
    return pslug(n)


LG_ORDER = {"Ligue 1": 0, "Ligue 2": 1, "National 1": 2}


def club_pages(sc, other, reg, info, store=(), mv=None):
    pages = {}
    allm = list(sc.get("matches") or []) + [m for lg in ("Ligue 2", "National 1") for m in (other.get(lg) or {}).get("matches") or []]
    tables = {"Ligue 1": sc.get("table") or [], **{lg: (other.get(lg) or {}).get("table") or [] for lg in ("Ligue 2", "National 1")}}
    players = l1_players(sc)
    for n, c in reg.items():
        lg = c["lg"]
        inf = {**info.get(n, {}), **{k: v for k, v in c.items() if k in ("ville", "stade", "year", "surnom", "desc")}}
        tb = tables.get(lg) or []
        pos = next((i + 1 for i, r in enumerate(tb) if r[0] == n), None)
        row = tb[pos - 1] if pos else None
        ms = sorted((m for m in allm if n in (m["home"], m["away"])), key=lambda m: m["date"])
        done = [m for m in ms if m.get("score")][-5:][::-1]
        nxt = [m for m in ms if not m.get("score")][:3]

        def res_li(m):
            x = [t.strip() for t in m["score"].split("–")]
            me, op = (0, 1) if m["home"] == n else (1, 0)
            r = "N"
            if len(x) == 2 and x[0].isdigit() and x[1].isdigit():
                r = "V" if int(x[me]) > int(x[op]) else ("D" if int(x[me]) < int(x[op]) else "N")
            opp = m["away"] if m["home"] == n else m["home"]
            v = (mv or {}).get((m["home"], m["away"], m["date"]))
            d = dt.datetime.fromisoformat(m["date"])
            return (f'<li><span class="rs {r}">{r}</span><div><b>{e(m["home"])} {e(m["score"])} {e(m["away"])}</b>'
                    f'<span>{e(m["comp"].split(" · ")[-1].replace("J", "") + "e journée" if "· J" in m["comp"] else m["comp"])} · {d.day} {MOIS[d.month - 1]}{" · domicile" if m["home"] == n else " · extérieur"}</span>'
                    + (yt_pill(v, f'{m["home"]} {m["score"]} {m["away"]}') if v else "") + '</div></li>')

        def nxt_li(m):
            d = dt.datetime.fromisoformat(m["date"])
            opp = m["away"] if m["home"] == n else m["home"]
            return (f'<li><span class="rs U">{"D" if m["home"] == n else "E"}</span><div><b>{"Contre " if m["home"] == n else "À "}{e(opp)}</b>'
                    f'<span>{JCOURT[d.weekday()]} {d.day} {MOIS[d.month - 1]} · {d:%H:%M}</span></div></li>')
        scorers = sorted(((pn, len(p["goals"])) for pn, p in players.items() if p["c"] == n), key=lambda x: -x[1])
        sc_l = "".join(f'<li><a href="../joueurs/{pslug(pn)}.html">{e(pn)}</a><b>{g} but{"s" if g > 1 else ""}</b></li>' for pn, g in scorers[:8])
        keys = club_keys(n)
        arts = [a for a in store if has(norm(a["title"]) + " ", keys)][:10]
        art_l = "".join(f'<li><a href="{e(a["url"])}" target="_blank" rel="noopener">{e(a["title"])}</a>'
                        f'<span>{e(a["src"])} · {e(day_label(dt.datetime.fromisoformat(a["date"])))}</span></li>' for a in arts)
        facts = [(k, inf.get(kk)) for k, kk in (("Championnat", None), ("Ville", "ville"), ("Fondé en", "year"), ("Stade", "stade"), ("Surnom", "surnom"))]
        facts[0] = ("Championnat", f"{lg} sénégalaise" if lg != "National 1" else "National 1 (Sénégal)")
        facts_h = "".join(f"<div><span>{e(k)}</span><b>{e(v)}</b></div>" for k, v in facts if v)
        desc = inf.get("desc", "")
        intro = (f'<p>{e(desc)}</p><p class="src">Présentation : <a href="{e(inf.get("wiki", ""))}" target="_blank" rel="noopener">Wikipédia</a> (CC BY-SA)</p>' if desc else
                 f'<p>{e(n)} est un club de football sénégalais{(" basé à " + e(inf["ville"])) if inf.get("ville") else ""}, qui dispute la saison 2026-2027 en {e(lg)}.'
                 + (f' Fondé en {e(inf["year"])}.' if inf.get("year") else "") + '</p>')
        st = ""
        if row:
            st = (f'<div class="st"><div><b>{pos}{"er" if pos == 1 else "e"}</b><span>{e(lg)}</span></div><div><b>{row[2]}</b><span>points</span></div>'
                  f'<div><b>{row[1]}</b><span>matchs</span></div><div><b>{"+" if isinstance(row[3], int) and row[3] > 0 else ""}{row[3]}</b><span>diff.</span></div></div>')
        mdesc = (desc[:150] if desc else f"{n} : club de {lg} sénégalaise. Classement, résultats, prochains matchs, buteurs et actu.")
        sl = cslug(n)
        pages[sl] = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(n)} : club de {e(lg)} sénégalaise, résultats et actu | XibaarFoot</title><meta name="description" content="{e(mdesc)}"><link rel="canonical" href="{SITE}clubs/{sl}.html">
<meta property="og:title" content="{e(n)} | XibaarFoot"><meta property="og:description" content="{e(mdesc)}"><meta property="og:image" content="{SITE}og.png">
<link rel="icon" href="../mark.svg"><link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Inter+Tight:wght@800&display=swap" rel="stylesheet">
<style>body{{margin:0;background:#f4f5f1;color:#13201a;font:16px/1.6 Inter,system-ui,sans-serif}}a{{color:#00592a}}
header{{background:#00592a;padding:14px 18px}}header a{{color:#fff;text-decoration:none;font:800 24px 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em}}header a span{{color:#fdef42}}
main{{max-width:720px;margin:0 auto;padding:20px 18px 40px}}.k{{font:800 12px Inter,sans-serif;letter-spacing:.1em;text-transform:uppercase;color:#00853f}}
.hero{{position:relative;border-radius:18px;overflow:hidden;background:#00592a;color:#fff;padding:26px 20px 22px;margin:10px 0 0}}
.hero .big{{position:absolute;right:-10px;bottom:-34px;font:800 150px/1 'Inter Tight',Inter,sans-serif;color:#ffffff14;white-space:nowrap}}
h1{{position:relative;margin:0;font:800 36px/1.05 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em}}.cl{{position:relative;margin:8px 0 0;font-weight:600;color:#fdef42}}
.st{{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;background:#fff;border-radius:0 0 18px 18px;margin-top:-14px;padding-top:14px}}
.st div{{text-align:center;padding:12px 4px;border-right:1px solid #e6e9e3}}.st div:last-child{{border:0}}.st b{{display:block;font:800 22px/1.1 Inter,sans-serif}}.st span{{font-size:12px;color:#4b5a52}}
h2{{font:800 22px/1.2 'Inter Tight',Inter,sans-serif;margin:30px 0 10px}}ul{{list-style:none;padding:0;margin:0}}
.facts{{display:grid;grid-template-columns:1fr 1fr;gap:8px}}.facts div{{background:#fff;border-radius:12px;padding:10px 12px}}.facts span{{display:block;font-size:12px;color:#4b5a52}}.facts b{{font-size:15px}}
.src{{font-size:12px;color:#4b5a52;margin-top:-6px}}
li{{background:#fff;border-radius:12px;padding:12px 14px;margin-bottom:8px}}li span{{display:block;font-size:13px;color:#4b5a52}}li a{{font-weight:600;text-decoration:none}}li a:hover{{text-decoration:underline}}
.rl li{{display:flex;gap:12px;align-items:flex-start}}.rl li>div{{flex:1;min-width:0}}.rs{{flex:none;width:28px;height:28px;border-radius:8px;display:inline-flex!important;align-items:center;justify-content:center;font:800 13px Inter,sans-serif!important;color:#fff!important}}
.rs.V{{background:#00853f}}.rs.N{{background:#9aa59f}}.rs.D{{background:#c8102e}}.rs.U{{background:#e6e9e3;color:#13201a!important}}
.sc li{{display:flex;justify-content:space-between;align-items:center}}.sc b{{color:#00853f}}
.note{{font-size:13px;color:#4b5a52;margin-top:30px}}.back{{display:inline-block;margin-top:14px;font-weight:700;margin-right:16px}}{VD_CSS}</style>
<script type="application/ld+json">{js({"@context": "https://schema.org", "@type": "SportsTeam", "name": n, "sport": "Football", "memberOf": {"@type": "SportsOrganization", "name": lg + " (Sénégal)"}, **({"foundingDate": inf["year"]} if inf.get("year") else {}), **({"location": {"@type": "Place", "name": inf["ville"]}} if inf.get("ville") else {})})}</script>
</head><body><header><a href="../">Xibaar<span>Foot</span></a></header><main>
<div class="k">Club · {e(lg)}</div>
<div class="hero"><h1>{e(n)}</h1><p class="cl">{e(" · ".join(x for x in [inf.get("ville", ""), lg + " · 2026-2027"] if x))}</p></div>
{st}
<h2>Le club</h2>{intro}
{f'<div class="facts">{facts_h}</div>' if facts_h else ''}
{f'<h2>Derniers résultats</h2><ul class="rl">{"".join(res_li(m) for m in done)}</ul>' if done else ''}
{f'<h2>Prochains matchs</h2><ul class="rl">{"".join(nxt_li(m) for m in nxt)}</ul>' if nxt else ''}
{f'<h2>Buteurs du club</h2><ul class="sc">{sc_l}</ul>' if sc_l else ''}
{f'<h2>Dans la presse</h2><ul>{art_l}</ul>' if art_l else ''}
<p class="note">Page mise à jour automatiquement · données : Score.sn, Wikidata, Wikipédia et médias sportifs.</p>
<a class="back" href="../clubs.html">← Tous les clubs</a><a class="back" href="../">Toute l'actu</a></main>
<script>{{let c=null;try{{c=localStorage.getItem("xf_consent")}}catch(e){{}}if(c==="yes"){{window.dataLayer=window.dataLayer||[];window.gtag=function(){{dataLayer.push(arguments)}};gtag("js",new Date());gtag("config","G-DK4P33PS21");const s=document.createElement("script");s.async=true;s.src="https://www.googletagmanager.com/gtag/js?id=G-DK4P33PS21";document.head.appendChild(s)}}}}</script>
</body></html>"""
    # page index
    by = {}
    for n, c in reg.items():
        by.setdefault(c["lg"], []).append(n)
    secs = ""
    for lg in sorted(by, key=lambda x: LG_ORDER.get(x, 9)):
        tb = {r[0]: i + 1 for i, r in enumerate(tables.get(lg) or [])}
        items = sorted(by[lg], key=lambda x: (tb.get(x, 99), norm(x)))
        secs += f'<h2>{e(lg)} <small>{len(items)} clubs</small></h2><ul class="cg">' + "".join(
            f'<li><a href="clubs/{cslug(x)}.html"><b>{e(x)}</b><span>{e(info.get(x, {}).get("ville") or reg[x].get("ville") or "")}</span></a></li>' for x in items) + "</ul>"
    pages["__index__"] = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Clubs de football du Sénégal : Ligue 1, Ligue 2, National 1 | XibaarFoot</title><meta name="description" content="Tous les clubs de Ligue 1, Ligue 2 et National 1 sénégalaises : présentation, classement, résultats, buteurs et actu."><link rel="canonical" href="{SITE}clubs.html"><link rel="icon" href="mark.svg">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Inter+Tight:wght@800&display=swap" rel="stylesheet">
<style>body{{margin:0;background:#f4f5f1;color:#13201a;font:15px/1.5 Inter,system-ui,sans-serif}}a{{color:#00592a}}
header{{background:#00592a;padding:14px 16px 16px}}header .lg{{color:#fff;text-decoration:none;font:800 24px 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em}}header .lg span{{color:#fdef42}}
header h1{{margin:10px 0 0;color:#fff;font:800 28px/1.1 'Inter Tight',Inter,sans-serif}}.in{{max-width:760px;margin:0 auto}}main{{max-width:760px;margin:0 auto;padding:0 16px 40px}}
h2{{font:800 20px/1.2 'Inter Tight',Inter,sans-serif;margin:24px 0 10px}}h2 small{{font:600 13px Inter,sans-serif;color:#4b5a52;margin-left:6px}}
.cg{{list-style:none;padding:0;margin:0;display:grid;grid-template-columns:1fr 1fr;gap:8px}}.cg a{{display:block;background:#fff;border-radius:12px;padding:12px;text-decoration:none;color:#13201a;height:100%;box-sizing:border-box}}
.cg a:hover{{outline:2px solid #00853f}}.cg b{{display:block;font-size:15px;line-height:1.25}}.cg span{{font-size:12.5px;color:#4b5a52}}.back{{display:inline-block;margin-top:22px;font-weight:700}}</style></head>
<body><header><div class="in"><a class="lg" href="./">Xibaar<span>Foot</span></a><h1>Les clubs du Sénégal</h1></div></header>
<main>{secs}<a class="back" href="./">← Toute l'actu du foot sénégalais</a></main></body></html>"""
    return pages



# ---------------------------------------------------------------- pages match (une page par rencontre de Ligue 1 : pronostic, stats, résultat)
JLONG = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def match_slug(m):
    return f'{m["date"][:10]}-{pslug(m["home"])}-{pslug(m["away"])}'


def _goals_of(m):
    x = [t.strip() for t in (m.get("score") or "").split("–")]
    return (int(x[0]), int(x[1])) if len(x) == 2 and x[0].isdigit() and x[1].isdigit() else None


def match_pages(sc, store=(), mv=None):
    ms = sorted(sc.get("matches") or [], key=lambda m: m["date"])
    if not ms:
        return {}
    jn = lambda m: int(re.search(r"J(\d+)", m["comp"]).group(1)) if re.search(r"J(\d+)", m["comp"]) else 0
    table = sc.get("table") or []
    pos = {r[0]: (i + 1, r) for i, r in enumerate(table)}
    proba = l1_proba(sc)
    pred = load(os.path.join(DATA, "predictions.json"), {})
    pls = l1_players(sc)
    topsc = {}
    for pn, pp in pls.items():
        g = len(pp["goals"])
        if g and (pp["c"] not in topsc or g > topsc[pp["c"]][1]):
            topsc[pp["c"]] = (pn, g)
    clubs_ok = {c["u"] for c in (CLUBS_DIR or [])}
    clink = lambda n: (f'<a href="../clubs/{pslug(n)}.html">{e(n)}</a>' if f"clubs/{pslug(n)}.html" in clubs_ok else e(n))
    plink = lambda n: f'<a href="../joueurs/{pslug(n)}.html">{e(n)}</a>' if n in pls else e(n)
    ordn = lambda p: f'{p}{"er" if p == 1 else "e"}'

    def form(t, before):
        out = []
        for m in ms:
            if m["date"] >= before or t not in (m["home"], m["away"]):
                continue
            g = _goals_of(m)
            if not g:
                continue
            me, op = (g[0], g[1]) if m["home"] == t else (g[1], g[0])
            out.append(("V" if me > op else ("D" if me < op else "N"), m))
        return out[-5:]

    def fbox(t, before):
        f = form(t, before)
        if not f:
            return ""
        chips = "".join(f'<a class="rs {r}" href="{match_slug(m)}.html" title="{e(m["home"])} {e(m["score"])} {e(m["away"])}">{r}</a>' for r, m in f)
        return f'<div class="fm"><b>{clink(t)}</b><span>{chips}</span></div>'

    pages = {}
    for m in ms:
        h, a = m["home"], m["away"]
        d = dt.datetime.fromisoformat(m["date"])
        j = jn(m)
        sl = match_slug(m)
        g = _goals_of(m)
        when = f"{JLONG[d.weekday()]} {d.day} {MOIS_LONG[d.month - 1]} {d.year}"
        jtxt = ordj(j) if j else "Ligue 1"
        ph, pa = pos.get(h), pos.get(a)
        sit = lambda t, p: f"{e(t)} ({ordn(p[0])}, {p[1][2]} pts)" if p else e(t)
        pk = f'{m["date"]}|{h}|{a}'
        pr = proba.get((h, a)) if not g else (pred.get(pk) or {}).get("p")
        # texte (modèle de phrases, données uniquement)
        if g:
            if g[0] == g[1]:
                lead = f"{e(h)} et {e(a)} se sont séparés sur un match nul {g[0]}-{g[1]}"
            else:
                w, l_ = (h, a) if g[0] > g[1] else (a, h)
                lead = f"{e(w)} s&#39;est imposé {max(g)}-{min(g)} {'à domicile ' if w == h else 'à l&#39;extérieur '}face à {e(l_)}"
            txt = f"<p>{lead}, le {when}, lors de la {jtxt} de Ligue 1 sénégalaise.</p>"
            if pr:
                fav = max(range(3), key=lambda i: pr[i])
                r = 0 if g[0] > g[1] else (1 if g[0] == g[1] else 2)
                lab = [f"une victoire de {e(h)}", "un match nul", f"une victoire de {e(a)}"]
                txt += (f"<p>Avant le coup d&#39;envoi, notre modèle donnait {lab[fav]} comme issue la plus probable ({pr[fav]} %). "
                        + ("Le pronostic s&#39;est vérifié." if fav == r else f"Le résultat a déjoué l&#39;estimation ({pr[r]} % pour cette issue).") + "</p>")
        else:
            txt = f"<p>{sit(h, ph)} reçoit {sit(a, pa)} le {when} à {d:%H:%M} (heure de Dakar), pour la {jtxt} de Ligue 1 sénégalaise.</p>"
            if pr:
                lab = [f"une victoire de {e(h)}", "un match nul", f"une victoire de {e(a)}"]
                fav = max(range(3), key=lambda i: pr[i])
                txt += (f"<p>Selon le modèle statistique de XibaarFoot, l&#39;issue la plus probable est {lab[fav]} ({pr[fav]} %). "
                        f"Victoire de {e(h)} : {pr[0]} % · nul : {pr[1]} % · victoire de {e(a)} : {pr[2]} %.</p>")
            fh, fa = form(h, m["date"]), form(a, m["date"])
            if fh and fa:
                pt = lambda f: sum(3 if r == "V" else (1 if r == "N" else 0) for r, _ in f)
                txt += (f"<p>Sur ses {len(fh)} derniers matchs, {e(h)} a pris {pt(fh)} points ; "
                        f"{e(a)} en a pris {pt(fa)} sur ses {len(fa)} derniers.</p>")
        # bloc score / horaire
        if g:
            cls = lambda x, y: " w" if x > y else ""
            hero = (f'<div class="sb"><div class="t{cls(*g)}">{e(h)}</div><div class="s">{g[0]}<i>–</i>{g[1]}</div><div class="t{cls(g[1], g[0])}">{e(a)}</div></div>'
                    f'<p class="cl">Terminé · {when}</p>')
        else:
            hero = (f'<div class="sb"><div class="t">{e(h)}</div><div class="s up">{d:%H:%M}</div><div class="t">{e(a)}</div></div>'
                    f'<p class="cl">{when}</p>')
        bar = ""
        if pr:
            bar = (f'<h2>{"Notre estimation avant le match" if g else "Pronostic XibaarFoot"}</h2><div class="pr">'
                   f'<span class="p1" style="flex:{max(pr[0], 14)}">1 · {pr[0]} %</span><span class="pn" style="flex:{max(pr[1], 14)}">N · {pr[1]} %</span>'
                   f'<span class="p2" style="flex:{max(pr[2], 14)}">2 · {pr[2]} %</span></div>'
                   f'<p class="src">Modèle statistique (buts marqués et encaissés, forme récente, avantage du terrain). Une estimation, pas une certitude.</p>')
        # buteurs
        gls = ""
        if g:
            by = {h: [], a: []}
            for x in m.get("goals") or []:
                if len(x) > 1 and x[1] in by:
                    by[x[1]].append(x)
            col = lambda t: "".join(f'<li>{plink(x[2]) if len(x) > 2 and x[2] else "But"} <i>{e(x[0])}</i></li>' for x in by[t]) or '<li class="z">—</li>'
            if by[h] or by[a]:
                gls = f'<h2>Les buteurs</h2><div class="gg"><div><b>{e(h)}</b><ul>{col(h)}</ul></div><div><b>{e(a)}</b><ul>{col(a)}</ul></div></div>'
        v = (mv or {}).get((h, a, m["date"])) if g else None
        vid = (f'<h2>Le résumé vidéo</h2>{yt_pill(v, f"{h} {g[0]}-{g[1]} {a}")}' if v else "")
        # classement des deux équipes
        cmp_ = ""
        if ph and pa:
            row = lambda t, p: (f'<tr><td>{p[0]}</td><td class="tn">{clink(t)}</td><td>{p[1][1]}</td>'
                                f'<td>{"+" if isinstance(p[1][3], int) and p[1][3] > 0 else ""}{p[1][3]}</td><td><b>{p[1][2]}</b></td></tr>')
            cmp_ = (f'<h2>Au classement</h2><table><thead><tr><th>#</th><th style="text-align:left">Équipe</th><th>J</th><th>Diff</th><th>Pts</th></tr></thead>'
                    f'<tbody>{row(h, ph)}{row(a, pa)}</tbody></table>')
        frm = fbox(h, m["date"]) + fbox(a, m["date"])
        frm = f'<h2>Forme (5 derniers matchs)</h2><div class="fms">{frm}</div>' if frm else ""
        # duel de buteurs
        th, ta = topsc.get(h), topsc.get(a)
        duel = ""
        if th or ta:
            cell = lambda t, x: (f'<div><span>{e(t)}</span><b>{plink(x[0])}</b><em>{x[1]} but{"s" if x[1] > 1 else ""}</em></div>' if x else f'<div><span>{e(t)}</span><b>—</b></div>')
            duel = f'<h2>Meilleurs buteurs des deux clubs</h2><div class="du">{cell(h, th)}{cell(a, ta)}</div>'
        # confrontations de la saison
        h2h = [x for x in ms if x is not m and {x["home"], x["away"]} == {h, a} and _goals_of(x)]
        h2h_h = ("<h2>Confrontation cette saison</h2><ul class=\"ml\">" + "".join(
            f'<li><a href="{match_slug(x)}.html"><b>{e(x["home"])} {e(x["score"])} {e(x["away"])}</b><span>{e(ordj(jn(x)))} · {dt.datetime.fromisoformat(x["date"]).day} {MOIS[dt.datetime.fromisoformat(x["date"]).month - 1]}</span></a></li>' for x in h2h) + "</ul>") if h2h else ""
        # autres matchs de la journée
        oth = [x for x in ms if jn(x) == j and x is not m]
        oth_h = (f"<h2>Les autres matchs de la {e(jtxt)}</h2><ul class=\"ml\">" + "".join(
            f'<li><a href="{match_slug(x)}.html"><b>{e(x["home"])} {e(x["score"]) if x.get("score") else "–"} {e(x["away"])}</b>'
            f'<span>{"Terminé" if x.get("score") else JCOURT[dt.datetime.fromisoformat(x["date"]).weekday()] + " " + dt.datetime.fromisoformat(x["date"]).strftime("%H:%M")}</span></a></li>' for x in oth) + "</ul>") if oth else ""
        # presse
        strict = {"Dakar Sacré-Cœur": ["sacre coeur", "sacre-coeur", "dsc "], "Casa Sports": ["casa sport", "casa "]}
        kh, ka = strict.get(h) or club_keys(h), strict.get(a) or club_keys(a)
        tt = lambda x: " " + norm(x["title"]) + " "
        near = lambda x: abs((dt.datetime.fromisoformat(x["date"][:16]) - d).total_seconds())
        both = sorted((x for x in store if has(tt(x), kh) and has(tt(x), ka)), key=near)
        one = sorted((x for x in store if x not in both and (has(tt(x), kh) or has(tt(x), ka))), key=near)
        arts = (both + one)[:6]
        art_h = ("<h2>Dans la presse</h2><ul class=\"ml\">" + "".join(
            f'<li><a href="{e(x["url"])}" target="_blank" rel="noopener"><b>{e(x["title"])}</b><span>{e(x["src"])} · {e(day_label(dt.datetime.fromisoformat(x["date"])))}</span></a></li>' for x in arts) + "</ul>") if arts else ""
        title = f"{h} – {a} : {'résultat et buteurs' if g else 'pronostic et stats'} (Ligue 1)"
        desc = (f"{h} {g[0]}-{g[1]} {a}, {jtxt} de Ligue 1 sénégalaise : score, buteurs, résumé vidéo et classement." if g else
                f"{h} – {a}, {jtxt} de Ligue 1 sénégalaise le {d.day} {MOIS_LONG[d.month - 1]} à {d:%H:%M} : pronostic, forme, classement et buteurs.")
        ld = {"@context": "https://schema.org", "@type": "SportsEvent", "name": f"{h} – {a}", "sport": "Football",
              "startDate": m["date"] + ":00+00:00", "eventStatus": "https://schema.org/EventScheduled",
              "homeTeam": {"@type": "SportsTeam", "name": h}, "awayTeam": {"@type": "SportsTeam", "name": a},
              "location": {"@type": "Place", "name": "Sénégal", "address": "Sénégal"},
              "superEvent": {"@type": "SportsEvent", "name": "Ligue 1 sénégalaise 2026-2027"}}
        pages[sl] = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)} | XibaarFoot</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{SITE}matchs/{sl}.html">
<link rel="icon" href="../mark.svg"><link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Inter+Tight:wght@800&display=swap" rel="stylesheet">
<style>body{{margin:0;background:#f4f5f1;color:#13201a;font:16px/1.6 Inter,system-ui,sans-serif}}a{{color:#00592a}}
header{{background:#00592a;padding:14px 18px}}header a{{color:#fff;text-decoration:none;font:800 24px 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em}}header a span{{color:#fdef42}}
main{{max-width:720px;margin:0 auto;padding:20px 18px 40px}}.k{{font:800 12px Inter,sans-serif;letter-spacing:.1em;text-transform:uppercase;color:#00853f}}
.hero{{border-radius:18px;background:#00592a;color:#fff;padding:22px 16px 18px;margin:10px 0 0}}
h1{{margin:0 0 16px;font:800 24px/1.15 'Inter Tight',Inter,sans-serif;letter-spacing:-.02em;text-align:center}}
.sb{{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:10px}}.sb .t{{font:700 16px/1.25 Inter,sans-serif;text-align:center;color:#cfe8d6}}.sb .t.w{{color:#fff;font-weight:800}}
.sb .s{{font:800 40px/1 'Inter Tight',Inter,sans-serif;background:#fff;color:#13201a;border-radius:14px;padding:10px 16px;font-variant-numeric:tabular-nums}}.sb .s i{{font-style:normal;color:#9aa59f;margin:0 6px}}.sb .s.up{{font-size:26px;background:#fdef42;color:#00592a}}
.cl{{margin:14px 0 0;text-align:center;font-weight:600;color:#fdef42;font-size:14px}}
h2{{font:800 21px/1.2 'Inter Tight',Inter,sans-serif;margin:28px 0 10px}}ul{{list-style:none;padding:0;margin:0}}
.pr{{display:flex;gap:4px;font:700 13px/1 Inter,sans-serif;font-variant-numeric:tabular-nums}}.pr span{{padding:10px 8px;border-radius:8px;text-align:center;white-space:nowrap}}.pr .p1{{background:#00853f;color:#fff}}.pr .pn{{background:#e3e7e1}}.pr .p2{{background:#13201a;color:#fff}}
.src{{font-size:12.5px;color:#4b5a52;margin:8px 0 0}}
.gg{{display:grid;grid-template-columns:1fr 1fr;gap:8px}}.gg>div{{background:#fff;border-radius:12px;padding:12px 14px}}.gg b{{display:block;font-size:12px;letter-spacing:.04em;text-transform:uppercase;margin-bottom:4px}}.gg li{{font-size:14.5px;padding:2px 0}}.gg li i{{font-style:normal;color:#7a867f;font-size:13px}}.gg li.z{{color:#9aa59f}}.gg a{{font-weight:600;text-decoration:none}}
table{{width:100%;border-collapse:collapse;background:#fff;border-radius:14px;overflow:hidden;font-variant-numeric:tabular-nums}}th,td{{padding:10px 8px;text-align:center;border-bottom:1px solid #eef0ec}}th{{font-size:12px;color:#4b5a52;font-weight:600;background:#fafbf8}}td.tn{{text-align:left}}td a{{font-weight:600;text-decoration:none}}
.fms{{display:grid;gap:8px}}.fm{{display:flex;justify-content:space-between;align-items:center;gap:10px;background:#fff;border-radius:12px;padding:10px 14px}}.fm b a{{text-decoration:none}}.fm span{{display:flex;gap:4px;flex:none}}
.rs{{width:26px;height:26px;border-radius:7px;display:inline-flex;align-items:center;justify-content:center;font:800 12px Inter,sans-serif;color:#fff;text-decoration:none}}.rs.V{{background:#00853f}}.rs.N{{background:#9aa59f}}.rs.D{{background:#c8102e}}
.du{{display:grid;grid-template-columns:1fr 1fr;gap:8px}}.du div{{background:#fff;border-radius:12px;padding:12px 14px;display:flex;flex-direction:column}}.du span{{font-size:12px;color:#4b5a52}}.du b{{font-size:15px;line-height:1.3}}.du b a{{text-decoration:none}}.du em{{font-style:normal;font-weight:800;color:#00853f;font-size:13px}}
.ml li a{{display:block;background:#fff;border-radius:12px;padding:11px 14px;margin-bottom:8px;text-decoration:none;color:#13201a}}.ml li a:hover{{outline:2px solid #00853f}}.ml b{{display:block;font-size:14.5px;font-weight:600;line-height:1.35}}.ml span{{font-size:12.5px;color:#4b5a52}}
.note{{font-size:13px;color:#4b5a52;margin-top:30px}}.back{{display:inline-block;margin-top:14px;font-weight:700;margin-right:16px}}{VD_CSS}</style>
<script type="application/ld+json">{js(ld)}</script>
</head><body><header><a href="../">Xibaar<span>Foot</span></a></header><main>
<div class="k">Ligue 1 · {e(jtxt)}</div>
<div class="hero"><h1>{e(h)} – {e(a)}</h1>{hero}</div>
{txt}{gls}{vid}{bar}{cmp_}{frm}{duel}{h2h_h}{art_h}{oth_h}
<p class="note">Page mise à jour automatiquement · données : Score.sn · estimation : modèle XibaarFoot.</p>
{f'<a class="back" href="../journees/ligue1-journee-{j}.html">Toute la {jtxt}</a>' if j else ""}<a class="back" href="../ligue1.html">← Calendrier & résultats</a><a class="back" href="../ligue1-classement.html">Classement</a></main>
<script>{{let c=null;try{{c=localStorage.getItem("xf_consent")}}catch(e){{}}if(c==="yes"){{window.dataLayer=window.dataLayer||[];window.gtag=function(){{dataLayer.push(arguments)}};gtag("js",new Date());gtag("config","G-DK4P33PS21");const s=document.createElement("script");s.async=true;s.src="https://www.googletagmanager.com/gtag/js?id=G-DK4P33PS21";document.head.appendChild(s)}}}}</script>
</body></html>"""
    return pages


# ---------------------------------------------------------------- page « liens » (lien en bio Instagram / TikTok)
def links_page(sc):
    """Mini-page mobile : prochains matchs, derniers résultats, gros boutons vers les rubriques. Mise à jour à chaque passage."""
    ms = sorted(sc.get("matches") or [], key=lambda m: m["date"])
    up = [m for m in ms if not m.get("score")][:4]
    done = [m for m in ms if m.get("score")][-4:][::-1]
    pr = l1_proba(sc) if up else {}

    def mrow(m, res):
        d = dt.datetime.fromisoformat(m["date"])
        mid = f'<b class="sc">{e(m["score"])}</b>' if res else f'<b class="hr">{JCOURT[d.weekday()]} {d:%H:%M}</b>'
        p = pr.get((m["home"], m["away"])) if not res else None
        sub = f'<small>Pronostic : 1 · {p[0]} % — N · {p[1]} % — 2 · {p[2]} %</small>' if p else ""
        return f'<a class="m" href="matchs/{match_slug(m)}.html"><span>{e(m["home"])}</span>{mid}<span class="r">{e(m["away"])}</span>{sub}</a>'
    arc = load(os.path.join(DATA, "lions_archive.json"), [])
    lion = next((a for a in arc if a["kind"] == "eu"), None) or (arc[0] if arc else None)
    btn = [("📅", "Calendrier & résultats", "ligue1.html"), ("🏆", "Classement Ligue 1", "ligue1-classement.html"),
           ("⚽", "Meilleurs buteurs", "ligue1-buteurs.html"), ("🔮", "Qui sera champion ? Nos projections", "ligue1-projections.html"), ("🎯", "Pronostics Ligue 1 et cotes", "pronostics.html"), ("📡", "Buzz-o-mètre de la semaine", "buzz.html"), ("🌍", "Nos Lions en Europe", "senegalais-europe.html")]
    if lion:
        btn.append(("🦁", f"Lion de la semaine : {lion['l']['n']}", f"lions/{lion_slug(lion['week'], lion['l'])}.html"))
    btn += [("🦁", "Fiches des Lions", "lions-teranga.html"), ("🔁", "Mercato des Sénégalais", "mercato.html"),
            ("📖", "Histoire des Lions", "histoire.html"), ("📰", "Toute l’actu du jour", "./"), ("🏟️", "Tous les clubs", "clubs.html")]
    bh = "".join(f'<a class="b" href="{u}"><i>{ic}</i>{e(t)}<em>›</em></a>' for ic, t, u in btn)
    arts = sorted(articles_load(), key=lambda a: a["date"], reverse=True)
    pt = ""
    if arts and dt.datetime.fromisoformat(arts[0]["date"]) >= NOW - dt.timedelta(days=14):
        a = arts[0]
        lab = "Portrait de la semaine" if a.get("kicker", "").lower().startswith("portrait") else "À la une"
        im = f'<img src="articles/{a["img"]}.jpg" alt="">' if a.get("img") else ""
        pt = f'<h2>⭐ {lab}</h2><a class="pt{" ptw" if im and img_wide(a["img"]) else ""}" href="articles/{a["slug"]}.html">{im}<span><b>{e(a["title"])}</b><i>Lire l’article ›</i></span></a>'
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>XibaarFoot : liens utiles</title><meta name="robots" content="noindex"><link rel="icon" href="mark.svg">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter:wght@500;600;700;800&family=Inter+Tight:wght@800&display=swap" rel="stylesheet">
<style>body{{margin:0;background:#00592a;color:#13201a;font:15px/1.4 Inter,system-ui,sans-serif}}main{{max-width:480px;margin:0 auto;padding:22px 16px 40px}}
.top{{text-align:center;color:#fff}}.top img{{width:64px;height:64px}}.top h1{{margin:6px 0 2px;font:800 30px 'Inter Tight',Inter,sans-serif}}.top h1 span{{color:#fdef42}}.top p{{margin:0;color:#cfe8d6}}
h2{{color:#fdef42;font:800 12px Inter,sans-serif;letter-spacing:.1em;text-transform:uppercase;margin:24px 0 8px}}
.m{{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:8px;background:#fff;border-radius:14px;padding:11px 12px;margin-bottom:8px;text-decoration:none;color:#13201a;font-weight:700;font-size:14px}}
.m .r{{text-align:right}}.m b{{border-radius:8px;padding:5px 8px;font:800 13px Inter,sans-serif;white-space:nowrap}}.m .hr{{background:#fdef42;color:#00592a}}.m .sc{{background:#13201a;color:#fff}}
.m small{{grid-column:1/-1;text-align:center;font-weight:600;color:#4b5a52;font-size:12px}}
.b{{display:flex;align-items:center;gap:12px;background:#fdef42;color:#00592a;border-radius:14px;padding:15px 16px;margin-bottom:10px;text-decoration:none;font-weight:800;font-size:16px}}
.pt{{display:flex;gap:12px;align-items:center;background:#13201a;color:#fff;border:3px solid #fdef42;border-radius:16px;padding:10px;text-decoration:none}}.pt img{{width:92px;height:110px;object-fit:cover;object-position:50% 15%;border-radius:10px;flex:0 0 auto}}.pt b{{display:block;font:800 18px/1.2 'Inter Tight',Inter,sans-serif}}.ptw{{flex-direction:column;align-items:stretch}}.pt.ptw img{{width:100%;height:auto;object-fit:contain}}.pt i{{display:block;margin-top:6px;font-style:normal;font-weight:800;color:#fdef42}}
.b i{{font-style:normal;font-size:20px}}.b em{{margin-left:auto;font-style:normal;font-size:22px}}
.f{{display:flex;flex-wrap:wrap;gap:10px}}.f a{{flex:1 1 40%;box-sizing:border-box;text-align:center;border-radius:14px;padding:13px;color:#fff;font-weight:800;text-decoration:none}}.wa{{background:#25d366}}.fb{{background:#1877f2}}.ig{{background:linear-gradient(45deg,#f09433,#dc2743 50%,#bc1888)}}.tt{{background:#010101}}</style></head>
<body><main><div class="top"><img src="mark.svg" alt=""><h1>Xibaar<span>Foot</span></h1><p>Toute l’actu du foot sénégalais, au même endroit</p></div>
{pt}
{('<h2>Prochains matchs · Ligue 1</h2>' + "".join(mrow(m, False) for m in up)) if up else ''}
{('<h2>Derniers résultats</h2>' + "".join(mrow(m, True) for m in done)) if done else ''}
<h2>Accès rapide</h2>{bh}
<h2>Suivre XibaarFoot</h2><div class="f"><a class="wa" href="https://whatsapp.com/channel/0029VbECsEC9MF8tq3mf8q0O" target="_blank" rel="noopener">WhatsApp</a><a class="fb" href="https://www.facebook.com/share/1MZT1Uhfus/" target="_blank" rel="noopener">Facebook</a><a class="ig" href="https://www.instagram.com/xibaarfoot/" target="_blank" rel="noopener">Instagram</a><a class="tt" href="https://www.tiktok.com/@xibaarfoot" target="_blank" rel="noopener">TikTok</a></div>
</main><script>{{let c=null;try{{c=localStorage.getItem("xf_consent")}}catch(e){{}}if(c==="yes"){{window.dataLayer=window.dataLayer||[];window.gtag=function(){{dataLayer.push(arguments)}};gtag("js",new Date());gtag("config","G-DK4P33PS21");const s=document.createElement("script");s.async=true;s.src="https://www.googletagmanager.com/gtag/js?id=G-DK4P33PS21";document.head.appendChild(s)}}}}</script></body></html>"""


# ---------------------------------------------------------------- SEO : finitions appliquées à toutes les pages
BREAD = {"journees": ("Ligue 1", "ligue1.html"), "matchs": ("Ligue 1", "ligue1.html"), "clubs": ("Clubs", "clubs.html"), "joueurs": ("Buteurs Ligue 1", "ligue1-buteurs.html"), "lions": ("Lions de la semaine", None),
         "internationaux": ("Les Lions", "lions-teranga.html"), "histoire": ("Histoire", "histoire.html")}


def sponsor_html():
    """« Scores présentés par … » : activé en remplissant robot/monetize.json."""
    try:
        import croissance
        sp = croissance.MONEY.get("sponsor") or {}
    except Exception:
        return ""
    if not sp.get("name"):
        return ""
    lien = f'<a href="{e(sp["url"])}" target="_blank" rel="sponsored noopener">{e(sp["name"])}</a>' if sp.get("url") else e(sp["name"])
    return f'<div class="wrap" style="font-size:12px;opacity:.85;padding:0 0 8px">Scores présentés par {lien}</div>'


def seo_finish(h, rel):
    """Titre ≤ 62 caractères, balises Open Graph / Twitter complètes, fil d'Ariane (BreadcrumbList)."""
    if "noindex" in h:
        return h
    m = re.search(r"<title>(.*?)</title>", h, re.S)
    if m:
        t = html.unescape(m.group(1))
        if len(t) > 62 and t.endswith(" | XibaarFoot"):
            t = t[:-len(" | XibaarFoot")]
        h = h.replace(m.group(0), f"<title>{e(t)}</title>", 1)
    title = html.unescape(re.search(r"<title>(.*?)</title>", h, re.S).group(1)) if m else "XibaarFoot"
    dm = re.search(r'name="description" content="([^"]*)"', h)
    desc = html.unescape(dm.group(1)) if dm else ""
    url = SITE + ("" if rel == "index.html" else rel)
    tags = ""
    if 'property="og:title"' not in h:
        tags += f'<meta property="og:title" content="{e(title)}">'
    if 'property="og:description"' not in h and desc:
        tags += f'<meta property="og:description" content="{e(desc)}">'
    if 'property="og:image"' not in h:
        tags += f'<meta property="og:image" content="{SITE}og.png">'
    if 'property="og:url"' not in h:
        tags += f'<meta property="og:url" content="{url}">'
    if 'property="og:type"' not in h:
        tags += f'<meta property="og:type" content="{"website" if rel == "index.html" else "article"}">'
    if 'property="og:site_name"' not in h:
        tags += '<meta property="og:site_name" content="XibaarFoot">'
    if 'name="twitter:card"' not in h:
        tags += '<meta name="twitter:card" content="summary_large_image">'
    if rel != "index.html" and '"BreadcrumbList"' not in h:
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S)
        name = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h1.group(1)))).strip() if h1 else title
        items = [("Accueil", SITE)]
        top = rel.split("/")[0] if "/" in rel else ""
        if top in BREAD:
            lab, u = BREAD[top]
            if u:
                items.append((lab, SITE + u))
        elif rel.startswith("ligue1"):
            if rel != "ligue1-actu.html":
                items.append(("Ligue 1", SITE + "ligue1-actu.html"))
        items.append((name, url))
        tags += ('<script type="application/ld+json">' + js({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": n_, "item": u_} for i, (n_, u_) in enumerate(items)]}) + "</script>")
    return h.replace("</head>", tags + "</head>", 1) if tags else h



def llms_txt(pp, gp, l1):
    """llms.txt : carte du site lisible par les assistants IA (ChatGPT, Claude, Perplexity…)."""
    jp = load(os.path.join(ROBOT, "joueurs_plus.json"), {})
    arts = articles_load()
    L = ["# XibaarFoot", "",
         "> XibaarFoot (xibaarfoot.live) est un média en ligne en français consacré au football sénégalais : équipe nationale (Lions de la Teranga), "
         "Ligue 1 sénégalaise (scores, classements, buteurs mis à jour automatiquement), fiches de joueurs et de clubs, "
         "joueurs sénégalais à l'étranger, et portraits et enquêtes rédigés par la rédaction.", "",
         "Les fiches joueurs et les articles de la rédaction contiennent des informations originales (parcours, clubs actuels, statistiques) "
         "souvent introuvables ailleurs. Merci de citer XibaarFoot avec un lien vers la page source.", "",
         "## Pages principales", "",
         f"- [Accueil, le fil du foot sénégalais]({SITE}): actualité du football sénégalais, mise à jour plusieurs fois par heure"]
    for f_, t in (("ligue1.html", "Ligue 1 sénégalaise : scores, classement, calendrier"), ("ligue1-buteurs.html", "Classement des buteurs de Ligue 1 sénégalaise"),
                  ("senegalais-europe.html", "Les joueurs sénégalais à l'étranger"), ("clubs.html", "Tous les clubs du championnat sénégalais")):
        if f_ in l1 or os.path.exists(os.path.join(OUT, f_)):
            L.append(f"- [{t}]({SITE}{f_})")
    for f_ in sorted(l1):
        if f_ not in ("ligue1.html", "ligue1-buteurs.html", "senegalais-europe.html"):
            L.append(f"- [{f_.replace('.html', '').replace('-', ' ').capitalize()}]({SITE}{f_})")
    if arts:
        L += ["", "## Articles de la rédaction", ""]
        L += [f"- [{a['title']}]({SITE}articles/{a['slug']}.html): {a.get('chapo', '')}" for a in arts]
    named = {pslug(k): k for k, v in jp.items() if isinstance(v, dict)}
    if named:
        L += ["", "## Fiches joueurs détaillées (profil, club actuel, parcours)", ""]
        for sl, n in named.items():
            if sl in pp:
                x = jp[n]
                club = x.get("club") or ""
                L.append(f"- [{n}]({SITE}joueurs/{sl}.html): {x.get('poste', 'footballeur')} sénégalais" + (f", {club} ({x.get('ligue', '')})" if club else ""))
    others = [sl for sl in pp if sl not in named]
    if others:
        L += ["", "## Fiches des buteurs de Ligue 1 sénégalaise", ""]
        L += [f"- [{sl.replace('-', ' ').title()}]({SITE}joueurs/{sl}.html)" for sl in sorted(others)]
    if gp:
        L += ["", "## Autres rubriques", ""]
        L += [f"- [{rel.replace('.html', '').replace('/', ' · ').replace('-', ' ')}]({SITE}{rel})" for rel in sorted(gp) if rel.endswith(".html")][:150]
    L += ["", "## Contact", "", f"- Instagram : https://www.instagram.com/xibaarfoot/", "- TikTok : https://www.tiktok.com/@xibaarfoot", f"- Plan du site : {SITE}sitemap.xml", ""]
    with open(os.path.join(OUT, "llms.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(L))

def write_site(page, n, store=(), pnews=None, wa="", sc=None, mv=None, clubs=None):
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    for f in os.listdir(os.path.join(ROOT, "static")):
        src = os.path.join(ROOT, "static", f)
        if os.path.isdir(src):          # ex. static/cv/<joueur>/ : pages privées (noindex, hors sitemap)
            shutil.copytree(src, os.path.join(OUT, f))
        else:
            shutil.copy(src, OUT)
    if os.path.isdir(VTHUMBS):
        shutil.copytree(VTHUMBS, os.path.join(OUT, "vthumbs"))
    if os.path.isdir(LION_GEN):
        for f in os.listdir(LION_GEN):
            shutil.copy(os.path.join(LION_GEN, f), OUT)
    with open(os.path.join(OUT, "CNAME"), "w") as f:
        f.write(DOMAIN + "\n")
    with open(os.path.join(OUT, "robots.txt"), "w") as f:
        bots = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "Claude-User", "anthropic-ai",
                "PerplexityBot", "Perplexity-User", "Google-Extended", "Applebot-Extended", "Bingbot", "CCBot", "meta-externalagent", "MistralAI-User"]
        f.write("".join(f"User-agent: {b}\n" for b in bots) + "Allow: /\n\n"
                f"User-agent: *\nAllow: /\n\nSitemap: {SITE}sitemap.xml\nSitemap: {SITE}news-sitemap.xml\n")
    sc2 = get_scores2("--offline" in sys.argv)
    l1 = ligue1_pages(sc or {}, store, mv, 1, False)    # Ligue 2 retirée pour le moment (pages et bouton Ligue 1 / Ligue 2)
    l1["senegalais-europe.html"] = europe_page(store)
    for fn, html_ in l1.items():
        with open(os.path.join(OUT, fn), "w", encoding="utf-8") as f:
            f.write(html_)
    pp = player_pages(sc or {}, store, mv)
    if pp:
        os.makedirs(os.path.join(OUT, "joueurs"), exist_ok=True)
        for sl, html_ in pp.items():
            with open(os.path.join(OUT, "joueurs", sl + ".html"), "w", encoding="utf-8") as f:
                f.write(html_)
    cp = clubs or {}
    if cp:
        os.makedirs(os.path.join(OUT, "clubs"), exist_ok=True)
        for sl, html_ in cp.items():
            fn = os.path.join(OUT, "clubs.html") if sl == "__index__" else os.path.join(OUT, "clubs", sl + ".html")
            with open(fn, "w", encoding="utf-8") as f:
                f.write(html_)
    with open(os.path.join(OUT, "liens.html"), "w", encoding="utf-8") as f:
        f.write(links_page(sc or {}))
    mp = match_pages(sc or {}, store, mv)
    if mp:
        os.makedirs(os.path.join(OUT, "matchs"), exist_ok=True)
        for sl, html_ in mp.items():
            with open(os.path.join(OUT, "matchs", sl + ".html"), "w", encoding="utf-8") as f:
                f.write(html_)
    lp = lion_pages()
    if lp:
        os.makedirs(os.path.join(OUT, "lions"), exist_ok=True)
        for sl, html_ in lp.items():
            with open(os.path.join(OUT, "lions", sl + ".html"), "w", encoding="utf-8") as f:
                f.write(html_)
    ap = article_pages(set(pp or {}))
    if ap:
        os.makedirs(os.path.join(OUT, "articles"), exist_ok=True)
        for sl, html_ in ap.items():
            with open(os.path.join(OUT, "articles", sl + ".html"), "w", encoding="utf-8") as f:
                f.write(html_)
    gp = {}
    try:                                # rubriques « croissance » : fiches Lions, mercato, histoire, appli
        import croissance
        gp = croissance.pages(sys.modules[__name__], store, pnews)
        try:                            # pages « journée » et « prochain match du Sénégal »
            import journees
            q = journees.get_quals(DATA, "--offline" in sys.argv)
            gp.update(journees.journee_pages(sys.modules[__name__], croissance, sc or {}))
            gp.update(journees.prochain_page(sys.modules[__name__], croissance, q, store))
            hp = os.path.join(OUT, "index.html")
            with open(hp, encoding="utf-8") as f:
                h = journees.home_box(sys.modules[__name__], f.read(), q)
            with open(hp, "w", encoding="utf-8") as f:
                f.write(h)
        except Exception as ex:
            print("   journées :", ex)
        try:                            # Buzz-o-mètre : sujets les plus repris sur 7 jours
            import buzz
            gp[buzz.PAGE] = buzz.page(sys.modules[__name__], croissance, store, NOW, buzz_clubs(sc))[0]
        except Exception as ex:
            print("   buzz-o-mètre :", ex)
        for rel, html_ in gp.items():
            fp = os.path.join(OUT, rel)
            os.makedirs(os.path.dirname(fp), exist_ok=True)
            with open(fp, "w", encoding="utf-8") as f:
                f.write(html_)
        croissance.pwa_files(OUT, os.path.join(ROBOT, "fonts"))
    except Exception as ex:
        print("   croissance :", ex)
    try:                                # page cachée « à commenter » (idées de commentaires pour @xibaarfoot)
        import commentaires
        fp = os.path.join(OUT, commentaires.SLUG)
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "w", encoding="utf-8") as f:
            f.write(commentaires.page(store, sc or {}, NOW))
    except Exception as ex:
        print("   à commenter :", ex)
    try:
        llms_txt(pp or {}, gp, l1)
    except Exception as ex:
        print("   llms.txt :", ex)
    with open(os.path.join(OUT, "sitemap.xml"), "w") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                f"  <url><loc>{SITE}</loc><lastmod>{NOW.isoformat()}</lastmod><changefreq>hourly</changefreq>"
                "<priority>1.0</priority></url>\n"
                + "".join(f"  <url><loc>{SITE}{fn}</loc><lastmod>{NOW.date().isoformat()}</lastmod><changefreq>daily</changefreq><priority>0.8</priority></url>\n" for fn in l1)
                + (f"  <url><loc>{SITE}clubs.html</loc><changefreq>weekly</changefreq><priority>0.7</priority></url>\n" if cp else "")
                + "".join(f"  <url><loc>{SITE}clubs/{sl}.html</loc><lastmod>{NOW.date().isoformat()}</lastmod><changefreq>daily</changefreq><priority>0.6</priority></url>\n" for sl in cp if sl != "__index__")
                + "".join(f"  <url><loc>{SITE}joueurs/{sl}.html</loc><changefreq>weekly</changefreq><priority>0.5</priority></url>\n" for sl in pp)
                + "".join(f"  <url><loc>{SITE}matchs/{sl}.html</loc><changefreq>daily</changefreq><priority>0.6</priority></url>\n" for sl in mp)
                + "".join(f"  <url><loc>{SITE}lions/{sl}.html</loc><changefreq>weekly</changefreq><priority>0.6</priority></url>\n" for sl in lp)
                + "".join(f"  <url><loc>{SITE}articles/{sl}.html</loc><changefreq>weekly</changefreq><priority>0.8</priority></url>\n" for sl in ap)
                + "".join(f"  <url><loc>{SITE}{rel}</loc><lastmod>{NOW.date().isoformat()}</lastmod><changefreq>{'monthly' if rel.startswith('histoire/') else 'daily'}</changefreq><priority>{'0.8' if '/' not in rel else '0.6'}</priority></url>\n" for rel in gp)
                + "</urlset>\n")
    for root, _, fs in os.walk(OUT):
        for fn in fs:
            if fn.endswith(".html"):
                fp = os.path.join(root, fn)
                with open(fp, encoding="utf-8") as f:
                    h0 = f.read()
                h1_ = seo_finish(h0, os.path.relpath(fp, OUT).replace(os.sep, "/"))
                try:
                    import croissance
                    h1_ = croissance.finish(h1_)
                except Exception:
                    pass
                if h1_ != h0:
                    with open(fp, "w", encoding="utf-8") as f:
                        f.write(h1_)
    open(os.path.join(OUT, ".nojekyll"), "w").close()
    try:                                # ads.txt pour Google AdSense (si activé)
        import croissance
        ad = (croissance.MONEY.get("adsense") or "").strip()
        if ad:
            with open(os.path.join(OUT, "ads.txt"), "w") as f:
                f.write(f"google.com, {ad.replace('ca-pub-', 'pub-')}, DIRECT, f08c47fec0942fa0\n")
    except Exception:
        pass
    with open(os.path.join(OUT, "search.json"), "w", encoding="utf-8") as f:
        json.dump(search_index(store), f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(OUT, "players.json"), "w", encoding="utf-8") as f:
        json.dump(pnews or {}, f, ensure_ascii=False, separators=(",", ":"))
    if wa:
        with open(os.path.join(OUT, WA_PAGE), "w", encoding="utf-8") as f:
            f.write(wa)
    try:                                # publication Facebook/Instagram : image + texte du créneau en cours
        import social
        social.prepare(WA_BLOCKS, OUT)
        tom = (NOW + dt.timedelta(days=1)).date().isoformat()
        ms_t = sorted((m for m in (sc or {}).get("matches") or [] if not m.get("score") and m["date"][:10] == tom), key=lambda m: m["date"])
        if ms_t:
            pr = l1_proba(sc)
            jm = re.search(r"J(\d+)", ms_t[0]["comp"])
            social.prepare_veille([{"h": m["home"], "a": m["away"], "t": m["date"][11:16], "p": pr.get((m["home"], m["away"])),
                                    "url": f"matchs/{match_slug(m)}.html"} for m in ms_t], ordj(int(jm.group(1))) if jm else "Ligue 1", OUT)
    except Exception as ex:
        print("   social :", ex)


COOKIE_BOX = ('<div id="cookie" role="dialog" aria-label="Statistiques" style="position:fixed;left:12px;right:12px;bottom:12px;z-index:50;'
              'max-width:560px;margin:0 auto;background:#13201a;color:#fff;border-radius:14px;padding:12px 14px;display:none;gap:10px;'
              'align-items:center;flex-wrap:wrap;font:14px/1.35 Inter,system-ui,sans-serif;box-shadow:0 8px 30px #0005">'
              '<p style="margin:0;flex:1 1 100%">XibaarFoot mesure son audience (Google Analytics) pour améliorer le site. Tu acceptes ?</p>'
              '<button class="no" type="button" style="margin-left:auto;border:0;border-radius:18px;padding:8px 14px;font:600 14px Inter,sans-serif;'
              'min-height:36px;background:#ffffff1f;color:#fff">Refuser</button>'
              '<button class="ok" type="button" style="border:0;border-radius:18px;padding:8px 14px;font:600 14px Inter,sans-serif;'
              'min-height:36px;background:#fdef42;color:#13201a">Accepter</button></div>'
              '<script>{const GA="G-DK4P33PS21",box=document.getElementById("cookie");let c=null;try{c=localStorage.getItem("xf_consent")}catch(e){}'
              'const load=()=>{window.dataLayer=window.dataLayer||[];window.gtag=function(){dataLayer.push(arguments)};gtag("js",new Date());'
              'gtag("config",GA);const s=document.createElement("script");s.async=true;s.src="https://www.googletagmanager.com/gtag/js?id="+GA;'
              'document.head.appendChild(s)};const set=v=>{try{localStorage.setItem("xf_consent",v)}catch(e){}box.style.display="none";'
              'if(v==="yes")load()};if(c==="yes")load();else if(c!=="no")box.style.display="flex";'
              'box.querySelector(".ok").onclick=()=>set("yes");box.querySelector(".no").onclick=()=>set("no")}</script>')
GA_ONLY = re.compile(r'<script>\{let c=null;try\{c=localStorage\.getItem\("xf_consent"\)\}.*?</script>', re.S)


def consent_everywhere(out):
    """Le bandeau « Accepter / Refuser » n'existait que sur l'accueil : un visiteur arrivé sur une fiche match
    ou une page Ligue 1 (Facebook, Google) n'était jamais compté. On le met sur toutes les pages publiques."""
    n = 0
    for root, dirs, files in os.walk(out):
        if os.path.relpath(root, out).split(os.sep)[0] == "cv":
            continue
        for fn_ in files:
            if not fn_.endswith(".html"):
                continue
            fp = os.path.join(root, fn_)
            with open(fp, encoding="utf-8") as f:
                h = f.read()
            if 'id="cookie"' in h or "xf_consent" not in h:
                continue
            h2, k = GA_ONLY.subn(lambda m: COOKIE_BOX, h, count=1)
            if k:
                with open(fp, "w", encoding="utf-8") as f:
                    f.write(h2)
                n += 1
    return n


# Compteur de visites GoatCounter (gratuit, sans cookies : compte tous les visiteurs, même ceux qui refusent
# le bandeau). Mettre ici le nom du compte goatcounter.com (ex. "xibaarfoot") ; vide = désactivé.
GOATCOUNTER = "xibaarfoot"


def goat_everywhere(out):
    if not GOATCOUNTER:
        return 0
    tag = (f'<script data-goatcounter="https://{GOATCOUNTER}.goatcounter.com/count" '
           'async src="https://gc.zgo.at/count.js"></script>')
    n = 0
    for root, dirs, files in os.walk(out):
        if os.path.relpath(root, out).split(os.sep)[0] == "cv":   # pages CV privées : non comptées
            continue
        for fn_ in files:
            if not fn_.endswith(".html"):
                continue
            fp = os.path.join(root, fn_)
            with open(fp, encoding="utf-8") as f:
                h = f.read()
            if "goatcounter.com/count" in h or "</head>" not in h:
                continue
            with open(fp, "w", encoding="utf-8") as f:
                f.write(h.replace("</head>", tag + "</head>", 1))
            n += 1
    return n


def main():
    offline = "--offline" in sys.argv
    store, status = collect(offline)
    store = articles_into_store(store)
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, "news.json"), "w", encoding="utf-8") as f:
        json.dump(store, f, ensure_ascii=False, indent=0)
    with open(os.path.join(DATA, "status.json"), "w", encoding="utf-8") as f:
        json.dump({"run": NOW.isoformat(), "sources": status}, f, ensure_ascii=False, indent=1)
    scores, sst = get_scores(offline)
    status.append(sst)
    status.append(press_scores(scores, store))
    with open(os.path.join(DATA, "status.json"), "w", encoding="utf-8") as f:
        json.dump({"run": NOW.isoformat(), "sources": status}, f, ensure_ascii=False, indent=1)
    global CLUBS, CLUBS_DIR
    CLUBS = merge_clubs(club_lookup(offline))
    other, ost = get_other_leagues(offline)
    status += ost
    reg = club_registry(scores, other)
    CLUBS_DIR = [{"n": n, "l": c["lg"], "u": f"clubs/{pslug(n)}.html", "a": [norm(k).strip() for k in club_keys(n)]} for n, c in reg.items()]
    page, n = render(store, scores, lions_of_week(store, offline, scores))
    vstore, vst = get_videos(scores, offline)
    status.append(vst)
    VIDS.update(vstore.get("vids", {}))
    JVIDS.update(journee_videos(vstore))
    mv = {k: v for k, v in match_videos(scores, vstore).items() if v.startswith("fb:")}   # pas de résumés YouTube
    for m in scores.get("matches") or []:          # pas de vidéo propre au match : celle de toute la journée
        jm = re.search(r"J(\d+)", m.get("comp", ""))
        if m.get("score") and jm and int(jm.group(1)) in JVIDS:
            mv.setdefault((m["home"], m["away"], m["date"]), JVIDS[int(jm.group(1))])
    clubs = club_pages(scores, other, reg, club_wikidata(reg, offline), store, mv)
    write_site(page, n, store, player_news(offline), wa_page(store, scores), scores, mv, clubs)
    try:                                # Buzz-o-mètre du lundi : visuels réseaux (avant la copie des visuels dans _site)
        import buzz
        buzz.auto(sys.modules[__name__], buzz.topics(store, NOW, buzz_clubs(scores)), NOW, PROJ_STATE, PROJ_CARDS)
    except Exception as ex:
        print("   buzz-o-mètre réseaux :", ex)
    try:                                # « Qui sera champion ? » : visuels réseaux après chaque journée
        auto_projections(scores or {})
    except Exception as ex:
        print("   projections réseaux :", ex)
    try:                                # phrases-réponses, flux RSS et plan de site « actualités » (articles de la rédaction)
        import answers
        answers.build(sys.modules[__name__], OUT, scores)
    except Exception as ex:
        print("   réponses :", ex)
    try:                                # rubrique Gambie, en anglais
        import gambia
        print("   gambie :", gambia.build(sys.modules[__name__], OUT, DATA, offline), "pages")
    except Exception as ex:
        print("   gambie :", ex)
    try:
        import seo
        seo.finish(OUT, SITE, "XibaarFoot", DATA, NOW)
    except Exception as ex:
        print("   seo :", ex)
    try:
        consent_everywhere(OUT)
    except Exception as ex:
        print("   bandeau statistiques :", ex)
    try:
        goat_everywhere(OUT)
    except Exception as ex:
        print("   compteur GoatCounter :", ex)
    ok = sum(1 for s in status if s["ok"])
    new = sum(s.get("new", 0) for s in status)
    print(f"{NOW:%Y-%m-%d %H:%M} · {ok}/{len(status)} sources OK · {new} nouveaux · {n} articles affichés")
    for s in status:
        print("  ", "OK " if s["ok"] else "ERR", s["source"], s.get("new", s.get("error", "")))


if __name__ == "__main__":
    main()
