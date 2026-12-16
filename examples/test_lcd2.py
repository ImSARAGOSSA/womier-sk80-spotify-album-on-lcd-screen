"""Segundo teste: imagem diferente, confirma a troca sem reconectar."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from image_util import to_rgb565
from lcd import upload, WIDTH, HEIGHT

im = Image.new("RGB", (320, 320), (10, 20, 60))
d = ImageDraw.Draw(im)
d.rectangle((20, 20, 300, 300), outline=(20, 220, 180), width=8)
d.ellipse((90, 90, 230, 230), fill=(250, 200, 40))
d.text((135, 145), "2", fill=(10, 20, 60))
im.save(Path(__file__).parent / "teste2.png")

print("enviando imagem 2...")
upload([to_rgb565(im)], [1000])
print("pronto")
