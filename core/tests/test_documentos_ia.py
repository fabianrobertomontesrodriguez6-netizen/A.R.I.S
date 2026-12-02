"""Skills nuevas: redactar y resumir documentos, y aprender de la IA (sin internet: la IA se simula)."""
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from aris import ia
from aris.habilidades import REGISTRO
from aris.habilidades.documentos import escribir_docx, escribir_pdf, resumen
from aris.intenciones import interpretar
from aris.texto import limpiar


class TestEntender(unittest.TestCase):
    def test_ordenes_nuevas(self):
        casos = {"aprende de la ia": "entrenarse_ia", "preguntale a la ia que es docker compose": "preguntar_ia",
                 "hazme un documento sobre las tuplas": "documento_crear", "resume el documento informe.docx":
                 "documento_resumir", "busca un libro de python": "libro_descargar"}
        for frase, intencion in casos.items():
            self.assertEqual(interpretar(limpiar(frase))[0], intencion, frase)
            self.assertIn(intencion, REGISTRO)

    def test_no_pisa_ordenes_viejas(self):
        self.assertEqual(interpretar(limpiar("aprende de los datos de github"))[0], "entrenarse_github")
        self.assertEqual(interpretar(limpiar("documentate sobre symfony"))[0], "documentarse")
        self.assertEqual(interpretar(limpiar("busca el archivo presupuesto"))[0], "buscar")

    def test_formato_del_documento(self):
        self.assertEqual(interpretar(limpiar("redacta un informe de git en pdf"))[1], {"tema": "git", "formato": "pdf"})


class TestDocumentos(unittest.TestCase):
    def test_escribe_word_y_pdf(self):
        d = tempfile.mkdtemp()
        secciones = [("Qué es", ["Una tupla es una secuencia inmutable de valores."], None),
                     ("Ejemplo", [], "t = (1, 2)\nprint(t[0])")]
        escribir_docx(os.path.join(d, "x.docx"), "Tuplas", secciones, ["«Python para todos», página 137"])
        escribir_pdf(os.path.join(d, "x.pdf"), "Tuplas", secciones, ["«Python para todos», página 137"])
        from aris.biblioteca import leer_docx
        texto = " ".join(t for *_, t in leer_docx(os.path.join(d, "x.docx")))
        self.assertIn("secuencia inmutable", texto)
        import pymupdf
        with pymupdf.open(os.path.join(d, "x.pdf")) as pdf:
            self.assertIn("secuencia inmutable", pdf[0].get_text())

    def test_resumen_elige_lo_central(self):
        texto = ("Git es un sistema de control de versiones distribuido muy usado. "
                 "Hoy hace sol y fuimos a la playa con la familia entera. "
                 "Con Git cada copia del repositorio guarda toda la historia de versiones. "
                 "Las ramas de Git permiten trabajar en versiones paralelas del repositorio.")
        r = resumen(texto, n=2)
        self.assertEqual(len(r), 2)
        self.assertFalse(any("playa" in f for f in r))


class _Respuesta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def _groq_falsa(frases_por_orden):
    def abrir(peticion, timeout=None):
        pedido = json.loads(json.loads(peticion.data)["messages"][1]["content"].split("\n", 1)[1])
        contenido = {e: frases_por_orden(e) for e in pedido}
        return _Respuesta(json.dumps({"choices": [{"message": {"content": json.dumps(contenido)}}]}).encode())
    return abrir


class TestAprenderDeLaIA(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        for nombre, valor in (("CARPETA", self.dir), ("CACHE", os.path.join(self.dir, "e.json")), ("PAUSA", 0),
                              ("RUTA_CLAVE", os.path.join(self.dir, "groq.json"))):
            p = mock.patch.object(ia, nombre, valor)
            p.start()
            self.addCleanup(p.stop)
        with open(ia.RUTA_CLAVE, "w") as f:
            json.dump({"clave": "falsa"}, f)

    def test_tira_las_frases_del_examen_y_las_repetidas(self):
        from aris.aprendizaje import FRASES_NUEVAS, leer_frases
        examen, esperada = leer_frases(FRASES_NUEVAS)[0]

        def frases(e):
            return [f"una forma nueva de pedir {e.replace('/', ' ')}", examen, "que hora es"]
        pares = ia.generar(None, abrir=_groq_falsa(frases))
        dichas = [f for f, _ in pares]
        self.assertNotIn(examen, dichas)                    # el examen sigue siendo honesto
        self.assertNotIn("que hora es", dichas)             # ya era un ejemplo suyo
        self.assertIn("una forma nueva de pedir hora", dichas)
        with open(ia.CACHE, encoding="utf-8") as f:
            self.assertGreaterEqual(json.load(f)["tirados_por_examen"], 1)

    def test_solo_entran_si_se_las_quedo(self):
        ia.generar(None, abrir=_groq_falsa(lambda e: [f"otra manera de {e}"]))

        class Memoria:
            def __init__(self, v):
                self.v = v

            def ajuste(self, k):
                return self.v
        self.assertEqual(ia.pares_ia(Memoria("0")), [])
        self.assertTrue(ia.pares_ia(Memoria("1")))

    def test_sin_clave_avisa(self):
        os.remove(ia.RUTA_CLAVE)
        with self.assertRaises(ia.SinIA):
            ia.preguntar([{"role": "user", "content": "hola"}])


if __name__ == "__main__":
    unittest.main()
