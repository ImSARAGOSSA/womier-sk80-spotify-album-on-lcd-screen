"""Monta o frame 160x96: capa + album + musica + tempo."""
import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from cd_anim import draw_hole

WIDTH, HEIGHT = 160, 96
COVER = 94
COVER_X, COVER_Y = 1, 1
X0 = COVER_X + COVER + 4
TEXT_W = WIDTH - X0 - 3

_FONT_FILE = Path(r"C:\Users\junio\Downloads\womier\_install_dump\font\OpenSans-Regular.ttf")
if not _FONT_FILE.exists():
    _FONT_FILE = Path(r"C:\Windows\Fonts\arial.ttf")


def font(size):
    return ImageFont.truetype(str(_FONT_FILE), size)


def fmt_time(ms):
    s = max(0, int(ms / 1000))
    return f"{s // 60}:{s % 60:02d}"


def fit_text(draw, text, fnt, max_w):
    text = " ".join(str(text).split())
    if draw.textlength(text, font=fnt) <= max_w:
        return text
    while len(text) > 1 and draw.textlength(text + "…", font=fnt) > max_w:
        text = text[:-1].rstrip()
    return text + "…"


def make_frame(cover_bytes, album, title, progress_ms=0, duration_ms=0,
               disc=None):
    """Frame padrao. Se `disc` for dado, desenha o CD no lugar da capa."""
    im = Image.new("RGB", (WIDTH, HEIGHT), (14, 14, 20))
    draw = ImageDraw.Draw(im)

    if disc is not None:
        cx, cy = COVER_X + COVER // 2, COVER_Y + COVER // 2
        im.paste(disc, (COVER_X, COVER_Y), disc)
        draw_hole(draw, cx, cy, max(3, int(COVER * 0.11)))
    else:
        cover = Image.open(io.BytesIO(cover_bytes)).convert("RGB")
        w, h = cover.size
        side = min(w, h)
        cover = cover.crop(((w - side) // 2, (h - side) // 2,
                            (w + side) // 2, (h + side) // 2))
        cover = cover.resize((COVER, COVER), Image.LANCZOS)
        im.paste(cover, (COVER_X, COVER_Y))

    f_album = font(11)
    f_title = font(10)
    f_time = font(9)

    draw.text((X0, 6), fit_text(draw, album, f_album, TEXT_W),
              font=f_album, fill=(240, 240, 240))
    draw.text((X0, 38), fit_text(draw, title, f_title, TEXT_W),
              font=f_title, fill=(190, 190, 200))

    t = fmt_time(duration_ms)
    tw = draw.textlength(t, font=f_time)
    draw.text((X0 + max(0, (TEXT_W - tw) / 2), 78), t,
              font=f_time, fill=(120, 200, 255))
    return im


def make_cd_frames(cover_bytes, album, title, progress_ms=0, duration_ms=0,
                   n=4, reverse=False):
    """Mesmo layout, com a capa girando dentro do CD em n frames."""
    from cd_anim import make_disc_frames

    discs = make_disc_frames(cover_bytes, COVER, n, reverse=reverse)
    return [make_frame(cover_bytes, album, title, progress_ms, duration_ms,
                       disc=d) for d in discs]
