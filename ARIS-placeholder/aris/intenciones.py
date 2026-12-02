"""Comprensión de órdenes: gramática de patrones y, si falla, un clasificador por similitud."""
import math
import re
from collections import Counter

from .texto import NUM, plano, registrar_vocabulario

ORDINALES = {"primero": 1, "primera": 1, "segundo": 2, "segunda": 2, "tercero": 3,
             "tercera": 3, "cuarto": 4, "cuarta": 4, "quinto": 5, "quinta": 5}
_ORD = "|".join(ORDINALES)
_PCT = r"(?: por ciento| porciento| ?%)?"

# (intención, patrón sobre el texto sin acentos, parámetros fijos). El orden importa.
_PATRONES = [
    ("ensenar", r"cuando (?:yo )?(?:te )?diga (?P<frase>.+?) (?:haz|ejecuta|significa) (?P<pasos>.+)", {}),
    ("ensenar", r"(?:si|cuando) (?:yo )?(?:te )?(?:digo|diga|escribo|escriba|pongo|ponga|pido|pida) "
                r"(?P<frase>.+?),? (?:es que|significa|quiere decir|equivale a|haz|ejecuta|es) (?P<pasos>.+)", {}),
    ("corregir", r"eso (?:significa|era|quiere decir) (?P<comando>.+)", {}),
    ("corregir", r"(?:no,? )?(?:lo que )?(?:quise|queria|quiero) decir (?:es |era )?(?P<comando>.+)", {}),
    # Callarse: lo primero tras enseñar, para que corte la voz al momento.
    ("callar", r"(?:\w+ ){0,2}(?:callate|calla|callese|silencio|basta|detente|stop|shh+|para ya|"
               r"cierra la boca|(?:para|deja) de hablar|no hables(?: mas)?|ya esta bien|suficiente)(?: \w+){0,3}", {}),
    ("callar", r"para(?: aris)?", {}),
    ("confirmar", r"(?:si|claro|exacto|correcto|eso|eso es|asi es|si eso|afirmativo|sip|aja|dale|vale|ok|okey)"
                  r"(?: (?:aris|eso|si|lo mismo|era eso|apréndelo|aprendelo))?", {}),
    ("negar", r"(?:no|nop|nada|para nada|no era eso|eso no|olvidalo|dejalo)", {}),
    ("saludo", r"(?:hola|buenos dias|buenas tardes|buenas noches|buenas)(?: aris)?", {}),
    ("charla", r"(?:como estas|que tal(?: estas)?|como te va|como andas|como vas)", {"tipo": "estado"}),
    ("charla", r"(?:(?:muchas )?gracias|te lo agradezco|(?:genial|perfecto|vale|ok) gracias)", {"tipo": "gracias"}),
    ("charla", r"(?:quien eres|como te llamas|que eres|presentate)", {"tipo": "quien"}),
    ("charla", r"(?:adios|hasta luego|hasta manana|nos vemos|me voy)", {"tipo": "adios"}),
    ("charla", r"(?:muy bien|bien hecho|buen trabajo|eres genial|excelente|perfecto)", {"tipo": "elogio"}),
    ("charla", r"(?:estas ahi|sigues ahi|me (?:oyes|escuchas)|estas despierta|despierta|aris)", {"tipo": "presente"}),
    ("charla", r"(?:no (?:me )?entiendes(?: nada)?|no me haces caso|que tonta|eres tonta|no sirves(?: para nada)?)",
     {"tipo": "frustracion"}),
    # --- dudas de la noche ---
    ("dudas", r"(?:repasemos|repasa|revisemos|revisa|veamos|vamos a ver|ensename|dime|cuales son) (?:tus |las |mis )?"
              r"dudas|que no (?:me )?entendiste(?: ayer| anoche| hoy)?|que (?:frases|cosas) no (?:me )?entendiste", {}),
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
    ("resumir", r"(?:resume|resumeme|resumen de|haz(?:me)? un resumen de|dame un resumen de)(?: (?P<que>.+))?", {}),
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
    ("volumen", r"(?:subele|subelo|mas volumen|mas alto|sube(?:le)? (?:el )?sonido)", {"modo": "subir"}),
    ("volumen", r"(?:bajale|bajalo|menos volumen|mas bajo|baja(?:le)? (?:el )?sonido)", {"modo": "bajar"}),
    ("abrir", r"(?:abre|abrir|abreme|abre algo|inicia|lanza|ejecuta)", {}),
    ("abrir_resultado", rf"abre (?:el |la )?(?:resultado )?(?:numero )?(?P<n>\d+|{_ORD})", {}),
    ("abrir", r"(?:abre|abrir|inicia|lanza|ejecuta) (?P<objetivo>.+)", {}),
    ("cerrar", r"(?:cierralo|cierrala|quitalo|cierra(?:lo|la)? (?:eso|ese|esa|ya)|cierra lo que abriste"
               r"|cierra el ultimo|cierra)", {}),
    ("cerrar", r"(?:cierra|cerrar|mata) (?:el programa |la aplicacion )?(?P<programa>.+)", {}),
    ("buscar", r"(?:busca|buscar|encuentra) (?:el archivo |la carpeta |archivo |carpeta )?(?P<nombre>.+)", {}),
    ("buscar", r"donde esta (?:el archivo |la carpeta )?(?P<nombre>.+)", {}),
    ("buscar", r"(?:busca|buscar|buscame|encuentra|busca un archivo)", {}),
    ("recordatorio", r"(?:recuerdame|avisame|ponme una alarma|pon una alarma)(?: algo)?", {}),
    ("recordar", r"(?:recuerda|anota|apunta|guarda)(?: algo| esto| una cosa| un dato)?", {}),
    ("definir", r"(?:explicame|explica|define)(?: algo)?", {}),
    ("crear_proyecto", r"(?:crea|crear|creame|haz|hazme|empieza|inicia) (?:un |el )?(?:nuevo )?proyecto"
                       r"(?: (?:de|en) (?P<lenguaje>python|c\+\+|c mas mas|c sharp|c#|csharp|c))?", {}),
    ("papelera_vaciar", r"(?:vacia|limpia|borra|vaciar|limpiar|elimina) (?:toda )?(?:la |mi )?papelera"
                        r"|(?:borra|elimina) (?:todo )?lo (?:de|que hay en) la papelera", {}),
    ("papelera", r"(?:borra|elimina|manda a la papelera|mueve a la papelera|tira a la papelera) "
                 r"(?:el archivo |la carpeta )?(?P<ruta>.+)", {}),
    ("recordatorios", r"(?:que recordatorios (?:tengo|hay)|recordatorios|mis recordatorios)", {}),
    ("recordatorio", r"recuerdame (?P<resto>.+)", {}),
    ("recordar", r"(?:recuerda|anota|apunta|guarda) que (?P<hecho>.+)", {}),
    ("consultar", r"que (?:sabes|recuerdas) (?:de|del|sobre|acerca de) (?P<tema>.+)", {}),
    ("pendientes", r"(?:que hay pendiente|pendientes|que tienes pendiente|que esta pendiente|que tengo pendiente)", {}),
    ("aprobar", rf"(?:aprueba|apruebo|aprobar|aprobado)(?: el| la)?(?: pendiente)?(?: numero)?(?: (?P<n>{NUM}))?", {}),
    ("rechazar", rf"(?:rechaza|rechazo|rechazar|descarta)(?: el| la)?(?: pendiente)?(?: numero)?(?: (?P<n>{NUM}))?", {}),
    # --- seguir la conversación ---
    ("repetir", r"(?:repite(?:lo|me)?(?: eso)?|que dijiste|no te (?:oi|escuche|entendi bien)|como dijiste|perdona que)", {}),
    ("rehacer", r"(?:otra vez|de nuevo|hazlo (?:otra vez|de nuevo)|vuelve a hacerlo|repite la orden)", {}),
    ("ejemplo", r"(?:dame|ponme|muestrame|ensename|hay|tienes|pon) (?:un |algun |algunos |unos )?ejemplos?"
                r"(?: (?:de|sobre|con) (?P<tema>.+))?|(?:un |algun )?ejemplos?(?: (?:de|sobre) (?P<tema2>.+))?"
                r"|como (?:seria|se ve|queda) en codigo", {}),
    ("seguimiento", r"y (?:en|para|con|usando|desde) (?P<x>.+)", {"modo": "contexto"}),
    ("seguimiento", r"y (?:de|del|sobre|acerca de|que tal|que hay de|que me dices de|que pasa con|si es|si son)"
                    r" (?P<x>.+)", {"modo": "sujeto"}),
    ("seguimiento", r"(?P<x>(?:y )?(?:por que|para que (?:sirve|se usa|sirven)|como (?:se usa|funciona|se hace)"
                    r"|cuando (?:se usa|lo uso)|que ventajas tiene|y eso))", {"modo": "pregunta"}),
    ("seguimiento", r"y (?P<x>.+)", {"modo": "sujeto"}),
    ("historial", r"(?:que hiciste(?: hoy)?|historial|que has hecho(?: hoy)?)", {}),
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
    ("concepto_tipos", r"(?:dime|nombrame|lista|enumera) (?:los |unos |algunos )?tipos de (?P<b>.+)", {}),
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
EJEMPLOS["historial"] += ["que cosas has hecho"]
# «intención/valor»: la etiqueta lleva fijo el parámetro que dice PARAMETRO_FIJO.
PARAMETRO_FIJO = {"charla": "tipo", "volumen": "modo"}
EJEMPLOS["charla/estado"] = ["como estas", "como te encuentras", "que tal estas", "como te va", "todo bien"]
EJEMPLOS["charla/gracias"] = ["gracias", "te lo agradezco", "muchas gracias por todo", "eres muy amable"]
EJEMPLOS["charla/adios"] = ["me voy a dormir", "hasta luego", "nos vemos manana", "me tengo que ir"]
EJEMPLOS["charla/quien"] = ["quien eres", "que eres tu", "como te llamas", "eres una persona"]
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
        if self._matriz is not None:
            q = self.sentido.vector(plano(texto).lower())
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
