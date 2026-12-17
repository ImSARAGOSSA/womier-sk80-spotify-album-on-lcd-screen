"""Spomierfy: Spotify -> capa + album + musica + tempo na tela do Womier SK80.

Uso:
  python main.py            # roda em loop, atualiza quando trocar de musica
  python main.py --once     # envia a capa atual e sai
"""
import argparse
import sys
import time

import spotify
from image_util import to_rgb565
from layout import make_cd_frames, make_frame
from lcd import upload

POLL = 3


def current_id():
    return spotify.reg_get("last_track")


def save_id(track_id):
    spotify.reg_set("last_track", track_id)


def update(info, on_cover=None, cd_mode=None, cd_frames=None, cd_repeat=None,
           cd_reverse=None):
    if cd_mode is None:
        cd_mode = spotify.reg_get("cd_mode") == "1"
    if cd_frames is None:
        try:
            cd_frames = int(spotify.reg_get("cd_frames", "8"))
        except (TypeError, ValueError):
            cd_frames = 8
    if cd_repeat is None:
        try:
            cd_repeat = int(spotify.reg_get("cd_repeat", "1"))
        except (TypeError, ValueError):
            cd_repeat = 1
    if cd_reverse is None:
        cd_reverse = spotify.reg_get("cd_direction", "horario") == "anti"
    url, track_id, title, artist, album, progress, duration = info
    print(f"nova musica: {title} - {artist}\n  album: {album}", flush=True)
    cover = spotify.download_cover(url)
    if on_cover:
        try:
            on_cover(cover)
        except Exception as e:
            print(f"erro ao atualizar icone: {e}", flush=True)

    if cd_mode:
        # O firmware nao aceita frames repetidos identicos: em vez de repetir
        # o mesmo frame, geramos frames intermediarios (angulos menores).
        posicoes = max(4, (int(cd_frames) // 4) * 4)
        repeticoes = max(1, min(20, int(cd_repeat)))
        total = posicoes * repeticoes
        # limite seguro testado: 12 frames distintos
        n = min(12, max(4, total))
        frames = make_cd_frames(cover, album, title, progress, duration,
                                n=n, reverse=cd_reverse)
        # delays altos fazem o firmware travar; 100 (= 200ms) e o testado
        delays = [100] * len(frames)
        sentido = "anti-horario" if cd_reverse else "horario"
        print(f"  modo CD: {n} frames ({sentido}) - "
              f"{posicoes} posicoes x{repeticoes}", flush=True)
    else:
        frames = [make_frame(cover, album, title, progress, duration)]
        delays = [1000]
    print(f"  capa {len(cover)} bytes -> frame {len(to_rgb565(frames[0]))} bytes", flush=True)
    upload([to_rgb565(f) for f in frames], delays)
    save_id(track_id)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    args = ap.parse_args()

    if not spotify.has_config():
        raise SystemExit("Configure Client ID e Client Secret no menu Configuracoes")
    if not spotify.has_token():
        spotify.authorize()

    while True:
        try:
            info = spotify.currently_playing()
            if info:
                if info[1] != current_id():
                    update(info)
                    if args.once:
                        break
            else:
                print("nada tocando agora...", flush=True)
        except Exception as e:
            print(f"erro: {e}", file=sys.stderr, flush=True)
        time.sleep(POLL)


if __name__ == "__main__":
    main()
