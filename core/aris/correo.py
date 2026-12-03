"""Tu correo y tu calendario de Google: leerlos, clasificarlos por importancia y avisarte de lo nuevo.

- Correo por IMAP (Gmail, Outlook, Yahoo, Nauta o el que sea). Para leer, el buzón se abre en solo lectura
  y los mensajes se leen con BODY.PEEK (no se marcan como leídos). Lo único que ARIS cambia es **mandar a la
  papelera** los correos que tú apruebas («aprueba N»): los mueve a la Papelera de tu proveedor (Gmail los
  guarda 30 días), nunca los borra para siempre, y antes comprueba que cada número sigue siendo ese correo.
  No envía, no marca como leído ni mueve nada más.
- La importancia (importante, normal, poco importante) sale de reglas que se pueden explicar (asunto,
  envíos masivos, remitentes automáticos…) y, por encima de todo, de lo que tú le enseñas: «los correos
  de X son importantes» o «…no me importan».
- Calendario por la «dirección secreta en formato iCal» de Google Calendar (Configuración del calendario →
  Integrar el calendario). No hace falta un proyecto de Google Cloud.

Las credenciales viven solo en este PC: DATOS/correo.json y DATOS/calendario.json, con permisos 600.
Se configuran con «./aris-consola correo» y «./aris-consola calendario» (la contraseña no se ve al escribirla).
Es la única parte de ARIS que usa internet, y solo para hablar con tu proveedor de correo y con Google.
"""
import email
import email.header
import email.utils
import html
import imaplib
import json
import logging
import os
import re
import sqlite3
import threading
import time
import urllib.request
from datetime import date, datetime, timedelta

from . import config
from .texto import plano

log = logging.getLogger("aris")
RUTA_CORREO = os.path.join(config.DATOS, "correo.json")
RUTA_CALENDARIO = os.path.join(config.DATOS, "calendario.json")
SERVIDORES = {      # dominio: servidor IMAP
    "gmail.com": "imap.gmail.com", "googlemail.com": "imap.gmail.com",
    "outlook.com": "outlook.office365.com", "hotmail.com": "outlook.office365.com",
    "live.com": "outlook.office365.com", "msn.com": "outlook.office365.com",
    "yahoo.com": "imap.mail.yahoo.com", "yahoo.es": "imap.mail.yahoo.com",
    "nauta.cu": "imap.nauta.cu", "icloud.com": "imap.mail.me.com", "proton.me": "127.0.0.1",
}
_ESQUEMA = """
CREATE TABLE IF NOT EXISTS correos(
    uid INTEGER PRIMARY KEY, de TEXT, de_nombre TEXT, asunto TEXT, fecha REAL, sin_leer INTEGER,
    cuerpo TEXT, avisado INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS eventos_avisados(clave TEXT PRIMARY KEY, ts REAL);
CREATE TABLE IF NOT EXISTS correo_reglas(patron TEXT PRIMARY KEY, nivel TEXT NOT NULL, ts REAL);
"""
# Servidores de salida (para enviar) de los proveedores más comunes
SMTP = {"gmail.com": "smtp.gmail.com", "googlemail.com": "smtp.gmail.com", "outlook.com": "smtp-mail.outlook.com",
        "hotmail.com": "smtp-mail.outlook.com", "live.com": "smtp-mail.outlook.com", "yahoo.com": "smtp.mail.yahoo.com",
        "yahoo.es": "smtp.mail.yahoo.com", "icloud.com": "smtp.mail.me.com", "nauta.cu": "smtp.nauta.cu"}
NIVELES = ("importante", "normal", "poco")
NOMBRE_NIVEL = {"importante": "importante", "normal": "normal", "poco": "poco importante"}


def guardar_secreto(ruta, datos):
    """JSON legible solo por ti (600)."""
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    fd = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
    os.chmod(ruta, 0o600)


def leer_secreto(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def servidor_para(usuario):
    dominio = usuario.rpartition("@")[2].lower()
    return SERVIDORES.get(dominio) or f"imap.{dominio}"


# --- leer un mensaje ---------------------------------------------------------------------------------

def _decodificar(valor):
    if not valor:
        return ""
    partes = []
    for texto, cod in email.header.decode_header(valor):
        if isinstance(texto, bytes):
            try:
                texto = texto.decode(cod or "utf-8", errors="replace")
            except LookupError:
                texto = texto.decode("utf-8", errors="replace")
        partes.append(texto)
    return re.sub(r"\s+", " ", "".join(partes)).strip()


def html_a_texto(h):
    h = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", h)
    h = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</li>|</h\d>", "\n", h)
    h = re.sub(r"(?s)<[^>]+>", " ", h)
    h = html.unescape(h)
    h = re.sub(r"[ \t ]+", " ", h)
    return re.sub(r"\n\s*\n+", "\n\n", h).strip()


def cuerpo_de(msg):
    """El texto del mensaje: la parte text/plain o, si no hay, el HTML pasado a texto."""
    plano, rico = None, None
    partes = msg.walk() if msg.is_multipart() else [msg]
    for p in partes:
        if p.get_content_maintype() == "multipart" or p.get("Content-Disposition", "").startswith("attachment"):
            continue
        try:
            datos = p.get_payload(decode=True) or b""
            texto = datos.decode(p.get_content_charset() or "utf-8", errors="replace")
        except (LookupError, AttributeError):
            continue
        if p.get_content_type() == "text/plain" and plano is None:
            plano = texto
        elif p.get_content_type() == "text/html" and rico is None:
            rico = texto
    texto = plano if plano and plano.strip() else html_a_texto(rico or "")
    lineas = []
    for l in texto.replace("\r", "").splitlines():
        if re.match(r"^(?:>|El .{5,80} escribió:$|On .{5,80} wrote:$)", l.strip()):
            break                                   # lo citado de correos anteriores no hace falta
        lineas.append(l.rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lineas)).strip()


def remitente(valor):
    nombre, direccion = email.utils.parseaddr(_decodificar(valor))
    return direccion.lower(), (nombre or direccion.split("@")[0]).strip(' "')


# --- importancia -------------------------------------------------------------------------------------

_ASUNTO_IMPORTANTE = re.compile(
    r"\b(?:urgente|importante|seguridad|security|contrasena|password|verifica\w*|codigo de (?:acceso"
    r"|seguridad)|actividad sospechosa|suspicious|nuevo dispositivo|new device|factura|cobro|vence|vencimiento|deuda|multa|cita|reunion|entrevista|examen|contrato|nomina"
    r"|transferencia|inicio de sesion|sign-?in|hacienda|matricula|plazo|ultimo aviso|accion requerida"
    r"|action required)\b")
_ASUNTO_PUBLICIDAD = re.compile(
    r"%|\b(?:ofertas?|descuentos?|rebajas?|promo\w*|newsletter|boletin|gratis|sorteo|webinar|black friday|cyber"
    r"|cupon\w*|ahorra|liquidacion|novedades|no te pierdas|ultimas unidades|sale|deals?|off)\b")
_REMITENTE_AUTOMATICO = re.compile(
    r"(?:^|[._+-])(?:no-?reply|do-?not-?reply|newsletters?|news|marketing|promo\w*|info|notificaciones"
    r"|notifications?|mailer|bounces?|hola|hello|team|equipo|ventas|sales)(?:[._+-]|@)")
_DOMINIOS_PERSONALES = {"gmail.com", "googlemail.com", "hotmail.com", "hotmail.es", "outlook.com", "outlook.es",
                        "live.com", "yahoo.com", "yahoo.es", "icloud.com", "proton.me", "nauta.cu"}


def importancia(c, reglas=()):
    """(nivel, motivo) de un correo: «importante», «normal» o «poco». Lo que tú me enseñaste manda; si no hay
    regla, sumo y resto puntos con cosas que se pueden explicar."""
    de = (c.get("de") or "").lower()
    nombre = plano(c.get("de_nombre") or "").lower()
    for patron, nivel in reglas:
        if patron in de or patron in nombre:
            return nivel, "me lo enseñaste tú"
    asunto = plano(c.get("asunto") or "").lower()
    puntos, motivos = 0, []
    if _ASUNTO_IMPORTANTE.search(asunto):
        puntos += 3
        motivos.append("el asunto suena importante")
    if c.get("masivo"):
        puntos -= 2
        motivos.append("es un envío masivo")
    if _REMITENTE_AUTOMATICO.search(de):
        puntos -= 1
        motivos.append("lo manda un sistema automático")
    elif de.rpartition("@")[2] in _DOMINIOS_PERSONALES and not c.get("masivo"):
        puntos += 1
        motivos.append("lo escribe una persona")
    if _ASUNTO_PUBLICIDAD.search(asunto):
        puntos -= 2
        motivos.append("parece publicidad")
    if re.match(r"(?:re|rv|fw|fwd|reenviado)\s*:", asunto) and not c.get("masivo"):
        puntos += 1
        motivos.append("sigue una conversación")
    nivel = "importante" if puntos >= 2 else "poco" if puntos <= -2 else "normal"
    return nivel, ", ".join(motivos) or "nada lo destaca"


def es_masivo(cab):
    """Boletines, publicidad y listas: llevan «List-Unsubscribe», «List-Id» o «Precedence: bulk»."""
    return int(bool(cab.get("List-Unsubscribe") or cab.get("List-Id")
                    or (cab.get("Precedence") or "").strip().lower() in ("bulk", "list", "junk")))


# --- el buzón ----------------------------------------------------------------------------------------

class ErrorCorreo(Exception):
    pass


class Correo:
    """Tu buzón de entrada, en solo lectura, con una copia local de las cabeceras para responder rápido."""

    def __init__(self, ruta_db, ruta_cfg=RUTA_CORREO, imap=None):
        self.ruta_cfg = ruta_cfg
        self._imap = imap or imaplib.IMAP4_SSL          # en las pruebas, un buzón falso
        self.total_sin_leer = None                      # lo que dice el servidor (la copia local guarda 50)
        self._db = sqlite3.connect(ruta_db, check_same_thread=False)
        self._db.execute("PRAGMA synchronous=NORMAL")
        self._db.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock, self._db:
            self._db.executescript(_ESQUEMA)
            columnas = {f[1] for f in self._db.execute("PRAGMA table_info(correos)")}
            if "masivo" not in columnas:
                # Copia de antes de la importancia: se vuelve a llenar sola con las cabeceras nuevas (y, al
                # quedar vacía, no avisa de nada antiguo).
                self._db.execute("ALTER TABLE correos ADD COLUMN masivo INTEGER DEFAULT 0")
                self._db.execute("DELETE FROM correos")

    def configurado(self):
        cfg = leer_secreto(self.ruta_cfg)
        return bool(cfg and cfg.get("usuario") and cfg.get("clave"))

    # --- importancia ---
    def reglas(self):
        with self._lock:
            return [(r[0], r[1]) for r in self._db.execute("SELECT patron, nivel FROM correo_reglas ORDER BY ts DESC")]

    def regla(self, patron, nivel):
        """Lo que tú me enseñas: «los correos de X son importantes». «normal» borra la regla."""
        patron = plano(patron).lower().strip()
        with self._lock, self._db:
            if nivel == "normal":
                self._db.execute("DELETE FROM correo_reglas WHERE patron = ?", (patron,))
            else:
                self._db.execute("INSERT OR REPLACE INTO correo_reglas VALUES(?, ?, ?)", (patron, nivel, time.time()))

    def clasificar(self, correos):
        """Le pone a cada correo su «importancia» y su «motivo»."""
        reglas = self.reglas()
        for c in correos:
            c["importancia"], c["motivo"] = importancia(c, reglas)
        return correos

    def cerrar(self):
        self._db.close()

    def cuenta(self):
        cfg = leer_secreto(self.ruta_cfg) or {}
        return cfg.get("usuario")

    def _abrir(self, escribir=False):
        cfg = leer_secreto(self.ruta_cfg)
        if not cfg or not cfg.get("usuario") or not cfg.get("clave"):
            raise ErrorCorreo("Todavía no tengo tu correo. En una terminal, en la carpeta de ARIS, escribe "
                              "«./aris-consola correo» y sigue los pasos (la contraseña no pasa por nadie más).")
        try:
            m = self._imap(cfg.get("servidor") or servidor_para(cfg["usuario"]), int(cfg.get("puerto", 993)),
                           timeout=25)
            m.login(cfg["usuario"], cfg["clave"])
        except imaplib.IMAP4.error as e:
            raise ErrorCorreo("Tu proveedor no aceptó el usuario o la contraseña. En Gmail hace falta una "
                              f"«contraseña de aplicación», no la normal ({e}).") from None
        except OSError as e:
            raise ErrorCorreo(f"No pude conectar con tu correo (¿hay internet?): {e}") from None
        m.select("INBOX", readonly=not escribir)    # para leer, solo lectura: no cambia nada en tu buzón
        return m

    @staticmethod
    def _cerrar(m):
        try:
            m.logout()
        except Exception:
            pass

    def _cabeceras(self, m, uids):
        filas = []
        for i in range(0, len(uids), 50):
            lote = b",".join(str(u).encode() for u in uids[i:i + 50])
            typ, datos = m.uid("fetch", lote, "(UID FLAGS BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE LIST-UNSUBSCRIBE LIST-ID PRECEDENCE)])")
            if typ != "OK":
                continue
            for d in datos:
                if not isinstance(d, tuple):
                    continue
                meta = d[0].decode(errors="replace")
                uid = int(re.search(r"UID (\d+)", meta).group(1))
                cab = email.message_from_bytes(d[1])
                de, nombre = remitente(cab.get("From"))
                try:
                    fecha = email.utils.parsedate_to_datetime(cab.get("Date")).timestamp()
                except (TypeError, ValueError):
                    fecha = time.time()
                filas.append({"uid": uid, "de": de, "de_nombre": nombre, "asunto": _decodificar(cab.get("Subject"))
                              or "(sin asunto)", "fecha": fecha, "sin_leer": int("\\Seen" not in meta),
                              "masivo": es_masivo(cab)})
        return filas

    def revisar(self):
        """Mira el buzón. Devuelve los correos nuevos desde la última vez (la primera vez, ninguno: no te
        aviso de todo lo antiguo)."""
        m = self._abrir()
        try:
            typ, datos = m.uid("search", None, "UNSEEN")
            sin_leer = [int(x) for x in (datos[0] or b"").split()] if typ == "OK" else []
            self.total_sin_leer = len(sin_leer)
            typ, datos = m.uid("search", None, "ALL")
            todos = [int(x) for x in (datos[0] or b"").split()] if typ == "OK" else []
            with self._lock:
                fila = self._db.execute("SELECT max(uid) FROM correos").fetchone()
            ultimo = fila[0]
            primera_vez = ultimo is None
            recientes = todos[-30:]                                   # para «léeme el último»
            pedir = sorted(set(recientes) | set(sin_leer[-50:]))
            conocidos = set()
            if pedir:
                with self._lock:
                    conocidos = {r[0] for r in self._db.execute(
                        f"SELECT uid FROM correos WHERE uid IN ({','.join('?' * len(pedir))})", pedir)}
            filas = self._cabeceras(m, [u for u in pedir if u not in conocidos])
        finally:
            self._cerrar(m)
        with self._lock, self._db:
            for f in filas:
                self._db.execute("INSERT OR REPLACE INTO correos(uid, de, de_nombre, asunto, fecha, sin_leer, masivo, avisado)"
                                 " VALUES(:uid, :de, :de_nombre, :asunto, :fecha, :sin_leer, :masivo, :avisado)",
                                 dict(f, avisado=int(primera_vez)))
            no_leidos = set(sin_leer)
            self._db.execute(f"UPDATE correos SET sin_leer = CASE WHEN uid IN ({','.join('?' * len(no_leidos)) or 'NULL'})"
                             " THEN 1 ELSE 0 END", list(no_leidos))
            nuevos = [dict(r) for r in self._db.execute(
                "SELECT * FROM correos WHERE avisado = 0 AND sin_leer = 1 ORDER BY uid")]
            self._db.execute("UPDATE correos SET avisado = 1 WHERE avisado = 0")
        return self.clasificar(nuevos)

    def lista(self, solo_sin_leer=False, de=None, limite=10):
        sql, args = "SELECT * FROM correos WHERE 1", []
        if solo_sin_leer:
            sql += " AND sin_leer = 1"
        if de:
            sql += " AND (lower(de) LIKE ? OR lower(de_nombre) LIKE ? OR lower(asunto) LIKE ?)"
            args += [f"%{de.lower()}%"] * 3
        with self._lock:
            return [dict(r) for r in self._db.execute(sql + " ORDER BY uid DESC LIMIT ?", args + [limite])]

    def lista_uids(self, uids):
        """Los correos de la copia local con esos uid, en ese orden."""
        if not uids:
            return []
        with self._lock:
            filas = {r["uid"]: dict(r) for r in self._db.execute(
                f"SELECT * FROM correos WHERE uid IN ({','.join('?' * len(uids))})", list(uids))}
        return [filas[u] for u in uids if u in filas]

    def buscar(self, texto, limite=10, de=None):
        """En el servidor (todo tu buzón, no solo lo reciente): de quién o de qué. Con `de` («linkedin»), solo los
        de ese remitente que dicen `texto` en cualquier parte. Si el remitente y el asunto no lo tienen, se busca
        también en el texto del correo (las alertas de empleo nombran la empresa en el cuerpo)."""
        m = self._abrir()

        def buscar_en(*criterios):
            try:
                typ, datos = m.uid("search", "CHARSET", "UTF-8", *[c.encode("utf-8") if i % 2 else c
                                                                   for i, c in enumerate(criterios)])
            except imaplib.IMAP4.error:
                typ, datos = m.uid("search", None, *[c if i % 2 == 0 else f'"{c}"' for i, c in enumerate(criterios)])
            return {int(x) for x in (datos[0] or b"").split()} if typ == "OK" else set()
        try:
            uids = set()
            if de and texto:
                uids = buscar_en("FROM", de, "TEXT", texto)
            elif de:
                uids = buscar_en("FROM", de)
            else:
                for campo in ("FROM", "SUBJECT"):
                    uids |= buscar_en(campo, texto)
                if not uids:
                    uids = buscar_en("TEXT", texto)
            uids = sorted(uids)[-limite:]
            filas = self._cabeceras(m, uids) if uids else []
        finally:
            self._cerrar(m)
        with self._lock, self._db:
            for f in filas:
                self._db.execute("INSERT OR IGNORE INTO correos(uid, de, de_nombre, asunto, fecha, sin_leer, masivo, avisado)"
                                 " VALUES(:uid, :de, :de_nombre, :asunto, :fecha, :sin_leer, :masivo, 1)", f)
        return sorted(filas, key=lambda f: -f["uid"])

    def leer(self, uid):
        """El correo entero, sin marcarlo como leído."""
        with self._lock:
            r = self._db.execute("SELECT * FROM correos WHERE uid = ?", (uid,)).fetchone()
        if r and r["cuerpo"]:
            return dict(r)
        m = self._abrir()
        try:
            typ, datos = m.uid("fetch", str(uid).encode(), "(BODY.PEEK[])")
            crudo = next((d[1] for d in datos if isinstance(d, tuple)), None) if typ == "OK" else None
        finally:
            self._cerrar(m)
        if not crudo:
            raise ErrorCorreo("Ese correo ya no está en tu bandeja de entrada.")
        msg = email.message_from_bytes(crudo)
        de, nombre = remitente(msg.get("From"))
        try:
            fecha = email.utils.parsedate_to_datetime(msg.get("Date")).timestamp()
        except (TypeError, ValueError):
            fecha = time.time()
        fila = {"uid": uid, "de": de, "de_nombre": nombre, "asunto": _decodificar(msg.get("Subject")) or "(sin asunto)",
                "fecha": fecha, "cuerpo": cuerpo_de(msg), "masivo": es_masivo(msg)}
        with self._lock, self._db:
            self._db.execute("INSERT INTO correos(uid, de, de_nombre, asunto, fecha, sin_leer, cuerpo, masivo, avisado) "
                             "VALUES(:uid, :de, :de_nombre, :asunto, :fecha, 0, :cuerpo, :masivo, 1) "
                             "ON CONFLICT(uid) DO UPDATE SET cuerpo = excluded.cuerpo", fila)
        return fila

    # --- mandar a la papelera (lo único que cambia tu buzón, y solo con tu aprobación) ---
    _PAPELERAS = ("[gmail]/papelera", "[gmail]/trash", "[google mail]/trash", "[google mail]/papelera", "trash",
                  "papelera", "deleted items", "deleted messages", "elementos eliminados")

    def _papelera(self, m):
        """El nombre de la papelera en tu servidor (Gmail la marca como \\Trash; en español, «[Gmail]/Papelera»)."""
        typ, lineas = m.list()
        candidatas = []
        for l in lineas or []:
            l = l.decode(errors="replace") if isinstance(l, bytes) else str(l)
            r = re.match(r'^\((?P<marcas>[^)]*)\) (?:"(?:[^"\\]|\\.)*"|NIL) (?P<nombre>.+)$', l)
            if not r:
                continue
            nombre = r.group("nombre").strip()
            if "\\trash" in r.group("marcas").lower():
                return nombre
            candidatas.append(nombre)
        for c in candidatas:
            if c.strip('"').lower() in self._PAPELERAS:
                return c
        raise ErrorCorreo("No encuentro la papelera de tu correo, y no borro nada para siempre: lo dejo como está.")

    def direcciones(self, quien):
        """Direcciones de los correos que tengo guardados cuyo remitente se parece a `quien`: [(direccion, nombre, veces)]."""
        k = f"%{plano(quien).lower().replace(' ', '%')}%"
        with self._lock:
            filas = self._db.execute(
                "SELECT de, de_nombre, COUNT(*) n FROM correos WHERE lower(de) LIKE ? OR lower(de_nombre) LIKE ? "
                "GROUP BY de ORDER BY n DESC LIMIT 5", (k, k)).fetchall()
        return [(f["de"], f["de_nombre"], f["n"]) for f in filas if f["de"] and "@" in f["de"]]

    def enviar(self, para, asunto, cuerpo, adjuntos=()):
        """Manda un correo con tu cuenta (SMTP). Solo lo llama una orden roja: tú lo apruebas antes con «aprueba N».
        Gmail guarda la copia en «Enviados» por su cuenta."""
        import mimetypes
        import smtplib
        from email.message import EmailMessage
        cfg = leer_secreto(self.ruta_cfg)
        if not cfg or not cfg.get("usuario") or not cfg.get("clave"):
            raise ErrorCorreo("Todavía no tengo tu correo configurado («./aris-consola correo»).")
        msg = EmailMessage()
        msg["From"] = email.utils.formataddr((cfg.get("nombre") or "", cfg["usuario"]))
        msg["To"] = para
        msg["Subject"] = asunto
        msg["Date"] = email.utils.formatdate(localtime=True)
        msg["Message-ID"] = email.utils.make_msgid()
        msg.set_content(cuerpo)
        for ruta in adjuntos:
            tipo, _ = mimetypes.guess_type(ruta)
            principal, _, secundario = (tipo or "application/octet-stream").partition("/")
            with open(ruta, "rb") as f:
                msg.add_attachment(f.read(), maintype=principal, subtype=secundario, filename=os.path.basename(ruta))
        dominio = cfg["usuario"].rpartition("@")[2].lower()
        servidor = cfg.get("smtp") or SMTP.get(dominio) or f"smtp.{dominio}"
        try:
            with smtplib.SMTP_SSL(servidor, int(cfg.get("puerto_smtp", 465)), timeout=30) as s:
                s.login(cfg["usuario"], cfg["clave"])
                s.send_message(msg)
        except smtplib.SMTPAuthenticationError:
            raise ErrorCorreo("Tu proveedor no aceptó la contraseña para enviar (en Gmail, la «contraseña de "
                              "aplicación» sirve también para enviar).") from None
        except (smtplib.SMTPException, OSError) as e:
            raise ErrorCorreo(f"No pude enviar el correo: {e}") from None

    def probar_envio(self):
        """Solo inicia sesión en el servidor de salida (no manda nada): para saber si podré enviar."""
        import smtplib
        cfg = leer_secreto(self.ruta_cfg) or {}
        dominio = cfg.get("usuario", "").rpartition("@")[2].lower()
        with smtplib.SMTP_SSL(cfg.get("smtp") or SMTP.get(dominio) or f"smtp.{dominio}", 465, timeout=30) as s:
            s.login(cfg["usuario"], cfg["clave"])
        return True

    def a_papelera(self, correos):
        """Mueve a la papelera los correos [{uid, de, asunto}] que siguen siendo esos mismos. Devuelve los movidos."""
        if not correos:
            return []
        m = self._abrir(escribir=True)
        try:
            papelera = self._papelera(m)
            if not papelera.startswith('"'):
                papelera = '"' + papelera.replace("\\", "\\\\").replace('"', '\\"') + '"'
            actuales = {f["uid"]: f for f in self._cabeceras(m, [c["uid"] for c in correos])}
            buenos = [c for c in correos if c["uid"] in actuales and actuales[c["uid"]]["de"] == c["de"]
                      and actuales[c["uid"]]["asunto"] == c["asunto"]]      # el número sigue siendo ese correo
            if buenos:
                lote = ",".join(str(c["uid"]) for c in buenos)
                if "MOVE" in (getattr(m, "capabilities", None) or ()):
                    typ, datos = m.uid("MOVE", lote, papelera)
                else:                                                       # servidores sin MOVE
                    typ, datos = m.uid("COPY", lote, papelera)
                    if typ == "OK":
                        m.uid("STORE", lote, "+FLAGS.SILENT", "(\\Deleted)")
                        typ, datos = m.uid("EXPUNGE", lote)                 # solo esos, no otros marcados
                if typ != "OK":
                    raise ErrorCorreo(f"Tu servidor no me dejó moverlos a la papelera: {datos}")
        finally:
            self._cerrar(m)
        with self._lock, self._db:
            for c in buenos:
                self._db.execute("DELETE FROM correos WHERE uid = ?", (c["uid"],))
        if self.total_sin_leer is not None:
            self.total_sin_leer = max(0, self.total_sin_leer - sum(1 for c in buenos if c.get("sin_leer")))
        return buenos

    def probar(self):
        """Para la configuración: entra y dice cuántos correos sin leer hay."""
        m = self._abrir()
        try:
            typ, datos = m.uid("search", None, "UNSEEN")
            return len((datos[0] or b"").split()) if typ == "OK" else 0
        finally:
            self._cerrar(m)


# --- el calendario -----------------------------------------------------------------------------------

class Calendario:
    """Tu Google Calendar por su dirección secreta iCal (solo lectura). Se descarga como mucho cada 15 min."""
    CADA = 15 * 60

    def __init__(self, ruta_db, ruta_cfg=RUTA_CALENDARIO, descargar=None):
        self.ruta_cfg = ruta_cfg
        self._descargar = descargar or self._bajar
        self._ics, self._cuando = None, 0.0
        self._db = sqlite3.connect(ruta_db, check_same_thread=False)
        self._db.execute("PRAGMA synchronous=NORMAL")
        self._lock = threading.RLock()
        with self._lock, self._db:
            self._db.executescript(_ESQUEMA)

    def configurado(self):
        cfg = leer_secreto(self.ruta_cfg)
        return bool(cfg and cfg.get("urls"))

    def cerrar(self):
        self._db.close()

    @staticmethod
    def _bajar(url):
        peticion = urllib.request.Request(url, headers={"User-Agent": "ARIS-calendario"})
        with urllib.request.urlopen(peticion, timeout=25) as r:
            return r.read()

    def _calendarios(self, forzar=False):
        if self._ics is not None and not forzar and time.time() - self._cuando < self.CADA:
            return self._ics
        cfg = leer_secreto(self.ruta_cfg)
        if not cfg or not cfg.get("urls"):
            raise ErrorCorreo("Todavía no tengo tu calendario. Escribe «./aris-consola calendario» en la carpeta "
                              "de ARIS y pega la dirección secreta iCal de tu Google Calendar.")
        import icalendar
        salida = []
        for url in cfg["urls"]:
            try:
                salida.append(icalendar.Calendar.from_ical(self._descargar(url)))
            except Exception as e:
                log.warning("no pude leer un calendario: %s", e)
        if not salida and self._ics is None:
            raise ErrorCorreo("No pude descargar tu calendario (¿hay internet?).")
        if salida:
            self._ics, self._cuando = salida, time.time()
        return self._ics

    def eventos(self, desde, hasta):
        """[{inicio, fin, titulo, lugar, todo_el_dia}] entre dos datetimes locales (sin zona)."""
        import recurring_ical_events
        salida = []
        for cal in self._calendarios():
            for ev in recurring_ical_events.of(cal).between(desde, hasta):
                ini = ev.get("DTSTART").dt
                fin = ev.get("DTEND").dt if ev.get("DTEND") else ini
                todo = not isinstance(ini, datetime)
                if todo:
                    ini, fin = datetime.combine(ini, datetime.min.time()), datetime.combine(fin, datetime.min.time())
                elif ini.tzinfo:
                    ini, fin = ini.astimezone().replace(tzinfo=None), fin.astimezone().replace(tzinfo=None)
                salida.append({"inicio": ini, "fin": fin, "titulo": str(ev.get("SUMMARY") or "(sin título)"),
                               "lugar": str(ev.get("LOCATION") or ""), "todo_el_dia": todo,
                               "uid": str(ev.get("UID") or "")})
        return sorted(salida, key=lambda e: (e["inicio"], e["titulo"]))

    def del_dia(self, dia):
        ini = datetime.combine(dia, datetime.min.time())
        return self.eventos(ini, ini + timedelta(days=1))

    def por_avisar(self, minutos=15, ahora=None):
        """Eventos que empiezan dentro de `minutos` y de los que aún no avisé."""
        ahora = ahora or datetime.now()
        proximos = [e for e in self.eventos(ahora, ahora + timedelta(minutes=minutos)) if not e["todo_el_dia"]
                    and e["inicio"] >= ahora - timedelta(minutes=1)]
        salida = []
        with self._lock, self._db:
            for e in proximos:
                clave = f"{e['uid']}|{e['inicio'].isoformat()}"
                if not self._db.execute("SELECT 1 FROM eventos_avisados WHERE clave = ?", (clave,)).fetchone():
                    self._db.execute("INSERT INTO eventos_avisados VALUES(?, ?)", (clave, time.time()))
                    salida.append(e)
        return salida


def hora_legible(dt, ahora=None):
    ahora = ahora or datetime.now()
    h = f"{dt.hour}:{dt.minute:02d}"
    if dt.date() == ahora.date():
        return f"hoy a las {h}"
    if dt.date() == ahora.date() + timedelta(days=1):
        return f"mañana a las {h}"
    if dt.date() == ahora.date() - timedelta(days=1):
        return f"ayer a las {h}"
    return f"el {dt.day}/{dt.month} a las {h}"


def hace(ts, ahora=None):
    s = (ahora or time.time()) - ts
    if s < 3600:
        return f"hace {max(1, int(s // 60))} min"
    if s < 86400:
        return f"hace {int(s // 3600)} h"
    d = int(s // 86400)
    return "ayer" if d == 1 else f"hace {d} días"


def cargar(ruta_db):
    """(correo, calendario) de ARIS. Funcionan aunque no estén configurados: lo dicen al usarlos."""
    try:
        return Correo(ruta_db), Calendario(ruta_db)
    except Exception:
        log.exception("no pude preparar el correo")
        return None, None
