"""CD animado: a propria imagem da capa gira dentro do circulo."""
import io

from PIL import Image, ImageDraw


def make_disc_frames(cover_bytes, size=94, n=4, reverse=False):
    """Retorna n imagens RGBA da capa girada em passos de 360/n graus.

    `reverse=True` gira no sentido anti-horario.
    """
    capa = Image.open(io.BytesIO(cover_bytes)).convert("RGB")
    w, h = capa.size
    side = min(w, h)
    capa = capa.crop(((w - side) // 2, (h - side) // 2,
                      (w + side) // 2, (h + side) // 2))
    capa = capa.resize((size, size), Image.LANCZOS)

    r = size // 2
    hole = max(3, int(size * 0.11))
    mask = Image.new("L", (size, size), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse((0, 0, size - 1, size - 1), fill=255)
    md.ellipse((r - hole, r - hole, r + hole, r + hole), fill=0)

    base = capa.copy()
    base.putalpha(mask)

    frames = []
    for i in range(n):
        angle = ((i if not reverse else -i) * 360) / n
        frames.append(base.rotate(angle, resample=Image.BICUBIC,
                                  expand=False, fillcolor=(0, 0, 0, 0)))
    return frames


def draw_hole(draw, cx, cy, hole, color=(10, 10, 16)):
    """Furo central do CD, sem borda (ele fica parado no meio)."""
    draw.ellipse((cx - hole, cy - hole, cx + hole, cy + hole), fill=color)
