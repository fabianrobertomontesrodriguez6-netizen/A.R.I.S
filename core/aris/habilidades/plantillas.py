"""Código de muestra escrito a mano y probado: «hazme un hola mundo en python», «un bucle for en C»,
«hola mundo en 3 lenguajes». No inventa código: elige entre plantillas fijas y correctas."""
import re

from ..texto import a_numero, plano
from . import ErrorHabilidad, Respuesta, habilidad

LENGUAJES = {   # nombre bonito: formas de decirlo
    "Python": r"python|py",
    "C": r"c(?! ?(?:\+|mas|sharp|#))|lenguaje c",
    "C++": r"c\+\+|c ?mas ?mas|cpp",
    "C#": r"c#|c ?sharp|csharp",
    "PHP": r"php",
    "JavaScript": r"javascript|js|node",
    "Java": r"java(?!script)",
    "Bash": r"bash|shell|terminal|consola de linux",
}
ORDEN = ["Python", "C", "C++", "C#", "PHP", "JavaScript", "Java", "Bash"]

CODIGO = {
    "hola mundo": {
        "Python": 'print("Hola, mundo")',
        "C": '#include <stdio.h>\n\nint main(void) {\n    printf("Hola, mundo\\n");\n    return 0;\n}',
        "C++": '#include <iostream>\n\nint main() {\n    std::cout << "Hola, mundo" << std::endl;\n    return 0;\n}',
        "C#": 'using System;\n\nclass Programa {\n    static void Main() {\n        Console.WriteLine("Hola, mundo");\n    }\n}',
        "PHP": '<?php\necho "Hola, mundo\\n";',
        "JavaScript": 'console.log("Hola, mundo");',
        "Java": 'public class Main {\n    public static void main(String[] args) {\n        System.out.println("Hola, mundo");\n    }\n}',
        "Bash": '#!/bin/bash\necho "Hola, mundo"',
    },
    "bucle for": {
        "Python": 'for i in range(1, 6):\n    print(i)',
        "C": '#include <stdio.h>\n\nint main(void) {\n    for (int i = 1; i <= 5; i++) {\n        printf("%d\\n", i);\n    }\n    return 0;\n}',
        "C++": '#include <iostream>\n\nint main() {\n    for (int i = 1; i <= 5; i++) {\n        std::cout << i << std::endl;\n    }\n}',
        "C#": 'for (int i = 1; i <= 5; i++)\n{\n    Console.WriteLine(i);\n}',
        "PHP": '<?php\nfor ($i = 1; $i <= 5; $i++) {\n    echo $i . "\\n";\n}',
        "JavaScript": 'for (let i = 1; i <= 5; i++) {\n    console.log(i);\n}',
        "Java": 'for (int i = 1; i <= 5; i++) {\n    System.out.println(i);\n}',
        "Bash": 'for i in 1 2 3 4 5; do\n    echo "$i"\ndone',
    },
    "bucle while": {
        "Python": 'n = 1\nwhile n <= 5:\n    print(n)\n    n += 1',
        "C": 'int n = 1;\nwhile (n <= 5) {\n    printf("%d\\n", n);\n    n++;\n}',
        "C++": 'int n = 1;\nwhile (n <= 5) {\n    std::cout << n << std::endl;\n    n++;\n}',
        "C#": 'int n = 1;\nwhile (n <= 5)\n{\n    Console.WriteLine(n);\n    n++;\n}',
        "PHP": '<?php\n$n = 1;\nwhile ($n <= 5) {\n    echo $n . "\\n";\n    $n++;\n}',
        "JavaScript": 'let n = 1;\nwhile (n <= 5) {\n    console.log(n);\n    n++;\n}',
        "Java": 'int n = 1;\nwhile (n <= 5) {\n    System.out.println(n);\n    n++;\n}',
        "Bash": 'n=1\nwhile [ "$n" -le 5 ]; do\n    echo "$n"\n    n=$((n + 1))\ndone',
    },
    "condicional": {
        "Python": 'edad = 20\nif edad >= 18:\n    print("Mayor de edad")\nelse:\n    print("Menor de edad")',
        "C": 'int edad = 20;\nif (edad >= 18) {\n    printf("Mayor de edad\\n");\n} else {\n    printf("Menor de edad\\n");\n}',
        "C++": 'int edad = 20;\nif (edad >= 18) {\n    std::cout << "Mayor de edad" << std::endl;\n} else {\n    std::cout << "Menor de edad" << std::endl;\n}',
        "C#": 'int edad = 20;\nif (edad >= 18)\n    Console.WriteLine("Mayor de edad");\nelse\n    Console.WriteLine("Menor de edad");',
        "PHP": '<?php\n$edad = 20;\nif ($edad >= 18) {\n    echo "Mayor de edad\\n";\n} else {\n    echo "Menor de edad\\n";\n}',
        "JavaScript": 'const edad = 20;\nif (edad >= 18) {\n    console.log("Mayor de edad");\n} else {\n    console.log("Menor de edad");\n}',
        "Java": 'int edad = 20;\nif (edad >= 18) {\n    System.out.println("Mayor de edad");\n} else {\n    System.out.println("Menor de edad");\n}',
        "Bash": 'edad=20\nif [ "$edad" -ge 18 ]; then\n    echo "Mayor de edad"\nelse\n    echo "Menor de edad"\nfi',
    },
    "funcion": {
        "Python": 'def sumar(a, b):\n    return a + b\n\nprint(sumar(2, 3))',
        "C": '#include <stdio.h>\n\nint sumar(int a, int b) {\n    return a + b;\n}\n\nint main(void) {\n    printf("%d\\n", sumar(2, 3));\n    return 0;\n}',
        "C++": '#include <iostream>\n\nint sumar(int a, int b) {\n    return a + b;\n}\n\nint main() {\n    std::cout << sumar(2, 3) << std::endl;\n}',
        "C#": 'static int Sumar(int a, int b)\n{\n    return a + b;\n}\n\nConsole.WriteLine(Sumar(2, 3));',
        "PHP": '<?php\nfunction sumar($a, $b) {\n    return $a + $b;\n}\n\necho sumar(2, 3) . "\\n";',
        "JavaScript": 'function sumar(a, b) {\n    return a + b;\n}\n\nconsole.log(sumar(2, 3));',
        "Java": 'static int sumar(int a, int b) {\n    return a + b;\n}\n\n// dentro de main:\nSystem.out.println(sumar(2, 3));',
        "Bash": 'sumar() {\n    echo $(($1 + $2))\n}\n\nsumar 2 3',
    },
    "clase": {
        "Python": 'class Perro:\n    def __init__(self, nombre):\n        self.nombre = nombre\n\n    def ladrar(self):\n        print(f"{self.nombre} dice guau")\n\nPerro("Toby").ladrar()',
        "C++": '#include <iostream>\n#include <string>\n\nclass Perro {\npublic:\n    explicit Perro(std::string nombre) : nombre(nombre) {}\n    void ladrar() const { std::cout << nombre << " dice guau" << std::endl; }\nprivate:\n    std::string nombre;\n};\n\nint main() {\n    Perro("Toby").ladrar();\n}',
        "C#": 'class Perro\n{\n    public string Nombre { get; }\n    public Perro(string nombre) { Nombre = nombre; }\n    public void Ladrar() => Console.WriteLine($"{Nombre} dice guau");\n}\n\nnew Perro("Toby").Ladrar();',
        "PHP": '<?php\nclass Perro {\n    public function __construct(private string $nombre) {}\n\n    public function ladrar(): void {\n        echo "{$this->nombre} dice guau\\n";\n    }\n}\n\n(new Perro("Toby"))->ladrar();',
        "JavaScript": 'class Perro {\n    constructor(nombre) {\n        this.nombre = nombre;\n    }\n    ladrar() {\n        console.log(`${this.nombre} dice guau`);\n    }\n}\n\nnew Perro("Toby").ladrar();',
        "Java": 'class Perro {\n    private final String nombre;\n\n    Perro(String nombre) { this.nombre = nombre; }\n\n    void ladrar() { System.out.println(nombre + " dice guau"); }\n}\n\n// dentro de main:\nnew Perro("Toby").ladrar();',
    },
    "leer entrada": {
        "Python": 'nombre = input("¿Cómo te llamas? ")\nprint("Hola,", nombre)',
        "C": '#include <stdio.h>\n\nint main(void) {\n    char nombre[50];\n    printf("¿Cómo te llamas? ");\n    scanf("%49s", nombre);\n    printf("Hola, %s\\n", nombre);\n    return 0;\n}',
        "C++": '#include <iostream>\n#include <string>\n\nint main() {\n    std::string nombre;\n    std::cout << "¿Cómo te llamas? ";\n    std::getline(std::cin, nombre);\n    std::cout << "Hola, " << nombre << std::endl;\n}',
        "C#": 'Console.Write("¿Cómo te llamas? ");\nstring nombre = Console.ReadLine();\nConsole.WriteLine($"Hola, {nombre}");',
        "PHP": '<?php\n$nombre = readline("¿Cómo te llamas? ");\necho "Hola, $nombre\\n";',
        "JavaScript": 'const readline = require("readline");\nconst rl = readline.createInterface({ input: process.stdin, output: process.stdout });\nrl.question("¿Cómo te llamas? ", nombre => {\n    console.log(`Hola, ${nombre}`);\n    rl.close();\n});',
        "Java": 'import java.util.Scanner;\n\nScanner sc = new Scanner(System.in);\nSystem.out.print("¿Cómo te llamas? ");\nString nombre = sc.nextLine();\nSystem.out.println("Hola, " + nombre);',
        "Bash": 'read -p "¿Cómo te llamas? " nombre\necho "Hola, $nombre"',
    },
}
# Cómo lo dices tú → plantilla.
QUE = [
    ("hola mundo", r"hola,? mundo|hello,? world"),
    ("bucle for", r"(?:un |el )?(?:bucle|ciclo|loop) for|(?:un )?for"),
    ("bucle while", r"(?:un |el )?(?:bucle|ciclo|loop) while|(?:un )?while"),
    ("condicional", r"(?:un )?(?:condicional|if(?: else)?|if-else)"),
    ("funcion", r"(?:una )?(?:funcion|metodo)(?: que sume)?"),
    ("clase", r"(?:una )?clase"),
    ("leer entrada", r"(?:leer|pedir|lea|pida) (?:un dato|datos|el nombre|por teclado|del teclado|algo por teclado)"
                     r"|(?:leer|pedir) (?:la )?entrada"),
]
PATRON_QUE = "|".join(p for _, p in QUE)
_EXT = {"Python": "python", "C": "c", "C++": "cpp", "C#": "csharp", "PHP": "php", "JavaScript": "javascript",
        "Java": "java", "Bash": "bash"}


def _que(texto):
    t = plano(texto or "").lower()
    for nombre, p in QUE:
        if re.search(rf"(?<!\w)(?:{p})(?!\w)", t):
            return nombre
    return None


def _lenguajes(texto):
    t = plano(texto or "").lower()
    hallados = []
    for nombre, p in LENGUAJES.items():
        m = re.search(rf"(?<![\w+#])(?:{p})(?![\w+#])", t)
        if m:
            hallados.append((m.start(), nombre))
    return [n for _, n in sorted(hallados)]


def _cuantos(texto):
    m = re.search(r"(\w+) lenguajes", plano(texto or "").lower())
    if not m:
        return None
    try:
        n = a_numero(m.group(1))
    except ValueError:
        return None
    return n if isinstance(n, int) and 1 <= n <= len(ORDEN) else None


_ARCHIVO = {"Python": "py", "C": "c", "C++": "cpp", "C#": "cs", "PHP": "php", "JavaScript": "js", "Java": "java",
            "Bash": "sh"}


@habilidad("plantilla_codigo", "escribirte código de muestra (hola mundo, bucles, funciones, clases)",
           "hazme un hola mundo en python")
def plantilla_codigo(ctx, que, lenguajes=None):
    concepto = _que(que)
    if not concepto:
        raise ErrorHabilidad("Sé escribirte: hola mundo, un bucle for o while, un condicional, una función, "
                             "una clase o leer datos del teclado. Dime en qué lenguaje.")
    pedidos = _lenguajes(lenguajes)
    cuantos = _cuantos(lenguajes)
    hay = CODIGO[concepto]
    if not pedidos:
        ultimo = getattr(ctx, "lenguaje_actual", None)
        pedidos = ([ultimo] if ultimo in hay and not cuantos else
                   [l for l in ORDEN if l in hay][:cuantos or 1])
    faltan = [l for l in pedidos if l not in hay]
    pedidos = [l for l in pedidos if l in hay]
    if not pedidos:
        raise ErrorHabilidad(f"No tengo «{concepto}» en {', '.join(faltan)}. Lo tengo en: "
                             f"{', '.join(l for l in ORDEN if l in hay)}.")
    ctx.lenguaje_actual = pedidos[-1]
    ctx.ultima_intencion, ctx.tema_actual = "plantilla_codigo", concepto
    titulo = "Un «hola mundo»" if concepto == "hola mundo" else f"Un ejemplo de {concepto}"
    bloques = [f"{l}:\n```{_EXT[l]}\n{hay[l]}\n```" for l in pedidos]
    texto = f"{titulo} en {', '.join(pedidos)}:\n\n" + "\n\n".join(bloques)
    if faltan:
        texto += f"\n\n(En {', '.join(faltan)} no tengo este ejemplo.)"
    voz = f"Te dejo en pantalla {titulo.lower()} en {', '.join(pedidos)}."
    if len(pedidos) == 1:
        ext = _ARCHIVO.get(pedidos[0], "txt")
        ctx.ultimo_codigo = {"tema": concepto, "lenguaje": pedidos[0], "ext": ext, "bloques": [hay[pedidos[0]]]}
        ctx.oferta = {"pregunta": f"¿Quieres que te lo guarde en un archivo .{ext} para que lo pruebes?",
                      "intencion": "archivo_codigo", "params": {}}
    return Respuesta(texto, voz=voz)
