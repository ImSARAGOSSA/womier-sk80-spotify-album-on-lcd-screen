"""Converte a capa do Spotify para o formato da tela do SK80 (160x96, RGB565 LE)."""
import io

from PIL import Image

WIDTH = 160
HEIGHT = 96


def rgba_to_rgb565(r, g, b, a=255):
    if a < 128:
        return 0x0000
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def fit(image_bytes) -> Image.Image:
    im = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    # crop quadrado central, depois redimensiona para a tela
    w, h = im.size
    side = min(w, h)
    im = im.crop(((w - side) // 2, (h - side) // 2,
                  (w + side) // 2, (h + side) // 2))
    return im.resize((WIDTH, HEIGHT), Image.LANCZOS)


def to_rgb565(im: Image.Image, width=WIDTH, height=HEIGHT) -> bytes:
    """RGB565 little-endian no tamanho pedido (padrao 160x96)."""
    px = im.load()
    out = bytearray()
    for y in range(height):
        for x in range(width):
            v = rgba_to_rgb565(*px[x, y])
            out.append(v & 0xFF)
            out.append(v >> 8)
    return bytes(out)


def rgb565_le(image_bytes) -> bytes:
    return to_rgb565(fit(image_bytes))


def save_gif(image_bytes, path, delay_ms=100):
    """GIF de 1 frame para abrir no software oficial (modo fallback)."""
    im = fit(image_bytes)
    im.save(path, format="GIF", duration=delay_ms, loop=0)
    return path


if __name__ == "__main__":
    import sys
    data = open(sys.argv[1], "rb").read()
    print(len(rgb565_le(data)), "bytes RGB565")
