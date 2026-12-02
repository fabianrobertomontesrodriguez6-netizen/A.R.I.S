"""Videos con SHORTS: el guion, la pronunciación, las escenas y las órdenes."""
import os
import tempfile
import unittest
from unittest import mock

from aris import videos
from aris.habilidades import videos as hv
from test_nucleo import Base

GUION = """color: #ff0000
musica: short5
# Debounce en 7 líneas
> FRONTEND
¿Tu buscador hace una petición por cada *tecla*?

## código search.js | LENTO
```
input.oninput = (e) => {
  fetch(e.target.value);
};
```
Cada letra dispara una llamada a tu API, y eso son 8 peticiones.

## consola localhost:5173 | Buscador
$ escribiendo
✗ Sin debounce: 8 peticiones
✓ Con debounce: 1 petición
Pasas de ocho a una.

## final Menos requests | Sígueme para más
¿Hiciste un cómit? || ¿Un *commit*?
"""


class Guion(unittest.TestCase):
    def test_leer(self):
        g = videos.leer_guion(GUION)
        self.assertEqual(g["opciones"], {"color": "#ff0000", "musica": "short5"})
        v = g["visuales"]
        self.assertEqual(v["e0"], {"type": "hook", "kicker": "FRONTEND", "title": "Debounce en 7 líneas"})
        self.assertEqual(v["e1"]["badge"], {"text": "LENTO", "tone": "bad"})
        self.assertIn("fetch(e.target.value);", v["e1"]["code"])
        self.assertEqual([l["kind"] for l in v["e2"]["lines"]], ["cmd", "err", "ok"])
        self.assertEqual(v["e3"], {"type": "cta", "title": "Menos requests", "subtitle": "Sígueme para más"})
        self.assertEqual(g["segments"][3]["chunks"], [{"tts": "¿Hiciste un cómit?", "caption": "¿Un *commit*?"}])
        dicho = " ".join(c["tts"] for c in g["segments"][1]["chunks"])
        self.assertIn("ocho peticiones", dicho)              # el número se dice con letras
        self.assertNotIn("*", dicho)

    def test_errores_claros(self):
        with self.assertRaisesRegex(videos.ErrorGuion, "no dice nada"):
            videos.leer_guion("# Título\n\n## final Fin\n")
        with self.assertRaisesRegex(videos.ErrorGuion, "sin cerrar"):
            videos.leer_guion("# T\nhola.\n## código a.py\n```\nx = 1\n")
        with self.assertRaisesRegex(videos.ErrorGuion, "No conozco"):
            videos.leer_guion("# T\nhola.\n## baile\nadiós.\n")

    def test_pronunciacion_y_numeros(self):
        self.assertEqual(videos.para_voz("Usa *git reset* en React"), "Usa guit risét en riact")
        self.assertEqual(videos.para_voz("Con 300 ms basta"), "Con trescientos milisegundos basta")
        self.assertEqual(videos.para_voz("docker", {"docker": "dóquer"}), "dóquer")
        self.assertEqual(videos.numero_en_letras(1999), "mil novecientos noventa y nueve")
        self.assertEqual(videos.numero_en_letras(21), "veintiuno")

    def test_subtitulos_cortos(self):
        frase = "Una tupla es una secuencia de valores separados por comas dentro de un par de paréntesis."
        partes = videos.trozos(frase)
        self.assertEqual(" ".join(partes), frase)
        self.assertTrue(all(len(p.split()) <= 9 for p in partes))

    def test_escenas_desde_la_voz(self):
        g = videos.leer_guion(GUION)
        timings = {"total": 20.0, "segments": [{"scene": f"e{i}", "from": 0.3 + 5 * i, "to": 4.5 + 5 * i,
                                                 "captions": []} for i in range(4)]}
        es = videos.escenas(timings, g["visuales"])
        self.assertAlmostEqual(sum(e["seconds"] for e in es), 20.0, places=1)
        self.assertIn("typingSeconds", es[1])


class Ordenes(Base):
    def setUp(self):
        super().setUp()
        self.shorts = os.path.join(self.tmp.name, "SHORTS")
        os.makedirs(os.path.join(self.shorts, "out"))
        open(os.path.join(self.shorts, "remotion.config.ts"), "w").close()
        self.aris.memoria.ajustar("carpeta_shorts", self.shorts)
        self.lanzados = []
        p = mock.patch.object(videos.Trabajo, "empezar", lambda t: self.lanzados.append(t))
        p.start()
        self.addCleanup(p.stop)
        q = mock.patch.object(videos, "herramientas_listas", lambda s: [])
        q.start()
        self.addCleanup(q.stop)
        hv._trabajo = None

    def test_nuevo_guion_y_hacerlo(self):
        self.assertIn("haz el video", self.di("nuevo guion sobre docker"))
        ruta = os.path.join(self.shorts, "guiones-aris", "docker.md")
        self.assertTrue(os.path.isfile(ruta))
        self.assertIn("tu voz clonada", self.di("haz el video"))
        t = self.lanzados[-1]
        self.assertEqual((t.nombre, t.voz), ("docker", "tuya"))
        self.assertIn("Ya estoy con el video", self.di("haz el video"))
        hv._trabajo = None
        self.assertIn("mi voz", self.di("hazlo con tu voz"))
        self.assertEqual(self.lanzados[-1].voz, "aris")

    def test_guion_con_error(self):
        os.makedirs(os.path.join(self.shorts, "guiones-aris"))
        with open(os.path.join(self.shorts, "guiones-aris", "malo.md"), "w") as f:
            f.write("# Título\n")
        self.assertIn("problema", self.di("haz el video malo"))

    def test_pronunciar_y_lista(self):
        self.assertIn("dóquer", self.di("pronuncia docker como dóquer"))
        self.assertEqual(hv._pronunciacion(self.aris), {"docker": "dóquer"})
        open(os.path.join(self.shorts, "out", "x.mp4"), "w").close()
        self.assertIn("1. x.mp4", self.di("qué videos tengo"))
        self.assertIn("Abriendo x.mp4", self.di("abre el video"))

    def test_sin_shorts(self):
        self.aris.memoria.ajustar("carpeta_shorts", "/no/existe")
        with mock.patch.dict(os.environ, {"HOME": self.tmp.name}), mock.patch.object(videos.config, "HOME",
                                                                                         self.tmp.name), \
                mock.patch.object(videos.config, "SHORTS", os.path.join(self.tmp.name, "no-hay")):
            os.remove(os.path.join(self.shorts, "remotion.config.ts"))
            self.assertIn("No encuentro el programa SHORTS", self.di("haz el video"))


class Entrega(unittest.TestCase):
    GUION = ("# Los diccionarios en 30 segundos\n> PYTHON\n¿Sabes qué son los diccionarios?\n"
             "Te lo explico en treinta segundos.\n\n## tarjeta ¿Qué son? | DEFINICIÓN\n"
             "Un *diccionario* es como una lista, pero más general.\n\n"
             "## final ¿Te sirvió? | Fuente: Python para todos\nGuárdalo y sígueme para más.\n")

    def test_descripcion_y_hashtags(self):
        g = videos.leer_guion(self.GUION)
        t = videos.titulo_de(g)
        self.assertEqual(t, "Los diccionarios en 30 segundos")
        d = videos.descripcion(t, g)
        self.assertTrue(d.startswith("Los diccionarios en 30 segundos\n"))
        self.assertIn("¿Sabes qué son los diccionarios? Un diccionario es como una lista", d)
        self.assertNotIn("treinta segundos", d)               # «te lo explico en 30 s» no aporta
        self.assertNotIn("*", d)
        self.assertIn("Charles Severance (CC BY-NC-SA 3.0)", d)
        tags = d.strip().splitlines()[-1].split()
        self.assertEqual(tags[:2], ["#python", "#diccionarios"])
        self.assertNotIn("#definicion", tags)
        self.assertIn("#shorts", tags)
        self.assertLessEqual(len(tags), 15)

    def test_hashtags_del_guion_y_titulo_que_no_es_tema(self):
        g = videos.leer_guion("hashtags: #miserie dev\n# Deshaz tu último commit\nUsa git reset.\n")
        tags = videos.hashtags(videos.titulo_de(g), g)
        self.assertEqual(tags[:2], ["#miserie", "#dev"])
        self.assertIn("#git", tags)
        self.assertNotIn("#deshaz", tags)

    def test_entregar(self):
        with tempfile.TemporaryDirectory() as tmp:
            mp4 = os.path.join(tmp, "x.mp4")
            open(mp4, "wb").write(b"video")
            v, txt = videos.entregar(mp4, 'Git: ¿"reset" o revert?', "texto\n", os.path.join(tmp, "Videos"))
            self.assertEqual(os.path.basename(v), "Git ¿ reset o revert.mp4")
            self.assertEqual(open(v, "rb").read(), b"video")
            self.assertEqual(open(txt, encoding="utf-8").read(), "texto\n")


if __name__ == "__main__":
    unittest.main()
