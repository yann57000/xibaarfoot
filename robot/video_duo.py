"""Reel « duo » XibaarFoot : les diapos de l'article au centre, Aïda (l'info) et Ibou (notre avis) en petite bulle.

Aïda et Ibou sont des présentateurs VIRTUELS (images générées par IA, personnages inventés) :
la vidéo Instagram affiche toujours « Contenu généré par IA » ; la version TikTok (<slug>-reel-tiktok.mp4) ne l'affiche pas (demande de Yann) : activer l'étiquette IA sur TikTok à la publication.

  python3 robot/video_duo.py <slug> <script.json>

script.json : {"moods": {"aida": "surprise", "ibou": "confiant"} (UNE expression par personnage pour toute la vidéo, demande de Yann),
               "episode": "FEUILLETON CAMARA · ÉP. 2" (facultatif),
               "scenes": [{"slide": 1, "who": "aida", "text": "…", "sec": 3.5}, {"slide": 4, "who": "ibou", "text": "Notre avis : …"}, …]}
"slide" = numéro de la diapo static/social_special/<slug>-0N.jpg (ou, conseillé, <slug>-r0N.jpg avec "slide_prefix": "r" : diapos reel 1080x900,
texte très gros, sans zone vide, affichées en 960x800 pleine largeur) ; "who" = "aida" ou "ibou" ; "sec" facultatif (5 s par défaut, 4,5 s minimum) ; fondu enchaîné de 0,6 s entre les scènes ;
"mood" facultatif = expression de la bulle, fichier robot/personnages/bulles/<who>_<mood>.png
(Aïda : joie, surprise, question, serieux, neutre, maillot, boubou, chic ;
 Ibou : confiant, sceptique, rire, choque, neutre, maillot, sweat).
Sans mood ou si l'image manque : <who>_neutre.png.
Tenue « chic » d'Aïda (robe verte à col montant) : pour les grosses annonces (transfert conclu, liste des Lions, titre).
Texte des bulles : une phrase parlée qui COMPLÈTE la diapo (un détail, une mise en situation, un conseil), jamais la copie du texte de la diapo.
Sortie : static/social_special/<slug>-reel.mp4 (1080x1920, 30 i/s, H.264, sans son).
Cadrage « zone sûre » TikTok/Reels (demande de Yann) : tout le contenu tient dans x 110-880 et y 130-1345,
car les téléphones allongés rognent ~100 px de chaque côté, les boutons J'aime/Commentaires couvrent la droite
à partir de la mi-hauteur et la légende/le lieu couvrent le bas de l'écran.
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
# zone sûre TikTok / Reels : diapo 750x937 en haut à gauche, personnage + bulle juste dessous, rien à droite de x=880 ni sous y=1345
SX, SY, SW, SH = 120, 190, 750, 937
CY = 1232                  # centre vertical du rang personnage + bulle
BX0, BX1 = 300, 870        # bord gauche / droit de la bulle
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
    global SX, SY, SW, SH, CY, BX0, BX1
    sc = json.load(open(script_path, encoding="utf-8"))
    pre = sc.get("slide_prefix", "")
    if pre == "r":      # format v3 : diapo reel 1080x900 en 960x800 pleine largeur, personnage + bulle juste dessous
        SX, SY, SW, SH = 60, 220, 960, 800
        CY, BX0, BX1 = 1175, 250, 880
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
    prev, last, FADE = None, None, 18          # fondu de 0,6 s entre deux scènes
    for s in sc["scenes"]:
        slide = Image.open(os.path.join(ROOT, "static", "social_special", f"{slug}-{pre}{int(s['slide']):02d}.jpg")).convert("RGB")
        who = s.get("who", "aida")
        text = s["text"].replace(" :", "\u00a0:").replace(" ?", "\u00a0?").replace(" !", "\u00a0!").replace(" M€", "\u00a0M€")
        hl = who == "ibou"
        face = bubble(who, sc.get("moods", {}).get(who) or s.get("mood"))   # une expression par personnage pour toute la vidéo
        sl = slide.resize((SW, SH), Image.LANCZOS)
        N = int(max(float(s.get("sec", 5)), 4.5) * 30)          # au moins 4,5 s par scène (demande de Yann : pas trop rapide)
        ft = font("b", 38 if pre == "r" else 34)
        tmpd = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        lines = wrap(tmpd, text, ft, BX1 - BX0 - 52)
        if len(lines) > 3:
            ft = font("b", 32 if pre == "r" else 29)
            lines = wrap(tmpd, text, ft, BX1 - BX0 - 52)
        lh = int(ft.size * 1.28)
        for i in range(N):
            t_ = i / 30.0
            im = Image.new("RGB", (W0, H0), BG)
            im.paste(sl, (SX, SY))                      # diapo entière, jamais rognée, dans la zone sûre
            d = ImageDraw.Draw(im)
            if sc.get("episode"):
                ft2 = font("b", 28)
                tw = d.textlength(sc["episode"], font=ft2)
                d.rounded_rectangle([SX + SW - tw - 30, SY - 52, SX + SW, SY - 8], 10, fill=Y)
                d.text((SX + SW - tw - 15, SY - 46), sc["episode"], font=ft2, fill=BG)
            # grand cercle du personnage, qui « pop » à l'entrée de la scène
            D = 150
            k = min(1.0, t_ / 0.6)
            sc_ = 0.7 + 0.3 * k + 0.08 * math.sin(math.pi * k) if k < 1 else 1.0
            dd = max(40, int(D * sc_))
            cx, cy = SX + D // 2, CY
            if face is not None:
                fm = Image.new("L", (dd, dd), 0)
                ImageDraw.Draw(fm).ellipse([0, 0, dd - 1, dd - 1], fill=255)
                im.paste(face.resize((dd, dd), Image.LANCZOS), (cx - dd // 2, cy - dd // 2), fm)
            d.ellipse([cx - dd // 2 - 4, cy - dd // 2 - 4, cx + dd // 2 + 4, cy + dd // 2 + 4], outline=Y, width=6)
            ft2 = font("b", 24)
            name = PEOPLE[who][2]
            tw = d.textlength(name, font=ft2)
            d.rounded_rectangle([cx - tw / 2 - 12, cy + D // 2 - 8, cx + tw / 2 + 12, cy + D // 2 + 28], 10, fill=RD if who == "ibou" else G)
            d.text((cx - tw / 2, cy + D // 2 - 5), name, font=ft2, fill=W)
            # bulle de dialogue façon BD, qui glisse depuis le personnage
            k2 = min(1.0, max(0.0, (t_ - 0.25) / 0.5))
            off = int(40 * (1 - k2) ** 2)
            h = len(lines) * lh + 40
            x0, x1 = BX0 + off, BX1
            y0 = cy - h // 2
            fill = Y if hl else W
            d.rounded_rectangle([x0, y0, x1, y0 + h], 26, fill=fill)
            d.polygon([(x0 + 2, cy - 18), (x0 + 2, cy + 18), (x0 - 28, cy + 4)], fill=fill)
            y = y0 + 20
            for ln in lines:
                d.text((x0 + 26, y), ln, font=ft, fill=BG)
                y += lh
            if prev is not None and i < FADE:            # fondu enchaîné doux avec la scène précédente
                im = Image.blend(prev, im, (i + 1) / (FADE + 1))
            im.save(f"{tmp}/f{n:04d}.jpg", quality=88)
            last = im
            n += 1
        prev = last
    # deux versions (demande de Yann) : <slug>-reel.mp4 avec la mention « Contenu généré par IA » (Instagram/Facebook),
    # <slug>-reel-tiktok.mp4 sans la mention (sur TikTok, l'étiquette IA est activée à la publication) ; tiktok.py prend la seconde.
    base = os.path.join(ROOT, "static", "social_special", f"{slug}-reel")
    enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-an"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "30", "-i", f"{tmp}/f%04d.jpg"] + enc + [base + "-tiktok.mp4"], check=True)
    ov = Image.new("RGBA", (W0, H0), (0, 0, 0, 0))
    ImageDraw.Draw(ov).text((SX + 4, SY + SH + 8), "Contenu généré par IA", font=font("s", 19), fill=(120, 135, 127))
    ov.save(f"{tmp}/ia.png")
    out = base + ".mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "30", "-i", f"{tmp}/f%04d.jpg", "-i", f"{tmp}/ia.png",
                    "-filter_complex", "[0][1]overlay=0:0"] + enc + [out], check=True)
    shutil.copy(f"{tmp}/f{n // 2:04d}.jpg", os.path.join(tmp, "..", f"{slug}-reel-apercu.jpg"))
    shutil.rmtree(tmp)
    print(out, n / 30, "s")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
