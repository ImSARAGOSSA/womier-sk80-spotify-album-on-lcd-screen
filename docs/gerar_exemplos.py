"""Gera as imagens de exemplo dos layouts usadas no README."""
import io
import sys
from pathlib import Path

from PIL import Image, ImageDraw

DOCS = Path(__file__).resolve().parent
ROOT = DOCS.parent
sys.path.insert(0, str(ROOT / "src"))

from layout import make_cd_frames, make_frame  # noqa: E402

# capa sintetica de exemplo (quadrada, bem diferente do CD)
capa = Image.new("RGB", (400, 400))
px = capa.load()
for y in range(400):
    for x in range(400):
        px[x, y] = (int(15 + y * 0.25), int(55 + x * 0.35), int(140 + y * 0.2))
d = ImageDraw.Draw(capa)
d.rectangle((40, 40, 360, 170), fill=(245, 195, 70))
d.rectangle((40, 190, 360, 230), fill=(235, 85, 95))
d.rectangle((40, 250, 360, 290), fill=(120, 230, 210))
d.rectangle((40, 310, 360, 350), fill=(250, 250, 250))
buf = io.BytesIO()
capa.save(buf, format="PNG")
cover = buf.getvalue()

ALBUM = "A Fever You Can't Sweat Out"
TITLE = "Build God, Then We'll Talk"
DURATION = 216000

make_frame(cover, ALBUM, TITLE, 0, DURATION).save(DOCS / "layout-capa.png")
make_cd_frames(cover, ALBUM, TITLE, 0, DURATION, n=4)[0].save(
    DOCS / "layout-cd.png")
print("geradas:", DOCS / "layout-capa.png", DOCS / "layout-cd.png")
