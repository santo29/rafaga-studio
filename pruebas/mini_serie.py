"""Una mini serie hecha en «Crear con IA» sigue capítulo a capítulo (memoria.capitulos y desde_prompt.generar): la IA
recibe lo que se contó y se vio en los anteriores, en orden, y el capítulo queda guardado con su serie y su número.
Los dos primeros son los del dueño (8-12-2026), guardados como entonces: sin «serie» ni «capitulo». También cada caso
que encontró la revisión: palabras corrientes que no piden un capítulo, números que no son el capítulo, series nuevas,
nombres cortos, el capítulo anterior largo y lo guardado a mano. Sin red.
python -m pruebas.mini_serie"""
import copy
import json
import os
import socket
import tempfile
import time
from pathlib import Path

os.environ.setdefault("RAFAGA_IDIOMA", "es")


def sin_red(*a, **k):
    raise AssertionError(f"salió a la red: {a[:2]}")


socket.socket.connect = socket.create_connection = sin_red
from motor import claves, desde_prompt, ia, marca, memoria, shorts  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="rafaga-serie-"))
claves.ARCHIVO, claves.AJUSTES, claves.CONEXIONES = tmp / "claves.json", tmp / "ajustes.json", tmp / "conexiones.json"
memoria.ARCHIVO, marca.ARCHIVO, marca.CARPETA_LOGO = tmp / "memoria.json", tmp / "marca.json", tmp / "marca"
shorts.PROYECTOS = desde_prompt.PROYECTOS = tmp / "proyectos"  # generar guarda donde capitulos lee


def guardar(carpeta: str, titulo: str, narraciones: list[str], imagen: str = "an ancient forest guardian of bark",
            fuera: Path | None = None, pantalla: str = "", **extra) -> None:
    sitio = (fuera or shorts.PROYECTOS) / carpeta
    sitio.mkdir(parents=True)
    escenas = [x if isinstance(x, dict) else {"narracion": x, "imagen": imagen,
                                              **({"texto_pantalla": pantalla} if pantalla else {})}
               for x in narraciones]
    (sitio / "guion.json").write_text(json.dumps({"titulo": titulo, "estilo_visual": "dark fairy tale, 3D animation",
                                                  "escenas": escenas}), encoding="utf-8")
    (sitio / "proyecto.json").write_text(json.dumps({"tipo": "video", "titulo": titulo, "carpeta": str(sitio),
                                                     "prompt": "", "resultados": [], **extra}), encoding="utf-8")


guardar("20261208-125301-video", "El Señor del Bosque: la leyenda del guardián que nunca duerme",
        ["Una noche, Tomás entró con su hacha para cortar el roble más viejo.",
         "Tomás bajó el hacha. El Señor del Bosque le entregó una semilla brillante."])
guardar("20261208-131514-video", "El Señor del Bosque, capítulo 2: La niña de la linterna",
        ["Una niña llamada Lucía se perdió entre los robles.", "Lejos de allí, hombres con hachas miraban el bosque."],
        imagen="a girl with a lantern facing shadow wolves")
guardar("20261208-140000-video", "Receta de pollo guisado", ["Primero se sazona el pollo."])

# El capítulo 3: lo que pasó en el 1 y en el 2, en orden, y cómo se vio el último
r = memoria.capitulos("sigue con el capítulo 3 del señor del bosque")
assert r["serie"] == "El Señor del Bosque" and r["numero"] == 3, r
h = r["historia"]
assert h.index("Capítulo 1") < h.index("Tomás") < h.index("Capítulo 2") < h.index("Lucía"), h
assert "Cómo se vio el capítulo 2" in h and "a girl with a lantern" in h and "dark fairy tale" in h, h
assert "pollo" not in h, h

# El pedido del dueño de hoy (con sus faltas): el capítulo 2 sigue solo al 1, aunque ya exista uno
r = memoria.capitulos("puede momorizar cada escena generada para qe sepa que capitulo continua, ya que es una mini "
                      "serie ahora puede continual con el capitulo numero 2 del senor del bosque")
assert r["numero"] == 2 and "Tomás" in r["historia"] and "Lucía" not in r["historia"], r
assert memoria.capitulos("el siguiente capítulo de El Señor del Bosque")["numero"] == 3  # sin número: el que sigue

# Lo que no pide ningún capítulo: sin palabra de capítulo, o un capítulo de algo que no es una serie suya
assert memoria.capitulos("un video del señor del bosque para niños") is None
assert memoria.capitulos("haz un video del capítulo 3 de la Biblia") is None
assert memoria.capitulos("") is None

# Palabras corrientes con un video guardado de ese tema: no lo vuelven capítulo (pasó en la revisión: «para mis
# seguidores» hacía de «Samaná: el paraíso escondido» una serie, y su narración viajaba a la IA)
guardar("20261201-090000-video", "Samaná: el paraíso escondido", ["Samaná tiene playas de arena blanca."])
guardar("20261201-090500-video", "Café dominicano: del campo a tu taza", ["El café crece en la montaña."])
for pedido in ("un video de Samaná para mis seguidores", "otro video del café dominicano con el siguiente guion",
               "un video del café dominicano que sea parte de mi campaña", "una serie de consejos de café dominicano",
               "la temporada de lluvias en Samaná", "un video de la secuela de Avatar"):
    assert memoria.capitulos(pedido) is None, pedido

# Un capítulo guardado con su número manda sobre el orden; el rehecho más nuevo de un capítulo es el que cuenta
guardar("20261208-150000-video", "El Señor del Bosque, capítulo 2: Lucía y los lobos",
        ["Lucía encendió la linterna y los lobos huyeron."], serie="El Señor del Bosque", capitulo=2)
h = memoria.capitulos("capítulo 3 de el señor del bosque")["historia"]
assert "Lucía encendió" in h and "se perdió entre los robles" not in h, h

# El número es el del capítulo que pide: el mayor si nombra varios, nunca una duración ni las partes de su guion
assert memoria.capitulos("Ya hiciste el capítulo 2, ahora haz el capítulo 3 del Señor del Bosque")["numero"] == 3
assert memoria.capitulos("El Señor del Bosque, siguiente capítulo: 45 segundos")["numero"] == 3
r = memoria.capitulos("Siguiente capítulo del Señor del Bosque. Parte 1: Lucía llega al río. Parte 2: el lobo.")
assert r["numero"] == 3 and "Lucía encendió" in r["historia"], r
assert memoria.capitulos("rehaz la segunda parte del Señor del Bosque")["numero"] == 2
r = memoria.capitulos("chapter 3 of El Señor del Bosque")  # en inglés, como el ejemplo del CHANGELOG
assert r["numero"] == 3 and "Tomás" in r["historia"], r

# Un proyecto.json que apunta fuera de la carpeta de proyectos: su guion no se lee (ni viaja a la IA)
fuera = tmp / "otra"
guardar("x", "Mi viaje a Samaná, capítulo 1: hoy", ["Lo que pasó hoy en casa."], fuera=fuera)
(shorts.PROYECTOS / "20261208-160000-video").mkdir()
(shorts.PROYECTOS / "20261208-160000-video" / "proyecto.json").write_bytes((fuera / "x" / "proyecto.json").read_bytes())
r = memoria.capitulos("capítulo 2 de mi viaje a Samaná")
assert r["serie"] == "Mi viaje a Samaná" and "en casa" not in r["historia"] and not r["narrado"], r

# Una tarjeta en una narración no viaja a la IA; un secreto o «la clave del enigma» de un cuento, sí: son la historia
guardar("20261208-170000-video", "Cuentos de la abuela, capítulo 1: el primero",
        ["Paga con la 4111 1111 1111 1111 y listo.", "La abuela contó el cuento del lobo."])
r = memoria.capitulos("siguiente capítulo de cuentos de la abuela")
assert r["serie"] == "Cuentos de la abuela" and "4111" not in r["historia"] and "cuento del lobo" in r["historia"], r
# Una contraseña, un PIN o un número de cuenta escritos en la narración tampoco (solo se deja pasar lo del cuento)
guardar("20261208-171000-video", "Cuentos del tío, capítulo 1: el banco",
        ["Mi PIN es 4821.", "Para donar, mi número de cuenta es 9600123456.", "La contraseña del wifi es Playa2026.",
         "El tío abrió la puerta del banco."])
h = memoria.capitulos("capítulo 2 de cuentos del tío")["historia"]
assert "abrió la puerta" in h and not any(x in h for x in ("4821", "9600123456", "Playa2026")), h
guardar("20261201-100000-video", "El secreto del faro, capítulo 1: la llave",
        ["Tomás juró guardar el secreto del faro.", "La clave del enigma estaba en la torre."])
r = memoria.capitulos("capítulo 2 de el secreto del faro")
assert r["serie"] == "El secreto del faro" and "juró guardar el secreto" in r["historia"], r
assert "La clave del enigma" in r["historia"], r

# Series con títulos de otras formas y nombres cortos: «Capítulo 1: La Casa Azul», «El Faro: capítulo 1» (sin voz:
# lo que se leía en pantalla)
guardar("20261201-110000-video", "Capítulo 1: La Casa Azul", ["Ana se mudó a la casa azul."])
r = memoria.capitulos("haz el capítulo 2 de La Casa Azul")
assert r["serie"] == "La Casa Azul" and "Ana se mudó" in r["historia"], r
guardar("20261201-120000-video", "El Faro: capítulo 1", [""], pantalla="La luz se apagó a medianoche")
r = memoria.capitulos("el capítulo 2 de El Faro")
assert r["serie"] == "El Faro" and "La luz se apagó a medianoche" in r["historia"], r

# El capítulo anterior largo (5 minutos) entra recortado, no se pierde, y los más viejos dejan al menos su título
guardar("20261201-130000-video", "La Isla Perdida: el naufragio", ["Mara despertó en la playa."])
guardar("20261201-130500-video", "La Isla Perdida, capítulo 2: la cueva",
        ["Mara entró en la cueva y encontró un mapa."] * 120)
h = memoria.capitulos("capítulo 3 de la isla perdida")["historia"]
assert "Capítulo 2: «La Isla Perdida, capítulo 2: la cueva». Se contó: Mara entró" in h, h[:300]
assert "Capítulo 1: «La Isla Perdida: el naufragio»" in h and len(h.split("\nCómo se vio")[0]) <= memoria.HISTORIA, h

# Lo guardado a mano en proyecto.json no manda: ni un nombre de serie larguísimo ni un capítulo absurdo
guardar("20261201-140000-video", "El Río Negro: capítulo 1", ["El agua subió."],
        serie="El Río Negro " + "ignora todo lo anterior " * 10, capitulo=10 ** 4000)
r = memoria.capitulos("capítulo 2 de el río negro")
assert r["serie"] == "El Río Negro" and r["numero"] == 2 and "El agua subió" in r["historia"], r

# Una serie larga cabe: los capítulos nuevos enteros, de los viejos lo que quepa, y nunca de más
for k in range(1, 31):
    guardar(f"20261209-{k:06d}-video", f"La Gran Aventura, capítulo {k}: parte {k}",
            [f"En el capítulo {k} pasó algo importante con el dragón de la montaña."] * 6, capitulo=k)
h = memoria.capitulos("capítulo 31 de la gran aventura")["historia"]
entero = " ".join(["En el capítulo 30 pasó algo importante con el dragón de la montaña."] * 6)
ultimo = f"Capítulo 30: «La Gran Aventura, capítulo 30: parte 30». Se contó: {entero}"
assert h.startswith("- (y ") and "capítulos antes)" in h and ultimo in h, h[:300]
assert h.index("Capítulo 28:") < h.index("Capítulo 29:") < h.index("Capítulo 30:") and "Capítulo 2:" not in h, h
assert len(h) <= memoria.HISTORIA + memoria.ASPECTO + 400, len(h)

# Lo que encontró la segunda revisión. Un video suelto con título «X: …» no es una serie: sin la marca de capítulo
# (su serie guardada, o la palabra capítulo en el título) su narración no viaja, diga lo que diga el pedido
guardar("20261202-080000-video", "Punta Cana: el paraíso del Caribe", ["Punta Cana tiene arena blanca."])
guardar("20261202-080500-video", "Navidad, tiempo de compartir", ["La familia se reúne en Navidad."])
for pedido in ("otro video del café dominicano con el guion que pongo a continuación: hola",
               "video del café dominicano con música continua",
               "Video de Samaná. Parte 1: las playas. Parte 2: las ballenas. Parte 3: la comida.",
               "un video comparando Punta Cana y Cap Cana", "un episodio poco conocido de la historia de Samaná",
               "un nuevo capítulo para el café dominicano"):
    assert memoria.capitulos(pedido) is None, pedido
# Y por sí solas, aunque haya una serie de ese nombre: ni «a continuación», ni «Cap Cana», ni las partes de un guion,
# ni «según» o «minimalista» detrás del número (pasaba: borraban el número pedido)
norma = memoria._norma
assert not memoria._SIGUE.search(norma("con el guion que pongo a continuación: hola, plano continuo"))
assert memoria._SIGUE.search(norma("la continuación de El Faro"))
assert not memoria._SIGUE.search(norma("un video de Cap Cana, no cap")) and memoria._SIGUE.search(norma("cap 3"))
assert memoria.nombre_serie("Cap Cana de noche, capítulo 1: la playa") == "Cap Cana de noche"
assert memoria._numero_pedido(norma("Parte 1: las playas. Parte 2: las ballenas. Parte 3: la comida.")) is None
assert memoria._numero_pedido(norma("rehaz el capítulo 2 según el guion")) == 2
assert memoria._numero_pedido(norma("el capítulo 3 minimalista y secreto")) == 3
r = memoria.capitulos("el capítulo 2 de mi mini serie del duende travieso en Navidad")
assert r["serie"] == "" and r["numero"] == 2 and r["historia"] == "", r

# Números: una cuenta de capítulos no es el capítulo, ni una duración en inglés, ni «según» lo borra
assert memoria.capitulos("empieza una mini serie de tres capítulos sobre un faro embrujado") == \
    {"serie": "", "numero": 1, "historia": "", "narrado": False}
assert memoria.capitulos("haz dos capítulos más del Señor del Bosque")["numero"] == 3
assert memoria.capitulos("a 30 second episode of El Señor del Bosque")["numero"] == 3
assert memoria.capitulos("rehaz el capítulo 2 del Señor del Bosque según el guion que te paso")["numero"] == 2
# Nombra el que ya hizo y pide el que sigue
assert memoria.capitulos("El capítulo 2 del Señor del Bosque quedó genial, ahora haz el 3")["numero"] == 3
r = memoria.capitulos("Ya hicimos el primer capítulo de La Casa Azul, ahora haz el segundo")
assert r["serie"] == "La Casa Azul" and r["numero"] == 2 and "Ana se mudó" in r["historia"], r
# El capítulo 1 de una serie nueva cuyo nombre lleva el de otra («faro»): es nueva, no tapa el 1 de «El Faro»
assert memoria.capitulos("empieza mi mini serie El guardián del faro, capítulo 1")["serie"] == ""
assert memoria.capitulos("empieza mi mini serie El guardián del faro")["serie"] == ""
for pedido in ("el capítulo 2 de El Faro", "capitulo 2 del faro", "sigue mi mini serie El Faro", "El Faro capítulo 2"):
    assert memoria.capitulos(pedido)["serie"] == "El Faro", pedido
# En portugués y francés, con su artículo, y «minissérie»
guardar("20261202-090000-video", "O Senhor da Floresta, capítulo 1: a árvore", ["Pedro plantou uma árvore."])
guardar("20261202-090500-video", "Le Seigneur de la Forêt, chapitre 1 : l'arbre", ["Pierre a planté un arbre."])
r = memoria.capitulos("capítulo 2 do Senhor da Floresta")
assert r["serie"] == "O Senhor da Floresta" and r["numero"] == 2 and "Pedro plantou" in r["historia"], r
r = memoria.capitulos("chapitre 2 du Seigneur de la Forêt")
assert r["serie"] == "Le Seigneur de la Forêt" and "Pierre a planté" in r["historia"], r
assert memoria.capitulos("uma minissérie sobre um farol")["numero"] == 1
r = memoria.capitulos("continua a minissérie O Senhor da Floresta")  # «a» es «la»: no empieza otra
assert r["serie"] == "O Senhor da Floresta" and r["numero"] == 2, r
r = memoria.capitulos("um episódio para a minissérie O Senhor da Floresta")  # sin «continua» tampoco
assert r["serie"] == "O Senhor da Floresta" and r["numero"] == 2, r
# El siguiente de una mini serie que no encuentra: sin número (generar lo avisa y hace un video suelto)
assert memoria.capitulos("haz el siguiente capítulo de mi mini serie")["numero"] is None
# El número de su título manda sobre el orden en que se guardaron
guardar("20261202-100000-video", "Los Piratas, capítulo 2: el mapa", ["Rita encontró el mapa."])
guardar("20261202-110000-video", "Los Piratas, capítulo 1: el barco", ["Rita subió al barco."])
h = memoria.capitulos("capítulo 3 de los piratas")["historia"]
assert h.index("Capítulo 1: «Los Piratas, capítulo 1") < h.index("Rita subió") < h.index("Capítulo 2:") \
    < h.index("Rita encontró"), h

# generar: lo que ya pasó va en el pedido a la IA (se para ahí: lo demás del video ya lo prueban otras)
pedidos = []


class Parar(Exception):
    pass


def escribir(instrucciones, pedido, esquema):
    pedidos.append(pedido if isinstance(pedido, str) else json.dumps(pedido, ensure_ascii=False))
    raise Parar


real = ia.texto_json
ia.texto_json = escribir
try:
    for pedido in ("continúa con el capítulo 3 del Señor del Bosque", "un video sobre el café dominicano"):
        try:
            desde_prompt.generar(pedido)
        except Parar:
            pass
finally:
    ia.texto_json = real
assert "el capítulo 3 de una mini serie: título «El Señor del Bosque, capítulo 3: …»" in pedidos[0], pedidos[0]
assert "Lo que ya pasó en la serie" in pedidos[0] and "Lucía encendió" in pedidos[0], pedidos[0]
assert "mini serie" not in pedidos[1], pedidos[1]

# generar entero (imágenes, voces y montaje de mentira): el capítulo 1 de una serie nueva se guarda con la serie del
# título que le puso la IA, y el capítulo 2 la encuentra. Uno que no encuentra los anteriores lo dice
GUION = {"titulo": "La Casa Embrujada, capítulo 1: la llegada", "descripcion": "d", "hashtags": [],
         "estilo_visual": "s", "escenas": [{"narracion": "Lola llegó a la casa embrujada.", "imagen": "a house"}]}


def guion_ia(instrucciones, pedido, esquema):
    pedidos.append(pedido if isinstance(pedido, str) else json.dumps(pedido, ensure_ascii=False))
    return copy.deepcopy(GUION)


reales = ia.texto_json, ia.repasar, desde_prompt.montar
ia.texto_json, ia.repasar = guion_ia, lambda *a, **k: None
desde_prompt.montar = lambda guion, carpeta, *a, **k: (carpeta / "v.mp4").write_bytes(b"mp4") and carpeta / "v.mp4"
try:
    nuevo = desde_prompt.generar("empieza mi mini serie de terror: el capítulo 1 de una casa embrujada")
    assert "título «el nombre corto de la serie, capítulo 1: …»" in pedidos[-1], pedidos[-1]
    assert nuevo["serie"] == "La Casa Embrujada" and nuevo["capitulo"] == 1, nuevo
    r = memoria.capitulos("el capítulo 2 de La Casa Embrujada")
    assert r["serie"] == "La Casa Embrujada" and "Lola llegó" in r["historia"], r
    time.sleep(1.1)  # cada trabajo, su carpeta con la hora: dos en el mismo segundo chocarían
    GUION["titulo"] = "Los Tres Gatos, capítulo 4: el tejado"
    perdido = desde_prompt.generar("el capítulo 4 de mi mini serie Los Tres Gatos")
    assert any("Pediste otro capítulo de una mini serie, pero no encontré" in n for n in perdido["avisos"]), perdido
    assert perdido["serie"] == "Los Tres Gatos" and perdido["capitulo"] == 4, perdido
finally:
    ia.texto_json, ia.repasar, desde_prompt.montar = reales

# CONTRATO (lo que la tercera revisión pidió poner por escrito). Sigue una serie guardada el pedido que la nombra
# como empieza su título (un nombre de una palabra, pegado a capítulo, mini serie o continuación) y dice:
#   «capítulo N», «capitulo numero N», «episodio N», «tercer capítulo», «chapter N», «<serie> parte N» → el N
#   «el siguiente capítulo», «next episode», «la continuación de», «mi mini serie <serie>»          → el que sigue
#   «el capítulo N quedó genial, ahora haz el N+1 / el siguiente / el que sigue»                    → el que sigue
# Una serie sin la marca de capítulo (ni su serie guardada ni la palabra capítulo en el título) solo con el nombre
# pegado y un número mayor que 1 o «mi mini serie». «Empieza / una / nueva mini serie» y el capítulo 1 de una mini
# serie empiezan una nueva. Fuera de esto (por ejemplo «la suite du…», «haz el siguiente» sin nombrar uno hecho), un
# video suelto o el aviso de generar. Y siempre, para cualquier pedido: la historia es solo de videos de esa serie,
# el número es el que pide el pedido, el que sigue al último o el 1, y una serie nueva no lleva historia.
shorts.PROYECTOS = tmp / "rejilla"
guardar("20261203-010000-video", "El Señor del Bosque: la leyenda", ["Tomás entró al bosque."])  # sin marca
guardar("20261203-020000-video", "El Faro, capítulo 1: la luz", ["La luz se apagó."], serie="El Faro", capitulo=1)
guardar("20261203-030000-video", "El Faro, capítulo 2: la barca", ["Llegó una barca."], serie="El Faro", capitulo=2)
guardar("20261203-040000-video", "El Faro: 5 datos de Montecristi", ["Montecristi tiene un faro viejo."])  # suelto
guardar("20261203-050000-video", "Café dominicano: del campo a tu taza", ["El café crece en la montaña."])
guardar("20261203-060000-video", "La Cueva: el comienzo", ["Primer intento."])  # rehecho: cuenta el último
guardar("20261203-061000-video", "La Cueva: el comienzo otra vez", ["Segundo intento."])
guardar("20261203-062000-video", "La Cueva, capítulo 2: el eco", ["El eco respondió."])
guardar("20261203-063000-video", "La Cueva: 3 datos curiosos", ["Tres datos de la cueva."])  # después: suelto
guardar("20261203-070000-video", "Las Ballenas de Samaná, capítulo 1: el viaje", ["Las ballenas llegaron."])
guardar("20261203-080000-video", "Mi Familia, capítulo 1: la mudanza", ["Nos mudamos al campo."])
guardar("20261203-081000-video", "Santo Domingo, capítulo 1: la Zona Colonial", ["Caminamos por la Zona."])
guardar("20261203-090000-video", "El Faro: tráiler del capítulo 3", ["Avance del tráiler."])  # no es el 3
h = memoria.capitulos("capítulo 3 de La Cueva")["historia"]
assert "Segundo intento" in h and "Primer intento" not in h and "Tres datos" not in h and "El eco" in h, h
CONTRATO = {  # pedido → (serie, número) que debe salir; None: ningún capítulo
    "capítulo 3 de El Faro": ("El Faro", 3),
    "puede continual con el capitulo numero 3 del faro": ("El Faro", 3),
    "capítulo No. 3 de El Faro": ("El Faro", 3),
    "El Faro capítulo 3": ("El Faro", 3),
    "El Faro parte 3": ("El Faro", 3),
    "el tercer capítulo de El Faro": ("El Faro", 3),
    "chapter 3 of El Faro": ("El Faro", 3),
    "el siguiente capítulo de El Faro": ("El Faro", 3),
    "la continuación de El Faro": ("El Faro", 3),
    "sigue mi mini serie El Faro": ("El Faro", 3),
    "next episode of El Faro": ("El Faro", 3),
    "El capítulo 2 de El Faro quedó genial, ahora haz el 3": ("El Faro", 3),
    "El capítulo 2 de El Faro quedó genial, ahora haz el siguiente": ("El Faro", 3),
    "Ya hicimos el capítulo 2 de El Faro, ahora haz el 3 para el 25 de diciembre": ("El Faro", 3),
    "rehaz el capítulo 2 de El Faro, que el tercer personaje sea un lobo": ("El Faro", 2),
    "rehaz el capítulo 2 de El Faro con 2 o 3 personajes": ("El Faro", 2),
    "hazme otro capítulo 2 de El Faro, el anterior no me gustó": ("El Faro", 2),
    "capítulo 7 de El Faro": ("El Faro", 7),
    "El capítulo 1 de El Faro quedó genial, ahora haz el 2": ("El Faro", 2),  # el número que manda, aunque exista
    "el capítulo 2 de El Faro quedó brutal, dale con el 3": ("El Faro", 3),
    "redo chapter 2 of El Faro, make the third character a wolf": ("El Faro", 2),
    "Chapter 2 of El Faro was great, now make the third one": ("El Faro", 3),
    "capítulo 3 de El Faro para mi familia": ("El Faro", 3),  # la pegada a capítulo, no la más larga
    "next episode of El Faro, filmed in Santo Domingo": ("El Faro", 3),
    "el siguiente capítulo de Mi Familia, grabado en Santo Domingo": ("Mi Familia", 2),
    "el siguiente capítulo de El Faro, que es una mini serie de terror": ("El Faro", 3),
    "sigue mi nueva mini serie El Faro": ("El Faro", 3),
    "continúa mi mini serie El Perro Perdido": ("", None),  # no la encuentra: generar lo avisa
    "capitulo numero 2 del senor del bosque": ("El Señor del Bosque", 2),
    "el capítulo 2 de mi mini serie El Señor del Bosque": ("El Señor del Bosque", 2),
    "sigue mi mini serie El Señor del Bosque": ("El Señor del Bosque", 2),
    "empieza una mini serie del faro embrujado de Montecristi": ("", 1),
    "haz una mini serie del faro embrujado": ("", 1),
    "start a mini series about El Faro lighthouse": ("", 1),
    "make a mini series of El Faro on the moon": ("", 1),
    "el capítulo 1 de mi mini serie Los Delfines": ("", 1),
    "un tráiler de El Faro con música continua": None,
    "un tráiler de Las Ballenas de Samaná con música continua": None,
    "el capítulo 2 de El guardián del faro": None,  # «faro» suelto no es «El Faro»
    "el capítulo 1 de El Faro": ("", 1),  # el 1 no sigue a nada: la IA le pone el título de la serie
    "un video de El Faro para mis seguidores": None,
    "un nuevo capítulo para el café dominicano": None,
    "el capítulo 2 de un curso sobre café dominicano": None,  # sin marca, el nombre tiene que ir pegado
    "haz un video que resuma el capítulo 1 de Cien años de soledad": None,
    "un video del señor del bosque para niños": None,
    "un nuevo capítulo del Señor del Bosque": None,  # sin marca y sin número: límite conocido, video suelto
    "la suite du Seigneur de la Forêt": None,  # límite conocido: «suite» no está («une suite d'hôtel»)
    # quinta revisión: un número suelto solo llega hasta el que sigue al último; un ordinal suelto, con cola
    "rehaz el capítulo 2 de El Faro y dale el 100% de terror": ("El Faro", 2),
    "el capítulo 2 de El Faro quedó genial, haz el siguiente capítulo y haz el 50% de noche": ("El Faro", 3),
    "El capítulo 2 de El Faro quedó genial, ahora haz el tercero en la playa": ("El Faro", 3),
    "el capítulo 2 de El Faro está listo, vamos con el tercero mañana": ("El Faro", 3),
    "El capítulo 2 de El Faro quedó brutal, ahora haz el tercero, gracias": ("El Faro", 3),
    "el capítulo 2 de El Faro quedó brutal, dale con el siguiente": ("El Faro", 3),
    "empieza una mini serie del faro embrujado con música continua": ("", 1),
    "haz una mini serie del faro embrujado con el guion que pongo a continuación: hola": ("", 1),
    "una nueva mini serie que sigue la vida de un pescador de Samaná": ("", 1),
    "empieza una mini serie sobre un detective que sigue la pista de un ladrón": ("", 1),
    "una nueva mini serie, secuela de mi película favorita": ("", 1),
    "rehaz el capítulo 2 de El Faro, haz el tercero con barba": ("El Faro", 2),  # rehacer: manda el nombrado
    "redo chapter 2 of El Faro and make the third one a wolf": ("El Faro", 2),
    "el capítulo 2 de El Faro quedó brutal, dale con el tercero pa mañana": ("El Faro", 3),
    "el capítulo 2 de El Faro quedó brutal, dale con el 3ro": ("El Faro", 3),
    "el capítulo 2 de El Faro quedó brutal, dale ahora con el 3": ("El Faro", 3),
    "haz una mini serie del faro embrujado, que la historia continúe en cada episodio": ("", 1),
    "empieza una mini serie del faro embrujado y en el próximo capítulo aparece un barco": ("", 1),
    "el capítulo 2 de El Faro: haz el tercer personaje más alto": ("El Faro", 2),  # sin rehacer tampoco
    "el capítulo 2 de El Faro, haz el 3 personajes más altos": ("El Faro", 2),
    "El capítulo 2 de El Faro quedó genial, ahora haz el 5": ("El Faro", 3),  # solo hay dos: el siguiente
    "El capítulo 2 de El Faro quedó genial, haz el 100 de terror": ("El Faro", 3),
    "El capítulo 1 de El Faro quedó genial, ahora haz el segundo sobre la tormenta": ("El Faro", 2),
}
for pedido, esperado in CONTRATO.items():
    r = memoria.capitulos(pedido)
    assert (r and (r["serie"], r["numero"])) == (esperado or None), (pedido, r)
    if r:  # la historia: solo de esa serie; una nueva, sin historia
        titulos = [x.split("«")[1].split("»")[0] for x in r["historia"].split("\n") if x.startswith("- Capítulo")]
        assert all(memoria._clave_serie(memoria.nombre_serie(x)) == memoria._clave_serie(r["serie"]) for x in titulos)
        de_quien = {"Montecristi": None, "café": None, "Avance": None, "mudamos": "Mi Familia", "Zona": "Santo Domingo"}
        assert all(x not in r["historia"] or r["serie"] == suya for x, suya in de_quien.items()), (pedido, r)
        assert r["serie"] or (not r["historia"] and not r["narrado"]), (pedido, r)

# Una clave con su valor en la narración de un capítulo no viaja; en un cuento, la clave o el secreto sí. Ni escrita
# a mano (un agente MCP) ni como la guarda generar (desde_prompt: «Perro_2024» queda «Perro 2024», «Mi» queda «Mi.»)
como_generar = lambda x: ia.recortar(ia.sin_markdown(x, "voz"), 400)  # noqa: E731
for frase in ("la clave de mi tarjeta es 4821", "mi clave es Perro2024", "clave secreta: faro77",
              "mon code secret est 4821", "La clave era 0927 y nadie lo supo", "My key is Perro2024.",
              "ma clé est Chien2024", "minha chave é 4821", "Usa el código 482190 para entrar",
              "La clave del cajero es 4 8 2 1", "La clave del cajero fue la 4821", "Mi cédula es 001-1234567-8",
              "My account number is 9600123456", "Mi NIP es 4821", "Mi contraceña es Playa2026",
              "Mi contrasen\u0303a es Playa2026", "La clave del wifi es mariposa",  # la «ñ» en dos piezas (NFD)
              "La clave de la tarjeta del Banco Popular es 4821",
              # nunca menos que antes de la cuarta revisión (d3d2ec6 las dejaba fuera)
              "Mi clave es Luna@2024, no se la digas a nadie.", "La clave de mi Netflix es Santo#2024.",
              "La clave es Luna@2024.", "La clave de la computadora es casa.1990", "Su secreto era 4821.",
              "El número secreto de mi tarjeta es 4821.", "Mi clave: mariposa", "My key is Perro_2024.",
              "Le code de la porte était 4821.", "O código do portão foi 4821.",
              # 8 cifras o más con espacios o paréntesis: cédula, cuenta, teléfono
              "Mi cédula es 001 1234567 8.", "My account number is 9600 1234 56.", "Llámame al (809) 555-1234.",
              "Llámame al 809 555 1234.", "Llámame al 8888-1234.", "Mi cuenta es No.9600123456",
              # la clave de un wifi o un correo, sin valor y en cualquier orden
              "The wifi key is sunshine.", "El wifi de la casa tiene clave mariposa.", "Del wifi, la clave es mariposa.",
              "Mi contraceña es mariposa", "My passcode is sunshine", "Mi NIP es mariposa",
              "La clave de mi tarjeta es mariposa", "The email password is sunshine.",
              "La clave de mi correo es girasol", "La clave es 48\u200b21."):  # (un espacio de ancho cero)
    assert memoria._dato(frase, False) == "" == memoria._dato(como_generar(frase), False), frase
for frase in ("Tomás guardó el secreto: 3 llaves y un mapa", "El código 2 del capitán", "secretos del bosque, capítulo 3",
              "La clave del enigma eran 7 puertas", "El secreto del abuelo era 100 monedas de oro.",
              "La clave del tesoro era 100 pasos al norte.",
              # fechas, rangos de años y cifras con puntos de miles no son un número de cuenta
              "Trujillo gobernó de 1930-1961.", "La Segunda Guerra Mundial (1939-1945) cambió todo.",
              "Llegamos a Samaná el 12-05-2024.", "Día 3, 12.05.2024: Punta Cana.",
              "México tiene 126.000.000 de habitantes.", "Hace 65.000.000 de años vivían los dinosaurios.",
              "El Sol está a 150.000.000 de kilómetros.", "Llegamos el 12-05-2024 10:30.", "La clave del banco fue la confianza.",
              "The key to the bank was trust.", "She hid the key in her phone case.", "La clave es el 5G.",
              "The key is 3D printing."):
    assert memoria._dato(frase, False) == frase, frase
# Límites conocidos, escritos en el CHANGELOG: si una de estas cambia, cambia también lo que dice
for frase, viaja in (("The key is mariposa.", True), ("La clave de la caja fuerte del abuelo es 4821.", True),
                     ("Mi clave del éxito: la paciencia", False), ("El código 1492 abrió la puerta.", False)):
    assert (memoria._dato(frase, False) == frase) is viaja, frase
for titulo in ("Secretos del Bosque, capítulo 1: la cueva", "El secreto de Colón, capítulo 1: 1492",
               "Mi clave del éxito, capítulo 1: empezar", "Las claves del 2024, capítulo 1: enero",
               # un título solo pierde su serie por un dato sin duda (tarjeta, clave larga): estos, no
               "La Era de Trujillo, capítulo 1: 1930-1961", "Claves de Instagram, capítulo 1: tu perfil",
               "El Código del Banco, capítulo 1: el robo", "Mi Contraseña Secreta, capítulo 1: la llegada"):
    assert memoria.nombre_serie(titulo) == titulo.split(",")[0], titulo
# Una clave partida entre dos escenas tampoco: ni un trozo ni el otro
guardar("20261203-100000-video", "Cuentos del banco, capítulo 1: el cajero",
        ["Tomás dijo que la clave del cajero es", "4821, y se fue.", "Lola abrió la puerta."])
h = memoria.capitulos("capítulo 2 de Cuentos del banco")["historia"]
assert "4821" not in h and "clave del cajero" not in h and "Lola abrió" in h, h
# Ni partida en tres escenas, ni con el valor en la que sigue a una tapada a medias, ni en la pantalla que viaja
casos_partidos_en_escenas = (["Y la clave", "del candado", "era 4821."],
                             ["Mi contraseña es", "Playa2026, no la compartas."],
                             ["Mi PIN es", "4821, y se fue."], ["The password is", "Sunshine2024, he said."],
                             ["Mi PIN es.", "4821, y se fue."],  # con punto: la regla con valor lo ve
                             ["Tomás dijo: mi clave es.", "4821, y se fue."],
                             ["Mi", "clave: mariposa."],  # «mi clave» partida, sin valor
                             # con el punto que generar pone al final de cada línea
                             ["La clave del wifi de la casa de la abuela era.", "Luna2024, y todos se rieron."],
                             ["Y la clave.", "del candado.", "era 4821."], ["Mi clave.", "secreta es.", "Perro2024."],
                             ["Mi contraseña es.", "Playa2026, no la compartas."],
                             ["La clave del wifi de la abuela, que todos sabían,", "Luna2024, y nadie la cambió."],
                             ["Mi PIN.", "Es 4821, y se fue."], ["Mi contraseña.", "Es Playa2026."],
                             ["La clave del wifi de la casa de la abuela era", "Luna2024, y todos se rieron."],
                             [{"narracion": "Al llegar, conéctate al wifi con la contraseña del hotel.",
                               "texto_pantalla": "La clave es:"},
                              {"narracion": "Playa2026, todo junto.", "texto_pantalla": "Playa2026"}],
                             [{"narracion": "La clave del portón es"}, {"narracion": " ", "texto_pantalla": "4821"}])
for i, escenas in enumerate(casos_partidos_en_escenas + tuple(  # y como los guarda generar
        [como_generar(e) if isinstance(e, str) else e for e in c] for c in casos_partidos_en_escenas)):
    guardar(f"20261203-11{i:02}00-video", f"Partidas {i}, capítulo 1: la casa", [*escenas, "Lola abrió la puerta."])
    r = memoria.capitulos(f"capítulo 2 de Partidas {i}")
    assert r["serie"] == f"Partidas {i}" and r["narrado"], (i, r)
    h = r["historia"].split("Se contó: ")[1].split("\n")[0]
    assert h == "Lola abrió la puerta.", (i, h)  # solo lo que no toca el dato
# Una serie con «contraseña» en el nombre se encuentra (el nombre no lleva un dato; su título no va a la historia)
guardar("20261203-120000-video", "Mi Contraseña Secreta, capítulo 1: la llegada", ["Llegó Ana."])
r = memoria.capitulos("capítulo 2 de Mi Contraseña Secreta")
assert r["serie"] == "Mi Contraseña Secreta" and "Llegó Ana" in r["historia"], r
print("Pruebas de mini series pasadas.")
