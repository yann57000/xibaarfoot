"""Visuels réseaux « Qui sera champion ? » : carrousel 1080x1350, story 1080x1920 et reel, à partir des projections Monte-Carlo.
Usage : python3 robot/projections_visuels.py   (écrit dans static/social_special/projections-j<N>-*)"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from social import _font, _frame, G, Y, R, DK, PALE  # noqa: E402

ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "static", "social_special")
W, H = 1080, 1350


PCT = None    # fonction de mise en forme des pourcentages (PCT), fournie par render()
RELEG = 2


def sur100(v):
    r = round(v)
    return "moins d'1 fois sur 100" if v > 0 and r == 0 else f"{r} fois sur 100"


def bar_rows(d, rows, key, col, y, label=None):
    fn, fv = _font("Bold", 36), _font("Black", 40, disp=True)
    for club, v in rows:
        d.rounded_rectangle((70, y, W - 70, y + 118), 22, fill="white")
        d.text((100, y + 16), club, font=fn, fill=DK)
        t = PCT(v)
        d.text((W - 100 - d.textlength(t, font=fv), y + 12), t, font=fv, fill=col if col != Y else G)
        d.rounded_rectangle((100, y + 76, W - 100, y + 96), 10, fill=(232, 236, 230))
        if v > 0:
            d.rounded_rectangle((100, y + 76, 100 + max(20, (W - 200) * v / 100), y + 96), 10, fill=col)
        y += 134
    return y


def para(d, text, font, y, fill="white", width=W - 140, lh=None, x=70):
    lh = lh or int(font.size * 1.25)
    words, lines, cur = text.replace(" %", "\u00a0%").replace(" ?", "\u00a0?").split(" "), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    for ln in lines:
        d.text((x, y), ln, font=font, fill=fill)
        y += lh
    return y


def render(pj, jmax, out, pct_txt, releg=2, reel=True, prev=None, jprev=None, moves=None, exploit=None):
    """Écrit projections-j<N>-01..06.jpg, -story.jpg et -reel.mp4 dans out ; renvoie la liste des fichiers."""
    global PCT, RELEG
    PCT, RELEG = pct_txt, releg
    rows = pj["rows"]
    tit = sorted(rows, key=lambda x: -x["titre"])
    rel = sorted(rows, key=lambda x: -x["releg"])
    fav, two, three = tit[0], tit[1], tit[2]
    left_j = pj["left"] // (len(rows) // 2)
    sub = f"Ligue 1 · après la J{jmax}"
    slug = f"projections-j{jmax}"
    OUT = out
    os.makedirs(OUT, exist_ok=True)
    files = []
    for f_ in os.listdir(OUT):                 # anciennes diapos de cette journée (leur nombre peut changer)
        if f_.startswith(slug + "-") and f_[len(slug) + 1:len(slug) + 3].isdigit():
            os.remove(os.path.join(OUT, f_))

    def save(im, i=None):
        p = os.path.join(OUT, f"{slug}-{len(files) + 1:02d}.jpg")
        im.save(p, quality=90)
        files.append(p)

    # 1. couverture
    im, d = _frame("QUI SERA CHAMPION ?", sub)
    para(d, f"On a fait jouer les {pj['left']} matchs restants 10 000 fois par ordinateur.", _font("ExtraBold", 62), 370, fill=Y)
    d.rounded_rectangle((70, 640, W - 70, 1010), 34, fill=DK)
    d.text((110, 680), "FAVORI", font=_font("ExtraBold", 32), fill=Y)
    fbig = _font("Black", 96, disp=True)
    d.text((110, 730), fav["club"], font=fbig, fill="white")
    para(d, f"champion {sur100(fav['titre'])}. Et les autres ?", _font("Bold", 44), 860, fill=PALE, width=W - 220, x=110)
    d.text((70, 1090), "Glisse pour tout voir  →", font=_font("ExtraBold", 44), fill=Y)
    save(im)

    if exploit:                                # l'exploit de la journée, d'après nos estimations d'avant-match
        im, d = _frame("L'EXPLOIT DE LA J" + str(jmax), sub)
        txt, pr = exploit if isinstance(exploit, tuple) else (exploit, None)
        d.text((70, 370), "Personne n'y croyait…", font=_font("Black", 76, disp=True), fill=Y)
        y = para(d, txt, _font("Bold", 54), 500)
        if pr is not None:
            d.rounded_rectangle((70, y + 50, W - 70, y + 330), 34, fill=DK)
            big = _font("Black", 190, disp=True)
            d.text((110, y + 70), f"{pr} %", font=big, fill=Y)
            para(d, "de chances avant le coup d'envoi", _font("Bold", 40), y + 270, fill=PALE, x=110, width=W - 220)
        d.text((70, 1150), "Chances calculées par XibaarFoot avant le match.", font=_font("SemiBold", 32), fill=PALE)
        save(im)

    # 2. course au titre
    im, d = _frame("COURSE AU TITRE", sub)
    d.text((70, 350), "Sur 100 fins de saison : combien de titres ?", font=_font("SemiBold", 38), fill=PALE)
    bar_rows(d, [(r["club"], r["titre"]) for r in tit[:6]], "titre", (0, 133, 63), 420)
    save(im)

    # 3. zone rouge
    im, d = _frame("LA ZONE ROUGE", sub)
    d.text((70, 350), f"Sur 100 fins de saison : combien de relégations ?", font=_font("SemiBold", 38), fill=PALE)
    bar_rows(d, [(r["club"], r["releg"]) for r in rel[:6]], "releg", R, 420)
    save(im)

    if moves:                                  # qui monte, qui descend depuis la journée précédente
        im, d = _frame("ÇA BOUGE !", sub)
        d.text((70, 350), f"Depuis la J{jprev}, sur 100 fins de saison", font=_font("SemiBold", 38), fill=PALE)
        y, fn, fv = 420, _font("Bold", 38), _font("Black", 40, disp=True)
        for club, k, a, b in moves[:6]:
            good = (b > a) == (k == "titre")
            col = (0, 133, 63) if good else R
            d.rounded_rectangle((70, y, W - 70, y + 118), 22, fill="white")
            d.text((100, y + 14), club, font=fn, fill=DK)
            lab = ("Titre" if k == "titre" else "Relégation") + f" : {round(a)} → {round(b)}"
            d.text((100, y + 66), lab, font=_font("SemiBold", 32), fill=(75, 90, 82))
            t = ("▲ +" if b > a else "▼ −") + str(abs(round(b - a)))
            d.text((W - 100 - d.textlength(t, font=fv), y + 36), t, font=fv, fill=col)
            y += 134
        save(im)

    # 4. notre avis
    im, d = _frame("NOTRE AVIS", sub)
    fb = _font("Bold", 46)
    y = para(d, f"{fav['club']} a une longueur d'avance, mais pas la couronne : {sur100(100 - fav['titre'])}, "
                f"c'est quelqu'un d'autre qui est sacré.", fb, 380)
    y = para(d, f"Les vrais outsiders : {two['club']} ({PCT(two['titre'])}) et {three['club']} ({PCT(three['titre'])}).",
             fb, y + 40, fill=Y)
    para(d, f"En bas, {rel[0]['club']} et {rel[1]['club']} sont dans le dur. Mais il reste {left_j} journées : rien n'est joué.", fb, y + 40)
    save(im)

    # 5. débat
    im, d = _frame("À TOI DE JUGER", sub)
    d.text((70, 400), "Dis-nous en", font=_font("Black", 100, disp=True), fill="white")
    d.text((70, 510), "commentaire", font=_font("Black", 100, disp=True), fill=Y)
    para(d, f"Qui sera champion ? {fav['club']}, {two['club']}, {three['club']}… ou une surprise que notre modèle n'a pas vue venir ?",
         _font("Bold", 48), 700)
    save(im)

    # 6. lien
    im, d = _frame("TOUS LES CLUBS", sub)
    para(d, "Titre, podium, relégation : les chances des 16 clubs, mises à jour après chaque match.", _font("Bold", 54), 400)
    d.rounded_rectangle((70, 820, W - 70, 980), 40, fill=Y)
    t = "Tous les chiffres : lien en bio"
    f = _font("Black", 54, disp=True)
    d.text((W / 2 - d.textlength(t, font=f) / 2, 868), t, font=f, fill=G)
    save(im)

    # story + reel
    from PIL import Image, ImageFilter
    story = os.path.join(OUT, f"{slug}-story.jpg")
    cover = Image.open(files[0])
    bg = cover.resize((1920 * W // H, 1920)).crop(((1920 * W // H - 1080) // 2, 0, (1920 * W // H - 1080) // 2 + 1080, 1920)).filter(ImageFilter.GaussianBlur(40))
    bg.paste(cover, (0, (1920 - H) // 2))
    bg.save(story, quality=90)
    tmp = os.path.join(OUT, f"_{slug}-frames")
    os.makedirs(tmp, exist_ok=True)
    for i, p in enumerate(files):
        im = Image.open(p)
        b = im.resize((1920 * W // H, 1920)).crop(((1920 * W // H - 1080) // 2, 0, (1920 * W // H - 1080) // 2 + 1080, 1920)).filter(ImageFilter.GaussianBlur(40))
        b.paste(im, (0, (1920 - H) // 2))
        b.save(os.path.join(tmp, f"{i:02d}.png"))
    reel_p = os.path.join(OUT, f"{slug}-reel.mp4")
    if reel:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "1/3", "-i", os.path.join(tmp, "%02d.png"), "-c:v", "libx264",
                        "-preset", "veryfast", "-crf", "20", "-r", "30", "-pix_fmt", "yuv420p", "-an", reel_p], check=True)
    for f_ in os.listdir(tmp):
        os.remove(os.path.join(tmp, f_))
    os.rmdir(tmp)
    return files + [story] + ([reel_p] if reel else [])


def captions(pj, jmax, url, pct_txt, exploit=None):
    """Légendes Instagram / Facebook et premier commentaire, uniquement à partir des chiffres."""
    rows = pj["rows"]
    tit = sorted(rows, key=lambda x: -x["titre"])
    rel = sorted(rows, key=lambda x: -x["releg"])
    fav, two, three = tit[0], tit[1], tit[2]
    left_j = pj["left"] // (len(rows) // 2)
    p = lambda v: pct_txt(v)
    if fav["titre"] >= 70:
        l1 = f"🏆 {fav['club']} champion {sur100(fav['titre'])} : le titre lui tend les bras"
        avis = f"Pour nous, {fav['club']} a fait le plus dur, mais il reste {left_j} journées : qui peut encore le faire trembler ?"
    elif fav["titre"] >= 40:
        l1 = f"🏆 {fav['club']} champion {sur100(fav['titre'])}… donc battu {sur100(100 - fav['titre'])}"
        avis = (f"Pour nous, {fav['club']} est favori mais pas intouchable : {two['club']} et {three['club']} ont une vraie carte à jouer 🔥")
    else:
        l1 = f"🏆 Personne ne se détache : {fav['club']} en tête avec seulement {p(fav['titre'])} de chances"
        avis = "Pour nous, c'est la course au titre la plus ouverte qui soit : tout peut basculer à chaque journée 🔥"
    body = (f"🔮 QUI SERA CHAMPION ? APRÈS LA J{jmax}, ON A FAIT JOUER LA FIN DU CHAMPIONNAT 10 000 FOIS PAR ORDINATEUR 🇸🇳\n\n"
            f"🧮 Les {pj['left']} matchs restants, rejoués 10 000 fois selon la forme de chaque club. On a compté qui finit champion, et qui descend.\n\n{l1}\n"
            f"⚡ {two['club']} ({p(two['titre'])}) et {three['club']} ({p(three['titre'])}) en embuscade\n"
            f"🚨 Zone rouge : {rel[0]['club']} ({p(rel[0]['releg'])}) et {rel[1]['club']} ({p(rel[1]['releg'])}) dans le dur\n"
            + (f"💥 L'exploit de la J{jmax} : {exploit}\n" if exploit else "")
            + (f"⏳ {left_j} journées à jouer : rien n'est encore fait\n" if left_j > 1 else "")
            + f"\n{fav['club']} au bout, ou une surprise que notre modèle n'a pas vue venir ? Dis-nous en commentaire 👇\n\n")
    tag = lambda c: "#" + "".join(ch for ch in c.replace("-", " ").title() if ch.isalnum())
    tags = "\n\n" + " ".join(["#Ligue1Sénégal", "#FootSénégal"] + [tag(x["club"]) for x in (fav, two, three)] + ["#Sénégal", "#XibaarFoot"])
    ig = body + "Tout le dossier sur xibaarfoot.live (lien en bio) 👆" + tags
    fb = body + "👉 Les chances des 16 clubs : " + url + tags
    return ig, fb, avis + " Et toi, tu vois qui champion ? 👇"


def main():
    sys.argv = [sys.argv[0], "--offline"]
    import build
    sc = json.load(open(os.path.join(ROOT, "data", "scores.json"), encoding="utf-8"))
    pj = build.l1_projections(sc)
    jmax = build.last_complete_journee(sc) or max(r[1] for r in sc["table"])
    for f_ in render(pj, jmax, OUT, build.pct_txt, build.RELEG):
        print(f_)


if __name__ == "__main__":
    main()
