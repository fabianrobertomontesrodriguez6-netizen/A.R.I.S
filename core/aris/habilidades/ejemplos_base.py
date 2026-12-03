"""Ejemplos propios de ARIS para lo básico de Python: cortos, completos y comprobados (se ejecutan sin error).

Los libros tienen buen texto pero sus trozos de código suelen venir sueltos (usan variables de otra página) o
pierden la sangría al sacarlos del PDF. Para lo que más se pregunta, ARIS tiene sus propios ejemplos y los usa
antes que los de los libros. Cada salida va como comentario «# →».
"""
import re

PYTHON = {
    r"tupla|tuple": [
        """mascotas = ("perro", "gato", "perro", "loro")
print(mascotas[0])             # → perro
print(len(mascotas))           # → 4
print(mascotas.count("perro")) # → 2""",
        """punto = (3, 5)
x, y = punto                   # desempaquetar
print(f"x={x}, y={y}")         # → x=3, y=5
# punto[0] = 10  ← esto da error a propósito: las tuplas no se pueden cambiar""",
        """def minimo_y_maximo(numeros):
    return min(numeros), max(numeros)   # devuelve una tupla

menor, mayor = minimo_y_maximo([4, 9, 1, 7])
print(menor, mayor)            # → 1 9""",
    ],
    r"diccionar|dict": [
        """edades = {"Ana": 31, "Luis": 27}
edades["Marta"] = 40           # añadir
print(edades["Ana"])           # → 31
print(edades.get("Pedro", 0))  # → 0 (no está: valor por defecto)""",
        """precios = {"pan": 1.2, "leche": 0.9, "huevos": 2.5}
for producto, precio in precios.items():
    print(f"{producto}: {precio} €")
# → pan: 1.2 €
# → leche: 0.9 €
# → huevos: 2.5 €""",
        """texto = "el perro y el gato y el loro"
cuenta = {}
for palabra in texto.split():
    cuenta[palabra] = cuenta.get(palabra, 0) + 1
print(cuenta["el"])            # → 3""",
    ],
    r"lista|list": [
        """compras = ["pan", "leche"]
compras.append("huevos")
print(compras)                 # → ['pan', 'leche', 'huevos']
print(compras[-1])             # → huevos""",
        """numeros = [5, 2, 8, 1]
numeros.sort()
print(numeros)                 # → [1, 2, 5, 8]
print(numeros[1:3])            # → [2, 5]""",
        """cuadrados = [n * n for n in range(1, 6)]
print(cuadrados)               # → [1, 4, 9, 16, 25]
pares = [n for n in cuadrados if n % 2 == 0]
print(pares)                   # → [4, 16]""",
    ],
    r"conjunto|\bsets?\b": [
        """colores = {"rojo", "azul", "rojo"}
print(len(colores))            # → 2 (no guarda repetidos)
colores.add("verde")
print("azul" in colores)       # → True""",
        """a = {1, 2, 3, 4}
b = {3, 4, 5}
print(a & b)                   # → {3, 4} (los dos)
print(a - b)                   # → {1, 2} (solo en a)""",
    ],
    r"funci": [
        """def saludar(nombre):
    return f"Hola, {nombre}"

print(saludar("Fabián"))       # → Hola, Fabián""",
        """def area_rectangulo(base, altura=1):
    return base * altura

print(area_rectangulo(4, 3))   # → 12
print(area_rectangulo(4))      # → 4 (altura por defecto)""",
        """def sumar_todo(*numeros):
    total = 0
    for n in numeros:
        total += n
    return total

print(sumar_todo(1, 2, 3))     # → 6""",
    ],
    r"clase|objeto|\bpoo\b": [
        """class Perro:
    def __init__(self, nombre):
        self.nombre = nombre

    def ladrar(self):
        return f"{self.nombre} dice guau"

firulais = Perro("Firulais")
print(firulais.ladrar())       # → Firulais dice guau""",
        """class Cuenta:
    def __init__(self, saldo=0):
        self.saldo = saldo

    def ingresar(self, cantidad):
        self.saldo += cantidad

c = Cuenta()
c.ingresar(50)
print(c.saldo)                 # → 50""",
    ],
    r"bucle for|\bfor\b|bucle": [
        """for i in range(3):
    print(i)
# → 0
# → 1
# → 2""",
        """frutas = ["manzana", "pera"]
for numero, fruta in enumerate(frutas, start=1):
    print(numero, fruta)
# → 1 manzana
# → 2 pera""",
    ],
    r"while": [
        """cuenta = 3
while cuenta > 0:
    print(cuenta)
    cuenta -= 1
print("¡Despegue!")
# → 3, 2, 1 y ¡Despegue!""",
        """intentos = 0
numero = 1
while numero < 100:
    numero *= 2
    intentos += 1
print(numero, intentos)        # → 128 7""",
    ],
    r"cadena|string|\bstr\b|texto": [
        """nombre = "aris"
print(nombre.upper())          # → ARIS
print(nombre[0])               # → a
print(len(nombre))             # → 4""",
        """frase = "hola mundo"
print(frase.replace("mundo", "Fabián"))  # → hola Fabián
print(frase.split())                     # → ['hola', 'mundo']""",
    ],
    r"excepci|error|\btry\b": [
        """try:
    resultado = 10 / 0
except ZeroDivisionError:
    resultado = None
    print("No se puede dividir entre cero")
# → No se puede dividir entre cero""",
        """def a_numero(texto):
    try:
        return int(texto)
    except ValueError:
        return 0

print(a_numero("42"), a_numero("hola"))  # → 42 0""",
    ],
    r"condicional|\bif\b": [
        """edad = 20
if edad >= 18:
    print("Mayor de edad")
else:
    print("Menor de edad")
# → Mayor de edad""",
        """nota = 7
if nota >= 9:
    print("Sobresaliente")
elif nota >= 5:
    print("Aprobado")
else:
    print("Suspenso")
# → Aprobado""",
    ],
}


def propios(tema, lenguaje="Python"):
    """Los ejemplos propios que valen para el tema (lista vacía si no tengo)."""
    if (lenguaje or "Python").lower() != "python":
        return []
    t = (tema or "").lower()
    for patron, ejemplos in PYTHON.items():
        if re.search(patron, t):
            return list(ejemplos)
    return []
