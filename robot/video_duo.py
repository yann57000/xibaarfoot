"""Reel « duo » XibaarFoot : les diapos de l'article au centre, Aïda (l'info) et Ibou (notre avis) en petite bulle.

Aïda et Ibou sont des présentateurs VIRTUELS (images générées par IA, personnages inventés) :
la vidéo affiche toujours « Contenu généré par IA ». Activer aussi l'étiquette IA sur TikTok.

  python3 robot/video_duo.py <slug> <script.json>

script.json : {"moods": {"aida": "surprise", "ibou": "confiant"} (UNE expression par personnage pour toute la vidéo, demande de Yann),
               "episode": "FEUILLETON CAMARA · ÉP. 2" (facultatif),
               "scenes": [{"slide": 1, "who": "aida", "text": "…", "sec": 3.5}, {"slide": 4, "who": "ibou", "text": "Notre avis : …"}, …]}
"slide" = numéro de la diapo static/social_special/<slug>-0N.jpg ; "who" = "aida" ou "ibou" ; "sec" facultatif (4 s par défaut) ;
"mood" facultatif = expression de la bulle, fichier robot/personnages/bulles/<who>_<mood>.png
(Aïda : joie, surprise, question, serieux, neutre, maillot, boubou, chic ;
 Ibou : confiant, sceptique, rire, choque, neutre, maillot, sweat).
Sans mood ou si l'image manque : <who>_neutre.png.
Tenue « chic » d'Aïda (robe verte à col montant) : pour les grosses annonces (transfert conclu, liste des Lions, titre).
Sortie : static/social_special/<slug>-reel.mp4 (1080x1920, 30 i/s, H.264, sans son).
"""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = "/usr/share/fonts/opentype/inter/"
Y, BG, W = (253, 239, 66), (19, 32, 26), (255, 255, 255)
G, RD = (0, 133, 63), (227, 27, 35)
W0, H0, BS = 1080, 1920, 200
PEOPLE = {"aida": ("aida.png", (150, 250, 890, 990), "Aïda"),
          "ibou": ("ibou.png", (170, 180, 910, 920), "Ibou"),
          "moussa": ("moussa.png", (170, 150, 910, 890), "Moussa")}


def font(w, s):
    return ImageFont.truetype(FONTS + {"b": "Inter-Black.otf", "x": "Inter-ExtraBold.otf", "s": "Inter-SemiBold.otf"}[w], s)


def wrap(d, t, ft, mw):
    lines, cur = [], ""
    for w in t.split(" "):
        s = (cur + " " + w).strip()
        if d.textlength(s, font=ft) <= mw:
            cur = s
        else:
            lines.append(cur)
            cur = w
    return lines + [cur]


def main(slug, script_path):
    sc = json.load(open(script_path, encoding="utf-8"))
    mask = Image.new("L", (BS, BS), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, BS - 1, BS - 1], fill=255)
    faces = {}
    for k, (fn, box, _) in PEOPLE.items():
        p = os.path.join(ROOT, "robot", "personnages", fn)
        if os.path.exists(p):
            faces[k] = Image.open(p).convert("RGB").resize((941, 1672)).crop(box).resize((BS, BS), Image.LANCZOS)
    bdir = os.path.join(ROOT, "robot", "personnages", "bulles")

    def bubble(who, mood):
        for m in (mood, "neutre"):
            p = os.path.join(bdir, f"{who}_{m}.png")
            if m and os.path.exists(p):
                return Image.open(p).convert("RGB").resize((400, 400), Image.LANCZOS)
        return faces.get(who)
    tmp = tempfile.mkdtemp()
    n = 0
    for s in sc["scenes"]:
        slide = Image.open(os.path.join(ROOT, "static", "social_special", f"{slug}-{int(s['slide']):02d}.jpg")).convert("RGB")
        who = s.get("who", "aida")
        text = s["text"].replace(" :", "\u00a0:").replace(" ?", "\u00a0?").replace(" !", "\u00a0!").replace(" M€", "\u00a0M€")
        hl = who == "ibou"
        face = bubble(who, sc.get("moods", {}).get(who) or s.get("mood"))   # une expression par personnage pour toute la vidéo
        sl = slide.resize((880, 1100), Image.LANCZOS)
        N = int(float(s.get("sec", 4)) * 30)
        ft = font("b", 46)
        tmpd = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        lines = wrap(tmpd, text, ft, 610)
        if len(lines) > 3:
            ft = font("b", 38)
            lines = wrap(tmpd, text, ft, 610)
        lh = int(ft.size * 1.28)
        for i in range(N):
            t_ = i / 30.0
            im = Image.new("RGB", (W0, H0), BG)
            im.paste(sl, (100, 130))                     # diapo entière, jamais rognée
            d = ImageDraw.Draw(im)
            ft2 = font("s", 19)                          # mention IA : petite et discrète (demande de Yann), mais toujours présente
            d.text((34, 40), "Contenu généré par IA", font=ft2, fill=(120, 135, 127))
            if sc.get("episode"):
                ft2 = font("b", 28)
                tw = d.textlength(sc["episode"], font=ft2)
                d.rounded_rectangle([W0 - 30 - tw - 30, 34, W0 - 30, 78], 10, fill=Y)
                d.text((W0 - 30 - tw - 15, 40), sc["episode"], font=ft2, fill=BG)
            # grand cercle du personnage, qui « pop » à l'entrée de la scène
            D = 300
            k = min(1.0, t_ / 0.35)
            sc_ = 0.55 + 0.45 * k + 0.12 * math.sin(math.pi * k) if k < 1 else 1.0
            dd = max(40, int(D * sc_))
            cx, cy = 45 + D // 2, 1285 + D // 2
            if face is not None:
                fm = Image.new("L", (dd, dd), 0)
                ImageDraw.Draw(fm).ellipse([0, 0, dd - 1, dd - 1], fill=255)
                im.paste(face.resize((dd, dd), Image.LANCZOS), (cx - dd // 2, cy - dd // 2), fm)
            d.ellipse([cx - dd // 2 - 4, cy - dd // 2 - 4, cx + dd // 2 + 4, cy + dd // 2 + 4], outline=Y, width=9)
            ft2 = font("b", 32)
            name = PEOPLE[who][2]
            tw = d.textlength(name, font=ft2)
            d.rounded_rectangle([cx - tw / 2 - 18, cy + D // 2 - 10, cx + tw / 2 + 18, cy + D // 2 + 40], 14, fill=RD if who == "ibou" else G)
            d.text((cx - tw / 2, cy + D // 2 - 5), name, font=ft2, fill=W)
            # bulle de dialogue façon BD, qui glisse depuis le personnage
            k2 = min(1.0, max(0.0, (t_ - 0.12) / 0.25))
            off = int(60 * (1 - k2) ** 2)
            h = len(lines) * lh + 56
            x0, x1 = 385 + off, 1045
            y0 = cy - h // 2
            fill = Y if hl else W
            d.rounded_rectangle([x0, y0, x1, y0 + h], 34, fill=fill)
            d.polygon([(x0 + 2, cy - 26), (x0 + 2, cy + 26), (x0 - 44, cy + 6)], fill=fill)
            y = y0 + 28
            for ln in lines:
                d.text((x0 + 34, y), ln, font=ft, fill=BG)
                y += lh
            im.save(f"{tmp}/f{n:04d}.jpg", quality=88)
            n += 1
    out = os.path.join(ROOT, "static", "social_special", f"{slug}-reel.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "30", "-i", f"{tmp}/f%04d.jpg", "-c:v", "libx264",
                    "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-an", out], check=True)
    shutil.copy(f"{tmp}/f{n // 2:04d}.jpg", os.path.join(tmp, "..", f"{slug}-reel-apercu.jpg"))
    shutil.rmtree(tmp)
    print(out, n / 30, "s")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
