"""Reels « qui accrochent » (1080x1920, 12 à 20 s) : accroche plein écran dans les 2 premières secondes, coupes rapides,
barres qui se remplissent, question débat, rappel discret du lien en bio, dernière image = première (incite à revoir).
Tout est tiré des chiffres : l'accroche est forte, jamais fausse."""
import os
import shutil
import subprocess
import tempfile

from social import _font, G, Y, R, DK, PALE

W, H = 1080, 1920
GREEN2 = (0, 133, 63)


def _canvas(bg=DK):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(im)
    for i, c in enumerate((GREEN2, Y, R)):
        d.rectangle((i * W // 3, 0, (i + 1) * W // 3, 16), fill=c)
    f = _font("ExtraBold", 44)
    x = W / 2 - d.textlength("XibaarFoot", font=f) / 2
    d.text((x, 70), "Xibaar", font=f, fill="white")
    d.text((x + d.textlength("Xibaar", font=f), 70), "Foot", font=f, fill=Y)
    return im, d


def _lines(d, text, font, width):
    words, out, cur = text.replace(" %", "\u00a0%").replace(" ?", "\u00a0?").replace(" !", "\u00a0!").split(" "), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= width or not cur:
            cur = t
        else:
            out.append(cur)
            cur = w
    out.append(cur)
    return out


def _fit(d, text, weight, size, width, max_lines, disp=True):
    while size > 40:
        f = _font(weight, size, disp=disp)
        ls = _lines(d, text, f, width)
        if len(ls) <= max_lines and all(d.textlength(l, font=f) <= width for l in ls):
            return f, ls
        size -= 6
    f = _font(weight, size, disp=disp)
    return f, _lines(d, text, f, width)


def _center(d, lines, font, y, fill, lh=1.12):
    for l in lines:
        d.text((W / 2 - d.textlength(l, font=font) / 2, y), l, font=font, fill=fill)
        y += int(font.size * lh)
    return y


def card(top, big, bottom="", big_col=Y, bg=DK):
    """Écran texte plein cadre : petite ligne, énorme phrase, ligne d'explication."""
    im, d = _canvas(bg)
    fb, lb = _fit(d, big, "Black", 150, W - 140, 4)
    ft = _font("ExtraBold", 50)
    lt = _lines(d, top, ft, W - 160) if top else []
    fs = _font("Bold", 50)
    ls = _lines(d, bottom, fs, W - 160) if bottom else []
    hb = len(lb) * int(fb.size * 1.12)
    tot = len(lt) * 62 + (40 if lt else 0) + hb + (50 if ls else 0) + len(ls) * 62
    y = (H - tot) // 2
    y = _center(d, lt, ft, y, PALE, 1.24) + (40 if lt else 0)
    y = _center(d, lb, fb, y, big_col) + (50 if ls else 0)
    _center(d, ls, fs, y, "white", 1.24)
    return im


def bars(title, sub, rows, col, frac=1.0, unit=" %", vmax=100):
    """Classement en barres ; frac < 1 pour l'animation de remplissage."""
    im, d = _canvas()
    ft, lt = _fit(d, title, "Black", 104, W - 140, 2)
    y = _center(d, lt, ft, 230, "white")
    fs = _font("SemiBold", 40)
    y = _center(d, _lines(d, sub, fs, W - 160), fs, y + 16, PALE, 1.24) + 40
    fn, fv = _font("Bold", 46), _font("Black", 52, disp=True)
    R_ = W - 150                               # marge droite : les boutons d'Instagram (j'aime, commentaires) couvrent le bord
    step = 196
    y = max(y, (H - 260 - step * len(rows)) // 2 + 120)
    for i, (name, v) in enumerate(rows):
        top = i == 0
        d.rounded_rectangle((60, y, R_, y + step - 24), 28, fill=Y if top else "white")
        nm = name
        while d.textlength(nm, font=fn) > R_ - 380 and len(nm) > 4:
            nm = nm[:-2].rstrip() + "…"
        d.text((100, y + 22), nm, font=fn, fill=DK)
        shown = v * frac
        t = f"{round(shown)}{unit}" if shown >= 1 or v == 0 else ("< 1" + unit if v > 0 else "0" + unit)
        d.text((R_ - 40 - d.textlength(t, font=fv), y + 18), t, font=fv, fill=DK if top else col)
        bw = R_ - 140
        d.rounded_rectangle((100, y + step - 74, 100 + bw, y + step - 50), 12, fill=(232, 236, 230) if not top else (240, 220, 40))
        if shown > 0:
            d.rounded_rectangle((100, y + step - 74, 100 + max(24, bw * min(shown, vmax) / vmax), y + step - 50), 12, fill=DK if top else col)
        y += step
    return im


def cta(question, link="Tous les chiffres : lien en bio"):
    im, d = _canvas(G)
    fq, lq = _fit(d, question, "Black", 120, W - 140, 5)
    y = _center(d, lq, fq, 560, "white") + 60
    f = _font("ExtraBold", 54)
    t = "Réponds en commentaire"
    _center(d, [t], f, y, Y)
    fl = _font("SemiBold", 38)
    _center(d, [link], fl, H - 300, PALE)
    return im


def animate(make, n=5, step=0.12, hold=1.8):
    """Remplissage des barres en n étapes, puis pause."""
    out = [(make(frac=(k + 1) / n), step) for k in range(n - 1)]
    return out + [(make(frac=1.0), hold)]


def render(frames, mp4):
    """frames : [(image PIL, durée en s)] -> MP4 H.264 (piste audio silencieuse, exigée par certains lecteurs)."""
    if not shutil.which("ffmpeg"):
        return False
    tmp = tempfile.mkdtemp(prefix="reel-")
    try:
        lst = []
        for i, (im, du) in enumerate(frames):
            p = os.path.join(tmp, f"{i:03d}.png")
            im.save(p)
            lst.append(f"file '{p}'\nduration {du:.3f}")
        lst.append(f"file '{os.path.join(tmp, f'{len(frames) - 1:03d}.png')}'")   # dernière image : durée prise en compte
        with open(os.path.join(tmp, "list.txt"), "w") as f:
            f.write("\n".join(lst))
        total = sum(du for _, du in frames)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", os.path.join(tmp, "list.txt"),
                        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-map", "0:v", "-map", "1:a", "-t", f"{total:.2f}",
                        "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                        "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", mp4], check=True, timeout=300)
        return os.path.exists(mp4)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- scénarios
def _sur100(v):
    r = round(v)
    return "moins d'1 fois sur 100" if v > 0 and r == 0 else f"{r} fois sur 100"


def projections_frames(pj, jmax, exploit=None):
    """exploit : (texte court, % de chances) ou None."""
    rows = pj["rows"]
    tit = sorted(rows, key=lambda x: -x["titre"])
    rel = sorted(rows, key=lambda x: -x["releg"])
    fav = tit[0]
    no = 100 - fav["titre"]
    if fav["titre"] >= 70:
        hook1 = card("", f"{fav['club']} a déjà le titre ?", "")
        hook2 = card(f"Après la J{jmax}, on a joué la fin du championnat 10 000 fois", f"Pas encore : battu {_sur100(no)}", "", big_col="white")
    else:
        hook1 = card("", f"{fav['club']} ne sera PAS champion…", "")
        hook2 = card(f"Après la J{jmax}, on a joué la fin du championnat 10 000 fois", f"…{_sur100(no)}.", "Et le titre, alors ?", big_col="white")
    fr = [(hook1, 1.0), (hook2, 1.6)]
    fr += animate(lambda frac: bars("QUI SERA CHAMPION ?", "Sur 100 fins de saison : combien de titres", [(r["club"], r["titre"]) for r in tit[:5]], GREEN2, frac))
    if exploit:
        txt, p = exploit
        fr += [(card("L'exploit de la journée", f"{p} %", "de chances avant le match…", bg=G), 1.2), (card("", "…et pourtant :", txt, big_col=Y), 2.0)]
    fr += animate(lambda frac: bars("LA ZONE ROUGE", "Sur 100 fins de saison : combien de relégations", [(r["club"], r["releg"]) for r in rel[:5]], R, frac))
    fr += [(cta(f"{fav['club']} au bout, ou une surprise ?"), 2.2), (hook1, 0.6)]
    return fr


def buzz_frames(tp, period):
    t0 = tp[0]
    fr = [(card("", f"{t0['sources']} médias. Un seul sujet.", ""), 1.0),
          (card(f"Le foot sénégalais {period}", t0["label"], "a fait parler plus que tout le reste", big_col=Y), 1.6)]
    fr += animate(lambda frac: bars("LE TOP 5 DE LA SEMAINE", "Nombre de médias qui en ont parlé", [(t["label"], t["sources"]) for t in tp[:5]],
                                    GREEN2, frac, unit="", vmax=max(t["sources"] for t in tp)), hold=2.4)
    fr += [(cta(f"Le sujet qui t'a le plus marqué ?", "Tout le classement : lien en bio"), 2.2), (fr[0][0], 0.6)]
    return fr
