"""Única puerta de ARIS hacia el sistema operativo. Las pruebas la sustituyen por una falsa."""
import glob
import os
import shutil
import subprocess
import threading

from .texto import clave

DIRS_APPS = ["/usr/share/applications", "/usr/local/share/applications",
             os.path.expanduser("~/.local/share/applications"),
             "/var/lib/flatpak/exports/share/applications",
             os.path.expanduser("~/.local/share/flatpak/exports/share/applications"),   # flatpak de tu usuario
             "/var/lib/snapd/desktop/applications"]


class Sistema:
    def existe(self, programa):
        return shutil.which(programa) if programa and "/" not in programa else None

    def ejecutar(self, args, timeout=15):
        """Ejecuta y espera. Devuelve (código, salida)."""
        try:
            r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
            return r.returncode, (r.stdout + r.stderr).strip()
        except FileNotFoundError:
            return 127, f"no está instalado: {args[0]}"
        except subprocess.TimeoutExpired:
            return 124, "tardó demasiado"

    def lanzar(self, args):
        """Arranca un programa sin esperar a que termine."""
        p = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        # que no quede «zombi» al cerrarlo: alguien tiene que recoger su final
        threading.Thread(target=p.wait, daemon=True, name=f"espera-{os.path.basename(args[0])}").start()

    def notificar(self, titulo, texto):
        if shutil.which("notify-send"):
            try:
                self.lanzar(["notify-send", "-a", "ARIS", titulo, texto])
            except OSError:
                pass

    def aplicaciones(self):
        """Aplicaciones instaladas: {nombre normalizado: ruta del .desktop}."""
        apps = {}
        for d in DIRS_APPS:
            for ruta in glob.glob(os.path.join(d, "*.desktop")):
                nombres, oculto = [], False
                try:
                    with open(ruta, encoding="utf-8", errors="replace") as f:
                        for linea in f:
                            if linea.startswith("[") and not linea.startswith("[Desktop Entry]"):
                                break
                            if linea.startswith(("Name=", "Name[es]=")):
                                nombres.append(linea.split("=", 1)[1].strip())
                            elif linea.strip() in ("NoDisplay=true", "Hidden=true"):
                                oculto = True
                except OSError:
                    continue
                if not oculto:
                    for n in nombres:
                        apps.setdefault(clave(n), ruta)
        return apps

    def estado(self):
        """Batería, memoria, disco y carga. Los valores que no se pueden leer no aparecen."""
        e = {}
        try:
            mem = {}
            with open("/proc/meminfo") as f:
                for linea in f:
                    k, v = linea.split(":", 1)
                    mem[k] = int(v.split()[0])
            e["ram_total_gb"] = mem["MemTotal"] / 1048576
            e["ram_libre_gb"] = mem["MemAvailable"] / 1048576
        except (OSError, KeyError, ValueError):
            pass
        try:
            d = shutil.disk_usage(os.path.expanduser("~"))
            e["disco_total_gb"] = d.total / 1e9
            e["disco_libre_gb"] = d.free / 1e9
        except OSError:
            pass
        for bat in sorted(glob.glob("/sys/class/power_supply/BAT*")):
            try:
                with open(os.path.join(bat, "capacity")) as f:
                    e["bateria"] = int(f.read().strip())
                with open(os.path.join(bat, "status")) as f:
                    e["cargando"] = f.read().strip() in ("Charging", "Full")
                break
            except (OSError, ValueError):
                continue
        try:
            e["carga"] = os.getloadavg()[0]
            e["nucleos"] = os.cpu_count() or 1
        except OSError:
            pass
        return e
