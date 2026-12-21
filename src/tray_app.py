"""Spomierfy — roda em segundo plano com icone na bandeja."""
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

APP_NAME = "Spomierfy"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = APP_NAME
POLL = 5
APP_DIR = (Path(sys.executable).resolve().parent if getattr(sys, "frozen", False)
           else Path(__file__).resolve().parent.parent)
LOG = APP_DIR / "app.log"
if getattr(sys, "frozen", False):
    ASSETS = Path(getattr(sys, "_MEIPASS", APP_DIR)) / "assets"
else:
    ASSETS = APP_DIR / "assets"
LOGO = ASSETS / "spomierfy.png"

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
        cd_frames=get_int_setting("cd_frames", 8),
        cd_repeat=get_int_setting("cd_repeat", 1),
        cd_reverse=spotify.reg_get("cd_direction", "horario") == "anti",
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
    """Usa a logo Spomierfy (quadrada) como icone da bandeja."""
    if LOGO.exists():
        im = Image.open(LOGO).convert("RGBA")
        w, h = im.size
        side = min(w, h)
        im = im.crop(((w - side) // 2, (h - side) // 2,
                      (w + side) // 2, (h + side) // 2))
        return im.resize((64, 64), Image.LANCZOS)
    im = Image.new("RGBA", (64, 64), (47, 142, 194, 255))
    d = ImageDraw.Draw(im)
    d.text((18, 20), "S", font=ImageFont.truetype(
        str(Path(r"C:\Windows\Fonts\arialbd.ttf")), 32),
        fill=(255, 255, 255, 255))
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
    """Mostra a logo em uma janelinha animada antes de ir pra bandeja."""
    try:
        import tkinter as tk

        root = tk.Tk()
        root.overrideredirect(True)
        w, h = 300, 250
        root.geometry(f"{w}x{h}+{int(root.winfo_screenwidth() / 2 - w / 2)}"
                      f"+{int(root.winfo_screenheight() / 2 - h / 2)}")
        root.configure(bg="#2f8ec2")
        if LOGO.exists():
            from PIL import ImageTk
            img = Image.open(LOGO).convert("RGB").resize((224, 224), Image.LANCZOS)
            root._logo = ImageTk.PhotoImage(img)
            tk.Label(root, image=root._logo, bg="#2f8ec2").pack(pady=(6, 0))
        else:
            tk.Label(root, text=APP_NAME, font=("Arial", 22, "bold"),
                     fg="white", bg="#2f8ec2").pack(expand=True)
        bar = tk.Canvas(root, width=260, height=5, bg="#1b5c82",
                        highlightthickness=0)
        bar.pack(pady=6)
        rect = bar.create_rectangle(0, 0, 8, 5, fill="white")
        state = {"n": 0}

        def step():
            state["n"] += 1
            bar.coords(rect, 0, 0, int(260 * state["n"] / 16), 5)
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
    """Janela de configuracoes com campos que aparecem conforme as opcoes."""
    def build():
        try:
            import tkinter as tk
            from tkinter import ttk, messagebox

            root = tk.Tk()
            root.title(f"{APP_NAME} - Configuracoes")
            root.geometry("560x780")
            root.resizable(False, True)
            root.minsize(560, 500)
            root.configure(bg="#f2f4f7")

            style = ttk.Style()
            try:
                style.theme_use("vista")
            except Exception:
                pass
            style.configure("Title.TLabel", font=("Segoe UI", 14, "bold"),
                            foreground="#1f6f9c")
            style.configure("Head.TLabelframe.Label", font=("Segoe UI", 9, "bold"),
                            foreground="#1f6f9c")

            header = ttk.Frame(root, padding=(14, 10))
            header.pack(fill="x")
            ttk.Label(header, text=APP_NAME, style="Title.TLabel").pack(side="left")
            if LOGO.exists():
                from PIL import ImageTk
                img = Image.open(LOGO).convert("RGB").resize((42, 42), Image.LANCZOS)
                header._logo = ImageTk.PhotoImage(img)
                ttk.Label(header, image=header._logo).pack(side="right")

            # --- Spotify ---
            spf = ttk.LabelFrame(root, text=" Spotify ", padding=12)
            spf.pack(fill="x", padx=14, pady=(4, 8))
            ttk.Label(spf, text="Client ID").pack(anchor="w")
            e_id = ttk.Entry(spf, width=58)
            e_id.pack(fill="x", pady=(2, 8))
            e_id.insert(0, spotify.reg_get("client_id", ""))
            ttk.Label(spf, text="Client Secret").pack(anchor="w")
            e_sec = ttk.Entry(spf, width=58, show="*")
            e_sec.pack(fill="x", pady=2)
            e_sec.insert(0, spotify.reg_get("client_secret", ""))
            ttk.Label(spf, text="Redirect URI: http://127.0.0.1:8080/callback",
                      foreground="#777").pack(anchor="w", pady=(6, 0))

            # --- Troca de musica ---
            music = ttk.LabelFrame(root, text=" Troca de musica ", padding=12)
            music.pack(fill="x", padx=14, pady=8)
            debounce = tk.BooleanVar(value=get_bool_setting("debounce", True))
            ttk.Checkbutton(music, text="Esperar a musica estabilizar",
                            variable=debounce).pack(anchor="w")
            debounce_opts = ttk.Frame(music, padding=(22, 6, 0, 0))
            ttk.Label(debounce_opts, text="Segundos de espera").pack(anchor="w")
            secs_row = ttk.Frame(debounce_opts)
            secs_row.pack(fill="x", pady=(2, 0))
            secs_var = tk.IntVar(value=get_int_setting("debounce_secs", 3))
            secs_label = ttk.Label(secs_row, text=f"{secs_var.get()} s", width=5)
            secs = ttk.Scale(secs_row, from_=1, to=15, variable=secs_var,
                             length=380,
                             command=lambda _: secs_label.config(
                                 text=f"{secs_var.get()} s"))
            secs.pack(side="left")
            secs_label.pack(side="left", padx=(10, 0))

            def sync_debounce():
                debounce_opts.pack(fill="x") if debounce.get() else debounce_opts.pack_forget()
            debounce.trace_add("write", lambda *_: sync_debounce())
            sync_debounce()

            # --- Modo CD ---
            cd = ttk.LabelFrame(root, text=" Modo CD ", padding=12)
            cd.pack(fill="x", padx=14, pady=8)
            cd_on = tk.BooleanVar(value=get_bool_setting("cd_mode", False))
            ttk.Checkbutton(cd, text="Capa girando como um disco",
                            variable=cd_on).pack(anchor="w")
            cd_opts = ttk.Frame(cd, padding=(22, 6, 0, 0))

            ttk.Label(cd_opts, text="Posicoes (multiplos de 4)").pack(anchor="w")
            frames = ttk.Spinbox(cd_opts, from_=4, to=12, increment=4, width=10)
            frames.set(get_int_setting("cd_frames", 8))
            frames.pack(anchor="w", pady=(2, 8))

            ttk.Label(cd_opts, text="Sentido de rotacao").pack(anchor="w")
            direction = ttk.Combobox(
                cd_opts, values=["Horario", "Anti-horario"], state="readonly", width=16)
            direction.set("Anti-horario" if spotify.reg_get(
                "cd_direction", "horario") == "anti" else "Horario")
            direction.pack(anchor="w", pady=(2, 8))

            ttk.Label(cd_opts, text="Frames extras por posicao").pack(anchor="w")
            repeat = ttk.Spinbox(cd_opts, from_=1, to=20, increment=1, width=10)
            repeat.set(get_int_setting("cd_repeat", 1))
            repeat.pack(anchor="w", pady=2)

            ttk.Label(cd_opts, text="Posicoes x frames extras = ate 12 frames distintos",
                      foreground="#777").pack(anchor="w", pady=(8, 0))

            def sync_cd():
                cd_opts.pack(fill="x") if cd_on.get() else cd_opts.pack_forget()
            cd_on.trace_add("write", lambda *_: sync_cd())
            sync_cd()

            # --- Windows ---
            win = ttk.LabelFrame(root, text=" Windows ", padding=12)
            win.pack(fill="x", padx=14, pady=8)
            startup = tk.BooleanVar(value=is_startup())
            ttk.Checkbutton(win, text="Iniciar com o Windows",
                            variable=startup).pack(anchor="w")

            def save():
                old = spotify.reg_get("client_id")
                spotify.save_config(e_id.get(), e_sec.get())
                spotify.reg_set("debounce", "1" if debounce.get() else "0")
                spotify.reg_set("debounce_secs", str(secs_var.get()))
                spotify.reg_set("cd_mode", "1" if cd_on.get() else "0")
                n = max(4, (int(float(frames.get())) // 4) * 4)
                spotify.reg_set("cd_frames", str(n))
                spotify.reg_set("cd_direction",
                                "anti" if direction.get() == "Anti-horario" else "horario")
                spotify.reg_set("cd_repeat", str(int(float(repeat.get()))))
                set_startup(startup.get())
                if old != e_id.get().strip():
                    spotify.reg_delete("token_json")
                    spotify.reg_delete("last_track")
                    msg = "Credenciais salvas.\nO app vai autorizar novamente."
                else:
                    msg = "Configuracoes salvas."
                messagebox.showinfo("OK", msg, parent=root)
                root.destroy()

            btns = ttk.Frame(root, padding=(14, 6))
            btns.pack(fill="x")
            ttk.Button(btns, text="Salvar", command=save).pack(side="left", padx=(0, 8))
            ttk.Button(btns, text="Ver logs",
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
            root.title(f"{APP_NAME} - log")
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
    cooldown = 0    # segundos de espera extra apos um 429
    last_error = None
    try:
        if not spotify.has_config():
            log("sem credenciais: abra o menu Configuracoes")
            return
        if not spotify.has_token():
            log("sem token, autorizando...")
            spotify.authorize()
        while not stop_event.is_set():
            wait = max(POLL, cooldown)
            cooldown = 0
            try:
                info = spotify.currently_playing()
                last_error = None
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
            except spotify.RateLimited as e:
                cooldown = min(300, max(e.retry_after, 30))
                if last_error != "rate":
                    log("Spotify limitou requisicoes; aguardando", cooldown, "s")
                last_error = "rate"
            except Exception as e:
                if last_error != repr(e):
                    log("erro no worker:", repr(e))
                last_error = repr(e)
                cooldown = 15
            stop_event.wait(wait)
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
    tray_icon = pystray.Icon(APP_NAME, icon_image(),
                             f"{APP_NAME} - capa do Spotify", menu)
    tray_icon.run()


if __name__ == "__main__":
    run_tray()
