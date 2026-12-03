"""Convierte un informe en Markdown a PDF con Chromium (sin internet ni librerías extra).

Uso:  python3 a_pdf.py "/media/rocko/ARIS/Informes ARIS/AAAA-MM-DD/fuentes/informe.md" "/media/rocko/ARIS/Informes ARIS/AAAA-MM-DD/informe.pdf"
Entiende lo que usan los informes: títulos, párrafos, listas, tablas, **negrita**, `código`, separadores.
"""
import html
import os
import re
import subprocess
import sys
import tempfile

CSS = """
@page { size: A4; margin: 18mm 16mm; }
body { font-family: "DejaVu Sans", "Liberation Sans", sans-serif; font-size: 10.5pt; line-height: 1.45; color: #1d2330; }
h1 { font-size: 19pt; color: #0b3d6e; border-bottom: 3px solid #0b3d6e; padding-bottom: 6px; margin: 0 0 12px; }
h2 { font-size: 14pt; color: #0b3d6e; margin: 22px 0 8px; border-bottom: 1px solid #c9d5e3; padding-bottom: 3px; }
h3 { font-size: 11.5pt; color: #24507f; margin: 16px 0 6px; }
p { margin: 6px 0; }
ul, ol { margin: 6px 0 6px 20px; padding: 0; } li { margin: 3px 0; }
table { border-collapse: collapse; width: 100%; margin: 8px 0 12px; font-size: 9.5pt; page-break-inside: auto; }
tr { page-break-inside: avoid; }
th { background: #0b3d6e; color: white; text-align: left; padding: 5px 7px; }
td { border-bottom: 1px solid #dde4ee; padding: 4px 7px; vertical-align: top; }
tr:nth-child(even) td { background: #f4f7fb; }
code { font-family: "DejaVu Sans Mono", monospace; font-size: 9pt; background: #eef2f7; padding: 1px 4px; border-radius: 3px; }
hr { border: 0; border-top: 1px solid #c9d5e3; margin: 16px 0; }
strong { color: #0b2a4a; }
pre { font-family: "DejaVu Sans Mono", monospace; font-size: 8.5pt; background: #f2f5f9; border-left: 3px solid #0b3d6e;
      padding: 8px 10px; white-space: pre-wrap; word-break: break-word; margin: 8px 0; page-break-inside: avoid; }
"""


def en_linea(t):
    t = html.escape(t, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", t)
    return t


def convertir(md):
    out, lineas, i = [], md.splitlines(), 0
    while i < len(lineas):
        l = lineas[i]
        if not l.strip():
            i += 1
            continue
        if l.strip().startswith("```"):                     # bloque de código, tal cual
            i += 1
            bloque = []
            while i < len(lineas) and not lineas[i].strip().startswith("```"):
                bloque.append(lineas[i])
                i += 1
            i += 1
            out.append("<pre>" + html.escape("\n".join(bloque), quote=False) + "</pre>")
            continue
        m = re.match(r"^(#{1,3}) (.*)", l)
        if m:
            n = len(m.group(1))
            out.append(f"<h{n}>{en_linea(m.group(2))}</h{n}>")
            i += 1
        elif re.match(r"^-{3,}\s*$", l):
            out.append("<hr>")
            i += 1
        elif l.lstrip().startswith("|"):
            filas = []
            while i < len(lineas) and lineas[i].lstrip().startswith("|"):
                filas.append([c.strip() for c in lineas[i].strip().strip("|").split("|")])
                i += 1
            cab, cuerpo = filas[0], [f for f in filas[1:] if not all(re.match(r"^:?-+:?$", c) for c in f)]
            out.append("<table><tr>" + "".join(f"<th>{en_linea(c)}</th>" for c in cab) + "</tr>"
                       + "".join("<tr>" + "".join(f"<td>{en_linea(c)}</td>" for c in f) + "</tr>" for f in cuerpo)
                       + "</table>")
        elif re.match(r"^\s*(?:[-*]|\d+\.) ", l):
            ordenada = bool(re.match(r"^\s*\d+\.", l))
            items = []
            while i < len(lineas) and (re.match(r"^\s*(?:[-*]|\d+\.) ", lineas[i])
                                       or (lineas[i].startswith("  ") and lineas[i].strip() and items)):
                if re.match(r"^\s*(?:[-*]|\d+\.) ", lineas[i]):
                    items.append(re.sub(r"^\s*(?:[-*]|\d+\.) ", "", lineas[i]))
                else:
                    items[-1] += " " + lineas[i].strip()
                i += 1
            tag = "ol" if ordenada else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{en_linea(x)}</li>" for x in items) + f"</{tag}>")
        else:
            parrafo = []
            while i < len(lineas) and lineas[i].strip() and not re.match(r"^(#{1,3} |\||-{3,}\s*$|```|\s*(?:[-*]|\d+\.) )",
                                                                          lineas[i]):
                parrafo.append(lineas[i].strip())
                i += 1
            # Las líneas de un párrafo se unen con espacios; las que empiezan con «**Etiqueta:**» van en su línea.
            texto = parrafo[0]
            for x in parrafo[1:]:
                texto += ("\n" if x.startswith("**") else " ") + x
            out.append("<p>" + "<br>".join(en_linea(x) for x in texto.split("\n")) + "</p>")
    return out


def main(origen, destino):
    md = open(origen, encoding="utf-8").read()
    pagina = (f"<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'><style>{CSS}</style></head><body>"
              + "\n".join(convertir(md)) + "</body></html>")
    with tempfile.TemporaryDirectory() as tmp:
        h = os.path.join(tmp, "informe.html")
        open(h, "w", encoding="utf-8").write(pagina)
        subprocess.run(["chromium", "--headless", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={destino}", f"file://{h}"], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    print(destino)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
