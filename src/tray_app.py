"""Womier Spotify LCD — roda em segundo plano com icone na bandeja."""
import ctypes
import io
import sys
import threading
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", message=".*Tcl interpreter is leaked.*")

import pystray
import winreg
from PIL import Image, ImageDraw, ImageFont

import main
import spotify

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "WomierSpotifyLCD"
POLL = 1
APP_DIR = (Path(sys.executable).resolve().parent if getattr(sys, "frozen", False)
           else Path(__file__).resolve().parent)
LOG = APP_DIR / "app.log"

stop_event = threading.Event()
tray_icon = None


def get_bool_setting(name, default=True):
    v = spotify.reg_get(name)
    return default if v is None else v == "1"


def get_int_setting(name, default):
    try:
        return int(spotify.reg_get(name, str(default)))
    except (TypeError, ValueError):
        return default


def cd_options():
    return dict(
        cd_mode=get_bool_setting("cd_mode", False),
        cd_frames=get_int_setting("cd_frames", 4),
        cd_delay=get_int_setting("cd_delay", 300),
        cd_repeat=get_int_setting("cd_repeat", 1),
    )


MAX_LOG = 1_000_000
_write_count = 0


def maybe_rotate():
    """Mantem o log em no maximo ~1 MB (ultimas 300 linhas)."""
    global _write_count
    _write_count += 1
    if _write_count % 50 or not LOG.exists():
        return
    try:
        if LOG.stat().st_size > MAX_LOG:
            lines = LOG.read_text(encoding="utf-8", errors="replace").splitlines()
            LOG.write_text("\n".join(lines[-300:]) + "\n", encoding="utf-8")
    except Exception:
        pass


class Tee:
    """Escreve no arquivo de log e, se aberto, tambem no console."""

    def __init__(self, stream):
        self.stream = stream
        self.console = None

    def write(self, s):
        self.stream.write(s)
        self.stream.flush()
        maybe_rotate()
        if self.console:
            try:
                self.console.write(s)
                self.console.flush()
            except Exception:
                pass

    def flush(self):
        self.stream.flush()
        if self.console:
            try:
                self.console.flush()
            except Exception:
                pass


_log_stream = LOG.open("a", encoding="utf-8", buffering=1)
_log_stream.write(f"\n=== iniciado {__import__('datetime').datetime.now()} ===\n")
sys.stdout = Tee(_log_stream)
sys.stderr = Tee(_log_stream)


def log(*args):
    print(*args, flush=True)


def icon_image():
    im = Image.new("RGBA", (64, 64), (18, 42, 92, 255))
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(str(Path(r"C:\Windows\Fonts\arialbd.ttf")), 40)
    d.text((9, 6), "W", font=f, fill=(255, 255, 255, 255))
    d.rectangle((0, 56, 63, 63), fill=(20, 190, 220, 255))
    return im


def set_cover_icon(cover_bytes):
    """Troca o icone da bandeja pela capa do album."""
    global tray_icon
    if not tray_icon:
        return
    im = Image.open(io.BytesIO(cover_bytes)).convert("RGB")
    w, h = im.size
    side = min(w, h)
    im = im.crop(((w - side) // 2, (h - side) // 2,
                  (w + side) // 2, (h + side) // 2))
    tray_icon.icon = im.resize((64, 64), Image.LANCZOS)


def show_splash():
    """Logozinha animada por ~1,6s antes de ir pra bandeja."""
    try:
        import tkinter as tk

        root = tk.Tk()
        root.overrideredirect(True)
        root.geometry("280x110+" + str(int(root.winfo_screenwidth() / 2 - 140)) +
                      "+" + str(int(root.winfo_screenheight() / 2 - 55)))
        tk.Label(root, text="Womier", font=("Arial", 20, "bold"),
                 fg="#ffffff", bg="#122a5c").pack(fill="both", expand=True)
        tk.Label(root, text="Spotify Album Cover", font=("Arial", 10),
                 fg="#14bee0", bg="#122a5c").pack(fill="x")
        bar = tk.Canvas(root, width=260, height=6, bg="#0a1830", highlightthickness=0)
        bar.pack(pady=8)
        rect = bar.create_rectangle(0, 0, 10, 6, fill="#14bee0")
        state = {"n": 0}

        def step():
            state["n"] += 1
            bar.coords(rect, 0, 0, int(260 * state["n"] / 16), 6)
            if state["n"] >= 16:
                root.destroy()
            else:
                root.after(100, step)

        root.after(100, step)
        root.mainloop()
    except Exception as e:
        log("falha no splash:", repr(e))


def startup_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    return f'"{sys.executable}" "{Path(__file__).resolve()}"'


def is_startup():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_NAME)
        return True
    except FileNotFoundError:
        return False


def set_startup(enable):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enable:
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, startup_command())
        else:
            try:
                winreg.DeleteValue(k, RUN_NAME)
            except FileNotFoundError:
                pass


def toggle_startup(icon, item):
    set_startup(not is_startup())
    icon.update_menu()


def update_now(icon, item):
    log("menu: atualizar agora")
    spotify.reg_delete("last_track")


def show_settings(icon, item):
    """Janela de configuracoes (credenciais, espera e logs)."""
    def build():
        try:
            import tkinter as tk
            from tkinter import messagebox

            root = tk.Tk()
            root.title("Configuracoes - Womier Spotify LCD")
            root.geometry("540x620")

            tk.Label(root, text="Spotify", font=("Arial", 10, "bold")).pack(
                anchor="w", padx=12, pady=(12, 2))
            tk.Label(root, text="Client ID:").pack(anchor="w", padx=12)
            e_id = tk.Entry(root, width=64)
            e_id.pack(fill="x", padx=12)
            e_id.insert(0, spotify.reg_get("client_id", ""))
            tk.Label(root, text="Client Secret:").pack(anchor="w", padx=12, pady=(8, 2))
            e_sec = tk.Entry(root, width=64, show="*")
            e_sec.pack(fill="x", padx=12)
            e_sec.insert(0, spotify.reg_get("client_secret", ""))

            tk.Label(root, text="Troca de musica", font=("Arial", 10, "bold")).pack(
                anchor="w", padx=12, pady=(14, 2))
            var = tk.BooleanVar(value=get_bool_setting("debounce", True))
            tk.Checkbutton(
                root, text="Esperar a musica estabilizar (evita trocas rapidas)",
                variable=var).pack(anchor="w", padx=12)
            scale = tk.Scale(root, from_=1, to=15, orient="horizontal",
                             label="Segundos de espera", length=440)
            scale.set(get_int_setting("debounce_secs", 3))
            scale.pack(anchor="w", padx=12)

            tk.Label(root, text="Modo CD", font=("Arial", 10, "bold")).pack(
                anchor="w", padx=12, pady=(10, 2))
            cd_var = tk.BooleanVar(value=get_bool_setting("cd_mode", False))
            tk.Checkbutton(root, text="Capa girando como um CD",
                           variable=cd_var).pack(anchor="w", padx=12)
            frames_scale = tk.Scale(root, from_=4, to=6, resolution=1,
                                    orient="horizontal", label="Frames", length=440)
            frames_scale.set(get_int_setting("cd_frames", 4))
            frames_scale.pack(anchor="w", padx=12)
            delay_scale = tk.Scale(root, from_=150, to=1000, resolution=50,
                                   orient="horizontal", label="Ms por frame", length=440)
            delay_scale.set(get_int_setting("cd_delay", 300))
            delay_scale.pack(anchor="w", padx=12)
            repeat_scale = tk.Scale(root, from_=1, to=4, resolution=1,
                                    orient="horizontal", label="Repeticoes por frame",
                                    length=440)
            repeat_scale.set(get_int_setting("cd_repeat", 1))
            repeat_scale.pack(anchor="w", padx=12)

            tk.Label(root, text="Windows", font=("Arial", 10, "bold")).pack(
                anchor="w", padx=12, pady=(10, 2))
            startup_var = tk.BooleanVar(value=is_startup())
            tk.Checkbutton(root, text="Iniciar com o Windows",
                           variable=startup_var).pack(anchor="w", padx=12)

            def save():
                old = spotify.reg_get("client_id")
                spotify.save_config(e_id.get(), e_sec.get())
                spotify.reg_set("debounce", "1" if var.get() else "0")
                spotify.reg_set("debounce_secs", str(scale.get()))
                spotify.reg_set("cd_mode", "1" if cd_var.get() else "0")
                spotify.reg_set("cd_frames", str(frames_scale.get()))
                spotify.reg_set("cd_delay", str(delay_scale.get()))
                spotify.reg_set("cd_repeat", str(repeat_scale.get()))
                set_startup(startup_var.get())
                if old != e_id.get().strip():
                    spotify.reg_delete("token_json")
                    spotify.reg_delete("last_track")
                    msg = "Credenciais salvas.\nO app vai autorizar novamente."
                else:
                    msg = "Configuracoes salvas."
                messagebox.showinfo("OK", msg, parent=root)
                root.destroy()

            btns = tk.Frame(root)
            btns.pack(fill="x", pady=14)
            tk.Button(btns, text="Salvar", command=save).pack(side="left", padx=12)
            tk.Button(btns, text="Mostrar console",
                      command=lambda: show_console(None, None)).pack(side="left")
            root.mainloop()
        except Exception as e:
            log("falhou ao abrir configuracoes:", repr(e))

    threading.Thread(target=build, daemon=True).start()


def show_console(icon, item):
    """Abre uma janela de texto com o log (fechar a janela NAO fecha o app)."""
    if getattr(sys, "_logwin", None):
        try:
            sys._logwin.deiconify()
            return
        except Exception:
            pass

    def build_window():
        try:
            import tkinter as tk

            root = tk.Tk()
            root.title("Womier Spotify LCD - log")
            root.geometry("760x420")
            txt = tk.Text(root, wrap="none")
            txt.pack(fill="both", expand=True)
            txt.insert("end", LOG.read_text(encoding="utf-8") if LOG.exists() else "")
            txt.see("end")
            tk.Button(root, text="Fechar janela (o app continua rodando)",
                      command=root.withdraw).pack(fill="x")
            sys._logwin = root

            def refresh():
                try:
                    if root.winfo_exists() and root.state() != "withdrawn":
                        data = LOG.read_text(encoding="utf-8") if LOG.exists() else ""
                        if data != txt.get("1.0", "end"):
                            txt.delete("1.0", "end")
                            txt.insert("end", data)
                            txt.see("end")
                except Exception:
                    pass
                root.after(1000, refresh)

            root.after(1000, refresh)
            root.mainloop()
        except Exception as e:
            log("falhou ao abrir janela de log:", repr(e))

    threading.Thread(target=build_window, daemon=True).start()


def quit_app(icon, item):
    log("menu: fechar")
    stop_event.set()
    icon.stop()


def worker():
    log("worker iniciado")
    pending = None  # (info, timestamp) enquanto espera estabilizar
    try:
        if not spotify.has_config():
            log("sem credenciais: abra o menu Configuracoes")
            return
        if not spotify.has_token():
            log("sem token, autorizando...")
            spotify.authorize()
        while not stop_event.is_set():
            try:
                info = spotify.currently_playing()
                if info:
                    tid = info[1]
                    if tid != main.current_id():
                        if get_bool_setting("debounce", True):
                            if pending is None or pending[0][1] != tid:
                                pending = (info, time.monotonic())
                                log("aguardando estabilizar:", info[2])
                            elif time.monotonic() - pending[1] >= get_int_setting("debounce_secs", 3):
                                log("trocou para:", info[2])
                                main.update(pending[0], on_cover=set_cover_icon,
                                            **cd_options())
                                pending = None
                        else:
                            log("trocou para:", info[2])
                            main.update(info, on_cover=set_cover_icon,
                                        **cd_options())
                    else:
                        pending = None
                else:
                    pending = None
                    log("nada tocando")
            except Exception as e:
                log("erro no worker:", repr(e))
            stop_event.wait(POLL)
    except Exception as e:
        log("erro fatal no worker:", repr(e))


def run_tray():
    global tray_icon
    splash = threading.Thread(target=show_splash, daemon=True)
    splash.start()
    splash.join()
    threading.Thread(target=worker, daemon=True).start()
    menu = pystray.Menu(
        pystray.MenuItem("Atualizar agora", update_now),
        pystray.MenuItem("Configuracoes...", show_settings),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Fechar", quit_app),
    )
    tray_icon = pystray.Icon("WomierSpotifyLCD", icon_image(),
                             "Womier Spotify Album Cover", menu)
    tray_icon.run()


if __name__ == "__main__":
    run_tray()
