"""Teste: CD animado dentro do layout padrao, 4 frames."""
import io
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from image_util import to_rgb565
from layout import make_cd_frames
from lcd import upload

capa = Image.new("RGB", (300, 300), (20, 90, 140))
d = ImageDraw.Draw(capa)
d.ellipse((40, 40, 260, 260), fill=(240, 180, 60))
d.rectangle((130, 130, 170, 170), fill=(60, 20, 80))
buf = io.BytesIO()
capa.save(buf, format="PNG")

frames = make_cd_frames(buf.getvalue(), "A Fever You Can't Sweat Out",
                        "Build God, Then We'll Talk", 0, 216000, n=4)
frames[0].save(Path(__file__).parent / "cd_layout.png")
frames[0].save(Path(__file__).parent / "cd_layout.gif", save_all=True,
               append_images=frames[1:], duration=300, loop=0)

print(f"enviando {len(frames)} frames (300ms cada)...")
upload([to_rgb565(f) for f in frames], [300] * len(frames))
print("pronto")
