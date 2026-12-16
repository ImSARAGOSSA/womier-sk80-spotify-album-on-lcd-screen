"""Driver HID para a tela do Womier SK80 (VID 05AC:024F).

Protocolo reverse-engineered do DeviceDriver.exe oficial:
  SET_FEATURE 04 18 ...            -> START
  SET_FEATURE 04 72 01 ... LL HH   -> IMAGE_CFG (LL HH = nº de chunks, LE)
  WRITE (report 0x00 + 4096 bytes) x N  -> dados
  SET_FEATURE 04 02 ...            -> SAVE

Interfaces USB:
  MI_03 / usage page 0xFF13 -> controle (feature reports de 65 bytes)
  MI_02 / usage page 0xFF68 -> dados (output reports de 4097 bytes)

Payload: [frame_count][delay de cada frame em 2ms][0xFF até 256]
         + frames RGB565 little-endian (160x96 por frame)
         + 0xFF até completar o último chunk de 4096.
"""
import time

import hid

VID = 0x05AC
PID = 0x024F
CHUNK = 4096
REPORT_SIZE = 65
WIDTH = 160
HEIGHT = 96
USAGE_CTRL = 0xFF13
USAGE_DATA = 0xFF68


def find_devices():
    """Abre e retorna (controle, dados)."""
    ctrl = data = None
    for dev in hid.enumerate():
        if dev["vendor_id"] != VID or dev["product_id"] != PID:
            continue
        up = dev["usage_page"]
        if up == USAGE_CTRL and dev["interface_number"] == 3:
            d = hid.device()
            d.open_path(dev["path"])
            d.set_nonblocking(False)
            ctrl = d
            print(f"  controle: {d.get_product_string()!r} MI_03")
        elif up == USAGE_DATA and dev["interface_number"] == 2:
            d = hid.device()
            d.open_path(dev["path"])
            d.set_nonblocking(False)
            data = d
            print(f"  dados:    {d.get_product_string()!r} MI_02")
    return ctrl, data


def send_raw_feature(dev, data, ack=True):
    # identico ao SK80 Studio: send, 8ms, um unico get (sem retry)
    dev.send_feature_report(bytes(data))
    if ack:
        time.sleep(0.008)
        try:
            dev.get_feature_report(0, REPORT_SIZE)
        except Exception:
            pass


def set_feature(dev, cmd, sub=0, extra=None, ack=True):
    buf = bytearray(REPORT_SIZE)   # byte 0 = report ID 0x00
    buf[1] = 0x04
    buf[2] = cmd
    buf[3] = sub
    for idx, val in (extra or {}).items():
        buf[idx] = val & 0xFF
        if val > 0xFF:
            buf[idx + 1] = (val >> 8) & 0xFF
    send_raw_feature(dev, buf, ack)


def initialize(ctrl):
    """Sequencia que o driver oficial envia ao abrir a aba LCD."""
    z = bytearray(REPORT_SIZE)

    # 04 18 - START
    b = bytearray(z); b[1:3] = b"\x04\x18"
    send_raw_feature(ctrl, b)

    # 04 17 01 ... 01
    b = bytearray(z); b[1:4] = b"\x04\x17\x01"; b[9] = 0x01
    send_raw_feature(ctrl, b)

    # 00 00 ... 02 00 02 ... aa 55
    b = bytearray([0] * 7 + [0x02, 0x00, 0x02] + [0] * 53 + [0xAA, 0x55])
    send_raw_feature(ctrl, b)

    # 04 02 - SAVE
    b = bytearray(z); b[1:3] = b"\x04\x02"
    send_raw_feature(ctrl, b)

    # 04 18 - START de novo
    b = bytearray(z); b[1:3] = b"\x04\x18"
    send_raw_feature(ctrl, b)

    # 04 13 ... 01
    b = bytearray(z); b[1:4] = b"\x04\x13\x00"; b[9] = 0x01
    send_raw_feature(ctrl, b)

    # 00 0b ff ... 01 05 03 ... aa 55
    b = bytearray([0x00, 0x0B, 0xFF] + [0] * 6 +
                  [0x01, 0x05, 0x03] + [0] * 3 + [0xAA, 0x55] + [0] * 48)
    send_raw_feature(ctrl, b)

    # 04 02 - SAVE
    b = bytearray(z); b[1:3] = b"\x04\x02"
    send_raw_feature(ctrl, b)

    # 04 f0 - reinicia o player de GIF
    b = bytearray(z); b[1:3] = b"\x04\xF0"
    send_raw_feature(ctrl, b)


def write_chunk(dev, chunk):
    """Escreve um chunk e espera o ACK (input report) do firmware."""
    if len(chunk) != CHUNK:
        raise ValueError(f"chunk com {len(chunk)} bytes")
    dev.write(b"\x00" + chunk)
    time.sleep(0.003)
    dev.set_nonblocking(True)
    ack = b""
    for _ in range(40):
        try:
            r = bytes(dev.read(65))
            if r:
                ack = r
                break
        except Exception:
            pass
        time.sleep(0.01)
    dev.set_nonblocking(False)
    return ack


def build_payload(frames_rgb565, delays_ms, width=WIDTH, height=HEIGHT):
    """frames_rgb565: lista de bytes; delays_ms: lista de inteiros."""
    if len(frames_rgb565) != len(delays_ms):
        raise ValueError("frames e delays com tamanhos diferentes")
    n = len(frames_rgb565)
    if n > 255:
        raise ValueError("maximo de 255 frames")
    expected = width * height * 2
    payload = bytearray([n])
    for d in delays_ms:
        payload.append(max(1, min(255, d // 2)))  # app.js: Math.round(ms / 2)
    payload.extend(b"\xFF" * (256 - len(payload)))
    for frame in frames_rgb565:
        if len(frame) != expected:
            raise ValueError(f"frame com {len(frame)} bytes, esperado {expected}")
        payload.extend(frame)
    if len(payload) % CHUNK:
        payload.extend(b"\xFF" * (CHUNK - len(payload) % CHUNK))
    return bytes(payload)


def transfer(ctrl, data, frames_rgb565, delays_ms, verbose=True,
             width=WIDTH, height=HEIGHT):
    """Faz o upload usando handles ja abertos (nao fecha)."""
    payload = build_payload(frames_rgb565, delays_ms, width, height)
    chunks = len(payload) // CHUNK
    if verbose:
        print(f"payload={len(payload)} bytes, chunks={chunks}")

    # initialize(ctrl)  # so e enviado pelo driver ao abrir a aba LCD, nao no upload
    set_feature(ctrl, 0x18)                       # START
    sub = 0x02 if len(frames_rgb565) == 1 else 0x01  # 02 = imagem unica
    set_feature(ctrl, 0x72, sub, {9: chunks})     # IMAGE_CFG (h[8] no report de 65)
    acks = 0
    for i in range(chunks):
        ack = write_chunk(data, payload[i * CHUNK:(i + 1) * CHUNK])
        acks += bool(ack)
        time.sleep(0.13)  # o driver oficial espera ~125ms por chunk
    if verbose:
        print(f"ACKs recebidos: {acks}/{chunks}")
    set_feature(ctrl, 0x02)                       # SAVE
    time.sleep(0.15)
    set_feature(ctrl, 0x02)                       # END
    time.sleep(0.30)
    # sequence enviada pelo driver oficial apos o upload: troca a TFT para a animacao
    # e devolve o teclado ao estado normal (sem ela, o teclado para de responder)
    set_feature(ctrl, 0x18)                       # BEGIN
    set_feature(ctrl, 0x17, 0x01, {9: 1})         # SETTINGS arg=1 count=1
    s = bytearray(64)
    s[6] = 0x02
    s[8] = 0x02   # valor capturado do driver deste teclado
    s[62:] = b"\xAA\x55"
    send_raw_feature(ctrl, bytes([0]) + s)        # feature report de 65 bytes
    set_feature(ctrl, 0x02)                       # END
    if verbose:
        print("upload concluido")


def upload(frames_rgb565, delays_ms, verbose=True, width=WIDTH, height=HEIGHT):
    ctrl, data = find_devices()
    if not ctrl or not data:
        raise RuntimeError("Interfaces HID nao encontradas. Teclado conectado?")
    try:
        transfer(ctrl, data, frames_rgb565, delays_ms, verbose, width, height)
    finally:
        ctrl.close()
        data.close()
