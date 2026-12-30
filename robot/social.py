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
import shutil
import subprocess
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
FEED_SLOTS = {"une"}  # seul ce créneau va dans la grille Instagram ; les autres partent en story
VEILLE = (17.5, 20.25)   # affiche « demain en Ligue 1 » : la veille des matchs, vers 18 h
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
ASK = {"reveil": "👇 Quelle info t'intéresse le plus ce matin ? Dis-le en commentaire.",
       "une": "💬 Ton avis sur le sujet ? Réponds en commentaire 👇",
       "veille": "🔮 Ton pronostic ? Écris 1, N ou 2 pour chaque match en commentaire 👇",
       "veille1": "🔮 Ton pronostic ? 1, N ou 2 en commentaire 👇",
       "res": "⚽ Quel résultat t'a le plus surpris ? 👇",
       "soir": "💬 Laquelle de ces infos te marque le plus ? 👇",
       "classement": "📊 Qui sera champion cette saison ? Ton pronostic en commentaire 👇",
       "buteurs": "🎯 Qui finira meilleur buteur ? Dis-le en commentaire 👇",
       "europe": "🌍 Quel Lion t'impressionne le plus en ce moment ? 👇",
       "mercato": "🔁 Bonne ou mauvaise affaire ? Ton avis en commentaire 👇",
       "lions": "🦁 Bon choix ? Dis-nous qui serait ton Lion de la semaine en commentaire 👇"}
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
    # date à droite du logo, côté gauche : en haut à droite, l'icône ▶️ des Reels la cachait sur la grille Instagram
    fs = _font("SemiBold", 30)
    xd = x0 + 100 + d.textlength("XibaarFoot", font=f) + 26
    d.text((xd, y0 + 16), "·  " + sub, font=fs, fill=PALE)
    # titre
    sz = 104
    ft = _font("Black", sz, disp=True)
    while sz > 60 and d.textlength(title, font=ft) > W - 132:   # titre long : on réduit pour qu'il tienne
        sz -= 4
        ft = _font("Black", sz, disp=True)
    d.text((66, 176 + (104 - sz) // 2), title, font=ft, fill="white")
    d.rectangle((70, 312, 190, 322), fill=Y)
    # bas : URL centrée (en bas à gauche, le compteur de vues Instagram la cachait)
    d.rectangle((0, H - 112, W, H), fill=Y)
    fu = _font("ExtraBold", 42)
    d.text((W / 2 - d.textlength("xibaarfoot.live", font=fu) / 2, H - 104), "xibaarfoot.live", font=fu, fill=G)
    t = "Toute l’actu du foot sénégalais"
    fm = _font("Medium", 24)
    d.text((W / 2 - d.textlength(t, font=fm) / 2, H - 46), t, font=fm, fill=G)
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


def draw_table(title, sub, chip, rows, path):
    """Classement / buteurs : rang, nom, valeur (pts ou buts) ; le 1er en jaune."""
    im, d = _frame(title, sub)
    W, y, maxy = 1080, 356, 1350 - 140
    _chip(d, 70, y, chip, (0, 133, 63))
    y += 56
    fr, fn_, fv = _font("Black", 38, disp=True), _font("Bold", 34), _font("Black", 36, disp=True)
    for rk, name, val in rows:
        if y + 76 > maxy:
            break
        top = rk == "1"
        d.rounded_rectangle((70, y, W - 70, y + 70), 20, fill=Y if top else "white")
        d.text((100, y + 13), rk, font=fr, fill=DK)
        nm = name
        while d.textlength(nm, font=fn_) > W - 420 and len(nm) > 4:
            nm = nm[:-2].rstrip() + "…" if not nm.endswith("…") else nm[:-2].rstrip() + "…"
        d.text((170, y + 15), nm, font=fn_, fill=DK)
        vw = d.textlength(val, font=fv)
        d.text((W - 100 - vw, y + 14), val, font=fv, fill=G)
        y += 82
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


def draw_veille(sub, chip, matches, path):
    """Affiche de la veille : un bloc par match (heure, équipes, barre 1 N 2)."""
    im, d = _frame("DEMAIN", sub)
    W, y, maxy = 1080, 356, 1350 - 140
    _chip(d, 70, y, chip, (0, 133, 63))
    y += 58
    ft, fh, fp = _font("ExtraBold", 36), _font("Black", 30, disp=True), _font("ExtraBold", 22)
    shown = 0
    for m in matches:
        hgt = 140 if m.get("p") else 92
        if y + hgt > maxy - (50 if shown < len(matches) - 1 else 0):
            break
        d.rounded_rectangle((70, y, W - 70, y + hgt), 24, fill="white")
        t = m["t"]
        tw = d.textlength(t, font=fh)
        d.rounded_rectangle((W / 2 - tw / 2 - 16, y + 18, W / 2 + tw / 2 + 16, y + 62), 12, fill=Y)
        d.text((W / 2 - tw / 2, y + 22), t, font=fh, fill=G)
        for name, right in ((m["h"], False), (m["a"], True)):
            f = ft
            while d.textlength(name, font=f) > (W - 140) / 2 - 110 and f.size > 24:
                f = _font("ExtraBold", f.size - 2)
            x = W - 100 - d.textlength(name, font=f) if right else 100
            d.text((x, y + 22 + (36 - f.size) // 2), name, font=f, fill=DK)
        if m.get("p"):
            p1, pn, p2 = m["p"]
            x0, x1, by = 100, W - 100, y + 84
            tot = max(p1, 12) + max(pn, 12) + max(p2, 12)
            x = x0
            for val, col, fg in ((p1, (0, 133, 63), "white"), (pn, (227, 231, 225), DK), (p2, DK, "white")):
                w = (x1 - x0 - 8) * max(val, 12) / tot
                d.rounded_rectangle((x, by, x + w, by + 40), 10, fill=col)
                lab = f"{val} %"
                d.text((x + w / 2 - d.textlength(lab, font=fp) / 2, by + 8), lab, font=fp, fill=fg)
                x += w + 4
        y += hgt + 12
        shown += 1
    if shown < len(matches):
        d.text((70, y + 4), f"+ {len(matches) - shown} autre{'s' if len(matches) - shown > 1 else ''} match{'s' if len(matches) - shown > 1 else ''} : programme complet sur le site",
               font=_font("SemiBold", 28), fill=PALE)
    else:
        d.text((70, y + 4), "Estimation XibaarFoot : 1 · N · 2", font=_font("Medium", 26), fill=PALE)
    im.save(path, optimize=True)


def prepare_veille(matches, jtxt, out, now=None):
    """matches : [{"h","a","t","p":(p1,pn,p2) ou None,"url"}] pour demain. Publie vers 18 h la veille."""
    now = now or dt.datetime.now(dt.timezone.utc)
    h = now.hour + now.minute / 60
    if not matches or not (VEILLE[0] <= h < VEILLE[1]) or os.environ.get("XF_FORCE_POST"):
        return None
    day = now.date().isoformat()
    if load(STATE, {}).get("veille") == day:
        return None
    tom = now + dt.timedelta(days=1)
    sub = f"{JOURS[tom.weekday()].capitalize()} {tom.day} {MOIS[tom.month - 1]}"
    try:
        os.makedirs(os.path.join(out, "social"), exist_ok=True)
        img = f"{day}-veille.png"
        draw_veille(sub, f"LIGUE 1 · {jtxt.upper()}", matches, os.path.join(out, "social", img))
    except Exception as ex:
        print("   social : image impossible", ex)
        return None
    lines = []
    for m in matches:
        pr = f" (1 : {m['p'][0]} % · N : {m['p'][1]} % · 2 : {m['p'][2]} %)" if m.get("p") else ""
        lines.append(f"🕓 {m['t']} · {m['h']} – {m['a']}{pr}")
    head = f"⚽ Demain en Ligue 1 🇸🇳 ({jtxt})\n\n" + "\n".join(lines)
    url = SITE + (matches[0]["url"] if len(matches) == 1 else "ligue1.html")
    ask = ASK["veille1" if len(matches) == 1 else "veille"]
    fb = head + f"\n\n{ask}\n\n📊 Pronostics, forme et stats de chaque match : {url}"
    ig = head + f"\n\n{ask}\n\n📊 Pronostics, forme et stats : lien en bio\n\n" + TAGS
    p = _with_reel({"slot": "veille", "day": day, "image": f"social/{img}", "fb": fb, "ig": ig}, out)
    with open(os.path.join(out, "social", "pending.json"), "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False)
    return p


def make_story(png, dst):
    """Story 1080×1920 : l'affiche 4:5 entière, sans recadrage, hors des zones couvertes par l'interface Instagram."""
    try:
        from PIL import Image, ImageDraw
        W, H, top = 1080, 1920, 250       # 250 px libres en haut (profil), 320 px en bas (réponse)
        im = Image.new("RGB", (W, H), G)
        with Image.open(png) as src:
            a = src.convert("RGB")
        if a.size != (W, 1350):
            a = a.resize((W, 1350), Image.LANCZOS)
        im.paste(a.crop((0, 15, W, 1350)), (0, top + 15))     # sans le drapeau, redessiné tout en haut
        d = ImageDraw.Draw(im)
        for i, c in enumerate(((0, 133, 63), Y, R)):
            d.rectangle((i * W // 3, 0, (i + 1) * W // 3, 14), fill=c)
        im.save(dst, optimize=True)
        return True
    except Exception as ex:
        print("   social : story impossible", ex)
        return False


def make_reel(png, mp4, secs=12):
    """Reel 1080×1920 : l'affiche avec un léger zoom, piste audio silencieuse (exigée par certains lecteurs)."""
    if not shutil.which("ffmpeg"):
        return False
    fr = secs * 30
    vf = (f"[0:v]scale=1080:1350,zoompan=z='min(zoom+0.0005,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={fr}:s=1080x1350:fps=30,"
          "pad=1080:1920:0:285:color=0x00592a,format=yuv420p[v]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", png, "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
           "-filter_complex", vf, "-map", "[v]", "-map", "1:a", "-t", str(secs), "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
           "-c:a", "aac", "-b:a", "64k", "-shortest", "-movflags", "+faststart", mp4]
    try:
        subprocess.run(cmd, check=True, timeout=180)
        return os.path.exists(mp4)
    except Exception as ex:
        print("   social : reel impossible", ex)
        return False


def _with_reel(p, out):
    """Les affiches de match (veille, résultats) partent aussi en Reel sur Instagram : c'est ce qui touche de nouveaux abonnés."""
    png = os.path.join(out, p["image"])
    mp4 = png[:-4] + ".mp4"
    if make_reel(png, mp4):
        p["video"] = p["image"][:-4] + ".mp4"
    if p["slot"] not in FEED_SLOTS and make_story(png, png[:-4] + "-story.png"):
        p["story"] = p["image"][:-4] + "-story.png"
    return p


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
        elif key == "soir" and any(k in blk[0].lower() for k in ("classement", "buteurs")):
            rows = [m_.groups() for l in lines for m_ in [re.match(r"^(\d+)\.\s+(.+?)\s+·\s+(.+)$", l)] if m_]
            if len(rows) < 5:
                return None
            m_ = re.search(r"après la (\d+e journée)", text)
            draw_table("CLASSEMENT" if "classement" in blk[0].lower() else "BUTEURS", sub,
                       ("LIGUE 1 · APRÈS LA " + m_.group(1).upper()) if m_ else "LIGUE 1 SÉNÉGALAISE", rows, path)
        else:
            items = [tagged(l) for l in lines][:5]
            if not items:
                return None
            bl = blk[0].lower()
            ttl = ("LE RÉVEIL" if key == "reveil" else "LIONS DE LA SEMAINE" if "lions de la semaine" in bl
                   else "NOS LIONS EN EUROPE" if "europe" in bl else "MERCATO" if "mercato" in bl else "LE POINT DU SOIR")
            draw_list(ttl, sub, items, path)
    except Exception as ex:   # Pillow absent : on ne publie pas, le site continue
        print("   social : image impossible", ex)
        return None
    plain = re.sub(r"\*([^*]+)\*", r"\1", text).strip()
    bl = blk[0].lower()
    ask = ASK[next((v for k, v in (("résultats", "res"), ("lions de la semaine", "lions"), ("classement", "classement"),
                                   ("buteurs", "buteurs"), ("europe", "europe"), ("mercato", "mercato")) if k in bl), key)]
    plain = re.sub(r"\n\n(👉[^\n]*)$", lambda m_: f"\n\n{ask}\n\n{m_.group(1)}", plain) if "👉" in plain else plain + "\n\n" + ask
    fb = plain.replace("👉 Tout le fil : xibaarfoot.live", "👉 Tout le fil : " + SITE).replace("👉 xibaarfoot.live", "👉 " + SITE)
    ig = re.sub(r"👉.*xibaarfoot\.live", "👉 Toute l’actu en direct : lien en bio", plain) + "\n\n" + TAGS
    p = {"slot": key, "day": day, "image": f"social/{img}", "fb": fb, "ig": ig}
    p = _with_reel(p, out)    # tout part en Reel sur Instagram : une photo ne touche que les abonnés, un Reel touche tout le monde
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
            c = None
            if p["slot"] not in FEED_SLOTS:      # posts de routine : en story, pour ne pas encombrer la grille
                c = api(f"{ig}/media", media_type="STORIES", image_url=SITE + p.get("story", p["image"]), access_token=tok)["id"]
                for _ in range(10):
                    if api_get(c, fields="status_code", access_token=tok).get("status_code") == "FINISHED":
                        break
                    time.sleep(3)
            if not c and p.get("video"):
                try:
                    c = api(f"{ig}/media", media_type="REELS", video_url=SITE + p["video"], caption=p["ig"], share_to_feed="true", access_token=tok)["id"]
                    for _ in range(40):          # la vidéo met 30 s à 2 min à être traitée
                        st_ = api_get(c, fields="status_code", access_token=tok).get("status_code")
                        if st_ == "FINISHED":
                            break
                        if st_ == "ERROR":
                            raise RuntimeError("reel refusé")
                        time.sleep(5)
                    else:
                        raise RuntimeError("reel trop long à traiter")
                except Exception as ex:
                    print("::warning::reel :", ex, "→ image à la place")
                    c = None
            if not c:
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


# ---------------------------------------------------------------- posts publics des clubs (Instagram)
CLUBS_IG = os.path.join(ROOT, "data", "clubs_ig.json")


def _clean_caption(c):
    """Première phrase utile d'une légende : sans hashtags, mentions finales ni retours à la ligne."""
    lines = [re.sub(r"(\s*[#@][\w.À-ÿ]+)+\s*$", "", x).strip() for x in (c or "").splitlines()]
    lines = [x for x in lines if len(re.sub(r"[^\wÀ-ÿ]", "", x)) >= 12]
    if not lines:
        return "", ""
    t = lines[0]
    if len(t) > 140:
        t = t[:140].rsplit(" ", 1)[0] + "…"
    rest = " ".join(lines[1:])
    if len(rest) > 220:
        rest = rest[:220].rsplit(" ", 1)[0] + "…"
    return t, rest


def fetch_clubs():
    """Une fois par heure : derniers posts publics des clubs (Business Discovery, même clé que les publications)."""
    tok, ig = (os.environ.get(k, "").strip() for k in ("FB_PAGE_TOKEN", "IG_USER_ID"))
    cur = load(CLUBS_IG, {})
    now = dt.datetime.now(dt.timezone.utc)
    if not tok or not ig:
        return
    if cur.get("fetched") and now - dt.datetime.fromisoformat(cur["fetched"]) < dt.timedelta(minutes=55):
        return
    conf = load(os.path.join(ROOT, "robot", "clubs_ig.json"), {}).get("comptes", [])
    if not conf:
        return
    items, status = [], []
    for c in conf:
        try:
            f = (f"business_discovery.username({c['ig']}){{username,media.limit(12)"
                 "{caption,permalink,timestamp,media_type}}")
            r = api_get(ig, fields=f, access_token=tok)["business_discovery"]
            n = 0
            for m in (r.get("media") or {}).get("data", []):
                d = dt.datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
                t, rest = _clean_caption(m.get("caption"))
                if not t or now - d > dt.timedelta(days=4):
                    continue
                items.append({"club": c["club"], "ig": c["ig"], "url": m["permalink"], "title": t, "sum": rest,
                              "date": d.astimezone(dt.timezone.utc).isoformat()})
                n += 1
            status.append({"club": c["club"], "ok": True, "items": n})
        except Exception as ex:
            err = getattr(ex, "read", lambda: b"")().decode()[:300] or str(ex)
            print(f"::warning::instagram club {c.get('ig')} :", err)
            status.append({"club": c.get("club"), "ok": False, "error": err[:200]})
    print(f"clubs instagram : {len(items)} posts récents")
    with open(CLUBS_IG, "w", encoding="utf-8") as fh:
        json.dump({"fetched": now.isoformat(), "status": status, "items": items}, fh, ensure_ascii=False, indent=0)


# ---------------------------------------------------------------- publications ponctuelles (robot/social_special.json)
def _live(url):
    try:
        with urllib.request.urlopen(url + "?t=" + str(int(time.time())), timeout=30) as r:
            return r.status == 200
    except Exception:
        return False


def _ig_publish(ig, tok, **params):
    c = api(f"{ig}/media", access_token=tok, **params)["id"]
    for _ in range(20):
        if api_get(c, fields="status_code", access_token=tok).get("status_code") == "FINISHED":
            break
        time.sleep(3)
    return _ig_send(ig, tok, c)


class Incertain(Exception):
    """L'envoi final a échoué côté réponse : Instagram a peut-être publié quand même. Ne JAMAIS réessayer."""


def _ig_send(ig, tok, c):
    """Envoi final. Instagram peut répondre par une erreur alors que le post est en ligne (26/12 : carrousel publié 6 fois)."""
    try:
        return api(f"{ig}/media_publish", creation_id=c, access_token=tok).get("id")
    except Exception as ex:
        raise Incertain(getattr(ex, "read", lambda: b"")().decode()[:300] or str(ex)) from ex


def publish_special():
    tok, page, ig = (os.environ.get(k, "").strip() for k in ("FB_PAGE_TOKEN", "FB_PAGE_ID", "IG_USER_ID"))
    if not tok or not page:
        return
    try:
        posts = json.load(open(os.path.join(ROOT, "robot", "social_special.json"), encoding="utf-8")).get("posts", [])
    except Exception:
        return
    try:                       # « Qui sera champion ? » programmé automatiquement après chaque journée (robot/build.py)
        posts += json.load(open(os.path.join(ROOT, "data", "projections_auto.json"), encoding="utf-8")).get("posts", [])
    except Exception:
        pass
    st = load(STATE, {})
    done = st.setdefault("special", {})
    now = dt.datetime.now(dt.timezone.utc)
    for p in posts:
        if p.get("done"):       # arrêt manuel : ne plus rien publier pour cette entrée
            continue
        if p.get("not_before"):
            try:
                if now < dt.datetime.fromisoformat(p["not_before"]):
                    continue
            except Exception:
                continue
        if p.get("wait_url") and not _live(p["wait_url"]):
            print("special : page pas encore en ligne", p["id"])
            continue
        d = done.setdefault(p["id"], {})
        if p.get("carousel"):
            imgs = [SITE + c["image"] for c in p["carousel"]]
            if not all(_live(u) for u in imgs):
                print("special : carrousel pas encore en ligne", p["id"])
                continue
            if "fb" not in d:
                try:
                    r = api(f"{page}/photos", url=imgs[0], caption=p.get("fb") or p["ig"], access_token=tok)
                    d["fb"] = r.get("post_id") or r.get("id")
                    print("special facebook :", d["fb"])
                except Exception as ex:
                    print("::warning::special facebook :", getattr(ex, "read", lambda: b"")().decode()[:300] or ex)
            if ig and "ig" not in d:
                try:
                    kids = []
                    for c, u in zip(p["carousel"], imgs):
                        prm = dict(image_url=u, is_carousel_item="true", access_token=tok)
                        if c.get("tags"):
                            try:
                                kids.append(api(f"{ig}/media", user_tags=json.dumps(c["tags"]), **prm)["id"])
                                continue
                            except Exception as ex:
                                print("::warning::special tag refusé :", c["tags"], getattr(ex, "read", lambda: b"")().decode()[:200] or ex)
                        kids.append(api(f"{ig}/media", **prm)["id"])
                    try:
                        if not p.get("collaborators"):
                            raise RuntimeError("pas de collaborateurs")
                        d["ig"] = _ig_publish(ig, tok, media_type="CAROUSEL", children=",".join(kids), caption=p["ig"],
                                              collaborators=json.dumps(p["collaborators"][:3]))
                    except Incertain:
                        raise
                    except Exception as ex:
                        if p.get("collaborators"):
                            print("::warning::special collaborateurs refusés, publication seule :", getattr(ex, "read", lambda: b"")().decode()[:200] or ex)
                        d["ig"] = _ig_publish(ig, tok, media_type="CAROUSEL", children=",".join(kids), caption=p["ig"])
                    print("special carrousel :", d["ig"])
                except Incertain as ex:
                    d["ig"] = "incertain"
                    print("::warning::special carrousel, envoi incertain, pas de nouvel essai :", ex)
                except Exception as ex:
                    print("::warning::special carrousel :", getattr(ex, "read", lambda: b"")().decode()[:300] or ex)
            for key, mid in (("comment", d.get("ig") if d.get("ig") != "incertain" else None), ("fb_comment", d.get("fb"))):
                if p.get("first_comment") and mid and key not in d:
                    try:
                        d[key] = api(f"{mid}/comments", message=p["first_comment"], access_token=tok).get("id")
                        print("special commentaire :", key, d[key])
                    except Exception as ex:
                        d[key] = "echec"
                        print("::warning::special commentaire :", key, getattr(ex, "read", lambda: b"")().decode()[:300] or ex)
            sto = SITE + p["story"] if p.get("story") else ""
            if ig and sto and "story" not in d and _live(sto):
                try:
                    d["story"] = _ig_publish(ig, tok, image_url=sto, media_type="STORIES")
                    print("special story :", d["story"])
                except Incertain as ex:
                    d["story"] = "incertain"
                    print("::warning::special story, envoi incertain, pas de nouvel essai :", ex)
                except Exception as ex:
                    print("::warning::special story :", getattr(ex, "read", lambda: b"")().decode()[:300] or ex)
            os.makedirs(os.path.dirname(STATE), exist_ok=True)
            with open(STATE, "w", encoding="utf-8") as f:
                json.dump(st, f, indent=0, ensure_ascii=False)
            continue
        if p.get("reel"):
            vid = SITE + p["reel"]
            if "reel" in d or not ig:
                continue
            if not _live(vid):
                print("special : vidéo pas encore en ligne", p["id"])
                continue
            try:
                c = api(f"{ig}/media", media_type="REELS", video_url=vid, caption=p["ig"], share_to_feed="true", access_token=tok)["id"]
                for _ in range(60):
                    sc_ = api_get(c, fields="status_code", access_token=tok).get("status_code")
                    if sc_ == "FINISHED":
                        break
                    if sc_ == "ERROR":
                        raise RuntimeError("reel refusé par Instagram")
                    time.sleep(5)
                d["reel"] = _ig_send(ig, tok, c)
                print("special reel :", d["reel"])
            except Incertain as ex:
                d["reel"] = "incertain"
                print("::warning::special reel, envoi incertain, pas de nouvel essai :", ex)
            except Exception as ex:
                print("::warning::special reel :", getattr(ex, "read", lambda: b"")().decode()[:300] or ex)
            os.makedirs(os.path.dirname(STATE), exist_ok=True)
            with open(STATE, "w", encoding="utf-8") as f:
                json.dump(st, f, indent=0, ensure_ascii=False)
            continue
        img, sto = SITE + p["image"], (SITE + p["story"] if p.get("story") else "")
        if not _live(img) or (sto and not _live(sto)):
            print("special : images pas encore en ligne", p["id"])
            continue
        if "fb" not in d:
            try:
                r = api(f"{page}/photos", url=img, caption=p.get("fb") or p["ig"], access_token=tok)
                d["fb"] = r.get("post_id") or r.get("id")
                print("special facebook :", d["fb"])
            except Exception as ex:
                print("::warning::special facebook :", getattr(ex, "read", lambda: b"")().decode()[:300] or ex)
        if ig and "ig" not in d:
            try:
                try:
                    d["ig"] = _ig_publish(ig, tok, image_url=img, caption=p["ig"], user_tags=json.dumps(p.get("user_tags", [])))
                except Incertain:
                    raise
                except Exception as ex:
                    print("::warning::special tags refusés, publication sans tag :", getattr(ex, "read", lambda: b"")().decode()[:200] or ex)
                    d["ig"] = _ig_publish(ig, tok, image_url=img, caption=p["ig"])
                print("special instagram :", d["ig"])
            except Incertain as ex:
                d["ig"] = "incertain"
                print("::warning::special instagram, envoi incertain, pas de nouvel essai :", ex)
            except Exception as ex:
                print("::warning::special instagram :", getattr(ex, "read", lambda: b"")().decode()[:300] or ex)
        if ig and sto and "story" not in d:
            try:
                d["story"] = _ig_publish(ig, tok, image_url=sto, media_type="STORIES")
                print("special story :", d["story"])
            except Incertain as ex:
                d["story"] = "incertain"
                print("::warning::special story, envoi incertain, pas de nouvel essai :", ex)
            except Exception as ex:
                print("::warning::special story :", getattr(ex, "read", lambda: b"")().decode()[:300] or ex)
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        with open(STATE, "w", encoding="utf-8") as f:
            json.dump(st, f, indent=0, ensure_ascii=False)


if __name__ == "__main__":
    try:
        publish_special()
    except Exception as ex:
        print("::warning::special :", ex)
    publish()
    try:
        fetch_clubs()
    except Exception as ex:
        print("::warning::clubs instagram :", ex)
    sys.exit(0)
