"""Buzz-o-mètre : les sujets du foot sénégalais repris par le plus de médias différents sur 7 jours.
- page buzz.html (mise à jour à chaque passage)
- chaque lundi après 11 h (Dakar) : carrousel + story + reel programmés pour Facebook / Instagram
Seuls des comptages et des titres de presse : aucune affirmation inventée."""
import datetime as dt
import json
import os
import re
import shutil

import trends

PAGE = "buzz.html"
DAYS = 7
DRAME = re.compile(r"d[ée]c[eè]s|\bmort|\bdécéd|deuil|accident|drame|tragique|agress|violence|bless[ée]s? grave|viol\b|prison|arrest|"
                   r"interpell|garde à vue|tribunal|justice|condamn|inculp|plainte|escroqu|enquête", re.I)
GENERIC = {"premier league", "ligue des champions", "champions league", "coupe du monde", "serie a", "la liga", "bundesliga",
           "ligue europa", "europa league", "manchester", "real madrid", "aston villa", "manchester city", "manchester united",
           "west ham", "newcastle united", "crystal palace", "nottingham forest", "leeds united", "hull city", "paris sg", "paris saint-germain",
           "bayern munich", "borussia dortmund", "atletico madrid", "inter milan", "ac milan", "olympique lyonnais", "olympique de marseille"}
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def _n(s):
    return trends._n(s).lower()


def topics(store, now, clubs=(), top=10):
    items = [n for n in store if not DRAME.search(n.get("title", ""))]
    raw = trends.detect(items, now, hours=24 * DAYS, min_src=3, top=40)
    cl = {_n(c) for c in clubs}
    out, seen = [], set()
    for t in raw:
        lab = trends.full_label(t)
        k = _n(lab)
        if k in seen or k in GENERIC or any(DRAME.search(i["title"]) for i in t["items"]):
            continue
        if len(lab.split()) < 2 and k not in cl:      # un nom seul (« Mendy ») est ambigu : seulement les clubs
            continue
        seen.add(k)
        out.append({"label": lab, "sources": t["sources"], "count": t["count"], "items": t["items"][:3]})
        if len(out) >= top:
            break
    out.sort(key=lambda x: (-x["sources"], -x["count"]))
    return out


def period(now):
    a = now - dt.timedelta(days=DAYS - 1)
    if a.month == now.month:
        return f"du {a.day} au {now.day} {MOIS[now.month - 1]}"
    return f"du {a.day} {MOIS[a.month - 1]} au {now.day} {MOIS[now.month - 1]}"


def page(B, C, store, now, clubs=()):
    e = B.e
    tp = topics(store, now, clubs)
    nsrc = len({n["src"] for n in store if n.get("src") != "XIBAARFOOT"})
    mx = max((t["sources"] for t in tp), default=1)
    css = """<style>.bz{list-style:none;margin:0;padding:0;counter-reset:b}.bz li{background:#fff;border-radius:14px;padding:12px 14px;margin-top:10px;box-shadow:0 1px 2px #0000000d}
.bz .t{display:flex;align-items:baseline;gap:10px}.bz .t i{font:800 15px Inter,sans-serif;font-style:normal;color:#7a867f;min-width:22px}.bz .t b{flex:1;font:800 18px/1.2 'Inter Tight',Inter,sans-serif}.bz .t em{font-style:normal;font-weight:800;color:#00592a;white-space:nowrap}
.bz u{display:block;height:8px;border-radius:4px;background:#eef0ec;margin:8px 0 6px 32px;text-decoration:none}.bz u s{display:block;height:100%;border-radius:4px;background:#00853f}.bz li:first-child u s{background:#e3c400}
.bz ul{list-style:none;margin:6px 0 0 32px;padding:0}.bz ul li{background:none;box-shadow:none;padding:3px 0;margin:0;font-size:13.5px;border-radius:0}.bz ul a{color:#13201a}.bz ul small{color:#7a867f;font-weight:700}
.bzi{font-size:14.5px}.bzm{font-size:13px;color:#4b5a52;margin-top:16px}</style>"""
    li = ""
    for i, t in enumerate(tp):
        hl = "".join(f'<li><small>{e(it["src"].title())} :</small> <a href="{e(it["url"])}" target="_blank" rel="noopener">{e(it["title"])}</a></li>' for it in t["items"])
        li += (f'<li><div class="t"><i>{i + 1}</i><b>{e(t["label"])}</b><em>{t["sources"]} médias</em></div>'
               f'<u><s style="width:{round(100 * t["sources"] / mx)}%"></s></u><ul>{hl}</ul></li>')
    lead = (f'<p class="bzi">De quoi a parlé le foot sénégalais {e(period(now))} ? On a compté combien de médias différents, parmi les {nsrc} '
            f'que suit XibaarFoot, ont repris chaque sujet. Plus la barre est longue, plus le sujet a fait parler.</p>')
    body = css + lead + (f'<ol class="bz">{li}</ol>' if li else "<p>Pas assez de sujets repris cette semaine.</p>") + (
        '<p class="bzm">Mis à jour plusieurs fois par heure, sur les 7 derniers jours glissants. Les faits divers et affaires judiciaires sont exclus. '
        'Chaque lundi, le classement de la semaine part sur notre Instagram <a href="https://www.instagram.com/xibaarfoot/">@xibaarfoot</a>.</p>')
    top = tp[0]["label"] if tp else "le foot sénégalais"
    return C.shell(B, 0, "", "Buzz-o-mètre : les sujets dont parle le foot sénégalais cette semaine | XibaarFoot",
                   f"Le classement des sujets du foot sénégalais repris par le plus de médias cette semaine. En tête : {top}.",
                   PAGE, "Buzz-o-mètre · 7 derniers jours", "De quoi parle le foot sénégalais ?", body), tp


# ---------------------------------------------------------------- visuels du lundi
def render(tp, now, out, reel=True):
    import subprocess
    from PIL import Image, ImageFilter
    from social import _font, _frame, G, Y, DK, PALE
    from projections_visuels import para, W, H
    slug = f"buzz-{now.date().isoformat()}"
    os.makedirs(out, exist_ok=True)
    files = []
    sub = "Semaine " + period(now)
    mx = max(t["sources"] for t in tp)

    def save(im):
        p = os.path.join(out, f"{slug}-{len(files) + 1:02d}.jpg")
        im.save(p, quality=90)
        files.append(p)

    im, d = _frame("BUZZ-O-MÈTRE", sub)
    para(d, "De quoi a parlé le foot sénégalais cette semaine ?", _font("ExtraBold", 62), 370, fill=Y)
    d.rounded_rectangle((70, 640, W - 70, 1010), 34, fill=DK)
    d.text((110, 680), "N°1 DE LA SEMAINE", font=_font("ExtraBold", 32), fill=Y)
    sz = 96
    while sz > 56 and d.textlength(tp[0]["label"], font=_font("Black", sz, disp=True)) > W - 220:
        sz -= 6
    d.text((110, 730), tp[0]["label"], font=_font("Black", sz, disp=True), fill="white")
    para(d, f"repris par {tp[0]['sources']} médias différents. Et derrière ?", _font("Bold", 44), 860, fill=PALE, width=W - 220, x=110)
    d.text((70, 1090), "Glisse pour le top  →", font=_font("ExtraBold", 44), fill=Y)
    save(im)

    for part, title in ((tp[:5], "LE TOP 5"), (tp[5:10], "DE 6 À 10")):
        if len(part) < 3:
            continue
        im, d = _frame(title, sub)
        d.text((70, 350), "Nombre de médias qui en ont parlé", font=_font("SemiBold", 38), fill=PALE)
        y = 420
        fn, fv = _font("Bold", 38), _font("Black", 40, disp=True)
        for t in part:
            d.rounded_rectangle((70, y, W - 70, y + 118), 22, fill="white")
            nm = t["label"]
            while d.textlength(nm, font=fn) > W - 380 and len(nm) > 4:
                nm = nm[:-2].rstrip() + "…"
            d.text((100, y + 16), nm, font=fn, fill=DK)
            v = f"{t['sources']} médias"
            d.text((W - 100 - d.textlength(v, font=fv), y + 12), v, font=fv, fill=G)
            d.rounded_rectangle((100, y + 76, W - 100, y + 96), 10, fill=(232, 236, 230))
            d.rounded_rectangle((100, y + 76, 100 + (W - 200) * t["sources"] / mx, y + 96), 10, fill=(0, 133, 63) if t is not tp[0] else (227, 196, 0))
            y += 134
        save(im)

    im, d = _frame("À TOI DE JUGER", sub)
    d.text((70, 400), "Dis-nous en", font=_font("Black", 100, disp=True), fill="white")
    d.text((70, 510), "commentaire", font=_font("Black", 100, disp=True), fill=Y)
    para(d, f"Le sujet qui t'a le plus marqué cette semaine ? {tp[0]['label']}, {tp[1]['label']}… ou un autre que les médias ont oublié ?",
         _font("Bold", 48), 700)
    save(im)

    im, d = _frame("LE CLASSEMENT", sub)
    para(d, "Les 10 sujets de la semaine, avec les articles de chaque média, mis à jour en continu.", _font("Bold", 54), 400)
    d.rounded_rectangle((70, 820, W - 70, 980), 40, fill=Y)
    t = "Tout le classement : lien en bio"
    f = _font("Black", 52, disp=True)
    d.text((W / 2 - d.textlength(t, font=f) / 2, 870), t, font=f, fill=G)
    save(im)

    def tall(src):
        im = Image.open(src)
        bw = 1920 * W // H
        b = im.resize((bw, 1920)).crop(((bw - 1080) // 2, 0, (bw - 1080) // 2 + 1080, 1920)).filter(ImageFilter.GaussianBlur(40))
        b.paste(im, (0, (1920 - H) // 2))
        return b
    story = os.path.join(out, f"{slug}-story.jpg")
    tall(files[0]).save(story, quality=90)
    res = files + [story]
    if reel:
        tmp = os.path.join(out, f"_{slug}-frames")
        os.makedirs(tmp, exist_ok=True)
        for i, p in enumerate(files):
            tall(p).save(os.path.join(tmp, f"{i:02d}.png"))
        mp4 = os.path.join(out, f"{slug}-reel.mp4")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "1/3", "-i", os.path.join(tmp, "%02d.png"), "-c:v", "libx264",
                        "-preset", "veryfast", "-crf", "20", "-r", "30", "-pix_fmt", "yuv420p", "-an", mp4], check=True)
        shutil.rmtree(tmp)
        res.append(mp4)
    return res


def captions(tp, now, url):
    med = ["🥇", "🥈", "🥉"]
    lines = "\n".join(f"{med[i]} {t['label']} ({t['sources']} médias)" for i, t in enumerate(tp[:3]))
    body = (f"📡 LE BUZZ-O-MÈTRE DE LA SEMAINE ({period(now).upper()}) 🇸🇳\n\n"
            "On a compté combien de médias différents ont parlé de chaque sujet du foot sénégalais cette semaine. Le podium :\n\n"
            f"{lines}\n\n"
            f"Le sujet qui t'a le plus marqué ? {tp[0]['label']}, {tp[1]['label']}… ou un autre que les médias ont oublié ? Dis-nous en commentaire 👇\n\n")
    tags = "\n\n#FootSénégal #LionsDuSénégal #Ligue1Sénégal #Sénégal #Football #XibaarFoot"
    return (body + "Tout le classement sur xibaarfoot.live (lien en bio) 👆" + tags,
            body + "👉 Tout le classement : " + url + tags,
            f"Pour nous, la vraie info de la semaine, c'est que {tp[0]['label']} a mis tout le monde d'accord : {tp[0]['sources']} médias en ont parlé 🔥 "
            "Et toi, quel sujet a manqué dans ce top ? 👇")


def auto(B, tp, now, state_path, cards):
    """Le lundi à partir de 11 h : une seule fois par semaine."""
    if now.weekday() != 0 or now.hour < 11 or len(tp) < 5:
        return
    st = B.load(state_path, {"done": [], "posts": []})
    wk = now.date().isoformat()
    if wk in st.setdefault("buzz_done", []):
        return
    has_ff = bool(shutil.which("ffmpeg"))
    os.makedirs(cards, exist_ok=True)
    for f in os.listdir(cards):                 # visuels buzz de plus de 15 jours
        m = re.match(r"buzz-(\d{4}-\d\d-\d\d)-", f)
        if m and (now.date() - dt.date.fromisoformat(m.group(1))).days > 15:
            os.remove(os.path.join(cards, f))
    files = render(tp, now, cards, reel=has_ff)
    url = B.SITE + PAGE
    ig, fb, com = captions(tp, now, url)
    slug = f"buzz-{wk}"
    t1 = B._daytime((now + dt.timedelta(minutes=20)).replace(second=0, microsecond=0))
    st["posts"].append({"id": f"{slug}-carrousel", "not_before": t1.isoformat(), "wait_url": url,
                        "carousel": [{"image": "social_special/" + os.path.basename(f)} for f in files if re.search(r"-\d\d\.jpg$", f)],
                        "story": f"social_special/{slug}-story.jpg", "ig": ig, "fb": fb, "first_comment": com})
    if has_ff:
        t2 = B._daytime(t1 + dt.timedelta(hours=4))
        st["posts"].append({"id": f"{slug}-reel", "not_before": t2.isoformat(), "wait_url": url, "reel": f"social_special/{slug}-reel.mp4", "ig": ig})
    st["buzz_done"] = (st["buzz_done"] + [wk])[-10:]
    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    print(f"   buzz-o-mètre : visuels de la semaine prêts ({len(files)} fichiers), réseaux à partir de {t1:%d/%m %H:%M}")
