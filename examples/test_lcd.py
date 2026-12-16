"""Teste rapido: manda uma imagem solida para a tela."""
import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from image_util import to_rgb565
from lcd import upload

ap = argparse.ArgumentParser()
ap.add_argument("--double", action="store_true", help="envia em 320x192")
args = ap.parse_args()

w, h = (320, 192) if args.double else (160, 96)
im = Image.new("RGB", (w, h), (30, 30, 30))
d = ImageDraw.Draw(im)
d.ellipse((w // 8, h // 8, w * 7 // 8, h * 7 // 8), fill=(220, 40, 70))
d.rectangle((w // 3, h // 3, w * 2 // 3, h * 2 // 3), fill=(40, 200, 220))
d.text((w // 2 - 10, h // 2 - 6), "OK", fill=(255, 255, 255))
im.save(Path(__file__).parent / "teste.png")

print(f"enviando imagem de teste {w}x{h}...")
upload([to_rgb565(im, w, h)], [1000], width=w, height=h)
print("pronto - olha a tela do teclado")
