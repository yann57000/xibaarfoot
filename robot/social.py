"""Publication automatique Facebook + Instagram (gratuit, API officielle Meta).

1. Pendant la construction du site, `prepare(blocks, out)` choisit le message du créneau en cours
   (réveil 8 h, à la une 13 h, soir 21 h, heure de Dakar = UTC) et dessine son image
   dans _site/social/ (+ pending.json).
2. Après la mise en ligne, `python robot/social.py` lit pending.json sur le site et publie,
   seulement si les secrets FB_PAGE_TOKEN, FB_PAGE_ID (et IG_USER_ID) existent.
   data/social.json garde la trace : jamais deux fois le même créneau le même jour.
"""
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = os.path.join(ROOT, "robot", "fonts")
STATE = os.path.join(ROOT, "data", "social.json")
SITE = "https://xibaarfoot.live/"
SLOTS = [  # (créneau, début, fin en heures UTC, préfixe du bloc WhatsApp)
    ("reveil", 7.5, 11.0, ("☀️",)),
    ("une", 12.5, 15.0, ("🔥",)),
    ("soir", 20.5, 23.5, ("🌙",)),
]
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
TAGS = "#Sénégal #FootSénégal #LionsDuSénégal #Ligue1Sénégal #Football"
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍\U0001F1E6-\U0001F1FF]+")


def load(p, d):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return d


def current_slot(now):
    h = now.hour + now.minute / 60
    return next((s for s in SLOTS if s[1] <= h < s[2]), None)


# ---------------------------------------------------------------- image
def _font(w, size):
    from PIL import ImageFont
    return ImageFont.truetype(os.path.join(FONTS, f"Inter-{w}.otf"), size)


def _wrap(d, text, font, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= width:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw(label, items, path, big=False):
    """Carte 1080×1350 (format Instagram 4:5) aux couleurs XibaarFoot."""
    from PIL import Image, ImageDraw
    W, H = 1080, 1350
    G, Y, DK = (0, 89, 42), (253, 239, 66), (19, 32, 26)
    im = Image.new("RGB", (W, H), G)
    d = ImageDraw.Draw(im)
    # logo
    x0, y0 = 70, 70
    d.rounded_rectangle((x0, y0, x0 + 92, y0 + 70), 20, fill=Y)
    d.polygon([(x0 + 16, y0 + 64), (x0 + 9, y0 + 92), (x0 + 40, y0 + 70)], fill=Y)
    d.ellipse((x0 + 22, y0 + 10, x0 + 70, y0 + 58), fill="white", outline=DK, width=3)
    d.regular_polygon((x0 + 46, y0 + 35, 9), 5, rotation=0, fill=DK)
    f = _font("ExtraBold", 54)
    d.text((x0 + 116, y0 + 6), "Xibaar", font=f, fill="white")
    d.text((x0 + 116 + d.textlength("Xibaar", font=f), y0 + 6), "Foot", font=f, fill=Y)
    # étiquette
    fl = _font("ExtraBold", 34)
    lw = d.textlength(label, font=fl)
    d.rounded_rectangle((70, 210, 70 + lw + 56, 274), 32, fill=Y)
    d.text((98, 222), label, font=fl, fill=G)
    # contenu
    y, maxy = 320, H - 170
    fi = _font("SemiBold", 52 if big else 40)
    for it in items:
        lines = _wrap(d, it, fi, W - 140 - 60)
        hgt = len(lines) * (fi.size + 14) + 44
        if y + hgt > maxy:
            break
        d.rounded_rectangle((70, y, W - 70, y + hgt), 26, fill="white")
        for i, ln in enumerate(lines):
            d.text((100, y + 22 + i * (fi.size + 14)), ln, font=fi, fill=DK)
        y += hgt + 18
    d.rectangle((0, H - 120, W, H), fill=Y)
    d.text((70, H - 88), "xibaarfoot.live", font=_font("ExtraBold", 44), fill=G)
    fs = _font("Medium", 30)
    t = "Toute l’actu du foot sénégalais"
    d.text((W - 70 - d.textlength(t, font=fs), H - 78), t, font=fs, fill=G)
    im.save(path, optimize=True)


# ---------------------------------------------------------------- étape 1 : préparer (pendant la construction)
def prepare(blocks, out, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    sl = current_slot(now)
    if not sl:
        return None
    key, day = sl[0], now.date().isoformat()
    if load(STATE, {}).get(key) == day:
        return None
    blk = next((b for b in blocks if b[0].startswith(sl[3])), None)
    if not blk:
        return None
    text = blk[2].replace("​", "")
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    body = [EMOJI.sub("", l).lstrip("•").strip().strip("*") for l in lines[1:] if "xibaarfoot.live" not in l]
    body = [b for b in body if b and not b.startswith("📰")]
    jour = f"{JOURS[now.weekday()]} {now.day} {MOIS[now.month - 1]}"
    label = {"reveil": f"LE RÉVEIL · {jour.upper()}", "une": "À LA UNE",
             "soir": ("LES RÉSULTATS · " if "résultats" in blk[0].lower() else "LE POINT DU SOIR · ") + jour.upper()}[key]
    items = [b for b in body if not b.endswith(("Ligue 1 sénégalaise", "Nos Lions en Europe"))][:6 if key != "une" else 1]
    if not items:
        return None
    try:
        os.makedirs(os.path.join(out, "social"), exist_ok=True)
        img = f"{day}-{key}.png"
        draw(label, items, os.path.join(out, "social", img), big=(key == "une"))
    except Exception as ex:   # Pillow absent : on ne publie pas, le site continue
        print("   social : image impossible", ex)
        return None
    plain = re.sub(r"\*([^*]+)\*", r"\1", text).strip()
    fb = plain.replace("👉 Tout le fil : xibaarfoot.live", "👉 Tout le fil : " + SITE).replace("👉 xibaarfoot.live", "👉 " + SITE)
    ig = re.sub(r"👉.*xibaarfoot\.live", "👉 Toute l’actu en direct : lien en bio", plain) + "\n\n" + TAGS
    p = {"slot": key, "day": day, "image": f"social/{img}", "fb": fb, "ig": ig}
    with open(os.path.join(out, "social", "pending.json"), "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False)
    return p


# ---------------------------------------------------------------- étape 2 : publier (après la mise en ligne)
def api(path, **params):
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request("https://graph.facebook.com/" + path, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def api_get(path, **params):
    with urllib.request.urlopen("https://graph.facebook.com/" + path + "?" + urllib.parse.urlencode(params), timeout=60) as r:
        return json.load(r)


def publish():
    tok, page, ig = (os.environ.get(k, "").strip() for k in ("FB_PAGE_TOKEN", "FB_PAGE_ID", "IG_USER_ID"))
    if not tok or not page:
        print("social : secrets absents, rien à publier")
        return False
    try:
        with urllib.request.urlopen(SITE + "social/pending.json?t=" + str(int(time.time())), timeout=30) as r:
            p = json.load(r)
    except Exception:
        print("social : rien en attente")
        return False
    st = load(STATE, {})
    if st.get(p["slot"]) == p["day"] or p["day"] != dt.datetime.now(dt.timezone.utc).date().isoformat():
        print("social : déjà publié ou périmé")
        return False
    img = SITE + p["image"]
    ok = False
    try:
        r = api(f"{page}/photos", url=img, caption=p["fb"], access_token=tok)
        print("facebook :", r.get("post_id") or r.get("id"))
        ok = True
    except Exception as ex:
        print("::warning::facebook :", getattr(ex, "read", lambda: b"")().decode()[:300] or ex)
    if ig:
        try:
            c = api(f"{ig}/media", image_url=img, caption=p["ig"], access_token=tok)["id"]
            for _ in range(10):
                if api_get(c, fields="status_code", access_token=tok).get("status_code") == "FINISHED":
                    break
                time.sleep(3)
            r = api(f"{ig}/media_publish", creation_id=c, access_token=tok)
            print("instagram :", r.get("id"))
            ok = True
        except Exception as ex:
            print("::warning::instagram :", getattr(ex, "read", lambda: b"")().decode()[:300] or ex)
    if ok:
        st[p["slot"]] = p["day"]
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        with open(STATE, "w", encoding="utf-8") as f:
            json.dump(st, f, indent=0)
    return ok


if __name__ == "__main__":
    publish()
    sys.exit(0)
