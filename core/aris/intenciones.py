"""Comprensión de órdenes: gramática de patrones y, si falla, un clasificador por similitud."""
import math
import re
from collections import Counter

from .texto import NUM, plano, registrar_vocabulario

ORDINALES = {"primero": 1, "primera": 1, "segundo": 2, "segunda": 2, "tercero": 3,
             "tercera": 3, "cuarto": 4, "cuarta": 4, "quinto": 5, "quinta": 5}
_ORD = "|".join(ORDINALES)
_PCT = r"(?: por ciento| porciento| ?%)?"

_DIAS = r"lunes|martes|miercoles|jueves|viernes|sabado|domingo"
CUANDO = (rf"hoy|ayer|antes de ayer|anteayer|anoche|esta manana|esta tarde|esta noche|esta semana"
          rf"|la semana pasada|(?:el )?(?:{_DIAS})(?: pasado)?|hace (?:{NUM}) dias?")

ALGORITMOS = {   # cómo lo dices: nombre del archivo (sin guiones ni mayúsculas) que lo contiene
    "ordenamiento burbuja|ordenamiento de burbuja|metodo burbuja|burbuja|bubble ?sort": "bubblesort",
    "quick ?sort|ordenamiento rapido": "quicksort",
    "merge ?sort|ordenamiento por mezcla|mezcla": "mergesort",
    "insertion ?sort|ordenamiento por insercion|insercion": "insertionsort",
    "selection ?sort|ordenamiento por seleccion|seleccion": "selectionsort",
    "heap ?sort|ordenamiento por monticulo": "heapsort",
    "counting ?sort|ordenamiento por conteo": "countingsort",
    "radix ?sort": "radixsort", "shell ?sort": "shellsort",
    "busqueda binaria|binary ?search": "binarysearch",
    "busqueda lineal|linear ?search|busqueda secuencial": "linearsearch",
    "fibonacci": "fibonacci", "factorial": "factorial", "palindromo": "palindrome",
    "numeros? primos?|es primo|primalidad": "prime",
    "criba de eratostenes|eratostenes": "sieveoferatosthenes",
    "maximo comun divisor|mcd|gcd": "gcd|greatestcommondivisor",
    "minimo comun multiplo|mcm|lcm": "lcm|leastcommonmultiple",
    "torres? de hanoi|hanoi": "towerofhanoi|towersofhanoi|hanoi",
    "dijkstra": "dijkstra",
    "busqueda en anchura|recorrido en anchura|bfs": "breadthfirstsearch|bfs",
    "busqueda en profundidad|recorrido en profundidad|dfs": "depthfirstsearch|dfs",
    "pila|stack": "stack", "cola|queue": "queue",
    "lista enlazada|linked ?list": "linkedlist|singlylinkedlist",
    "arbol binario de busqueda|bst": "binarysearchtree",
    "arbol binario": "binarytree",
    "invertir (?:una )?cadena|reverse ?string": "reversestring|reverse",
    "anagramas?": "anagram", "cifrado (?:de )?cesar|cesar": "caesarcipher|caesar",
    "decimal a binario": "decimaltobinary", "binario a decimal": "binarytodecimal",
    "potencia rapida|exponenciacion rapida": "binaryexponentiation|fastexponentiation",
    "mochila|knapsack": "knapsack", "kadane|subarreglo maximo|suma maxima": "kadane|maxsubarray",
    "multiplicacion de matrices": "matrixmultiplication", "suma de digitos": "sumofdigits",
}
PATRON_ALGORITMOS = "|".join(ALGORITMOS)

_CORREO = r"(?:correos?|emails?|e-?mails?|mails?|mensajes? de correo)"
_BORRA = r"(?:borra|borrame|elimina|eliminame|suprime|tira|quita|manda a la papelera|mueve a la papelera)"
_UNO = r"(?:\d+|primero|segundo|tercero|cuarto|quinto|ultimo)"
_VARIOS = rf"{_UNO}(?:(?:,| y|,? y) (?:el )?{_UNO})*"

# (intención, patrón sobre el texto sin acentos, parámetros fijos). El orden importa.
_PATRONES = [
    ("ensenar", r"cuando (?:yo )?(?:te )?diga (?P<frase>.+?) (?:haz|ejecuta|significa) (?P<pasos>.+)", {}),
    ("ensenar", r"(?:si|cuando) (?:yo )?(?:te )?(?:digo|diga|escribo|escriba|pongo|ponga|pido|pida) "
                r"(?P<frase>.+?),? (?:es que|significa|quiere decir|equivale a|haz|ejecuta|es) (?P<pasos>.+)", {}),
    ("corregir", r"eso (?:significa|era|quiere decir) (?P<comando>.+)", {}),
    # --- páginas web (HTML y CSS): hacerlas, entrenarse, mirar cómo programan Fabián y Claude ---
    ("pagina_entrenar", r"(?:entrenate|entrena|practica|aprende|estudia|ejercitate|mejora|ponte a practicar)(?: un poco| mas)?"
                        r"(?: a hacer| a programar| a escribir| a maquetar| a disenar| en| con| de)? (?:el |la |las |los )?"
                        r"(?:html|css|paginas? web|frontend|front end|diseno web|maquetacion|desarrollo web)"
                        r"(?:.*?\b(?P<n>\d+|uno|dos|tres|cuatro|cinco|seis|siete|ocho)\b)?.*", {}),
    ("pagina_progreso", r"(?:como vas|que tal vas|como te va|cuanto has mejorado|como llevas|que notas? (?:tienes|sacas|llevas))"
                        r"(?: con| en)? (?:el |la |las |los |tu )?(?:html|css|paginas? web|frontend|entrenamiento de "
                        r"(?:html|css|paginas?)).*", {}),
    ("pagina_progreso", r"(?:tus|dime tus|ensename tus) (?:notas|recompensas|progreso|resultados) (?:de|en|con) "
                        r"(?:html|css|paginas?|frontend).*", {}),
    ("pagina_crear", r"(?:hazme|haz|crea|creame|crear|disena|disename|programa|programame|maqueta|maquetame|genera|generame"
                     r"|escribe|escribeme|construye|construyeme|necesito|quiero)(?: tu)? (?:una |la |un |el |otra )?(?:nueva )?"
                     r"(?P<pedido>(?:pagina|web|sitio|landing|portafolio|portfolio)\b(?! de (?:wikipedia|google|youtube))"
                     r"(?! (?:que|en|del) (?:navegador|firefox|chrome)).*)", {}),
    ("observar_parar", r"(?:deja de|para de|no) (?:mirar|observar|vigilar)(?: como programo| mi codigo| lo que escribo"
                       r"| la carpeta)?|(?:sal del|desactiva el|termina el|quita el|apaga el) modo aprendizaje", {}),
    ("observar_claude", r"(?:deja de|para de|no) (?:mirar|observar|vigilar|monitorear|monitorizar|mires)(?: a| lo que hace)?"
                        r" claude(?: code)?.*", {"parar": "si"}),
    ("observar_claude", r"(?:mira|observa|vigila|monitorea|monitoriza|fijate en|aprende de|aprende mirando a|estudia)"
                        r"(?: lo que hace| como trabaja| como hace las cosas| como programa| a| lo que hago con| lo que le pido a)?"
                        r" claude(?: code)?\b.*", {}),
    ("claude_lecciones", r"como (?:hizo|hace|ha hecho|resolvio|arreglo|programo|lo hizo) claude(?: code)?(?: lo de| lo del| el| la)? "
                         r"(?P<que>.+)", {}),
    ("claude_lecciones", r"(?:que (?:has )?(?:aprendido|aprendiste|viste|has visto)|que te (?:ha )?ensenado|que (?:te )?"
                         r"ensen[oa])(?: (?:de|a|con|mirando a|viendo a))? claude.*", {}),
    ("observar_codigo", r"(?:mira|observa|fijate en|aprende (?:mirando|viendo))(?: como)? (?:yo )?(?:programo|escribo(?: el)?"
                        r" codigo|hago (?:la|una|las) paginas?|maqueto|trabajo|lo que (?:yo )?(?:escribo|programo))"
                        r"(?: (?:en|de) (?:la carpeta )?(?P<carpeta>.+))?", {}),
    ("observar_codigo", r"(?:activa|entra en|pon|ponte en|empieza|inicia|arranca)(?: el)? modo (?:aprendizaje|aprender|observar)"
                        r"(?: (?:en|de) (?:la carpeta )?(?P<carpeta>.+))?", {}),
    ("codigo_editar", r"en (?:la pagina|el html|el css|la web|el archivo html|el index),? (?P<orden>.+)", {}),
    ("pagina_deshacer", r"(?:deshaz|deshace|revierte|vuelve atras)(?: el)?(?: ultimo)? (?:cambio|lo ultimo|eso)?"
                        r" ?(?:de|en|del) (?:la pagina|el codigo|el html|el css|la web)", {}),
    # «ábreme una terminal con una sesión de Claude», «abre claude code en el proyecto X»
    ("claude_abrir", r"(?:abre|abreme|abrir|lanza|lanzame|inicia|iniciame|arranca|arrancame|pon|ponme|dame) (?:una |la |otra |un )?"
                     r"(?:consola|terminal|shell|bash)(?:[- ](?:bash|nueva))? con (?:una |otra )?(?:sesion (?:de |con )?)?claude"
                     r"(?: code)?(?: (?:en|dentro de) (?P<donde>.+))?", {}),
    ("claude_abrir", r"(?:abre|abreme|lanza|lanzame|inicia|iniciame|arranca|arrancame) (?:a |una sesion de |otra sesion de )?claude"
                     r"(?: code)?(?: en (?:una |la )?(?:consola|terminal))?(?: (?:en|dentro de) (?P<donde>.+))?", {}),
    ("consola_ejecutar", r"(?:abre(?:me)? (?:la |una )?(?:consola|terminal) y )?(?:ejecuta|ejecutame|corre|correme|lanza)"
                         r"(?: en (?:la |una )?(?:consola|terminal))?(?: el comando| la orden)? (?P<cmd>.+)", {}),
    ("consola_ejecutar", r"(?:abre(?:me)? (?:la |una )?(?:consola|terminal) y )?(?:escribe|escribeme|pon|ponme|tira)"
                         r" en (?:la |una )?(?:consola|terminal)(?: el comando| la orden)? (?P<cmd>.+)", {}),
    ("consola_ejecutar", r"(?:abre(?:me)? (?:la |una )?(?:consola|terminal) y )(?:escribe|pon|tira)(?: el comando| la orden)? "
                         r"(?P<cmd>.+)", {}),
    # --- el día a día: apagar, crear archivos, pantalla completa, leer y copiar documentos ---
    ("apagar", r"(?:(?:aris|oye),? )?(?:cierra|cerrar|cierrame|termina) (?:la |mi )?sesion(?:\b.*)?", {"modo": "sesion"}),
    ("apagar", r"(?:(?:aris|oye),? )?(?:apaga|apagar|apagame|apagate y apaga) (?:la pc|el pc|el equipo|el ordenador|la computadora"
               r"|la compu|la maquina|el portatil|la laptop|todo)(?:\b.*)?", {"modo": "apagar"}),
    ("apagar", r"(?:(?:aris|oye),? )?(?:reinicia|reiniciar|reiniciame) (?:la pc|el pc|el equipo|el ordenador|la computadora"
               r"|la compu|la maquina|el portatil|la laptop)(?:\b.*)?", {"modo": "reiniciar"}),
    ("crear_archivo", r"(?:crea|creame|crear|haz|hazme|genera|generame) (?:un |el |una )?(?:nuevo )?(?:archivo|fichero|script)"
                      r"(?P<que> .+)", {}),
    ("crear_archivo", r"(?:crea|creame|crear) (?:un |el )?(?P<que>[\w.-]+\.[a-z0-9]{1,5}\b.*)", {}),
    ("pantalla_completa", r"(?:pon|ponlo|ponla|ponmelo|ponmela|pon eso|dejalo|dejala|ponme(?: eso)?) (?:en )?(?:a )?"
                          r"pantalla completa.*", {}),
    ("pantalla_completa", r"(?:maximiza|maximizalo|maximizala|agrandalo|agrandala)(?: (?:eso|la ventana))?", {}),
    ("pantalla_completa", r"(?:quita|quitale|sal de) (?:la )?pantalla completa.*", {"quitar": "si"}),
    ("documento_leer", r"(?:leemelo|leemela|leelo en voz alta|leermelo|leermela|leeme (?:eso|ese documento|el documento|el pdf)"
                       r"|lee(?:me)? en voz alta(?: eso)?)", {}),
    ("documento_leer", r"(?:leeme|lee) (?:en voz alta )?(?:el |ese |este )?(?:documento|pdf|archivo) (?P<que>.+)", {}),
    ("biblioteca_copiar", r"(?:copiatelo|copiatela|copialo|copiala|guardatelo|guardatela|anadelo|agregalo|copiarlo|copiarla)"
                          r"(?: (?:a|en) (?:tu|la|mi) biblioteca)?(?: tambien)?", {}),
    ("biblioteca_copiar", r"(?:copia|copiate|guarda|guardate|anade|agrega|mete) (?:el |ese |este )?(?:documento |archivo |pdf )?"
                          r"(?P<que>.+?)? (?:a|en) (?:tu|la) biblioteca", {}),
    # --- preguntas SOBRE una orden («cómo te pongo a X», «qué comando uso para X»): explicar, no hacer ---
    ("como_pedir", r"(?:y )?(?:como|que) (?:te |le )?(?:pongo|pido|mando|ordeno|digo|escribo|tengo que (?:decir|pedir|poner)(?:te)?"
                   r"|debo (?:decir|pedir)(?:te)?|te (?:tengo|debo) que (?:decir|pedir)|hay que decir(?:te)?) "
                   r"(?:para (?:que )?|a |que )(?P<orden>.+)", {}),
    ("como_pedir", r"(?:y )?como (?:hago|consigo|logro|puedo hacer) (?:para que (?:tu )?|que (?:tu )?(?=me |te ))(?P<orden>.+)", {}),
    ("como_pedir", r"(?:(?:cual|que) (?:es )?(?:el |la )?(?:comando|orden|frase|palabra)(?: que)?|(?:con )?que (?:comando|orden|palabras?|frase))"
                   r"(?: (?:uso|utilizo|digo|pongo|escribo|tengo que (?:usar|decir)|debo (?:usar|decir)|hay|es|sirve))?"
                   r" (?:para (?:que )?|a )(?=.*\b(?:\w+(?:rte|rme)|te|me|que|contigo)\b)(?P<orden>.+)", {}),
    ("ayuda", r"(?:(?:dime|ensename|muestrame|explicame|cuales son|que son|lista(?:me)?) )?(?:los |tus |todos los |todos tus )?"
              r"(?:comandos|ordenes)(?: que (?:puedo (?:usar|decir|darte|darle)|tienes|hay|entiendes|conoces|sabes))?"
              r"(?: (?:contigo|con aris))?", {"tema": "todo"}),
    ("corregir", r"(?:no,? )?(?:lo que )?(?:quise|queria|quiero) decir (?:es |era )?(?P<comando>.+)", {}),
    ("volumen", r"(?:callame|calla|silenciame) (?:la pc|el pc|el equipo|la compu|el ordenador|la computadora"
                r"|el sonido|la musica)", {"modo": "silenciar"}),
    # Callarse: lo primero tras enseñar, para que corte la voz al momento.
    ("callar", r"(?:\w+ ){0,2}(?:callate|calla|callese|silencio|basta|detente|stop|shh+|para ya|"
               r"cierra la boca|(?:para|deja) de hablar|no hables(?: mas)?|ya esta bien|suficiente)(?: \w+){0,3}", {}),
    ("callar", r"para(?: aris)?", {}),
    ("confirmar", r"(?:si|claro|exacto|correcto|eso|eso es|asi es|si eso|afirmativo|sip|aja|dale|vale|ok|okey)"
                  r"(?: (?:aris|eso|si|lo mismo|era eso|apréndelo|aprendelo))?", {}),
    # Responder «sí» a lo que ARIS te ofrece, dicho de forma natural.
    ("confirmar", r"(?:(?:si|claro|dale|vale|ok|venga|perfecto|genial|bueno),? )*(?:hazlo|hazmelo|haz eso|si quiero|quiero"
                  r"|adelante|venga|si por favor|claro que si|por supuesto|me parece bien|perfecto|genial|de una|dale)"
                  r"(?:,? (?:porfa|por favor|plis|aris|gracias|hazmelo|hazlo))*", {}),
    ("negar", r"(?:no,? )?(?:no gracias|no hace falta|no quiero|no te preocupes|ahora no|dejalo asi|asi esta bien)", {}),
    ("negar", r"(?:no|nop|nada|para nada|olvidalo|dejalo|(?:no,? )?(?:no era eso|eso no|no es eso|eso no era|no,? no)"
              r"(?: era| es)?(?: lo que (?:te )?(?:pedi|dije|queria))?|te (?:has )?equivocado|te equivocaste"
              r"|(?:eso )?(?:esta )?mal|incorrecto|no (?:te )?(?:pedi|dije) eso)", {}),
    # --- quién soy y cómo me llamas ---
    ("nombre", r"(?:me llamo|mi nombre es|mi nombre real es)(?: aris,?)? (?P<nombre>[\w-]+(?: (?!pero\b|y\b|recuerdalo\b"
               r"|apuntalo\b)[\w-]+){0,2})(?:,? (?:pero|y|aunque) (?:tu )?(?:dime|llamame|tratame(?: de| como)?"
               r"|puedes llamarme|me puedes llamar|quiero que me (?:digas|llames)|prefiero que me (?:digas|llames))"
               r" (?P<trato>.+?))?(?:,? (?:recuerdalo|apuntalo|no lo olvides|acuerdate|porfa|por favor))?", {}),
    ("trato", r"(?:llamame|tratame(?: de| como)?|puedes llamarme|me puedes llamar|quiero que me (?:llames|digas)"
              r"|prefiero que me (?:llames|digas)|dirigete a mi como|a partir de ahora (?:llamame|dime)) (?P<trato>.+)", {}),
    ("fuentes", r"(?:(?:y |oye |pues )?(?:eso |esto )?(?:de donde|de que (?:libro|pagina|sitio|web)) (?:lo |la |eso )?(?:sacaste|has sacado"
                r"|salio|sale|viene|leiste|lo leiste)(?: eso)?|(?:dime |cuales son )?(?:las |tus )?fuentes|cual es la fuente)", {}),
    # --- memoria de la conversación: lo que hablamos y lo que me cuentas de ti ---
    ("conversacion", rf"(?:(?:oye|pues|y|bueno|por cierto|aris|a ver|dime|eh|mira|fijate|sabes),? )*(?:que fue lo que (?:hablamos|te dije|te pregunte)|(?:de )?(?:que|sobre que) (?:estabamos hablando|estamos hablando|hablabamos|hablamos|"
                     rf"te (?:dije|pregunte|pedi|conte)|te estaba (?:hablando|diciendo|contando|preguntando)|me (?:dijiste|contestaste|respondiste))|que te (?:acabo de|he) "
                     rf"(?:decir|preguntar|pedir)|(?:te )?acuerdas de (?:lo que|que) (?:te )?(?:dije|hablamos|pregunte)"
                     rf"|recuerdas (?:lo que|de que) (?:te dije|hablamos|te pregunte)|(?:dime |cuentame )?(?:lo|todo lo) "
                     rf"que (?:hablamos|te dije|te pregunte))(?: (?:antes|hace un (?:momento|rato)|ahora|al principio))?"
                     rf"(?: (?P<cuando>{CUANDO}))?(?: (?:en|por) la (?:manana|tarde|noche))?(?: yo)?", {}),
    ("perfil_preguntar", r"(?:(?:oye|pues|y|bueno|por cierto|aris|a ver|dime|eh|mira|fijate|sabes),? )*(?:cual|cuales|como|que|quien|quienes|donde) (?:es|son|se llama|se llaman|era|eran) "
                         r"(?:mi|mis) (?P<sujeto>(?!proxim|siguiente|agenda|reunion|cita|evento|correo|recordatorio|proyecto|carpeta|libro|tarea|nota|ip\b|bateria|disco|ram|memoria ram|nivel|nota del examen).+)(?:,? (?:yo|te lo dije|te lo he dicho|te lo conte|verdad|no|lo sabes|sabes|recuerdas|te acuerdas|porfa|por favor))*", {}),     # «dónde está mi documento» sigue siendo buscar
    ("perfil_preguntar", r"(?:(?:oye|pues|y|bueno|por cierto|aris|a ver|dime|eh|mira|fijate|sabes),? )*(?:te acuerdas(?: de)?|recuerdas|sabes|que te (?:dije|habia dicho|he dicho|conte) (?:de|sobre)|que sabes de|que recuerdas de) "
                         r"(?:cual (?:es|era) |como se llama(?:ba)? |donde esta(?:ba)? |quien es |quien era )?(?:mi|mis) (?P<sujeto>.+)(?:,? (?:yo|te lo dije|te lo he dicho|te lo conte|verdad|no|lo sabes|sabes|recuerdas|te acuerdas|porfa|por favor))*", {}),
    ("perfil_preguntar", r"(?:(?:oye|pues|y|bueno|por cierto|aris|a ver|dime|eh|mira|fijate|sabes),? )*(?:(?:que te (?:dije|habia dicho|he dicho|conte) (?:de )?)?(?:donde|en que ciudad|en que pais|en que sitio)) (?P<sujeto>vivo|trabajo|estudio)(?:,? (?:yo|te lo dije|te lo he dicho|te lo conte|verdad|no|lo sabes|sabes|recuerdas|te acuerdas|porfa|por favor))*", {}),
    ("perfil_preguntar", r"(?:(?:oye|pues|y|bueno|por cierto|aris|a ver|dime|eh|mira|fijate|sabes),? )*(?:en que|de que|a que) (?P<sujeto>trabajo|me dedico)(?:,? (?:yo|te lo dije|te lo he dicho|te lo conte|verdad|no|lo sabes|sabes|recuerdas|te acuerdas|porfa|por favor))*", {}),
    ("perfil_preguntar", r"(?:(?:oye|pues|y|bueno|por cierto|aris|a ver|dime|eh|mira|fijate|sabes),? )*(?:que|cuales|sabes que|que cosas) (?P<sujeto>me gusta|me gustan|me encanta|me encantan"
                         r"|no me gusta|no me gustan|odio)(?:,? (?:yo|te lo dije|te lo he dicho|te lo conte|verdad|no|lo sabes|sabes|recuerdas|te acuerdas|porfa|por favor))*", {}),
    ("perfil_preguntar", r"(?:(?:oye|pues|y|bueno|a ver|dime|eh),? )*(?:que (?:cosas )?sabes de mi|que (?:cosas )?sabes sobre mi|que recuerdas de mi|que te he contado de mi|que te (?:he|habia) (?:dicho|contado) (?:de|sobre) mi"
                         r"|que sabes de mi vida)(?P<sujeto>)(?:,? (?:yo|te lo dije|te lo he dicho|te lo conte|verdad|no|lo sabes|sabes|recuerdas|te acuerdas|porfa|por favor))*", {}),
    ("perfil_decir", r"(?:(?:oye|pues|y|bueno|por cierto|aris|a ver|dime|eh|mira|fijate|sabes),? )*(?:(?:sabes que|te cuento que|te digo que),? )?(?P<pos>mi|mis) (?P<sujeto>(?!nombre\b|ciudad\b|proyectos?\b|carpetas?\b|libros?\b|correos?\b|documentos?\b|archivos?\b|videos?\b|fotos?\b|musica\b|descargas\b|codigo\b)[\w ]{2,40}?) "
                     r"(?P<verbo>es|son|se llama|se llaman|esta en|estan en|vive en|viven en|cumple|cumplen)"
                     r" (?P<valor>.+)", {}),
    ("perfil_decir", r"(?:(?:oye|pues|y|bueno|por cierto|aris|a ver|dime|eh|mira|fijate|sabes),? )*(?:(?:sabes que|te cuento que|te digo que),? )?(?:yo )?(?P<sujeto>trabajo|estudio) "
                     r"(?P<verbo>en|como|de) (?P<valor>(?![/~]|la carpeta|esta carpeta|el proyecto|este proyecto|el repo).+)", {}),
    ("perfil_decir", r"(?:(?:oye|pues|y|bueno|por cierto|aris|a ver|dime|eh|mira|fijate|sabes),? )*(?:(?:sabes que|te cuento que|te digo que),? )?(?:a mi )?(?P<sujeto>me gusta|me gustan"
                     r"|me encanta|me encantan|no me gusta|no me gustan|odio) (?P<valor>.+)", {}),
    ("quien_soy", r"(?:dime )?(?:como me llamo|sabes como me llamo|cual es mi nombre|quien soy(?: yo)?"
                  r"|como me (?:dices|llamas)|sabes quien soy|te acuerdas de (?:mi nombre|como me llamo))", {}),
    ("hora_formato", r"(?:(?:dime|dame|di|ponme|pon|ponla|usa|cambia)(?: la hora)?(?: a)? )?(?:en )?(?:el )?formato"
                     r" (?:de )?(?P<f>12|doce|24|veinticuatro|am pm)(?: horas| h)?", {}),
    ("saludo", r"(?:hola|buenos dias|buenas tardes|buenas noches|buenas|hey|ey|que hubo|que onda)(?: aris)?", {}),
    ("charla", r"(?:como estas|que tal(?: estas)?|como te va|como andas|como vas|como te sientes(?: hoy)?"
               r"|que tal (?:tu|el) dia|como te ha ido(?: hoy)?|como va todo|todo bien(?: por ahi)?)(?: aris)?",
     {"tipo": "estado"}),
    ("charla", r"(?:(?:muchas |mil )?gracias(?: aris| por todo| por la ayuda)?|te lo agradezco|te debo una"
               r"|(?:genial|perfecto|vale|ok|estupendo) gracias|eres un sol|que amable)", {"tipo": "gracias"}),
    ("charla", r"(?:quien eres|como te llamas|que eres|presentate)", {"tipo": "quien"}),
    ("charla", r"(?:adios|hasta luego|hasta manana|hasta pronto|nos vemos|me voy(?: a (?:dormir|la cama|acostar))?"
               r"|chao|chau|bye|me retiro|buenas noches aris,? me voy)(?: aris)?", {"tipo": "adios"}),
    ("charla", r"(?:j[aeiou]){2,}j?|ja+|xd+|lol|que risa|me (?:hiciste|haces) reir", {"tipo": "risa"}),
    ("charla", r"(?:estoy|me siento|ando) (?:muy |un poco |algo |bastante |super )?(?:cansad[oa]|triste|agobiad[oa]"
               r"|frustrad[oa]|hart[oa]|estresad[oa]|desanimad[oa]|fatal|deprimid[oa])(?: .*)?", {"tipo": "animo"}),
    ("charla", r"(?:muy bien|bien hecho|buen trabajo|eres genial|excelente|perfecto)", {"tipo": "elogio"}),
    ("charla", r"(?:estas ahi|sigues ahi|me (?:oyes|escuchas)|estas despierta|despierta|aris)", {"tipo": "presente"}),
    ("charla", r"(?:no (?:me )?entiendes(?: nada)?|no me haces caso|que tonta|eres tonta|no sirves(?: para nada)?)",
     {"tipo": "frustracion"}),
    # --- entrenarse ---
    ("entrenarse_github", r"(?:aprende|entrenate|entrena(?:te)?|estudia)(?: con| de)? (?:los )?(?:datos|ejemplos|frases) de github"
                          r"|(?:usa|prueba) (?:los )?datos de github", {}),
    ("entrenarse", r"entrenate(?: ahora| ya)?|entrena(?:te)? (?:ahora|ya)|aprende (?:ahora|lo que te corregi)|ponte a entrenar"
                   r"|reentrenate", {}),
    ("importar_guias", r"(?:importa|anade|agrega|aprende(?:te)?|lee(?:te)?) (?:las )?guias(?: de programacion)?(?: de (?:github"
                       r"|learnxinyminutes))?|importa (?:los )?libros de github", {}),
    # --- utilidades: temporizador, cronómetro, cuentas, conversiones, notas, recordatorios ---
    ("temporizador", r"(?:pon(?:me)?|activa|inicia|crea|programa|arranca) (?:un |el )?temporizador(?: de| para| por)? (?P<duracion>.+?)(?: para (?P<para>.+))?", {}),
    ("temporizador", r"temporizador (?:de )?(?P<duracion>.+)", {}),
    ("cronometro", r"(?:pon|inicia|arranca|empieza|activa|enciende)(?: el| un)? cronometro", {"modo": "empezar"}),
    ("cronometro", r"(?:para|deten|apaga|termina|stop)(?: el)? cronometro", {"modo": "parar"}),
    ("cronometro", r"cuanto (?:tiempo )?llevo|(?:como va|cuanto marca|cuanto lleva) el cronometro", {"modo": "consultar"}),
    ("recordatorio_borrar", r"(?:borra|elimina|quita|cancela|olvida)(?: me)? (?P<que>todos) (?:los |mis )?recordatorios", {}),
    ("recordatorio_borrar", r"(?:borra|borrame|elimina|quita|cancela|olvida)(?: el| ese| mi| los| mis)? (?:recordatorio|aviso|alarma)s?"
                            r"(?: (?:de|del|para|que|sobre) (?P<que>.+))?", {}),
    ("recordatorio_cambiar", r"(?:cambia|mueve|pasa|retrasa|adelanta)(?: el| mi)? (?:recordatorio|aviso|alarma)(?: (?:de|del|para) (?P<que>.+?))?"
                             r" (?P<cuando>(?:a las|para las|en|a la|para el|para manana|manana|el|al) .+)", {}),
    ("convertir", r"cuant[oa]s? (?P<a>[a-z/ ]+?) (?:son|hay en|equivalen a|tiene|tienen) (?P<cantidad>[\d.,]+|un|una|dos|tres|cuatro|cinco"
                  r"|seis|siete|ocho|nueve|diez|cien|mil) (?P<de>[a-z/ ]+)", {}),
    ("convertir", r"(?:convierte|convierteme|pasa|pasame|cambia|cuanto es|cuanto son|cuanto vale|cuanto valen|a cuanto equivalen?)"
                  r" (?P<cantidad>[\d.,]+|un|una|dos|tres|cuatro|cinco|diez|cien|mil) (?P<de>[a-z/ ]+?) (?:a|en) (?P<a>[a-z/ ]+)", {}),
    ("convertir", r"(?P<cantidad>[\d.,]+) (?P<de>grados (?:celsius|centigrados|fahrenheit)|[a-z/]+) (?:a|en) (?P<a>[a-z/ ]+)", {}),
    ("calcular", r"(?:cuanto (?:es|son|da|sale|seria)|calcula(?:me)?|resuelve|dime cuanto es|haz la cuenta(?: de)?) (?P<cuenta>.+)", {}),
    ("calcular", r"(?P<cuenta>(?:raiz cuadrada de |el )?[\d.,]+(?: ?(?:\+|-|\*|/|x|\^|mas|menos|por|entre|dividido (?:por|entre)"
                 r"|elevado a|% de|por ciento de) ?[\d.,]+)+)", {}),
    ("nota", r"(?:apunta|anota|escribe|guarda|agrega|anade|pon|mete)(?: esto)? (?:en |a )(?:mis |las |la |mi )?(?:notas|nota"
             r"|lista(?: de la compra| de compras| de tareas)?)(?: que|:)? (?P<texto>.+)", {}),
    ("notas_leer", r"(?:leeme|lee|muestrame|ensename|dime|abre|abreme)(?: mis| las| mi)? (?:notas|lista de la compra|lista de compras)"
                   r"|que (?:tengo|hay) en (?:mis|las) notas", {}),
    # --- escritorio y música ---
    ("captura", r"(?:haz|hazme|toma|saca|sacame)(?: una)? (?:captura|pantallazo|screenshot)(?: de (?:la )?pantalla)?"
                r"|captura (?:la )?pantalla", {}),
    ("fondo", r"(?:pon|ponme|cambia|usa)(?: de| como)? (?:el )?fondo(?: de pantalla| de escritorio)?(?: a| por| con)? (?P<imagen>.+)", {}),
    ("fondo", r"pon (?P<imagen>.+?) (?:de|como) fondo(?: de pantalla)?", {}),
    ("brillo", rf"(?:sube|aumenta|subele)(?: el| al)? brillo(?: (?:en |un )?(?P<n>{NUM}){_PCT})?|mas brillo", {"modo": "subir"}),
    ("brillo", rf"(?:baja|reduce|bajale)(?: el| al)? brillo(?: (?:en |un )?(?P<n>{NUM}){_PCT})?|menos brillo", {"modo": "bajar"}),
    ("brillo", rf"(?:pon )?(?:el )?brillo (?:a|al|en)(?: el)? (?P<n>{NUM}){_PCT}", {"modo": "fijar"}),
    ("brillo", r"(?:como|cuanto|a cuanto) (?:esta|tengo)(?: el)? brillo|que brillo tengo", {"modo": "consultar"}),
    ("musica", r"(?:pausa|pausala|para|deten|detén)(?: la)? (?:musica|cancion|reproduccion|spotify)|pausa(?: eso)?", {"modo": "pausar"}),
    ("musica", r"(?:sigue|continua|reanuda|vuelve a poner)(?: con)? la (?:musica|cancion)|reanuda|dale play|play|quita la pausa"
               r"|pon (?:la )?musica", {"modo": "seguir"}),
    ("musica", r"(?:siguiente|pasa(?: a la)?|salta(?: la| esta)?|cambia(?: la)?|otra) (?:cancion|tema|pista)|pon la siguiente(?: cancion)?",
     {"modo": "siguiente"}),
    ("musica", r"(?:la )?(?:cancion|tema|pista) anterior|pon la (?:anterior|de antes)|vuelve a la (?:cancion )?anterior", {"modo": "anterior"}),
    ("musica", r"que (?:cancion|tema|musica) (?:es|suena|esta sonando|es esta)|que (?:esta sonando|suena)"
               r"|como se llama (?:esta|la) cancion", {"modo": "que"}),
    # --- internet ---
    ("buscar_web", r"(?:y |oye |pues )?(?:que es |que son )?(?P<q>.+?),? (?:buscalo|buscamelo|busca eso"
                   r"|investigalo|investiga eso|miralo|averigualo) en (?:internet|la web|la red|google|linea)"
                   r"(?: porfa| por favor| plis)?", {}),
    ("buscar_web", r"(?:busca(?:me)?|googlea|investiga|mira)(?: en)? (?:internet|google|la web|la red|online)(?: (?:sobre|acerca de))? (?P<q>.+)", {}),
    ("buscar_web", r"(?:busca(?:me)?|pon(?:me)?|mira) (?P<q>.+?) en (?P<sitio>mi navegador|mi firefox|firefox|internet|google|youtube|github|stack ?overflow|mercadolibre"
                   r"|amazon|imagenes|mapas|maps|el traductor)", {}),
    ("buscar_web", r"(?:busca(?:me)?|pon(?:me)?)(?: en)? (?P<sitio>youtube|github) (?P<q>.+)", {}),
    ("abrir_web", r"(?:abre|abreme|entra en|entra a|ve a|llevame a)(?: la pagina(?: de)?| la web(?: de)?)? (?P<sitio>youtube|gmail|github"
                  r"|facebook|whatsapp(?: web)?|linkedin|google drive|drive|stack ?overflow|instagram|twitter|chatgpt"
                  r"|[\w-]+\.(?:com|org|net|es|cu|io|dev|app)\S*)", {}),
    ("ciudad_ajuste", r"(?:(?:yo )?vivo en|mi ciudad es|para el tiempo usa|usa la ciudad de) (?P<ciudad>.+)", {}),
    ("clima", r"(?:que|como) (?:tiempo|clima) (?:hace|hara|va a hacer|tendremos|hay)(?: (?:en|por) (?P<ciudad>.+?))?"
              r"(?: (?P<cuando>hoy|manana|pasado manana|esta semana|ahora))?", {}),
    ("clima", r"(?:va a llover|llovera|cuantos grados hace|que temperatura hace|que temperatura hay|como esta el (?:tiempo|clima)"
              r"|hace falta (?:paraguas|abrigo))(?: (?P<cuando>hoy|manana|pasado manana|esta semana))?(?: (?:en|por) (?P<ciudad>.+?))?"
              r"(?: (?P<cuando2>hoy|manana|pasado manana))?", {}),
    ("clima", r"(?:el )?(?:tiempo|clima|pronostico)(?: de| para)? (?P<cuando>hoy|manana|pasado manana|esta semana)", {}),
    ("clima", r"(?:el )?(?:tiempo|clima|pronostico)(?: de| para)? (?:en|de|para) (?P<ciudad>.+?)(?: (?P<cuando>hoy|manana|pasado manana"
              r"|esta semana))?", {}),
    # --- tus repositorios ---
    ("git_commit", r"(?:haz|hazme|crea|realiza)(?: un)? (?:commit|comit)(?: (?:en|de|del) (?:proyecto )?(?P<proyecto>.+?))?"
                   r"(?: con (?:el )?mensaje (?P<mensaje>.+))?", {}),
    ("git_commit", r"commitea(?: (?:en )?(?P<proyecto>.+))?|guarda (?:los )?cambios en git", {}),
    ("git_push", r"(?:sube|subeme|haz push(?: de)?|pushea|envia)(?: los| mis)? (?:cambios|commits?)(?: (?:a|al) (?:github|remoto"
                 r"|repositorio|origin))?|haz (?:un )?push", {}),
    ("git_estado", r"que (?:he )?cambi(?:e|ado)(?: (?P<cuando>hoy|ayer|esta semana))?(?: en (?:el proyecto )?(?P<proyecto>.+))?"
                   r"|(?:estado|status) del (?:repo|repositorio|proyecto)|git status|hay cambios sin guardar|que cambios tengo", {}),
    ("proyecto_info", r"(?:de que (?:va|trata)|que hace|explicame|resumeme|describe(?:me)?|que es) (?:el |mi |este )?(?:proyecto|repo"
                      r"|repositorio)(?: (?P<proyecto>.+))?", {}),
    ("codigo_definicion", r"(?:donde (?:se )?(?:define|esta definid[oa]|declara|esta declarad[oa])|en que archivo (?:esta|se define))"
                          r" (?:la |el )?(?:clase |funcion |metodo |variable |constante |senal |escena )?(?P<nombre>[\w.]+)"
                          r"(?: en (?:el )?(?:proyecto )?(?P<proyecto>.+))?", {}),
    ("codigo_buscar", r"busca (?P<texto>.+?) en (?:el |mi |este )?(?:proyecto|codigo|repo|repositorio)(?: (?P<proyecto>.+))?", {}),
    # --- saber de GitHub: comandos (tldr), algoritmos (TheAlgorithms), chistes (pyjokes) ---
    ("comando", r"(?P<frase>(?:como (?:uso|se usa|funciona|utilizo|se utiliza)|ejemplos? de|chuleta de|uso del?|ayuda con|que hace"
                r"|para que sirve|explicame) (?:el )?comando (?P<cmd>[\w.+-]+))", {}),
    ("comando", r"(?P<frase>(?:como (?:uso|se usa|utilizo)|ejemplos? de|chuleta de) (?P<cmd>[a-z0-9][\w.+-]*))", {}),
    ("algoritmo", rf"(?:hazme|haz|escribeme|escribe|dame|ponme|muestrame|ensename|implementa|implementame|programa|programame"
                  rf"|como (?:se hace|seria|programo|hago|se programa)|codigo (?:de|del|para))(?: un| una| el| la)?"
                  rf"(?: algoritmo (?:de|del|para))?(?: el| la)? (?P<que>{PATRON_ALGORITMOS})(?: (?:en|con|usando) (?P<lenguajes>.+))?", {}),
    ("algoritmo", rf"(?:el |la |un |una )?(?:algoritmo (?:de |del )?)?(?P<que>{PATRON_ALGORITMOS}) (?:en|con) (?P<lenguajes>.+)", {}),
    ("chiste", r"(?:cuentame|dime|cuenta|echame|sabes|ponme)(?: un| otro| algun)? chistes?(?: de programadores| de informaticos)?"
               r"|otro chiste|hazme reir|un chiste", {}),
    # --- idiomas: español ⇄ inglés con el diccionario ---
    ("diccionario_aprender", r"(?:aprende|aprendete|estudia|entrenate con|entrena con|leete|carga|ponte a (?:estudiar|aprender))"
                             r"(?: el| un)? (?:diccionario|ingles|idiomas?)(?: (?:de )?(?:espanol|ingles)(?:[ -](?:ingles|espanol))?)?"
                             r"(?: con (?:el|un) diccionario(?: (?:de )?espanol[ -]ingles)?)?", {}),
    ("traducir", r"(?:como se dice|como digo|como se escribe|como se traduce) (?P<texto>.+?) en (?P<a>ingles|espanol|castellano)", {}),
    ("traducir", r"(?:como se dice|como se traduce) (?P<texto>.+)", {}),
    ("traducir", r"(?:traduce(?:me)?|traducir|traduccion de|traduceme) (?P<texto>.+?)(?: (?:al|en|a) (?P<a>ingles|espanol|castellano))?", {}),
    ("traducir", r"(?:que significa|que quiere decir|significado de) (?P<texto>.+?) en (?:ingles|espanol|castellano)", {}),
    ("traducir", r"(?P<texto>[\w' -]{1,40}?) en (?P<a>ingles)", {}),
    # --- su propio examen de comprensión ---
    ("examinarse", r"(?:midete|mide tu (?:nivel|acierto|comprension)|hazte (?:el|un|tu) examen|examinate|ponte a prueba"
                   r"|cuanto (?:aciertas|entiendes)|que nota (?:sacas|tienes)|como vas (?:en|con) (?:el|tu) examen)", {}),
    # --- IA externa (Groq): entrenarse con ella y preguntarle (antes que «aprende de…» de documentarse) ---
    ("entrenarse_ia", r"(?:aprende|aprendete|entrenate|entrena|estudia|practica|mejora)(?: algo| un poco)? (?:de|con)"
                      r" (?:la |una )?(?:ia|inteligencia artificial|groq)(?: .*)?", {}),
    ("preguntar_ia", r"(?:preguntale|pregunta|preguntarle|consulta|consultale)(?: a)? (?:la |una )?(?:ia|inteligencia artificial"
                     r"|groq)(?:,| sobre| acerca de| por)? (?P<pregunta>.+)", {}),
    # --- documentos: redactar, resumir, libros libres ---
    # correo: la dirección de alguien, mandar el borrador, buscar en tus correos
    ("correo_direccion", r"(?:busca(?:me)?|encuentra(?:me)?|dime|cual es|averigua|consigue(?:me)?|sabes)(?: cual es)?(?: el| la)?"
                         r" (?:correo|email|e-mail|mail|direccion de correo|direccion de email|correo electronico)(?: electronico)?"
                         r" (?:de|del|de la) (?P<quien>.+)", {}),
    ("correo_enviar", r"(?:mandal[ao]|envial[ao]|mandasel[ao]|enviasel[ao]|mandal[ao]s|manda(?:la|lo|sela)?|envia(?:la|lo|sela)?)"
                      r"(?: a| al correo| a la direccion| por correo a)? (?P<para>[\w.+-]+@[\w-]+(?:\.[\w-]+)+)", {}),
    ("correo_buscar", r"(?:busca(?:me)?|mira|revisa|encuentra(?:me)?) (?:en|entre) (?:mis|tus|los) (?:correos?|emails?|mails?)"
                      r"(?: (?:de|en|que me (?:mando|envio|llego de)) (?P<remitente>linkedin|infojobs|indeed|computrabajo|tecnoempleo|glassdoor))?"
                      r"(?: (?:el|la|los|las|un|una|algo|alguna|algun))?(?: (?:solicitud|oferta|correo|mensaje|email|anuncio|vacante)s?)?"
                      r"(?: de empleo| de trabajo)?(?: (?:de|del|de la|sobre|que hable de|que diga))? (?P<de>.+)", {}),
    # cartas (antes de documento_crear): «haz una solicitud de empleo a Excelia», «escríbeme una carta de presentación para X»
    ("carta_crear", r"(?:hazme|haz|crea|creame|redacta|redactame|escribe|escribeme|genera|generame|preparame|prepara|necesito)"
                    r"(?: una| un| la| mi)?(?: carta de)? (?P<tipo>solicitud(?: de (?:empleo|trabajo))?|presentacion|candidatura"
                    r"|carta(?: de (?:solicitud de )?(?:empleo|trabajo))?)(?: de (?:empleo|trabajo))?"
                    r"(?: (?:a|para|en|dirigida a|con destino a) (?P<empresa>.+?))?"
                    r"(?: (?:para|como) (?:el )?(?:puesto|cargo|plaza) de (?P<puesto>.+))?", {}),
    ("documento_crear", r"(?:hazme|haz|crea|creame|redacta|redactame|escribe|escribeme|genera|generame|preparame|prepara)"
                        r" (?:un|el|una) (?:documento|informe|word|pdf|apunte|apuntes|ficha)(?: en (?:pdf|word|docx))?"
                        r" (?:sobre|de|acerca de|del|de la) (?P<tema>.+?)(?: en (?P<formato>pdf|word|docx))?", {}),
    ("documento_resumir", r"(?:resume|resumeme|resumir|haz(?:me)? un resumen de|dame un resumen de|de que (?:va|trata))"
                          r" (?:el |este |ese |mi |la )?(?:documento|archivo|pdf|word|informe) (?P<ruta>.+)", {}),
    ("documento_resumir", r"(?:resume|resumeme|haz(?:me)? un resumen de|de que (?:va|trata)) (?P<ruta>\S+\.(?:pdf|docx|txt|md|epub|html?))", {}),
    ("libro_descargar", r"(?:busca(?:me)?|descarga(?:me)?|baja(?:me)?|bajate|consigue(?:me)?|encuentra(?:me)?|aprendete)"
                        r" (?:un|algun|el|otro) libro (?:libre |gratis |gratuito )?(?:de|sobre|acerca de|del) (?P<tema>.+)", {}),
    # --- documentarse en internet ---
    ("documentarse", r"(?:documentate|documentarte|informate|investiga|averigua|buscate informacion|busca(?:me)? informacion"
                     r"|busca info|investiga en internet|aprende|aprendete|estudia) (?:sobre|acerca de|de|del)"
                     r" (?:que es |que son |quien (?:es|fue|era) )?(?P<tema>.+)", {}),
    ("documentarse", r"(?:documentate|informate|investiga|averigua) (?P<tema>.+)", {}),
    ("documentarse", r"(?:(?:si no )?(?:lo )?sabes,? )?(?:buscalo|averigualo|investigalo|investiga|documentate|informate)"
                     r"(?: en internet| en la red| en (?:la )?wikipedia)?|busca(?:lo)? en (?:internet|la red) y aprendelo", {}),
    # --- tareas sin terminar (las de mi memoria) ---
    ("pendientes", r"(?:que|cuales) (?:tareas|cosas|trabajos)(?: tengo| hay| quedan| quedaron| se quedaron| dejaste| dejamos"
                   r"| tienes)? (?:pendientes|a medias|sin terminar|sin acabar)(?: de antes)?", {}),
    ("pendientes", r"(?:que|algo) (?:dejaste|dejamos|quedo|se quedo|ha quedado|quedaron|se quedaron) (?:a medias|sin terminar"
                   r"|sin acabar|pendientes?|colgad[oa])|en que (?:estabas|te quedaste|nos quedamos)", {}),
    ("pendientes", r"(?:muestrame|dime|ensename|lista|listame|leeme|revisa)?(?: las| mis| tus)? ?tareas(?: pendientes| sin terminar"
                   r"| a medias| en curso| sin acabar)?|(?:hay|tienes|tengo) (?:alguna |algo )?(?:tareas?|algo) (?:pendientes?"
                   r"|a medias|sin terminar|en curso)|que (?:ha )?quedado pendiente|que quedo pendiente", {}),
    # «cuáles son las tareas pendientes», «qué tareas tengo sin terminar» (antes respondía con un libro de GitHub)
    ("pendientes", r"(?:cuales|que|dime cuales|dime que) (?:son|hay|tengo|tienes|quedan|me quedan|te quedan)?\s*(?:las |mis |tus )?"
                   r"tareas(?: (?:tengo|tienes|hay|quedan|me quedan|te quedan))?(?: pendientes| sin terminar| a medias| sin acabar)?"
                   r"(?: hay| tengo| tienes| quedan)?", {}),
    ("pendientes", r"(?:las |mis |tus )?tareas (?:pendientes|sin terminar|a medias|sin acabar)", {}),
    # «realiza las tareas», «haz las tareas pendientes»: te enseño cuáles hay y te pregunto por cuál empiezo
    ("tarea_retomar", r"(?:realiza|haz|hazme|ejecuta|termina|acaba|completa|retoma|reanuda|continua con|sigue con|ponte con)"
                      r"(?: todas)?(?: las| mis| tus)? tareas(?: pendientes| sin terminar| a medias| sin acabar| que quedaron)?", {}),
    ("tarea_retomar", rf"(?:retoma|reanuda|continua|sigue con|termina|acaba|reintenta|vuelve a (?:intentar|hacer|empezar)"
                      rf"|haz|hazme|realiza|ejecuta|completa)(?: con)?"
                      rf" (?:la )?tarea(?: numero)? (?P<n>\d+|{_ORD}|ultima|uno|una|dos|tres|cuatro|cinco)", {}),
    ("tarea_retomar", rf"(?:retoma|retomala|reanuda|reanudala|reintenta|reintentala)(?: la| el)?(?: numero)?"
                      rf"(?: (?P<n>\d+|{_ORD}|ultima|uno|una|dos|tres|cuatro|cinco))?(?: tarea)?", {}),
    ("tarea_descartar", rf"(?:olvida|descarta|borra|quita|cancela|elimina|olvidate de)(?: la)? tarea(?: numero)?"
                        rf" (?P<n>\d+|{_ORD}|ultima|uno|una|dos|tres|cuatro|cinco)", {}),
    ("tarea_descartar", r"(?:olvida|descarta|borra|quita|cancela|elimina|limpia|olvidate de)(?: todas)?(?: las| mis| tus)? tareas"
                        r"(?: pendientes| a medias| sin terminar| sin acabar)?", {"n": "todas"}),
    ("tarea_descartar", rf"no (?:quiero )?(?:retomar|seguir con|terminar)(?:la)?(?: la)?(?: tarea)?(?: numero)?"
                        rf" (?P<n>\d+|{_ORD}|ultima|uno|una|dos|tres|cuatro|cinco)", {}),
    # --- correo: importancia y papelera ---
    ("correo_regla", rf"(?:los )?{_CORREO} (?:de|del|de la) (?P<quien>.+?) (?:no (?:son|seran|es) (?:importantes?|urgentes?)"
                     rf"|no (?:me )?importan|me dan igual|son (?:basura|spam|publicidad|propaganda|poco importantes?)"
                     rf"|no valen nada)", {"nivel": "poco"}),
    ("correo_regla", rf"(?:los )?{_CORREO} (?:de|del|de la) (?P<quien>.+?) (?:son|seran|es|siempre son) (?:muy )?(?:importantes?"
                     rf"|urgentes?|prioritarios?|prioridad)", {"nivel": "importante"}),
    ("correo_regla", rf"(?:los )?{_CORREO} (?:de|del|de la) (?P<quien>.+?) son normales", {"nivel": "normal"}),
    ("correo_regla", rf"marca (?:el |ese )?(?:{_CORREO} )?(?:numero )?(?P<n>{_UNO}) como (?:poco importante|no importante"
                     rf"|sin importancia|spam|basura|publicidad)", {"nivel": "poco"}),
    ("correo_regla", rf"marca (?:el |ese )?(?:{_CORREO} )?(?:numero )?(?P<n>{_UNO}) como (?:importante|urgente|prioritario)",
     {"nivel": "importante"}),
    ("correo_regla", rf"(?:el |ese )(?:{_CORREO} )?(?:numero )?(?P<n>{_UNO}) no es importante", {"nivel": "poco"}),
    ("correo_regla", rf"(?:el |ese )(?:{_CORREO} )?(?:numero )?(?P<n>{_UNO}) es (?:muy )?importante", {"nivel": "importante"}),
    ("correo_borrar", rf"{_BORRA}(?: todos)?(?: los| mis)? {_CORREO}(?: que son)? (?:poco importantes|sin importancia"
                      rf"|no importantes|que no (?:son importantes|importan|me importan)|basura|spam|publicitarios"
                      rf"|de (?:publicidad|propaganda|promociones))", {"nivel": "poco"}),
    ("correo_borrar", r"limpia (?:mi |la |el )?(?:bandeja(?: de entrada)?|correo|gmail|buzon)(?: de (?:basura|spam|publicidad"
                      r"|lo que no importa))?", {"nivel": "poco"}),
    ("correo_borrar", rf"{_BORRA}(?: el| los| ese| esos)? {_CORREO}(?: numeros?)? (?P<n>{_VARIOS})", {}),
    ("correo_borrar", rf"{_BORRA}(?: el| los)? (?P<n>{_VARIOS})(?: {_CORREO})?", {}),
    ("correo_borrar", rf"{_BORRA} (?:todos )?(?:esos|estos|los) {_CORREO}", {"n": "todos"}),
    ("correo_borrar", rf"{_BORRA}(?: el| ese)? (?P<n>ultimo) {_CORREO} (?:de|del|de la|que me (?:mando|envio|ha mandado"
                      rf"|ha enviado)) (?P<de>.+)", {}),
    ("correo_borrar", rf"{_BORRA}(?: el| ese)? {_CORREO} (?:de|del|de la|que me (?:mando|envio|ha mandado|ha enviado)) (?P<de>.+)",
     {"n": "ultimo"}),
    ("correo_borrar", rf"{_BORRA}(?: todos)?(?: los| mis)? {_CORREO} (?:de|del|de la|que me (?:mando|envio|llegaron de"
                      rf"|han llegado de|ha mandado)) (?P<de>.+)", {}),
    ("correo_importancia", rf"(?:clasifica|ordena|organiza|prioriza|separa|agrupa)(?:me)?(?: mis| los| el| mi)? (?:{_CORREO}"
                           rf"|correo|bandeja(?: de entrada)?|gmail)(?: (?:por|segun)(?: su)? (?:importancia|prioridad))?", {}),
    ("correo_importancia", rf"(?:que|cuales) {_CORREO} (?:tengo |hay |me han llegado )?(?:son )?(?:importantes|urgentes"
                           rf"|prioritarios)|(?:tengo|hay|me ha llegado|me llego) (?:algun|algo)(?: {_CORREO})? (?:importante"
                           rf"|urgente)(?: en (?:el|mi) correo)?|{_CORREO} importantes|lo (?:importante|urgente) del correo",
     {"nivel": "importante"}),
    ("correo_importancia", rf"(?:que|cuales) {_CORREO} (?:son )?(?:poco importantes|sin importancia|basura|puedo borrar)",
     {"nivel": "poco"}),
    # --- correo y calendario ---
    ("correo_configurar", r"(?:configura|conecta|anade|agrega|pon|vincula|enlaza) (?:mi |el |tu |la )?(?:correo|email|gmail"
                          r"|cuenta de (?:correo|google)|calendario|google calendar|agenda de google)", {}),
    ("correo_leer", r"(?:lee|leeme|abre|abreme|muestrame|ensename|dime que dice) (?:el |ese )?(?P<n>ultimo) (?:correo|email"
                    r"|e-?mail|mail|mensaje de correo)(?: (?:de|del) (?P<de>.+))?", {}),
    ("correo_leer", r"(?:lee|leeme|abre|abreme|muestrame|ensename|dime que dice) (?:el |ese )?(?:correo|email|e-?mail|mail)"
                    r"(?: numero)? (?P<n>\d+|primero|segundo|tercero|cuarto|quinto|ultimo)", {}),
    ("correo_leer", r"(?:lee|leeme|abre|abreme|muestrame|ensename|dime que dice) (?:el |ese )?(?:correo|email|e-?mail|mail)"
                    r" (?:de|del|que me mando|que me envio) (?P<de>.+)", {}),
    ("correo_leer", r"(?:leeme|lee) el (?P<n>\d+|primero|segundo|tercero|cuarto|quinto)", {}),
    ("correo_buscar", r"(?:busca(?:me)?|tengo|hay|encuentra|ensename|muestrame) (?:los |algun |algunos )?(?:correos?|emails?"
                      r"|e-?mails?|mails?)(?: nuevos?)? (?:de|del|sobre|acerca de|que hablen de) (?P<de>.+)", {}),
    ("correo_buscar", r"(?:que|cuales) (?:correos|emails|mails) (?:tengo|hay) de (?P<de>.+)|(?:me ha escrito|me escribio) (?P<de2>.+)", {}),
    ("correo_nuevos", r"(?:tengo|hay|me (?:han )?llegado|llegaron|algun|alguno|nuevos)? ?(?:correos?|emails?|e-?mails?|mails?)"
                      r"(?: nuevos?| sin leer)?(?: hoy)?", {}),
    ("correo_nuevos", r"(?:revisa|mira|chequea|checa|comprueba|abre|abreme|leeme|lee)(?: mi| el| los| mis)? (?:correo|correos|email"
                      r"|emails|mail|mails|bandeja(?: de entrada)?|gmail)(?: nuevos?)?", {}),
    ("correo_nuevos", r"(?:que|cuales) (?:correos|emails|mails) (?:tengo|hay|me (?:han )?llegado|me llegaron)(?: hoy)?"
                      r"|me (?:ha )?escrito alguien|alguien me (?:ha )?escrito|(?:ha llegado|llego) algo(?: al correo)?", {}),
    ("agenda", r"(?:cual es |cuando es |que es |dime )?(?:mi |el |la )?(?:proxim[oa]|siguiente) (?:evento|cita|reunion|compromiso)"
               r"|(?:cuando|a que hora) (?:es|tengo) (?:la |mi |el )?(?:proxim[oa] |siguiente )?(?:reunion|cita|evento)", {"cuando": "proximo"}),
    ("agenda", rf"(?:que (?:tengo|hay)|dime|muestrame|leeme|como (?:tengo|esta)|revisa|mira)? ?(?:en )?(?:el |mi |la )?"
               rf"(?:calendario|agenda|eventos|citas|reuniones)(?: (?:de|para))?(?: (?P<cuando>hoy|manana|pasado manana|esta semana"
               rf"|la (?:proxima )?semana(?: que viene)?|(?:el )?(?:{_DIAS})))?", {}),
    ("agenda", rf"que (?:tengo|hay|me toca)(?: en el calendario| en la agenda| que hacer)? (?:para )?(?P<cuando>hoy|manana"
               rf"|pasado manana|esta semana|la semana que viene|el (?:{_DIAS}))", {}),
    # --- código de muestra ---
    ("plantilla_codigo", r"(?:hazme|haz|escribeme|escribe|dame|ponme|pon|muestrame|ensename|creame|crea|genera"
                         r"|generame|quiero ver|como (?:se )?(?:hace|escribe|seria))(?: un| una| el| la)?"
                         r"(?: comando| codigo| programa| script| ejemplo(?: de)?)?(?: (?:de|del))?"
                         r" (?P<que>hola,? mundo|hello,? world|(?:bucle|ciclo|loop) (?:for|while)"
                         r"|condicional|if(?: else)?|funcion|clase|leer (?:datos|por teclado|un dato))"
                         r"(?: (?:en|con|usando|para|de) (?P<lenguajes>.+))?", {}),
    ("plantilla_codigo", r"(?P<que>hola,? mundo|hello,? world) (?:en|con) (?P<lenguajes>.+)", {}),
    ("modo_avion", r"(?:pon|ponme|activa|activame|enciende|entra en|mete(?:te)? en)(?: el)? modo avion", {"activar": "si"}),
    ("modo_avion", r"(?:quita|quitame|desactiva|apaga|sal del|salte del|salir del)(?: el)? modo avion", {"activar": "no"}),
    # --- videos cortos con SHORTS ---
    ("video_guion", r"(?:haz|hazme|crea|creame|prepara|preparame|genera|generame|escribe|escribeme|quiero) "
                    r"un (?:video|short|reel|tiktok)(?: corto)? (?:de|sobre|acerca de|explicando|que explique) (?P<tema>.+)",
     {}),
    ("video_nuevo", r"(?:nuevo|crea un|empieza un|abre un) guion(?: (?:de video|para un video|de short))?"
                    r"(?: (?:de|sobre|para|llamado) (?P<nombre>.+))?", {}),
    ("video_editar", r"(?:edita|abre|abreme|cambia|ensename|muestrame) (?:el |ese |este |mi )?guion"
                     r"(?: (?:de|del|del video) (?P<nombre>.+))?", {}),
    ("video_hacer", r"(?:haz|hazme|graba|grabame|renderiza|monta|montame|genera|produce|termina)"
                    r" (?:el|ese|este|mi) (?:video|short|reel)(?: (?:de|del|llamado|sobre) (?P<nombre>.+?))?"
                    r"(?: con (?P<voz>mi voz|tu voz|la tuya|la mia|tu voz rapida|voz rapida))?", {}),
    ("video_hacer", r"(?:hazlo|grabalo|montalo|renderizalo) con (?P<voz>mi voz|tu voz|la tuya|la mia|tu voz rapida"
                    r"|voz rapida)", {}),
    ("video_hacer", r"(?:renderiza|monta|graba|haz) (?:el )?(?P<nombre>short \d+)", {}),
    ("video_estado", r"(?:como (?:va|vas con|llevas) (?:el|mi|ese) (?:video|short)|cuanto (?:le )?falta (?:al|para el) "
                     r"(?:video|short)|estado del video|ya (?:esta|terminaste) el (?:video|short))", {}),
    ("video_cancelar", r"(?:cancela|para|deten|detén|aborta|olvida) (?:el |ese )?(?:video|short|render)", {}),
    ("video_lista", r"(?:que (?:videos|shorts|guiones) (?:tengo|hay|has hecho)|mis (?:videos|shorts|guiones)"
                    r"|lista (?:de )?(?:videos|shorts|guiones))", {}),
    ("video_abrir", r"(?:abre|abreme|ponme|pon|muestrame|ensename|reproduce|quiero ver) (?:el )?(?:ultimo )?"
                    r"(?:video|short)(?: (?:de|del|sobre) (?P<nombre>.+))?", {}),
    ("pronunciar", r"pronuncia (?P<palabra>.+?) como (?P<como>.+)", {}),
    ("shorts_carpeta", r"(?:mis shorts|el programa (?:de )?shorts|shorts) (?:esta|estan|vive|viven) en (?P<ruta>.+)", {}),
    # --- memoria por fechas: «qué hice ayer», «abre lo mismo que ayer» ---
    ("rehacer_dia", rf"(?:haz|repite|vuelve a hacer|hazme) (?:lo mismo que|lo que (?:hice|hiciste|hicimos)) "
                    rf"(?P<cuando>{CUANDO})", {}),
    ("rehacer_dia", rf"(?:abre|abreme|vuelve a abrir|recupera) (?:lo mismo|todo lo|lo) que (?P<verbo>abri|abriste|"
                    rf"tenia abierto|tenias abierto|teniamos abierto)(?: (?P<cuando>{CUANDO}))?", {}),
    ("historial", rf"(?:que (?:cosas )?(?P<verbo>hiciste|has hecho|hicimos|hice|abri|abriste|cerre|cerraste)"
                  rf"|historial|que paso)(?: (?P<cuando>{CUANDO}))?", {}),
    # --- dudas de la noche ---
    ("dudas", r"(?:repasemos|repasa|revisemos|revisa|veamos|vamos a ver|ensename|dime|cuales son) (?:tus |las |mis )?"
              r"dudas|que no (?:me )?entendiste(?: ayer| anoche| hoy)?|que (?:frases|cosas) no (?:me )?entendiste", {}),
    ("fecha", rf"hoy es (?:{_DIAS})(?: o (?:{_DIAS}))?|(?:es|estamos a) (?:{_DIAS}) hoy", {}),
    ("hora", r"(?:que hora es|que horas son|(?:dame|dime|me das|me dices|sabes|tienes) (?:la )?hora|la hora|hora)", {}),
    ("fecha", r"(?:que dia es(?: hoy)?|que fecha es(?: hoy)?|(?:a )?que (?:dia|fecha) estamos(?: hoy)?"
              r"|(?:dame|dime|me das|me dices) (?:la )?fecha(?: de hoy)?|fecha)", {}),
    ("ayuda", r"(?:dime |explicame )?(?:resumido|rapido|por encima|en corto|brevemente|en resumen)?,? ?"
              r"(?:en )?(?:que|como) (?:me )?(?:puedes|podrias|sabes|vas a) (?:ayudar(?:me)?|hacer|servir(?:me)?)"
              r"(?: (?:en|con|sobre|para|de) (?:la |el |lo |los |las |mi |mis )?(?P<tema>.+))?", {}),
    ("ayuda", r"(?:ayuda(?:me)?|(?:me )?(?:puedes|podrias) ayudar(?:me)?|que puedes hacer|que sabes hacer|para que sirves|que haces)"
              r"(?: (?:con|en|para|sobre|de) (?:la |el |lo |los |las |mi |mis )?(?P<tema>.+))?", {}),
    # --- biblioteca y estudio ---
    ("libros", r"(?:que libros tienes|que libros hay|que has leido|(?:lista de |listar |mis |los |tus )?libros"
               r"|(?:mi |la |tu )?biblioteca)", {}),
    ("libros_actualizar", r"(?:actualiza|revisa|sincroniza|escanea) (?:la |mi |tu )?biblioteca"
                          r"|(?:lee|indexa) (?:los )?libros nuevos", {}),
    ("libros_actualizar", r"(?:revisa|mira|comprueba) si hay libros nuevos", {}),
    # --- código ---
    ("ir_al_error", rf"(?:llevame|ve|vamos|abre(?:me)?) (?:al|el) error (?:numero )?(?P<n>{NUM})", {}),
    ("ir_al_error", r"(?:llevame|ve|vamos) al (?:primer )?error|abre(?:me)? (?:el )?(?:primer )?error"
                    r"|(?:llevame|ve) a la linea del error|abrelo en el editor|muestrame el error en el editor", {}),
    ("carpeta_trabajo", r"(?:trabajo|estoy trabajando|estamos trabajando|trabajemos|estoy|cambia(?:te)?|vete|muevete)"
                        r" (?:en|a) (?:la carpeta )?(?P<ruta>(?:/|~).+)", {}),
    ("carpeta_trabajo", r"(?:mi carpeta de trabajo es|trabaja en la carpeta|trabajemos en la carpeta) (?P<ruta>.+)", {}),
    ("revisar_codigo", r"(?:revisa|revisame|analiza|comprueba|chequea|checa|corrige|corrigeme|depura|valida)"
                       r" (?:mi |el |este |tu )?(?:codigo|programa|script)", {}),
    ("revisar_codigo", r"revisa(?:lo|la)(?: otra vez| de nuevo)?", {"ruta": "este"}),
    ("revisar_codigo", r"por que no (?:me )?(?:funciona|compila|corre|arranca)(?: esto| eso| mi codigo| el codigo"
                       r"| mi programa| el programa)?", {"ruta": "este"}),
    ("revisar_codigo", r"(?:revisa|revisame|analiza|comprueba|chequea|checa|corrige|corrigeme|depura|valida)"
                       r" (?P<ruta>.+)", {}),
    ("revisar_codigo", r"(?:hay|tiene|ves) (?:algun |algunos )?errore?s? en (?P<ruta>.+)"
                       r"|(?:que|donde) (?:esta mal|falla|esta el error) (?:en )?(?P<ruta2>.+)"
                       r"|por que no (?:funciona|compila|corre) (?P<ruta3>.+)", {}),
    ("libro_anadir", r"(?:anade|agrega|incorpora|estudia|aprende(?:te)?|leete) (?:el |este |mi )?"
                     r"(?:libro|documento|pdf|epub|manual|archivo) (?P<ruta>.+)", {}),
    ("libro_prioridad", r"(?:prefiere|prioriza|da prioridad a|confia mas en|fiate mas de) (?:el )?libro (?P<titulo>.+)",
     {"prioridad": 1.5}),
    ("libro_prioridad", r"(?:no prefieras|quita la prioridad a|trata normal) (?:el )?libro (?P<titulo>.+)",
     {"prioridad": 1.0}),
    ("libro_quitar", r"(?:olvida|quita|saca|elimina|borra) (?:el )?libro (?P<titulo>.+?)(?: de la biblioteca)?", {}),
    ("leer_libro", r"(?:lee|leeme|empieza a leer) el libro (?P<titulo>.+)", {}),
    ("abrir_libro", r"(?:abrelo|abre (?:el|ese|este) libro|llevame al libro|abre la pagina|abre el pasaje)", {}),
    ("abrir_libro", r"abre el libro (?P<titulo>.+)", {}),
    ("abrir", r"(?:entra|metete|ve|vete|llevame) (?:en|a|al) (?:la carpeta )?(?P<objetivo>.+)", {}),
    ("libros_tema", r"que libros (?:hablan|tratan|tocan|explican) (?:de|sobre|acerca de) (?P<tema>.+)", {}),
    ("libros_buscar", r"(?:busca|buscar|consulta|mira) en (?:mis |los |tus )?libros(?: (?:sobre|de|acerca de|por|que))? (?P<pregunta>.+)", {}),
    ("libros_buscar", r"que (?:dicen|dice) (?:mis |los |tus )?libros (?:sobre|de|acerca de) (?P<pregunta>.+)", {}),
    ("resumir", r"(?:resume|resumeme|resumen del?|haz(?:me)? un resumen(?: del?| sobre)?|dame un resumen(?: del?| sobre)?)"
                r"(?: (?P<que>.+))?", {}),
    ("resumir", r"(?:resumelo|resumen|de que trata (?P<que>.+))", {}),
    ("leer", r"(?:leelo|leemelo|lee(?:me)? (?:el pasaje|todo|el pasaje completo|completo|entero)"
             r"|muestramelo(?: completo)?|muestrame el pasaje|pasaje completo|ensename el pasaje)", {}),
    ("seguir_leyendo", r"(?:sigue leyendo|continua leyendo|sigue|continua|lee (?:lo )?siguiente"
                       r"|siguiente pagina|pasa la pagina|y luego que)", {}),
    ("mas", r"(?:mas|otro|otra|siguiente|la siguiente|el siguiente|dame otro|dame otra|otra pregunta"
            r"|otro pasaje|y que mas|algo mas)", {}),
    ("examen", r"(?:preguntame|hazme (?:una )?preguntas?|examiname|ponme a prueba|repasemos|vamos a repasar"
               r"|quiero repasar|quiero estudiar|estudiemos|vamos a estudiar|tomame la leccion)"
               r"(?: (?:sobre|de|acerca de) (?P<tema>.+))?", {}),
    ("examen_rendirse", r"(?:no se|no lo se|me rindo|dime la respuesta|cual era|ni idea|paso)", {}),
    ("progreso", r"(?:como voy|mi progreso|cuanto he aprendido|como va (?:mi|el) repaso|como llevo el repaso)", {}),
    # --- programación ---
    ("proyectos_ruta", r"(?:mis proyectos (?:estan|viven|van|los guardo) en|guarda (?:los|mis) proyectos en) (?P<ruta>.+)", {}),
    ("editor_ajuste", r"(?:mi editor es|usa como editor|abre el codigo con|quiero programar con) (?P<editor>.+)", {}),
    ("crear_proyecto", r"(?:crea|crear|creame|haz|hazme|empieza|inicia) (?:un |el )?(?:nuevo )?proyecto"
                       r"(?: (?:de|en) (?P<lenguaje>python|c\+\+|c mas mas|c sharp|c#|csharp|c))?"
                       r"(?: (?:llamado|que se llame|con el nombre|con nombre))? (?P<nombre>.+)", {}),
    ("abrir_proyecto", r"(?:abre|abrir|trabajemos en|vamos a trabajar en) (?:el |mi )?proyecto (?P<nombre>.+)", {}),
    ("proyectos", r"(?:que proyectos tengo|mis proyectos|lista (?:de )?proyectos|proyectos)", {}),
    ("estado", r"(?:como esta (?:el sistema|la pc|el pc|la maquina|el equipo)|estado del sistema"
               r"|cuanta (?:bateria|memoria|ram)(?: .*)?|cuanto (?:disco|espacio)(?: .*)?)", {}),
    ("volumen", rf"(?:sube|aumenta) (?:el )?volumen(?: (?:en |un )?(?P<n>{NUM}){_PCT})?", {"modo": "subir"}),
    ("volumen", rf"(?:baja|reduce) (?:el )?volumen(?: (?:en |un )?(?P<n>{NUM}){_PCT})?", {"modo": "bajar"}),
    ("volumen", rf"(?:pon )?(?:el )?volumen (?:a|al|en)(?: el)? (?P<n>{NUM}){_PCT}", {"modo": "fijar"}),
    ("volumen", r"(?:quita el silencio|activa el sonido)", {"modo": "sonar"}),
    ("volumen", r"(?:silencia|mutea|quita el sonido|pon (?:el )?(?:volumen|sonido|audio) en silencio"
                r"|silencia (?:el )?(?:volumen|sonido|audio|equipo|la pc))", {"modo": "silenciar"}),
    ("volumen", r"(?:subele|subelo|mas volumen|mas alto|sube(?:le|lo)?(?: un poco| un poquito)?(?: al| el| a la)? (?:sonido|volumen|audio|musica))", {"modo": "subir"}),
    ("volumen", r"no (?:se )?(?:oye|oigo|escucho|se escucha)(?: nada| bien| casi nada)?", {"modo": "subir"}),
    ("volumen", r"(?:esta|suena|se oye) (?:muy |demasiado |super )?(?:fuerte|alto)(?: la musica| el sonido| eso)?"
                r"|(?:la musica|el sonido|el volumen) (?:esta|suena) (?:muy |demasiado )?(?:fuerte|alto)", {"modo": "bajar"}),
    ("volumen", r"(?:bajale|bajalo|menos volumen|mas bajo|baja(?:le|lo)?(?: un poco| un poquito)?(?: al| el| a la)? (?:sonido|volumen|audio|musica))", {"modo": "bajar"}),
    ("abrir", r"(?:abre|abrir|abreme|abre algo|inicia|lanza|ejecuta)", {}),
    ("abrir_resultado", rf"abre (?:el |la )?(?:resultado )?(?:numero )?(?P<n>\d+|{_ORD})", {}),
    ("abrir_resultado", r"(?:abre(?:me)? )?(?:la|el|los) (?:de|en|del|version en|version de|que esta en) (?:formato )?(?P<n>pdf|word|docx|odt)", {}),
    ("abrir", r"(?:abre|abrir|inicia|lanza|ejecuta) (?P<objetivo>.+)", {}),
    ("cerrar", r"(?:cierralo|cierrala|quitalo|cierra(?:lo|la)? (?:eso|ese|esa|ya)|cierra lo que abriste"
               r"|cierra el ultimo|cierra)", {}),
    ("cerrar", r"(?:cierra|cerrar|mata) (?:el programa |la aplicacion )?(?P<programa>.+)", {}),
    ("cerrar", r"(?:quita(?:me)?|saca(?:me)?) (?:el |la )?(?P<programa>(?!eso\b|esto\b|la prioridad\b)\S+)"
               r" de (?:delante|la pantalla|en medio|encima)", {}),
    ("buscar", r"(?:busca|buscar|encuentra) (?:el archivo |la carpeta |archivo |carpeta )?(?P<nombre>.+)", {}),
    ("buscar", r"(?:no se )?donde (?:esta|estan|guarde|deje|puse|meti|tengo) (?:el archivo |la carpeta )?(?P<nombre>.+)", {}),
    ("buscar", r"no (?:encuentro|doy con|se donde esta) (?:el archivo |la carpeta )?(?P<nombre>.+)", {}),
    ("buscar", r"(?:busca|buscar|buscame|encuentra|busca un archivo)", {}),
    ("recordatorio", r"(?:recuerdame|avisame|ponme una alarma|pon una alarma)(?: algo)?", {}),
    ("recordatorio", r"(?:ponme|pon|crea|creame|anade|haz|hazme|programa|programame) (?:un|una|otro|otra) "
                     r"(?:recordatorio|alarma|aviso)(?: .*)?", {}),
    ("recordar", r"(?:recuerda|anota|apunta|guarda)(?: algo| esto| una cosa| un dato)?", {}),
    ("definir", r"(?:yo )?(?:quiero|quisiera|me gustaria|necesito|ayudame a) (?:aprender|saber|entender|conocer)(?: (?:mas|un poco))?"
                r" (?:sobre|de|acerca de|que es|que son|como funciona|como funcionan|lo que es|lo que son) (?P<tema>.+)", {}),
    ("definir", r"(?:explicame|explica|define)(?: algo)?", {}),
    ("crear_proyecto", r"(?:crea|crear|creame|haz|hazme|empieza|inicia) (?:un |el )?(?:nuevo )?proyecto"
                       r"(?: (?:de|en) (?P<lenguaje>python|c\+\+|c mas mas|c sharp|c#|csharp|c))?", {}),
    ("papelera_vaciar", r"(?:vacia|limpia|borra|vaciar|limpiar|elimina) (?:toda )?(?:la |mi )?papelera"
                        r"|(?:borra|elimina) (?:todo )?lo (?:de|que hay en) la papelera", {}),
    ("papelera", r"(?:tira|manda|echa) (?:el archivo |la carpeta )?(?P<ruta>.+?) a la (?:basura|papelera)", {}),
    ("papelera", r"(?:borra|elimina|manda a la papelera|mueve a la papelera|tira a la papelera|tira a la basura"
                 r"|echa a la basura) "
                 r"(?:el archivo |la carpeta )?(?P<ruta>.+)", {}),
    ("recordatorios", r"(?:que recordatorios (?:tengo|hay)|recordatorios|mis recordatorios"
                      r"|que tengo (?:para |que hacer )?(?:hoy|manana)|tengo (?:algun )?recordatorios?(?: hoy)?)", {}),
    ("recordatorio", r"recuerdame (?P<resto>.+)", {}),
    ("recordar", r"(?:recuerda|anota|apunta|guarda|acuerdate de|toma nota de|no olvides|no te olvides de"
                 r"|ten en cuenta) que (?P<hecho>.+)", {}),
    ("consultar", r"(?:dime |cuentame )?que (?:sabes|recuerdas|te conte|te dije|tienes apuntado|me dijiste)"
                  r" (?:de|del|sobre|acerca de|de la|del tema) (?P<tema>.+)", {}),
    ("pendientes", r"(?:que hay pendiente|pendientes|que tienes pendiente|que esta pendiente|que tengo pendiente)", {}),
    ("aprobar", rf"(?:aprueba|apruebo|aprobar|aprobado)(?: el| la)?(?: pendiente)?(?: numero)?(?: (?P<n>{NUM}))?", {}),
    ("rechazar", rf"(?:rechaza|rechazo|rechazar|descarta)(?: el| la)?(?: pendiente)?(?: numero)?(?: (?P<n>{NUM}))?", {}),
    # --- seguir la conversación ---
    ("repetir", r"(?:repite(?:lo|me)?(?: eso)?|repitemelo|que dijiste|no te (?:oi|escuche|entendi)(?: bien)?|como dijiste"
                r"|perdona que|(?:dilo|dimelo|dime eso) (?:otra vez|de nuevo|again)|vuelve a decir(?:lo|melo))", {}),
    ("rehacer", r"(?:otra vez|de nuevo|hazlo (?:otra vez|de nuevo)|vuelve a hacerlo|repite la orden)", {}),
    ("ejemplo", r"(?:aris,? )?(?:dime|dame|ponme|muestrame|ensename|escribeme|hazme|pasame|quiero) (?P<n>\d+|dos|tres|cuatro"
                r"|cinco|un par de|unos|algunos|un|una) ejemplos? (?:de|sobre|con) (?P<tema>.+)", {}),
    ("archivo_codigo", r"(?:hazme|haz|crea|creame|genera|generame|ponlo|ponmelo|guardalo|guardamelo|metelo|mete eso|pasalo"
                       r"|pasamelo)(?: en)? (?:un |el |una )?(?:archivo|fichero)(?: \.?(?P<ext>py|php|js|txt|sh))?"
                       r"(?: (?:con|de) (?:eso|esos ejemplos|ese ejemplo|ese codigo|los ejemplos|el codigo|ellos))?", {}),
    ("ejemplo", r"(?:dame|ponme|muestrame|ensename|hay|tienes|pon) (?:un |algun |algunos |unos )?ejemplos?"
                r"(?: (?:de|sobre|con) (?P<tema>.+))?|(?:un |algun )?ejemplos?(?: (?:de|sobre) (?P<tema2>.+))?"
                r"|como (?:seria|se ve|queda) en codigo", {}),
    ("seguimiento", r"y (?:en|para|con|usando|desde) (?P<x>.+)", {"modo": "contexto"}),
    ("seguimiento", r"y (?:de|del|sobre|acerca de|que tal|que hay de|que me dices de|que pasa con|si es|si son)"
                    r" (?P<x>.+)", {"modo": "sujeto"}),
    ("seguimiento", r"(?P<x>(?:y )?(?:por que|para que (?:sirve|se usa|sirven)|como (?:se usa|funciona|se hace)"
                    r"|cuando (?:se usa|lo uso)|que ventajas tiene|y eso))", {"modo": "pregunta"}),
    ("seguimiento", r"y (?P<x>.+)", {"modo": "sujeto"}),
    ("habilidades", r"(?:que te he ensenado|habilidades|que habilidades tienes)", {}),
    ("olvidar", r"olvida (?:la habilidad |el comando )?(?P<frase>.+)", {}),
    # --- saber general: Wikipedia sin conexión ---
    ("wikipedia", r"(?:busca(?:me)? |mira |consulta |que dice |dime )?(?:en )?(?:la )?wikipedia(?: (?:sobre|de|acerca de|"
                  r"que es|quien (?:es|fue|era)|por))? (?P<tema>.+)", {}),
    ("wikipedia", r"(?P<tema>.+?) (?:en|segun) (?:la )?wikipedia", {}),
    ("wikipedia", r"(?:quien|quienes) (?:es|era|fue|son|eran|fueron) (?P<tema>.+)", {}),
    ("wikipedia", r"(?:donde (?:queda|se encuentra|esta situad[oa])|cual es la capital de|cuantos habitantes tiene"
                  r"|cuando (?:nacio|murio|vivio|ocurrio|empezo|termino|se fundo|se invento|se creo)|de que murio"
                  r"|que paso en|en que ano (?:nacio|murio|empezo|termino|se fundo)) (?P<tema>.+)", {}),
    # Preguntas sobre conceptos: al final, para no tapar órdenes como «qué hora es».
    ("definir", r"(?:que es|que son|que significa|que significan|que quiere decir|define|definicion de|"
                r"que hace|que hacen|explicame|explica|hablame (?:de|sobre)) (?:un |una |el |la |los |las |lo |"
                r"la funcion |el metodo |el modulo |el comando )?(?P<tema>.+)", {}),
    # --- mapa de conceptos ---
    ("concepto_tipos", r"(?:que|cuales) (?:tipos|clases) de (?P<b>.+?)(?: hay| existen| conoces| tienes)?", {}),
    ("concepto_tipos", r"cuales son los tipos de (?P<b>.+)", {}),
    ("concepto_tipos", rf"(?:dime|dame|nombrame|lista|enumera|cuentame) (?:los |unos |algunos )?(?:(?:{NUM}) )?tipos de (?P<b>.+)", {}),
    ("concepto_relacion", r"(?:que )?relacion (?:hay |existe |tienen |guardan )?entre (?P<a>.+?) y (?P<b>.+)", {}),
    ("concepto_relacion", r"que tienen que ver (?P<a>.+?) (?:y|con) (?P<b>.+)", {}),
    ("concepto_relacion", r"(?:en )?que se parecen (?P<a>.+?) y (?P<b>.+)", {}),
    ("concepto_relacion", r"como se relacionan (?P<a>.+?) y (?P<b>.+)", {}),
    ("concepto_mapa", r"(?:mapa|relaciones|conexiones) (?:de|del) (?:concepto )?(?P<a>.+)", {}),
    ("concepto_mapa", r"con que (?:se relaciona|tiene que ver) (?P<a>.+)", {}),
    ("concepto_es", r"(?:es|son) (?:un |una |el |la |los |las )?(?P<a>.+?) (?:un |una |unos |unas )"
                    r"(?:tipo de |clase de |especie de )?(?P<b>.+)", {}),
    ("concepto_es", r"(?:un |una |el |la |los |las )?(?P<a>[\w+#.\- ]+?) (?:es|son) (?:un |una |unos |unas )"
                    r"(?:tipo de |clase de |especie de )?(?P<b>.+)", {}),
    ("libros_buscar", r"(?P<pregunta>(?:como|para que sirven?|por que|cual es la diferencia entre|cuales son|"
                      r"cual es|diferencia entre|en que se diferencia|cuando (?:uso|se usa|debo usar|usar)|"
                      r"donde se usa|se puede|puedo) .+)", {}),
]
PATRONES = [(i, re.compile(rf"^(?:{p})$", re.I), f) for i, p, f in _PATRONES]

# Frases de ejemplo para el clasificador: otras formas de pedir lo mismo.
EJEMPLOS = {
    "saludo": ["hola", "buenos dias", "hola aris"],
    "hora": ["que hora es", "que horas son", "me dices la hora", "tienes hora", "dime que hora es"],
    "fecha": ["que dia es hoy", "a que fecha estamos", "que dia estamos", "dime la fecha de hoy"],
    "ayuda": ["que puedes hacer", "en que me puedes ayudar", "que comandos tienes", "ayudame"],
    "estado": ["como esta el sistema", "cuanta bateria queda", "cuanta memoria ram hay libre",
               "cuanto espacio queda en el disco", "como va la pc", "estado del equipo"],
    "abrir": ["abre firefox", "abre la terminal", "inicia el navegador", "quiero abrir un programa"],
    "cerrar": ["cierra firefox", "cierra el programa", "mata el proceso"],
    "buscar": ["busca el archivo informe", "donde esta mi documento", "encuentra la carpeta fotos"],
    "papelera": ["borra el archivo viejo", "elimina ese documento", "manda eso a la papelera"],
    "recordatorio": ["recuerdame llamar en diez minutos", "avisame a las cinco", "ponme una alarma"],
    "recordatorios": ["que recordatorios tengo", "que tengo que hacer", "mis recordatorios"],
    "archivo_codigo": ["hazme un archivo con esos ejemplos", "guardalo en un archivo", "ponlo en un archivo py"],
    "fuentes": ["de donde lo sacaste", "cual es la fuente", "dime las fuentes", "de que libro sale eso"],
    "conversacion": ["de que estabamos hablando", "que te dije antes", "que hablamos ayer",
                     "te acuerdas de lo que te dije", "de que hablamos esta manana", "que te pregunte hace un rato"],
    "perfil_preguntar": ["cual es mi color favorito", "donde vivo", "que me gusta", "como se llama mi perro",
                         "te acuerdas de mi cumpleanos", "que sabes de mi"],
    "perfil_decir": ["mi color favorito es el azul", "vivo en madrid", "me gusta el cafe", "mi perro se llama toby",
                     "trabajo en motorflash", "mis hermanos son dos"],
    "recordar": ["recuerda que mi coche es rojo", "anota que la clave esta en la libreta"],
    "consultar": ["que sabes sobre mi coche", "que recuerdas de la reunion"],
    "pendientes": ["que hay pendiente", "que esta esperando mi aprobacion", "tienes algo pendiente"],
    "historial": ["que hiciste hoy", "que has hecho", "muestrame el historial"],
    "libros": ["que libros tienes", "que has leido", "muestrame tus libros", "que hay en la biblioteca"],
    "libros_actualizar": ["actualiza la biblioteca", "lee los libros nuevos", "revisa si hay libros nuevos"],
    "libros_buscar": ["busca en mis libros como", "que dicen mis libros de", "como se hace en python"],
    "definir": ["que es una variable", "que significa recursion", "explicame que es un commit"],
    "resumir": ["resume el capitulo", "hazme un resumen", "de que trata el libro"],
    "leer": ["leelo entero", "lee el pasaje", "muestrame todo el pasaje"],
    "seguir_leyendo": ["sigue leyendo", "continua leyendo", "lee lo que sigue"],
    "mas": ["dame otro", "otro pasaje", "y que mas"],
    "examen": ["preguntame algo", "ponme a prueba", "quiero repasar git", "hazme preguntas de python"],
    "progreso": ["como voy con el repaso", "cuanto he aprendido", "como llevo el estudio"],
    "proyectos": ["que proyectos tengo", "muestrame mis proyectos", "lista mis proyectos"],
    "crear_proyecto": ["crea un proyecto nuevo", "quiero empezar un proyecto", "nuevo proyecto de python"],
    "abrir_proyecto": ["abre el proyecto", "vamos a trabajar en el proyecto"],
    "habilidades": ["que te he ensenado", "que habilidades tienes", "que comandos te ensene"],
    # --- la forma de hablar del usuario ---
    "callar": ["callate", "callate ya", "silencio", "basta", "para de hablar", "ya callate aris",
               "no hables mas", "cierra la boca", "deja de hablar", "detente"],
    "papelera_vaciar": ["vacia la papelera", "borra la papelera", "limpia la papelera",
                        "elimina todo lo de la papelera"],
}
EJEMPLOS["hora"] += ["dame la hora", "q hora es", "me das la hora", "sabes la hora", "hora porfa"]
EJEMPLOS["fecha"] += ["dame la fecha", "q dia es", "que dia es mañana no hoy", "a cuanto estamos"]
EJEMPLOS["ayuda"] += ["ayudame con mi codigo", "en que me puedes ayudar en programacion",
                      "dime resumido en que me ayudas", "para que sirves", "que sabes hacer tu"]
EJEMPLOS["abrir"] += ["abreme el navegador", "me abres vscode", "puedes abrir la terminal",
                      "entra en descargas", "quiero que abras firefox", "pon el vscode"]
EJEMPLOS["cerrar"] += ["cierralo", "cierra eso", "quita eso de la pantalla", "cierra el vscode ya",
                       "ya no quiero el navegador", "quita el spotify", "fuera el navegador", "termina el programa"]
EJEMPLOS["abrir"] += ["necesito el navegador", "usa firefox", "dame el editor", "necesito firefox", "pon spotify"]
EJEMPLOS["estado"] += ["como esta la pc", "como anda la maquina", "la pc va lenta", "cuanta ram me queda",
                       "q tal el sistema"]
EJEMPLOS["volumen/subir"] = ["sube el volumen", "mas volumen", "subele", "ponlo mas alto", "ponlo mas fuerte",
                            "no se oye nada", "no oigo nada", "subele al volumen"]
EJEMPLOS["volumen/bajar"] = ["baja el volumen", "bajale", "bajale un poco", "mas bajito", "esta muy alto",
                            "me molesta el ruido"]
EJEMPLOS["volumen/silenciar"] = ["silencia el sonido", "quita el sonido", "mutea", "sin sonido"]
EJEMPLOS["buscar"] += ["buscame el archivo", "donde deje el archivo", "no encuentro mi documento"]
EJEMPLOS["recordatorio"] += ["avisame en media hora", "recuerdame mañana", "no me dejes olvidar"]
EJEMPLOS["revisar_codigo"] = ["revisa mi codigo", "hay errores en mi codigo", "que falla en mi programa",
                             "corrige mi archivo", "mira si mi codigo esta bien", "por que no funciona mi programa"]
EJEMPLOS["ir_al_error"] = ["llevame al error", "abre el error en el editor", "donde esta el fallo"]
EJEMPLOS["dudas"] = ["que no entendiste", "repasemos tus dudas", "que frases no me entendiste",
                     "revisemos lo que no entendiste"]
EJEMPLOS["wikipedia"] = ["busca en wikipedia", "que dice la wikipedia"]
EJEMPLOS["proyectos"] += ["en que proyectos ando", "mis proyectos de programacion"]
EJEMPLOS["examen"] += ["vamos a estudiar", "hazme un examen", "examiname de python", "quiero practicar",
                       "tienes algo para que estudie", "quiero aprender algo"]
EJEMPLOS["pendientes"] += ["lo que tengo que aprobar", "que me falta por aprobar"]
EJEMPLOS["historial"] += ["que cosas has hecho", "que hice ayer", "que abri esta manana", "que hicimos el lunes"]
EJEMPLOS["video_guion"] = ["haz un video sobre las tuplas", "quiero un short de git", "prepara un reel de python"]
EJEMPLOS["video_hacer"] = ["haz el video", "graba el video", "renderiza el short", "monta el video ya"]
EJEMPLOS["video_estado"] = ["como va el video", "cuanto le falta al video", "ya esta el video"]
EJEMPLOS["video_lista"] = ["que videos tengo", "mis shorts", "que guiones tengo"]
EJEMPLOS["video_abrir"] = ["abre el video", "quiero ver el video", "ponme el ultimo short"]
EJEMPLOS["rehacer_dia"] = ["haz lo mismo que ayer", "abre lo que tenia abierto ayer", "repite lo de ayer",
                           "recupera lo que abri ayer"]
# «intención/valor»: la etiqueta lleva fijo el parámetro que dice PARAMETRO_FIJO.
PARAMETRO_FIJO = {"charla": "tipo", "apagar": "modo", "volumen": "modo", "musica": "modo", "brillo": "modo", "cronometro": "modo"}
EJEMPLOS["charla/estado"] = ["como estas", "como te encuentras", "que tal estas", "como te va", "todo bien",
                            "como te encuentras hoy", "que tal te va"]
EJEMPLOS["charla/gracias"] = ["gracias", "te lo agradezco", "muchas gracias por todo", "eres muy amable",
                             "gracias crack", "muy amable"]
EJEMPLOS["charla/adios"] = ["me voy a dormir", "hasta luego", "nos vemos manana", "me tengo que ir", "chau",
                           "me voy a acostar"]
EJEMPLOS["charla/quien"] = ["quien eres", "que eres tu", "como te llamas", "eres una persona"]
# Quién soy, código de muestra y más formas reales de pedir las cosas
EJEMPLOS["nombre"] = ["me llamo pedro", "mi nombre es ana", "me llamo luis, recuerdalo"]
EJEMPLOS["trato"] = ["llamame jefe", "quiero que me llames señor", "tratame de usted"]
EJEMPLOS["quien_soy"] = ["como me llamo", "sabes mi nombre", "quien soy yo", "te acuerdas de mi nombre"]
EJEMPLOS["plantilla_codigo"] = ["hazme un hola mundo", "escribeme un bucle for en c", "dame el codigo de una funcion",
                                "como se escribe un if en php", "muestrame una clase en java",
                                "hazme un programa que diga hola mundo"]
EJEMPLOS["modo_avion"] = ["pon el modo avion", "activa el modo avion", "modo avion"]
EJEMPLOS["abrir"] += ["quiero entrar a internet", "abre internet", "quiero ver algo en el navegador"]
EJEMPLOS["fecha"] += ["hoy que dia es", "estamos a que dia", "que dia cae hoy"]
EJEMPLOS["volumen/subir"] += ["casi no se oye", "sube eso", "ponlo mas duro que no oigo"]
EJEMPLOS["volumen/bajar"] += ["suena muy fuerte", "baja eso que molesta", "ponlo mas bajito"]
EJEMPLOS["volumen/silenciar"] += ["silencia el equipo", "quitale el sonido a la pc"]
EJEMPLOS["buscar"] += ["no se donde puse el archivo", "donde meti la foto", "localiza mi documento"]
EJEMPLOS["recordar"] += ["toma nota", "apunta esto", "no olvides que mañana hay reunion"]
EJEMPLOS["consultar"] += ["que te dije del coche", "que tienes apuntado sobre mi examen"]
EJEMPLOS["recordatorios"] += ["que tengo hoy", "tengo algo para mañana"]
EJEMPLOS["revisar_codigo"] += ["no me compila", "mi programa no corre", "por que falla mi codigo"]
EJEMPLOS["papelera"] += ["tira esto a la basura", "deshazte de ese archivo"]
EJEMPLOS["cerrar"] += ["quita firefox de la pantalla", "apaga el spotify"]
EJEMPLOS["correo_nuevos"] = ["tengo correos nuevos", "revisa mi correo", "me llego algun email", "hay mensajes en el gmail",
                             "mira la bandeja de entrada"]
EJEMPLOS["correo_leer"] = ["leeme el ultimo correo", "lee el correo de juan", "que dice el ultimo email"]
EJEMPLOS["correo_buscar"] = ["busca correos de la universidad", "tengo emails del banco"]
EJEMPLOS["traducir"] = ["como se dice ventana en ingles", "traduce though", "que significa stuff en ingles",
                         "traduceme perro al ingles", "como se traduce window"]
EJEMPLOS["diccionario_aprender"] = ["aprende ingles con el diccionario", "estudia el diccionario", "aprende idiomas"]
EJEMPLOS["examinarse"] = ["midete", "hazte el examen", "examinate", "que nota sacas en tu examen"]
EJEMPLOS["pagina_crear"] = ["hazme una pagina web de una panaderia", "crea una landing para mi taller",
                            "programame una web para un fotografo con galeria", "maquetame una pagina de un gimnasio"]
EJEMPLOS["pagina_entrenar"] = ["entrenate en html", "practica css con la profesora", "aprende a hacer paginas web"]
EJEMPLOS["pagina_progreso"] = ["como vas con html", "que tal vas con las paginas web", "tus notas de css"]
EJEMPLOS["observar_codigo"] = ["mira como programo", "activa el modo aprendizaje", "aprende mirando lo que escribo"]
EJEMPLOS["observar_claude"] = ["mira lo que hace claude", "aprende de claude", "observa como trabaja claude"]
EJEMPLOS["claude_lecciones"] = ["que aprendiste de claude", "que te enseño claude", "como hizo claude lo de los lectores"]
EJEMPLOS["entrenarse_ia"] = ["aprende de la ia", "entrenate con la inteligencia artificial", "practica con groq",
                             "mejora con la ia"]
EJEMPLOS["preguntar_ia"] = ["preguntale a la ia que es docker", "consulta a la inteligencia artificial como hago un join",
                            "pregunta a groq por las tuplas"]
EJEMPLOS["correo_direccion"] = ["busca el correo de excelia", "cual es el email de la empresa acme"]
EJEMPLOS["correo_enviar"] = ["mandala a rrhh@empresa.com", "enviasela a juan@ejemplo.es"]
EJEMPLOS["carta_crear"] = ["haz una solicitud de empleo a excelia", "escribeme una carta de presentacion para google",
                           "redacta una solicitud de trabajo para mercadona para el puesto de cajero",
                           "hazme una carta de solicitud de empleo para la empresa acme"]
EJEMPLOS["documento_crear"] = ["hazme un documento sobre las tuplas", "redacta un informe de git", "creame un pdf sobre python",
                               "escribe un word sobre las listas", "prepara unos apuntes de sql"]
EJEMPLOS["documento_resumir"] = ["resume el documento informe.docx", "de que trata el pdf manual.pdf",
                                 "hazme un resumen del archivo notas.txt"]
EJEMPLOS["libro_descargar"] = ["busca un libro de python", "descargame un libro sobre git", "bajate un libro libre de sql",
                               "consigue un libro de javascript"]
EJEMPLOS["documentarse"] = ["documentate sobre los agujeros negros", "informate de la revolucion francesa",
                             "averigua quien fue nikola tesla", "buscalo en internet", "si no lo sabes investigalo"]
EJEMPLOS["correo_importancia"] = ["clasifica mis correos", "ordena el correo por importancia", "que correos son importantes",
                                  "tengo algun correo importante", "separa lo importante del correo"]
EJEMPLOS["correo_regla"] = ["los correos del banco son importantes", "los correos de amazon no me importan",
                            "marca el correo 2 como importante", "los emails de la tienda son publicidad"]
EJEMPLOS["correo_borrar"] = ["borra el correo 2", "elimina los correos de publicidad", "borra los emails de amazon",
                             "manda ese correo a la papelera", "limpia mi bandeja de entrada", "borra el 1 y el 3"]
EJEMPLOS["pendientes"] += ["que quedo pendiente", "que tareas quedaron a medias", "que dejaste sin terminar",
                           "en que nos quedamos", "hay alguna tarea sin terminar"]
EJEMPLOS["tarea_retomar"] = ["retoma la tarea 1", "reintenta la tarea 2", "reanuda la ultima tarea", "vuelve a intentar la tarea 1"]
EJEMPLOS["tarea_descartar"] = ["descarta la tarea 1", "olvida la tarea 2", "borra todas las tareas", "no quiero retomar la tarea 1"]
EJEMPLOS["agenda"] = ["que tengo hoy en el calendario", "mi agenda de mañana", "cual es mi proxima reunion",
                      "que eventos tengo esta semana"]
EJEMPLOS["temporizador"] = ["pon un temporizador de cinco minutos", "temporizador de media hora", "activa una cuenta atras"]
EJEMPLOS["cronometro/empezar"] = ["pon el cronometro", "empieza a cronometrar"]
EJEMPLOS["cronometro/parar"] = ["para el cronometro", "deten el cronometro"]
EJEMPLOS["recordatorio_borrar"] = ["borra ese recordatorio", "quita la alarma de mañana", "cancela el aviso de las cinco"]
EJEMPLOS["calcular"] = ["cuanto es siete por ocho", "calcula la raiz cuadrada de 144", "cuanto da 1500 entre 3", "haz la cuenta"]
EJEMPLOS["convertir"] = ["cuantos metros son tres pies", "pasa 20 grados a fahrenheit", "cuantos euros son 50 dolares"]
EJEMPLOS["nota"] = ["apunta en mis notas llamar al casero", "añade pan a la lista de la compra"]
EJEMPLOS["notas_leer"] = ["que tengo en mis notas", "leeme la lista de la compra"]
EJEMPLOS["captura"] = ["haz una captura", "sacame un pantallazo", "guarda una foto de la pantalla"]
EJEMPLOS["brillo/subir"] = ["sube el brillo", "pon mas brillo que no veo", "la pantalla esta muy oscura"]
EJEMPLOS["brillo/bajar"] = ["baja el brillo", "la pantalla brilla demasiado"]
EJEMPLOS["musica/pausar"] = ["pausa la musica", "para la cancion", "pausa spotify"]
EJEMPLOS["musica/siguiente"] = ["siguiente cancion", "pasa de cancion", "salta esta cancion"]
EJEMPLOS["musica/que"] = ["que cancion es esta", "como se llama lo que suena"]
EJEMPLOS["buscar_web"] = ["busca en internet como instalar node", "googlea el precio del portatil", "busca videos de gatos en youtube"]
EJEMPLOS["abrir_web"] = ["abre youtube", "entra en github", "abre gmail en el navegador"]
EJEMPLOS["clima"] = ["que tiempo hace", "va a llover mañana", "cuantos grados hace", "el tiempo de esta semana"]
EJEMPLOS["git_commit"] = ["haz commit", "guarda los cambios en git", "commitea lo que hice"]
EJEMPLOS["git_push"] = ["sube los cambios a github", "haz push"]
EJEMPLOS["git_estado"] = ["que cambie hoy", "hay cambios sin guardar en el proyecto", "estado del repositorio"]
EJEMPLOS["proyecto_info"] = ["de que va el proyecto", "explicame este proyecto", "que hace mi repositorio"]
EJEMPLOS["codigo_definicion"] = ["donde se define la funcion conectar", "en que archivo esta la clase jugador"]
EJEMPLOS["codigo_buscar"] = ["busca login en el proyecto", "donde uso la variable puntos en el codigo"]
EJEMPLOS["comando"] = ["como uso el comando tar", "ejemplos del comando find", "que hace el comando chmod"]
EJEMPLOS["algoritmo"] = ["hazme un quicksort en c", "como se programa la busqueda binaria", "dame el algoritmo de dijkstra"]
EJEMPLOS["chiste"] = ["cuentame un chiste", "dime algo gracioso", "hazme reir"]
EJEMPLOS["entrenarse"] = ["entrenate", "ponte a entrenar"]
EJEMPLOS["como_pedir"] = ["como te pido que me leas algo", "que te digo para que apagues la musica",
                          "que orden uso para que busques un archivo"]
# Seguir la conversación
EJEMPLOS["repetir"] = ["repite", "que dijiste", "no te oi", "repitelo", "como dijiste"]
EJEMPLOS["ejemplo"] = ["dame un ejemplo", "ponme un ejemplo", "como seria en codigo", "muestrame un ejemplo"]


def _palabras_de(fuente):
    return re.findall(r"[a-z]{2,}", fuente)


registrar_vocabulario(w for _, p, _f in _PATRONES for w in _palabras_de(p))
registrar_vocabulario(w for frases in EJEMPLOS.values() for f in frases for w in _palabras_de(plano(f)))


def interpretar(texto):
    """Gramática: devuelve (intención, parámetros) o None. `texto` debe venir de limpiar()."""
    p = plano(texto)
    for intencion, patron, fijos in PATRONES:
        m = patron.match(p)
        if m:
            params = dict(fijos)
            for nombre, valor in m.groupdict().items():
                if valor is not None:
                    params[nombre] = texto[m.start(nombre):m.end(nombre)].strip()
            return intencion, params
    return None


def _vector(texto):
    t = f"  {plano(texto).lower()}  "
    return Counter(t[i:i + 3] for i in range(len(t) - 2))


class Clasificador:
    """Vecino más cercano. Sin modelo de sentido: TF-IDF de trigramas de caracteres (tolera
    plurales, conjugaciones y erratas). Con él, además, el significado de la frase: entiende
    formas de pedir algo que nunca ha visto. Se mezclan porque el sentido solo confunde
    órdenes opuestas («abre firefox» y «cierra firefox» se parecen mucho en significado)."""

    PESO_SENTIDO = 0.65

    def __init__(self, sentido=None):
        self.sentido = sentido
        self._idf = {}
        self._ejemplos = []      # (etiqueta, vector normalizado)
        self._matriz = None      # vectores de sentido de los ejemplos, en el mismo orden

    @property
    def con_sentido(self):
        return self._matriz is not None

    def entrenar(self, pares):
        """pares: iterable de (frase, etiqueta)."""
        pares = list(pares)
        crudos = [(etq, _vector(frase)) for frase, etq in pares]
        df = Counter()
        for _, v in crudos:
            df.update(v.keys())
        n = len(crudos)
        self._idf = {g: math.log((1 + n) / (1 + c)) + 1 for g, c in df.items()}
        self._ejemplos = [(etq, self._normalizar(v)) for etq, v in crudos]
        self._matriz = None
        if self.sentido and pares:
            try:
                self._matriz = self.sentido.frases([plano(f).lower() for f, _ in pares])
            except Exception:
                self._matriz = None

    def _normalizar(self, v):
        w = {g: c * self._idf.get(g, 0.0) for g, c in v.items()}
        norma = math.sqrt(sum(x * x for x in w.values())) or 1.0
        return {g: x / norma for g, x in w.items() if x}

    def puntuaciones(self, texto):
        """{etiqueta: mejor similitud entre 0 y 1}."""
        v = self._normalizar(_vector(texto))
        letras = [sum(x * e.get(g, 0.0) for g, x in v.items()) for _, e in self._ejemplos]
        self._q = None
        if self._matriz is not None:
            q = self._q = self.sentido.vector(plano(texto).lower())
            sentidos = self._matriz @ q
            p = self.PESO_SENTIDO
            sims = [p * max(0.0, float(s)) + (1 - p) * l for s, l in zip(sentidos, letras)]
        else:
            sims = letras
        mejores = {}
        for (etq, _), s in zip(self._ejemplos, sims):
            if s > mejores.get(etq, 0.0):
                mejores[etq] = s
        return mejores

    def clasificar(self, texto):
        """Devuelve (etiqueta, similitud entre 0 y 1) del ejemplo más parecido."""
        p = self.puntuaciones(texto)
        if not p:
            return None, 0.0
        etq = max(p, key=p.get)
        return etq, p[etq]

EJEMPLOS["apagar/sesion"] = ["cierra sesion", "cierra mi sesion que me voy", "aris cierra la sesion"]
EJEMPLOS["apagar/apagar"] = ["apaga la pc", "apaga el equipo que me voy a dormir", "voy a apagar la pc"]
EJEMPLOS["apagar/reiniciar"] = ["reinicia la pc", "reinicia el ordenador"]
EJEMPLOS["crear_archivo"] = ["crea un archivo llamado notas.txt en el escritorio", "creame index.php en mi proyecto",
                             "haz un archivo nuevo prueba.py en descargas"]
EJEMPLOS["pantalla_completa"] = ["ponlo en pantalla completa", "pon la ventana en pantalla completa", "maximizalo"]
EJEMPLOS["documento_leer"] = ["leemelo", "leeme el documento en voz alta", "lee el pdf en voz alta"]
EJEMPLOS["biblioteca_copiar"] = ["copiatelo a tu biblioteca", "guarda ese documento en tu biblioteca", "copialo"]
EJEMPLOS["claude_abrir"] = ["abre una terminal con una sesion de claude", "abreme claude code", "lanza claude en la consola",
                            "abre una consola con claude en el proyecto aris"]
EJEMPLOS["consola_ejecutar"] = ["abre la consola y ejecuta ls -la", "ejecuta git status", "corre npm install en la terminal",
                                "pon en la consola htop"]
