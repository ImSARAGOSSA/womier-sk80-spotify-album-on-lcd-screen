"""Testa o layout na tela sem precisar do Spotify."""
import io
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from image_util import to_rgb565
from layout import make_frame
from lcd import upload

capa = Image.new("RGB", (300, 300), (30, 110, 70))
d = ImageDraw.Draw(capa)
d.ellipse((60, 60, 240, 240), fill=(240, 200, 60))
buf = io.BytesIO()
capa.save(buf, format="PNG")

frame = make_frame(buf.getvalue(), "The Queen Is Dead",
                   "The Boy With The Thorn In His Side", 83000, 235000)
frame.save(Path(__file__).parent / "layout_teste.png")
print("enviando layout...")
upload([to_rgb565(frame)], [1000])
print("pronto")
