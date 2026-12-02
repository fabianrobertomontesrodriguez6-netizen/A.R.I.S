"""Correo y calendario, probados hablándole a ARIS (con un buzón IMAP y un calendario falsos)."""
import os
import unittest
from datetime import date, datetime, timedelta
from email.message import EmailMessage

from aris.correo import Calendario, Correo, guardar_secreto
from aris.habilidades.correo import aviso_correos
from test_nucleo import Base


def mensaje(de, asunto, cuerpo, html=False, fecha=None, masivo=False):
    m = EmailMessage()
    m["From"], m["Subject"] = de, asunto
    if masivo:
        m["List-Unsubscribe"] = "<mailto:baja@tienda.com>"
    m["Date"] = (fecha or datetime.now()).strftime("%a, %d %b %Y %H:%M:%S +0000")
    if html:
        m.set_content("")
        m.add_alternative(cuerpo, subtype="html")
    else:
        m.set_content(cuerpo)
    return m.as_bytes()


class BuzonFalso:
    """Lo justo de un servidor IMAP. Apunta todo lo que se le pide, para comprobar que ARIS no cambia nada
    (salvo mover a la papelera lo que apruebas)."""
    mensajes = {}           # uid: [bytes, leido]
    ordenes = []
    papelera = {}           # lo movido a la papelera
    carpetas = [b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasNoChildren \\Trash) "/" "[Gmail]/Papelera"']
    capabilities = ("IMAP4REV1", "MOVE")

    def list(self, *a):
        BuzonFalso.ordenes.append(("list",))
        return "OK", list(self.carpetas)

    def __init__(self, host, port, timeout=None):
        self.host = host

    def login(self, usuario, clave):
        import imaplib
        if clave != "buena":
            raise imaplib.IMAP4.error("AUTHENTICATIONFAILED")

    def select(self, buzon, readonly=False):
        BuzonFalso.ordenes.append(("select", readonly))
        return "OK", [str(len(self.mensajes)).encode()]

    def logout(self):
        pass

    def uid(self, orden, *args):
        BuzonFalso.ordenes.append((orden,) + args)
        if orden == "search":
            crit = [a.decode() if isinstance(a, bytes) else a for a in args if a not in (None, "CHARSET", "UTF-8")]
            uids = sorted(self.mensajes)
            if crit == ["UNSEEN"]:
                uids = [u for u in uids if not self.mensajes[u][1]]
            elif crit[0] in ("FROM", "SUBJECT"):
                q = crit[1].strip('"').lower()
                campo = "From" if crit[0] == "FROM" else "Subject"
                import email
                uids = [u for u in uids if q in (email.message_from_bytes(self.mensajes[u][0])[campo] or "").lower()]
            return "OK", [" ".join(map(str, uids)).encode()]
        if orden == "fetch":
            pedidos = [int(x) for x in args[0].decode().split(",")]
            salida = []
            for u in pedidos:
                crudo, leido = self.mensajes[u]
                flags = "(\\Seen)" if leido else "()"
                if "HEADER.FIELDS" in args[1]:
                    cab = crudo.split(b"\n\n", 1)[0] + b"\n\n"
                    salida += [(f"{u} (UID {u} FLAGS {flags} BODY[HEADER] {{{len(cab)}}}".encode(), cab), b")"]
                else:
                    salida += [(f"{u} (UID {u} BODY[] {{{len(crudo)}}}".encode(), crudo), b")"]
            return "OK", salida
        if orden == "MOVE":
            assert ("select", False) in BuzonFalso.ordenes, "mover exige abrir el buzón para escribir"
            for u in (int(x) for x in args[0].split(",")):
                BuzonFalso.papelera[u] = self.mensajes.pop(u)
            return "OK", [b"done"]
        raise AssertionError(f"ARIS no debería usar {orden}")


class Correos(Base):
    def setUp(self):
        super().setUp()
        BuzonFalso.mensajes = {
            1: [mensaje("Banco <avisos@banco.cu>", "Tu extracto", "Saldo: 100"), True],
            2: [mensaje("Juan Pérez <juan@uni.cu>", "Práctica de redes", "Hola Fabián,\nla práctica es el viernes.\n\n"
                        "> lo que escribiste antes"), False],
        }
        BuzonFalso.ordenes, BuzonFalso.papelera = [], {}
        cfg = os.path.join(self.tmp.name, "correo.json")
        guardar_secreto(cfg, {"usuario": "yo@gmail.com", "clave": "buena"})
        self.aris.correo = Correo(self.aris.memoria.ruta, cfg, imap=BuzonFalso)
        self.addCleanup(lambda: self.aris.correo.cerrar())

    def test_sin_configurar(self):
        self.aris.correo.cerrar()
        self.aris.correo = Correo(self.aris.memoria.ruta, os.path.join(self.tmp.name, "nada.json"), imap=BuzonFalso)
        self.assertIn("./aris-consola correo", self.di("¿tengo correos nuevos?"))

    def test_correos_nuevos_y_leer(self):
        r = self.di("¿tengo correos nuevos?")
        self.assertIn("1 correo sin leer", r)
        self.assertIn("Juan Pérez — «Práctica de redes»", r)
        r = self.di("léeme el 1")
        self.assertIn("la práctica es el viernes", r)
        self.assertNotIn("lo que escribiste antes", r)          # lo citado se quita
        self.assertIn("Asunto: Práctica de redes", r)
        self.assertIn("Correo de Juan Pérez", r.voz)
        r = self.di("léeme el último correo")
        self.assertIn("Práctica de redes", r)

    def test_solo_lectura(self):
        self.di("revisa mi correo")
        self.di("léeme el último correo")
        self.assertIn(("select", True), BuzonFalso.ordenes)      # buzón abierto en solo lectura
        ordenes = {o[0] for o in BuzonFalso.ordenes}
        self.assertLessEqual(ordenes, {"select", "search", "fetch"})   # nunca store, copy, expunge…
        fetch = [o for o in BuzonFalso.ordenes if o[0] == "fetch"]
        self.assertTrue(all("PEEK" in o[2] for o in fetch))     # leer no lo marca como leído

    def _con_publicidad(self):
        BuzonFalso.mensajes[3] = [mensaje("Tienda <ofertas@tienda.com>", "50% de descuento solo hoy", "Compra",
                                          masivo=True), False]
        BuzonFalso.mensajes[4] = [mensaje("Google <no-reply@accounts.google.com>", "Alerta de seguridad", "x"), False]
        BuzonFalso.mensajes[5] = [mensaje("Club <news@club.com>", "Novedades de diciembre", "x", masivo=True), False]

    def test_clasificar_por_importancia(self):
        self._con_publicidad()
        r = self.di("clasifica mis correos")
        imp, normal, poco = r.index("Importantes (1)"), r.index("Normales (1)"), r.index("Poco importantes (2)")
        self.assertLess(imp, normal)
        self.assertLess(normal, poco)
        self.assertIn("1. Google — «Alerta de seguridad»", r)
        self.assertIn("el asunto suena importante", r)               # explica por qué
        self.assertIn("parece publicidad", r)
        self.assertIn("1 importante", r.voz)
        r = self.di("¿tengo algún correo importante?")
        self.assertIn("Alerta de seguridad", r)
        self.assertNotIn("descuento", r)
        self.assertIn("★", self.di("¿tengo correos nuevos?"))           # la lista marca lo importante
        self.assertLessEqual({o[0] for o in BuzonFalso.ordenes}, {"select", "search", "fetch"})   # clasificar no cambia nada

    def test_aprende_la_importancia_que_le_das(self):
        self._con_publicidad()
        self.assertIn("Entendido", self.di("los correos de Juan son importantes"))
        r = self.di("clasifica mis correos")
        self.assertIn("Importantes (2)", r)
        self.assertLess(r.index("Juan Pérez"), r.index("Poco importantes"))
        self.assertIn("me lo enseñaste tú", r)
        self.di("los correos de google no me importan")
        r = self.di("¿qué correos son importantes?")
        self.assertIn("Juan Pérez", r)
        self.assertNotIn("Alerta de seguridad", r)
        self.di("clasifica mis correos")
        self.assertIn("poco importante", self.di("marca el correo 1 como poco importante"))
        self.assertNotIn("Juan", self.di("¿qué correos son importantes?"))

    def test_borrar_pide_aprobacion_y_va_a_la_papelera(self):
        self.di("¿tengo correos nuevos?")
        r = self.di("borra el correo 1")
        self.assertIn("Necesito tu aprobación para mandar a la papelera de tu correo 1 correo", r)
        self.assertIn("Juan Pérez — «Práctica de redes»", r)
        self.assertNotIn("MOVE", {o[0] for o in BuzonFalso.ordenes})     # sin aprobación no toca nada
        pid = self.aris.memoria.pendientes()[0]["id"]
        r = self.di(f"aprueba {pid}")
        self.assertIn("He mandado a la papelera 1 correo", r)
        self.assertIn("30 días", r)
        self.assertEqual(list(BuzonFalso.papelera), [2])
        self.assertIn(("MOVE", "2", '"[Gmail]/Papelera"'), BuzonFalso.ordenes)
        self.assertNotIn(2, BuzonFalso.mensajes)
        self.assertIn("ya lo mandé a la papelera", self.di("léeme el 1"))
        ordenes = {o[0] for o in BuzonFalso.ordenes}
        self.assertNotIn("STORE", ordenes)                               # nunca borra para siempre
        self.assertNotIn("EXPUNGE", ordenes)

    def test_borrar_rechazado_no_toca_nada(self):
        self.di("¿tengo correos nuevos?")
        self.di("borra el 1")
        pid = self.aris.memoria.pendientes()[0]["id"]
        self.assertIn("Descartado", self.di(f"rechaza {pid}"))
        self.assertEqual(BuzonFalso.papelera, {})

    def test_borrar_comprueba_que_sigue_siendo_ese_correo(self):
        self.di("¿tengo correos nuevos?")
        self.di("borra el 1")
        BuzonFalso.mensajes[2] = [mensaje("Otro <otro@x.cu>", "Otra cosa", "x"), False]   # el número cambió
        r = self.di("aprueba")
        self.assertIn("No borré nada", r)
        self.assertEqual(BuzonFalso.papelera, {})

    def test_borrar_sin_papelera_no_borra(self):
        BuzonFalso.carpetas = [b'(\\HasNoChildren) "/" "INBOX"']
        self.addCleanup(setattr, BuzonFalso, "carpetas", BuzonFalso.carpetas[:] + [
            b'(\\HasNoChildren \\Trash) "/" "[Gmail]/Papelera"'])
        self.di("¿tengo correos nuevos?")
        self.di("borra el 1")
        self.assertIn("no borro nada para siempre", self.di("aprueba"))
        self.assertEqual(BuzonFalso.papelera, {})

    def test_borrar_poco_importantes_y_de_alguien(self):
        self._con_publicidad()
        r = self.di("borra los correos poco importantes")
        self.assertIn("2 correos", r)
        self.assertIn("50% de descuento", r)
        self.assertNotIn("Alerta de seguridad", r)
        self.di("aprueba")
        self.assertEqual(sorted(BuzonFalso.papelera), [3, 5])
        r = self.di("borra los correos del banco")
        self.assertIn("Tu extracto", r)
        self.di("aprueba")
        self.assertIn(1, BuzonFalso.papelera)
        self.assertIn(4, BuzonFalso.mensajes)                            # lo importante sigue ahí

    def test_borrar_varios_por_numero(self):
        self._con_publicidad()
        self.di("clasifica mis correos")
        r = self.di("borra el 3 y el 4")
        self.assertIn("2 correos", r)
        self.di("aprueba")
        self.assertEqual(sorted(BuzonFalso.papelera), [3, 5])
        tareas = self.aris.memoria._q("SELECT estado, descripcion FROM tareas")
        self.assertEqual([tuple(t) for t in tareas], [("hecha", "mandar correos a la papelera (2 correos)")])

    def test_alerta_de_empleo_no_es_de_seguridad(self):
        from aris.correo import importancia
        self.assertEqual(importancia({"de": "jobalerts@linkedin.com", "asunto": "Se ha creado tu alerta de empleo",
                                      "masivo": 1})[0], "poco")
        self.assertEqual(importancia({"de": "security@x.com", "asunto": "Confirma tu nuevo dispositivo"})[0], "importante")

    def test_aprobacion_de_una_lista_se_dice_corta(self):
        self._con_publicidad()
        r = self.di("borra los correos poco importantes")
        self.assertIn("50% de descuento", r)                       # en pantalla, la lista
        self.assertNotIn("descuento", r.voz)                        # en voz, solo lo primero
        self.assertIn("2 correos", r.voz)
        self.assertEqual(self.di("rechaza"), "Descartado: mandar a la papelera de tu correo 2 correos.")

    def test_aviso_de_correo_importante(self):
        c = self.aris.correo
        c.revisar()
        BuzonFalso.mensajes[3] = [mensaje("Google <no-reply@accounts.google.com>", "Alerta de seguridad", "x"), False]
        self.assertEqual(aviso_correos(c.revisar()), "Correo importante de Google: «Alerta de seguridad».")

    def test_buscar_y_leer_de_alguien(self):
        r = self.di("busca correos del banco")
        self.assertIn("Tu extracto", r)
        self.assertIn("Saldo: 100", self.di("lee el correo del banco"))

    def test_avisos_solo_de_lo_nuevo(self):
        c = self.aris.correo
        self.assertEqual(c.revisar(), [])                   # la primera vez no avisa de lo antiguo
        BuzonFalso.mensajes[3] = [mensaje("Ana <ana@x.cu>", "¿Quedamos?", "A las 5"), False]
        nuevos = c.revisar()
        self.assertEqual([n["asunto"] for n in nuevos], ["¿Quedamos?"])
        self.assertEqual(aviso_correos(nuevos), "Correo nuevo de Ana: «¿Quedamos?».")
        self.assertEqual(c.revisar(), [])                   # no repite el aviso

    def test_html(self):
        BuzonFalso.mensajes[3] = [mensaje("Web <no@web.com>", "Oferta", "<p>Hola<br>mundo</p><style>x{}</style>",
                                          html=True), False]
        self.di("¿tengo correos?")
        r = self.di("lee el correo de web")
        self.assertIn("Hola\nmundo", r)
        self.assertNotIn("<p>", r)

    def test_contrasena_mala(self):
        guardar_secreto(self.aris.correo.ruta_cfg, {"usuario": "yo@gmail.com", "clave": "mala"})
        self.assertIn("contraseña de aplicación", self.di("¿tengo correos nuevos?"))

    def test_cuenta_todos_los_sin_leer(self):
        for u in range(3, 15):
            BuzonFalso.mensajes[u] = [mensaje(f"P{u} <p{u}@x.cu>", f"Asunto {u}", "x"), False]
        r = self.di("¿tengo correos nuevos?")
        self.assertIn("Tienes 13 correos sin leer (te enseño los 8 más recientes)", r)
        self.assertIn("13 correos sin leer", self.di("hola"))

    def test_saludo_cuenta_los_sin_leer(self):
        self.di("revisa mi correo")
        self.assertIn("1 correo sin leer", self.di("hola"))

    def test_secreto_con_permisos_600(self):
        self.assertEqual(os.stat(self.aris.correo.ruta_cfg).st_mode & 0o777, 0o600)


ICS = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:a
DTSTART:{hoy}T{h1}00
DTEND:{hoy}T{h2}00
SUMMARY:Reunión de equipo
LOCATION:Aula 3
END:VEVENT
BEGIN:VEVENT
UID:b
DTSTART;VALUE=DATE:{manana}
DTEND;VALUE=DATE:{pasado}
SUMMARY:Cumpleaños de mamá
END:VEVENT
BEGIN:VEVENT
UID:c
DTSTART:{hoy}T090000
DTEND:{hoy}T100000
RRULE:FREQ=DAILY;COUNT=5
SUMMARY:Estudiar
END:VEVENT
END:VCALENDAR
"""


class Agenda(Base):
    def setUp(self):
        super().setUp()
        hoy = date.today()
        dentro = datetime.now() + timedelta(minutes=10)
        if dentro.date() != hoy:            # cerca de medianoche
            dentro = datetime.combine(hoy, datetime.min.time()) + timedelta(hours=23, minutes=50)
        self.ics = ICS.format(hoy=hoy.strftime("%Y%m%d"), h1=dentro.strftime("%H%M"),
                              h2=(dentro + timedelta(hours=1)).strftime("%H%M") if dentro.hour < 23 else "235900"[:4],
                              manana=(hoy + timedelta(days=1)).strftime("%Y%m%d"),
                              pasado=(hoy + timedelta(days=2)).strftime("%Y%m%d")).replace("\n", "\r\n")
        cfg = os.path.join(self.tmp.name, "cal.json")
        guardar_secreto(cfg, {"urls": ["https://calendar.google.com/x/basic.ics"]})
        self.aris.calendario = Calendario(self.aris.memoria.ruta, cfg, descargar=lambda url: self.ics.encode())
        self.addCleanup(self.aris.calendario.cerrar)

    def test_hoy_y_manana(self):
        r = self.di("¿qué tengo hoy en el calendario?")
        self.assertIn("Reunión de equipo (Aula 3)", r)
        self.assertIn("9:00 — Estudiar", r)
        r = self.di("¿qué tengo mañana?")
        self.assertIn("todo el día — Cumpleaños de mamá", r)
        self.assertIn("9:00 — Estudiar", r)                  # el evento que se repite

    def test_proximo_y_aviso(self):
        self.assertIn("Reunión de equipo", self.di("¿cuál es mi próxima reunión?"))
        avisos = self.aris.calendario.por_avisar(15)
        self.assertEqual([e["titulo"] for e in avisos], ["Reunión de equipo"])
        self.assertEqual(self.aris.calendario.por_avisar(15), [])     # una sola vez

    def test_con_recordatorios(self):
        self.di("recuérdame llamar a Ana en 10 minutos")
        self.assertIn("llamar a Ana", self.di("¿qué tengo para hoy?"))


class AvisosDelServidor(Correos):
    """El servidor de ARIS mira el correo solo y avisa (notificación del escritorio y voz)."""

    def test_avisa_de_correo_nuevo(self):
        import asyncio
        from aris.servidor import Servidor
        notas, dichos = [], []
        self.sis.notificar = lambda titulo, texto: notas.append((titulo, texto))

        class Voz:
            def decir(self, t):
                dichos.append(t)
        srv = Servidor(self.aris, voz=Voz())
        srv._loop = None
        asyncio.run(srv._revisar_correo())                      # primera vez: no avisa de lo antiguo
        BuzonFalso.mensajes[3] = [mensaje("Ana <ana@x.cu>", "¿Quedamos?", "A las 5"), False]
        srv._de_dia = lambda: True                              # de día: también en voz alta
        asyncio.run(srv._revisar_correo())
        self.assertEqual(notas, [("Correo", "Correo nuevo de Ana: «¿Quedamos?».")])
        self.assertEqual(dichos, ["Correo nuevo de Ana: «¿Quedamos?»."])


if __name__ == "__main__":
    unittest.main()
