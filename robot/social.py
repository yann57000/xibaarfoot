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
def _font(w, size, disp=False):
    from PIL import ImageFont
    f = f"InterDisplay-{w}.otf" if disp else f"Inter-{w}.otf"
    if not os.path.exists(os.path.join(FONTS, f)):
        f = "Inter-ExtraBold.otf"
    return ImageFont.truetype(os.path.join(FONTS, f), size)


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


TAGS_CAT = {"🦁": ("LIONS", (227, 27, 35)), "🌍": ("INTERNATIONAL", (37, 99, 235)), "🇸🇳": ("LIGUE 1", (0, 133, 63)),
            "🔁": ("MERCATO", (234, 88, 12)), "🌱": ("JEUNES", (22, 163, 74)), "👩": ("FÉMININ", (190, 24, 93)),
            "🏖": ("BEACH SOCCER", (14, 165, 233)), "⚽": ("BUT", (0, 133, 63))}
G, Y, R, DK, PALE = (0, 89, 42), (253, 239, 66), (227, 27, 35), (19, 32, 26), (207, 232, 214)


def _frame(title, sub):
    """Fond commun : drapeau, logo, gros titre, bandeau bas."""
    from PIL import Image, ImageDraw
    W, H = 1080, 1350
    im = Image.new("RGB", (W, H), G)
    d = ImageDraw.Draw(im)
    # filigrane
    fw = _font("Black", 420, disp=True)
    d.text((-40, 760), "XF", font=fw, fill=(4, 99, 50))
    # drapeau
    for i, c in enumerate(((0, 133, 63), Y, R)):
        d.rectangle((i * W // 3, 0, (i + 1) * W // 3, 14), fill=c)
    # logo
    x0, y0 = 70, 64
    d.rounded_rectangle((x0, y0, x0 + 80, y0 + 60), 18, fill=Y)
    d.polygon([(x0 + 14, y0 + 54), (x0 + 8, y0 + 80), (x0 + 36, y0 + 60)], fill=Y)
    d.ellipse((x0 + 19, y0 + 8, x0 + 61, y0 + 50), fill="white", outline=DK, width=3)
    d.regular_polygon((x0 + 40, y0 + 30, 8), 5, fill=DK)
    f = _font("ExtraBold", 46)
    d.text((x0 + 100, y0 + 4), "Xibaar", font=f, fill="white")
    d.text((x0 + 100 + d.textlength("Xibaar", font=f), y0 + 4), "Foot", font=f, fill=Y)
    fs = _font("SemiBold", 30)
    d.text((W - 70 - d.textlength(sub, font=fs), y0 + 16), sub, font=fs, fill=PALE)
    # titre
    ft = _font("Black", 104, disp=True)
    d.text((66, 176), title, font=ft, fill="white")
    d.rectangle((70, 312, 190, 322), fill=Y)
    # bas
    d.rectangle((0, H - 112, W, H), fill=Y)
    d.text((70, H - 84), "xibaarfoot.live", font=_font("ExtraBold", 42), fill=G)
    t = "Toute l’actu du foot sénégalais"
    fm = _font("Medium", 28)
    d.text((W - 70 - d.textlength(t, font=fm), H - 72), t, font=fm, fill=G)
    return im, d


def _chip(d, x, y, text, col):
    f = _font("ExtraBold", 22)
    w = d.textlength(text, font=f)
    d.rounded_rectangle((x, y, x + w + 28, y + 38), 19, fill=col)
    d.text((x + 14, y + 7), text, font=f, fill="white")


def draw_list(title, sub, items, path):
    """Réveil / point du soir : 1re info en grand (carte jaune), les suivantes en cartes blanches avec rubrique."""
    im, d = _frame(title, sub)
    W, y, maxy = 1080, 356, 1350 - 140
    for k, (tag, txt) in enumerate(items):
        big = k == 0
        fi = _font("ExtraBold" if big else "SemiBold", 46 if big else 34)
        lines = _wrap(d, txt, fi, W - 140 - 64)[:3 if big else 2]
        lh = fi.size + 12
        hgt = 24 + (52 if tag else 0) + len(lines) * lh + 22
        if y + hgt > maxy:
            break
        d.rounded_rectangle((70, y, W - 70, y + hgt), 28, fill=Y if big else "white")
        ty = y + 24
        if tag:
            _chip(d, 102, ty, tag[0], tag[1])
            ty += 52
        for i, ln in enumerate(lines):
            d.text((102, ty + i * lh), ln, font=fi, fill=DK)
        y += hgt + 16
    im.save(path, optimize=True)


def draw_une(sub, txt, nsrc, path):
    im, d = _frame("À LA UNE", sub)
    W = 1080
    fi = _font("Black", 76, disp=True)
    lines = _wrap(d, txt, fi, W - 140)[:6]
    y = 400
    d.text((60, y - 70), "“", font=_font("Black", 200, disp=True), fill=Y)
    y += 70
    for i, ln in enumerate(lines):
        d.text((70, y + i * 92), ln, font=fi, fill="white")
    y += len(lines) * 92 + 40
    if nsrc:
        _chip(d, 70, y, f"{nsrc} MÉDIAS EN PARLENT", R)
    im.save(path, optimize=True)


def draw_results(title, sub, rows, goals, path):
    """Résultats : une ligne par match (équipes + score), puis les buts des Lions en Europe."""
    im, d = _frame(title, sub)
    W, y, maxy = 1080, 356, 1350 - 140
    if rows:
        _chip(d, 70, y, "LIGUE 1 SÉNÉGALAISE", (0, 133, 63))
        y += 56
        ft, fs = _font("Bold", 34), _font("Black", 40, disp=True)
        for h, a, sh, sa in rows:
            if y + 76 > maxy:
                break
            d.rounded_rectangle((70, y, W - 70, y + 70), 20, fill="white")
            wh, wa = (sh > sa), (sa > sh)
            d.text((100, y + 15), h, font=ft, fill=DK)
            d.text((W - 100 - d.textlength(a, font=ft), y + 15), a, font=ft, fill=DK)
            sc = f"{sh} – {sa}"
            sw = d.textlength(sc, font=fs)
            d.rounded_rectangle((W / 2 - sw / 2 - 18, y + 9, W / 2 + sw / 2 + 18, y + 61), 14, fill=DK)
            d.text((W / 2 - sw / 2, y + 12), sc, font=fs, fill=Y)
            y += 82
        y += 14
    if goals and y + 56 + 120 < maxy:
        _chip(d, 70, y, "NOS LIONS EN EUROPE", (37, 99, 235))
        y += 56
        fi = _font("SemiBold", 32)
        for g in goals:
            lines = _wrap(d, g, fi, W - 140 - 64)[:2]
            hgt = 26 + len(lines) * 44 + 14
            if y + hgt > maxy:
                break
            d.rounded_rectangle((70, y, W - 70, y + hgt), 22, fill="white")
            for i, ln in enumerate(lines):
                d.text((102, y + 22 + i * 44), ln, font=fi, fill=DK)
            y += hgt + 14
    im.save(path, optimize=True)


# ---------------------------------------------------------------- étape 1 : préparer (pendant la construction)
def prepare(blocks, out, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    sl = current_slot(now)
    if os.environ.get("XF_FORCE_POST"):        # test manuel : 1er message disponible (une, réveil, soir)
        sl = next((s for s in (SLOTS[1], SLOTS[0], SLOTS[2]) if any(b[0].startswith(s[3]) for b in blocks)), None)
    if not sl:
        return None
    key, day = sl[0], now.date().isoformat()
    if load(STATE, {}).get(key) == day:
        return None
    blk = next((b for b in blocks if b[0].startswith(sl[3])), None)
    if not blk:
        return None
    text = blk[2].replace("\u200b", "")
    lines = [l.strip() for l in text.splitlines() if l.strip()][1:]
    lines = [l for l in lines if "xibaarfoot.live" not in l and not l.startswith("📰")]
    jour = f"{JOURS[now.weekday()]} {now.day} {MOIS[now.month - 1]}"
    sub = jour.capitalize()

    def tagged(l):
        t = next((v for k, v in TAGS_CAT.items() if l.startswith(k)), None)
        return t, EMOJI.sub("", l).strip().strip("*").strip()
    try:
        os.makedirs(os.path.join(out, "social"), exist_ok=True)
        img = f"{day}-{key}.png"
        path = os.path.join(out, "social", img)
        if key == "une":
            m = re.search(r"(\d+) médias", text)
            draw_une(sub, EMOJI.sub("", lines[0]).strip(), m and m.group(1), path)
        elif key == "soir" and "résultats" in blk[0].lower():
            rows, goals = [], []
            for l in lines:
                m = re.match(r"•\s*(.+?)\s+(\d+)\s*–\s*(\d+)\s+(.+)$", l)
                if m:
                    rows.append((m.group(1), m.group(4), int(m.group(2)), int(m.group(3))))
                elif l.startswith("⚽"):
                    goals.append(EMOJI.sub("", l).strip())
            if not rows and not goals:
                return None
            draw_results("RÉSULTATS", sub, rows, goals, path)
        else:
            items = [tagged(l) for l in lines][:5]
            if not items:
                return None
            draw_list("LE RÉVEIL" if key == "reveil" else "LE POINT DU SOIR", sub, items, path)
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
