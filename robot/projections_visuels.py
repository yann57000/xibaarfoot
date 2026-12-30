"""Visuels réseaux « Qui sera champion ? » : carrousel 1080x1350, story 1080x1920 et reel, à partir des projections Monte-Carlo.
Usage : python3 robot/projections_visuels.py   (écrit dans static/social_special/projections-j<N>-*)"""
import json
import os
import subprocess
import sys

sys.argv = [sys.argv[0], "--offline"]
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build  # noqa: E402
import social  # noqa: E402
from social import _font, _frame, _wrap, G, Y, R, DK, PALE  # noqa: E402

ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "static", "social_special")
W, H = 1080, 1350


def bar_rows(d, rows, key, col, y, label=None):
    fn, fv = _font("Bold", 36), _font("Black", 40, disp=True)
    for club, v in rows:
        d.rounded_rectangle((70, y, W - 70, y + 118), 22, fill="white")
        d.text((100, y + 16), club, font=fn, fill=DK)
        t = build.pct_txt(v)
        d.text((W - 100 - d.textlength(t, font=fv), y + 12), t, font=fv, fill=col if col != Y else G)
        d.rounded_rectangle((100, y + 76, W - 100, y + 96), 10, fill=(232, 236, 230))
        if v > 0:
            d.rounded_rectangle((100, y + 76, 100 + max(20, (W - 200) * v / 100), y + 96), 10, fill=col)
        y += 134
    return y


def para(d, text, font, y, fill="white", width=W - 140, lh=None, x=70):
    lh = lh or int(font.size * 1.25)
    words, lines, cur = text.replace(" %", "\u00a0%").split(" "), [], ""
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


def main():
    sc = json.load(open(os.path.join(ROOT, "data", "scores.json"), encoding="utf-8"))
    pj = build.l1_projections(sc)
    rows = pj["rows"]
    jmax = max(r[1] for r in sc["table"])
    tit = sorted(rows, key=lambda x: -x["titre"])
    rel = sorted(rows, key=lambda x: -x["releg"])
    fav, two, three = tit[0], tit[1], tit[2]
    left_j = pj["left"] // (len(rows) // 2)
    sub = f"Ligue 1 · après la J{jmax}"
    slug = f"projections-j{jmax}"
    os.makedirs(OUT, exist_ok=True)
    files = []

    def save(im, i):
        p = os.path.join(OUT, f"{slug}-{i:02d}.jpg")
        im.save(p, quality=90)
        files.append(p)

    # 1. couverture
    im, d = _frame("QUI SERA CHAMPION ?", sub)
    d.text((70, 380), "10 000 saisons", font=_font("Black", 110, disp=True), fill=Y)
    d.text((70, 500), "simulées par XibaarFoot", font=_font("ExtraBold", 54), fill="white")
    d.rounded_rectangle((70, 640, W - 70, 1010), 34, fill=DK)
    d.text((110, 680), "FAVORI", font=_font("ExtraBold", 32), fill=Y)
    fbig = _font("Black", 96, disp=True)
    d.text((110, 730), fav["club"], font=fbig, fill="white")
    para(d, f"sacré dans {build.pct_txt(fav['titre'])} des scénarios. Et les autres ?", _font("Bold", 44), 860, fill=PALE, width=W - 220, x=110)
    d.text((70, 1090), "Glisse pour tout voir  →", font=_font("ExtraBold", 44), fill=Y)
    save(im, 1)

    # 2. course au titre
    im, d = _frame("COURSE AU TITRE", sub)
    d.text((70, 350), "Chances d'être champion", font=_font("SemiBold", 38), fill=PALE)
    bar_rows(d, [(r["club"], r["titre"]) for r in tit[:6]], "titre", (0, 133, 63), 420)
    save(im, 2)

    # 3. zone rouge
    im, d = _frame("LA ZONE ROUGE", sub)
    d.text((70, 350), f"Risque de finir dans les {build.RELEG} derniers", font=_font("SemiBold", 38), fill=PALE)
    bar_rows(d, [(r["club"], r["releg"]) for r in rel[:6]], "releg", R, 420)
    save(im, 3)

    # 4. notre avis
    im, d = _frame("NOTRE AVIS", sub)
    fb = _font("Bold", 46)
    y = para(d, f"{fav['club']} a une longueur d'avance, mais pas la couronne : dans {build.pct_txt(100 - fav['titre'])} "
                f"des scénarios, quelqu'un d'autre est sacré.", fb, 380)
    y = para(d, f"Les vrais outsiders : {two['club']} ({build.pct_txt(two['titre'])}) et {three['club']} ({build.pct_txt(three['titre'])}).",
             fb, y + 40, fill=Y)
    para(d, f"En bas, {rel[0]['club']} et {rel[1]['club']} sont dans le dur. Mais il reste {left_j} journées : rien n'est joué.", fb, y + 40)
    save(im, 4)

    # 5. débat
    im, d = _frame("À TOI DE JUGER", sub)
    d.text((70, 400), "Dis-nous en", font=_font("Black", 100, disp=True), fill="white")
    d.text((70, 510), "commentaire", font=_font("Black", 100, disp=True), fill=Y)
    para(d, f"Qui sera champion ? {fav['club']}, {two['club']}, {three['club']}… ou une surprise que notre modèle n'a pas vue venir ?",
         _font("Bold", 48), 700)
    save(im, 5)

    # 6. lien
    im, d = _frame("TOUS LES CLUBS", sub)
    para(d, "Titre, podium, relégation : les chances des 16 clubs, mises à jour après chaque match.", _font("Bold", 54), 400)
    d.rounded_rectangle((70, 820, W - 70, 980), 40, fill=Y)
    t = "Tous les chiffres : lien en bio"
    f = _font("Black", 54, disp=True)
    d.text((W / 2 - d.textlength(t, font=f) / 2, 868), t, font=f, fill=G)
    save(im, 6)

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
    reel = os.path.join(OUT, f"{slug}-reel.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "1/3", "-i", os.path.join(tmp, "%02d.png"), "-c:v", "libx264",
                    "-preset", "veryfast", "-crf", "20", "-r", "30", "-pix_fmt", "yuv420p", "-an", reel], check=True)
    for f_ in os.listdir(tmp):
        os.remove(os.path.join(tmp, f_))
    os.rmdir(tmp)
    print(slug, len(files), "diapos", story, reel)


if __name__ == "__main__":
    main()
