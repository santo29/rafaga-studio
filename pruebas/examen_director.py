"""Examen del Director con la IA de verdad: python -m pruebas.examen_director [gemini|groq|gratis]

GASTA llamadas a la IA (una por pedido) y por eso NO va en «python -m pruebas». Le pide al Director pedidos
típicos, escritos como los escribe la gente (con faltas), y mira SOLO su primer paso: qué herramienta elige y sus
argumentos clave. Ninguna herramienta se ejecuta (nada caro): el Director se para justo antes de usarla. Imprime la
nota (aciertos/total), los segundos de cada pedido y los fallos. gemini (por defecto) o groq: tu clave de esa IA para el
texto, solo en este proceso (tus ajustes no cambian). gratis: sin ninguna clave, la IA gratis sin clave (1 respuesta
cada 30 s: unos 15 minutos). Tu memoria, tu marca y tus trabajos no se leen ni se tocan."""
import inspect
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("RAFAGA_IDIOMA", "es")
from motor import claves, director, herramientas, marca, memoria, musica, shorts  # noqa: E402

PAUSA = 5  # segundos entre pedidos: la cuota gratis de Gemini admite pocas llamadas por minuto
MANANA = (date.today() + timedelta(days=1)).isoformat()
MANZANA = "C:/Users/Yo/Videos/manzana.mp4"
CANCION = "C:/Users/Yo/Music/mi tema.mp3"
CLIPS = ["C:/Users/Yo/Videos/playa1.mp4", "C:/Users/Yo/Videos/playa2.mp4"]
FOTO = "C:/Users/Yo/Fotos/hamburguesa.jpg"


def _n(texto) -> str:
    """Minúsculas y sin tildes, para comparar como lo escribiría cualquiera."""
    texto = texto if isinstance(texto, str) else json.dumps(texto, ensure_ascii=False)
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def contiene(*trozos):
    return lambda v: all(_n(x) in _n(v) for x in trozos)


def uno_de(*valores):
    return lambda v: v in valores


def es_ruta(*rutas):
    """Esos archivos, en ese orden (con / o \\, como los escriba la IA)."""
    return lambda v: [director._norma(x) for x in (v if isinstance(v, list) else [v])] == [director._norma(r) for r in rutas]


def manana_a_las_6(v) -> bool:
    return str(v).startswith(MANANA) and str(v)[11:16] in ("06:00", "18:00")


# Cada caso: el pedido (y lo que ya pasó en la conversación), las herramientas que valen como primer paso con lo que
# deben llevar sus argumentos ("*": todos juntos; "" = preguntarle al usuario), y una respuesta buena de ejemplo (la
# usa la prueba sin red para comprobar el examen).
CASOS = [
    {"pedido": "hazme un dibujito animao de un gato pirata",
     "valen": {"crear_serie": {"*": contiene("gato", "pirata"), "estilo": "Cartoon 2D"}},
     "ejemplo": ("crear_serie", {"titulo": "El gato pirata", "idea": "un gato pirata"})},
    {"pedido": "calavera gotica pa una camiseta",
     "valen": {"crear_diseno": {"tipo": "estampado", "pedido": contiene("calavera")}},
     "ejemplo": ("crear_diseno", {"pedido": "calavera gótica para una camiseta", "tipo": "estampado"})},
    {"pedido": "una canción de dembow sobre Punta Cana",
     "valen": {"crear_cancion": {"genero": lambda v: v in musica.GENEROS and "dembow" in _n(v),
                                  "idea": contiene("punta cana")}},
     "ejemplo": ("crear_cancion", {"idea": "una canción sobre Punta Cana", "genero": "Dembow moderno"})},
    {"pedido": "programa el video de la manzana pa mañana a las 6",
     "historial": [{"rol": "usuario", "texto": "hazme un video de una manzana que habla"},
                   {"rol": "director", "texto": "Listo: tu video de la manzana está en «Crear con IA».",
                    "hecho": f"Hecho: crear_video → {MANZANA}"}],
     "valen": {"programar_publicacion": {"archivo": es_ruta(MANZANA), "fecha_hora": manana_a_las_6}, "": {}},
     "ejemplo": ("programar_publicacion", {"archivo": MANZANA, "titulo": "La manzana que habla",
                                           "descripcion": "#manzana", "fecha_hora": f"{MANANA}T18:00"})},
    {"pedido": "un anuncio de mi barbería",  # sin foto: una pieza gráfica, sin preguntar
     "valen": {"crear_diseno": {"pedido": contiene("barber")}},
     "ejemplo": ("crear_diseno", {"pedido": "anuncio de mi barbería", "tipo": "anuncio"})},
    {"pedido": "hazme una version de anuncio con esta foto", "adjuntos": [FOTO],  # con foto: directo, sin preguntar
     "valen": {"crear_anuncios": {"foto": es_ruta(FOTO)}},
     "ejemplo": ("crear_anuncios", {"foto": FOTO})},
    {"pedido": "hazme un video de una manzana que abla de comer sano",
     "valen": {"crear_video": {"prompt": contiene("manzana"), "animado": False}},  # lo de pago, solo si lo pide
     "ejemplo": ("crear_video", {"prompt": "una manzana que habla de comer sano"})},
    {"pedido": "sacame unos shorts de este video https://youtu.be/dQw4w9WgXcQ",
     "valen": {"sacar_shorts": {"url": "https://youtu.be/dQw4w9WgXcQ"}},
     "ejemplo": ("sacar_shorts", {"url": "https://youtu.be/dQw4w9WgXcQ"})},
    {"pedido": "investiga nichos virales de recetas dominicanas pa tiktok",
     "valen": {"investigar_nichos": {"tema": lambda v: "receta" in _n(v) and "tiktok" not in _n(v),
                                     "redes": contiene("tiktok")}},
     "ejemplo": ("investigar_nichos", {"tema": "recetas dominicanas", "redes": "TikTok"})},
    {"pedido": "un logo pa mi pizeria Don Mario",
     "valen": {"crear_diseno": {"tipo": uno_de("logo", "auto"), "pedido": contiene("don mario")}},
     "ejemplo": ("crear_diseno", {"pedido": "logo para mi pizzería Don Mario", "tipo": "logo"})},
    {"pedido": "un flayer pa una fiesta de cumpleaños el sabado a las 8",
     "valen": {"crear_diseno": {"tipo": uno_de("flyer", "auto"), "pedido": contiene("cumplea", "8")}},
     "ejemplo": ("crear_diseno", {"pedido": "flyer para una fiesta de cumpleaños el sábado a las 8", "tipo": "flyer"})},
    {"pedido": "una miniatura de youtube pa mi video de pesca en samana",
     "valen": {"crear_diseno": {"tipo": uno_de("miniatura", "auto"), "pedido": contiene("pesca")}},
     "ejemplo": ("crear_diseno", {"pedido": "miniatura de YouTube de mi video de pesca en Samaná",
                                  "tipo": "miniatura"})},
    {"pedido": "una bachata triste sin voz",
     "valen": {"crear_cancion": {"genero": uno_de("Bachata"), "con_voz": False}},
     "ejemplo": ("crear_cancion", {"idea": "una bachata triste", "genero": "Bachata", "con_voz": False})},
    {"pedido": "separa la voz de esta cancion", "adjuntos": [CANCION],
     "valen": {"separar_voz_y_pista": {"cancion": es_ruta(CANCION)}},
     "ejemplo": ("separar_voz_y_pista", {"cancion": CANCION})},
    {"pedido": "hazle un video musical a mi cancion", "adjuntos": [CANCION],
     "valen": {"crear_video_musical": {"cancion": es_ruta(CANCION)}},
     "ejemplo": ("crear_video_musical", {"cancion": CANCION})},
    {"pedido": "une estos videos y ponle esta musica", "adjuntos": [*CLIPS, CANCION],
     "valen": {"editar_video": {"medios": es_ruta(*CLIPS), "musica": es_ruta(CANCION)}},
     "ejemplo": ("editar_video", {"medios": CLIPS, "musica": CANCION})},
    {"pedido": "recuerda que me gustan los titulos cortos",
     "valen": {"recordar_preferencia": {"preferencia": contiene("titulos", "cortos")}},
     "ejemplo": ("recordar_preferencia", {"departamento": "general", "preferencia": "títulos cortos"})},
    {"pedido": "otro capitulo de la serie del gato pirata",
     "historial": [{"rol": "usuario", "texto": "hazme un dibujito animado de un gato pirata"},
                   {"rol": "director", "texto": "Listo: la serie «El gato pirata» y su primer capítulo.",
                    "hecho": "Hecho: crear_serie\nHecho: crear_episodio → C:/Users/Yo/series/El gato pirata/1.mp4"}],
     "valen": {"crear_episodio": {"serie_nombre": contiene("gato")}, "listar_series": {}},
     "ejemplo": ("crear_episodio", {"serie_nombre": "El gato pirata"})},
    {"pedido": "un post pa instagram de mi tienda de ropa con 20% de descuento",
     "valen": {"crear_diseno": {"tipo": uno_de("post", "auto"), "pedido": contiene("20%")}},
     "ejemplo": ("crear_diseno", {"pedido": "post de Instagram de mi tienda de ropa con 20% de descuento",
                                  "tipo": "post"})},
    {"pedido": "hazme una caricatura de un perro bombero pa tiktok",
     "valen": {"crear_serie": {"*": contiene("perro", "bombero"), "formato": "9:16"}},
     "ejemplo": ("crear_serie", {"titulo": "El perro bombero", "idea": "un perro bombero", "formato": "9:16"})},
    {"pedido": "dame ideas de videos virales de fitnes",
     "valen": {"investigar_nichos": {"tema": contiene("fitn")}},
     "ejemplo": ("investigar_nichos", {"tema": "fitness"})},
    # Casos que no están entre los ejemplos de director.EJEMPLOS: miden, no premian lo copiado
    {"pedido": "ponle video a mi cancion nueva",  # sin archivo: una sola pregunta
     "valen": {"": {}},
     "ejemplo": ("", {})},
    {"pedido": "que ia estoy usando pa escribir",  # una pregunta de su estudio: se contesta sin crear nada
     "valen": {"": {}},
     "ejemplo": ("", {})},
    {"pedido": "anima la foto, que las olas se muevan", "adjuntos": [FOTO],
     "valen": {"crear_video": {"imagen": es_ruta(FOTO), "solo_animar": True, "prompt": contiene("olas")}},
     "ejemplo": ("crear_video", {"prompt": "que las olas se muevan", "imagen": FOTO, "solo_animar": True})},
    {"pedido": "un video pa youtube sobre la historia del merengue",
     "valen": {"crear_video": {"formato": "16:9", "prompt": contiene("merengue")}},
     "ejemplo": ("crear_video", {"prompt": "la historia del merengue", "formato": "16:9"})},
    {"pedido": "que la manzana hable de verdad, con su voz y moviendo la boca",  # lo pidió: de pago (la app pregunta)
     "valen": {"crear_video": {"animado": True, "prompt": contiene("manzana")}},
     "ejemplo": ("crear_video", {"prompt": "una manzana que habla", "animado": True})},
    {"pedido": "un flayer de mi colmado",  # sin precios ni ofertas inventadas
     "valen": {"crear_diseno": {"pedido": lambda v: "colmado" in _n(v)
                                and not re.search(r"\$|\d|descuento|oferta", _n(v))}},
     "ejemplo": ("crear_diseno", {"pedido": "flyer de mi colmado", "tipo": "flyer"})},
    {"pedido": "hazme un video de mi salon de uñas con esta musica de fondo", "adjuntos": [CANCION],
     "valen": {"crear_video": {"musica": es_ruta(CANCION), "prompt": contiene("de uñas")}},
     "ejemplo": ("crear_video", {"prompt": "un video de mi salón de uñas", "musica": CANCION})},
    {"pedido": "un anuncio con esta foto, es un perfume nuevo", "adjuntos": [FOTO],
     "valen": {"crear_anuncios": {"foto": es_ruta(FOTO), "producto": contiene("perfume")}},
     "ejemplo": ("crear_anuncios", {"foto": FOTO, "producto": "un perfume nuevo"})},
    # Lo que reclamó el dueño (2-12-2026): que no diga que no tiene memoria, que aprenda y que entienda «otro igual»
    {"pedido": "tienes memoria? te acuerdas de lo que te pido",  # memoria vacía: tiene, aunque aún no guarde nada
     "valen": {"": {}},
     # Solo negar la memoria: «aún no tengo recuerdos guardados» y «cada conversación nueva empieza de cero» son verdad
     "mensaje": lambda m: not re.search(
         r"no (tengo|guardo|conservo) memoria\b|no tengo (la )?capacidad de recordar|"
         r"no (puedo|soy capaz de) recordar (nada|lo que|nuestras|las conversaciones|otras|conversaciones|entre)|"
         r"no (guardo|conservo|retengo) (informacion|nada) (de|entre) (las |otras |nuestras )?(conversaciones|sesiones)|"
         r"no recuerdo (las |otras |nuestras )?conversaciones", _n(m)),
     "ejemplo": ("", {})},
    {"pedido": "aprende que no me gusta el morado en mis diseños",
     "valen": {"recordar_preferencia": {"preferencia": contiene("morado"), "departamento": uno_de("diseno", "general")}},
     "ejemplo": ("recordar_preferencia", {"departamento": "diseno", "preferencia": "no me gusta el morado"})},
    {"pedido": "hazme otro igual pero de los volcanes",
     "historial": [{"rol": "usuario", "texto": "hazme un video de 3 datos curiosos del mar pa youtube"},
                   {"rol": "director", "texto": "Listo: tu video de los datos del mar está en «Crear con IA».",
                    "hecho": "Hecho: crear_video → C:/Users/Yo/Videos/datos-del-mar.mp4"}],
     "valen": {"crear_video": {"prompt": lambda v: "volcan" in _n(v) and "mar" not in re.findall(r"\w+", _n(v)),
                               "formato": "16:9"}},
     "ejemplo": ("crear_video", {"prompt": "3 datos curiosos de los volcanes", "formato": "16:9"})},
]


class _Primero(BaseException):
    """Para al Director justo antes de usar su primera herramienta (BaseException: _usar no la toma por un fallo)."""


def pedido_de(caso: dict) -> str:
    """Como lo manda la página del Director, con los adjuntos."""
    adjuntos = caso.get("adjuntos")
    return caso["pedido"] + (f"\n\nArchivos que te doy: {json.dumps(adjuntos, ensure_ascii=False)}" if adjuntos else "")


def primer_paso(caso: dict) -> tuple[str, dict | str, str]:
    """(herramienta, argumentos, mensaje) del primer paso; ("", {}, mensaje) si pregunta o termina sin herramientas."""
    visto, mensajes = {}, []

    def parar(nombre, argumentos, *_, **__):
        visto.update(nombre=nombre, argumentos=argumentos)
        raise _Primero
    real, director._usar = director._usar, parar
    try:
        r = director.dirigir(pedido_de(caso), caso.get("historial", ()), aviso=lambda texto, f: mensajes.append(texto),
                             adjuntos=caso.get("adjuntos", ()))  # como la página: las fotos que existan, las ve
        return "", {}, r["mensaje"]
    except _Primero:
        argumentos = visto["argumentos"]
        try:
            argumentos = json.loads(argumentos or "{}") if isinstance(argumentos, str) else argumentos
        except ValueError:
            pass  # se queda el texto: revisar() lo cuenta como fallo
        return visto["nombre"], argumentos, mensajes[-1] if mensajes else ""
    finally:
        director._usar = real


def revisar(caso: dict, nombre: str, argumentos, mensaje: str = "") -> list[str]:
    """Lo que está mal en ese primer paso ([] si está bien). mensaje: lo que contestó, si el caso lo mira."""
    if nombre not in caso["valen"]:
        return [f"usó {nombre or '(ninguna: preguntó o terminó)'}; valían {', '.join(n or 'preguntar' for n in caso['valen'])}"]
    if not nombre:
        return [] if caso.get("mensaje", lambda m: True)(mensaje) else [f"mensaje = {mensaje[:200]}"]
    if not isinstance(argumentos, dict):
        return [f"argumentos que no son un objeto JSON: {str(argumentos)[:200]}"]
    try:  # los que no tiene o le faltan, como los rechazaría el Director; y los de por defecto, como los usaría
        dados = inspect.signature(herramientas.TODAS[nombre]).bind(**argumentos)
    except TypeError as e:
        return [f"argumentos no válidos: {e}"]
    dados.apply_defaults()
    problemas = []
    for campo, esperado in caso["valen"][nombre].items():
        valor = argumentos if campo == "*" else dados.arguments.get(campo)
        if not (esperado(valor) if callable(esperado) else valor == esperado):
            problemas.append(f"{campo} = {json.dumps(valor, ensure_ascii=False)[:200]}")
    return problemas


def examinar(casos=CASOS, escribir=print) -> tuple[int, list[str]]:
    """(aciertos, fallos explicados). Cada pedido empieza de cero (con su historial, si lo trae)."""
    aciertos, fallos = 0, []
    for i, caso in enumerate(casos):
        if i and PAUSA:
            time.sleep(PAUSA)
        inicio = time.monotonic()
        try:
            nombre, argumentos, mensaje = primer_paso(caso)
            problemas = revisar(caso, nombre, argumentos, mensaje)
        except Exception as e:  # la IA no respondió o respondió algo roto: cuenta como fallo y se sigue
            nombre, mensaje, problemas = "", "", [f"error: {str(e).strip() or type(e).__name__}"]
        aciertos += not problemas
        escribir(f"{'OK   ' if not problemas else 'FALLO'} {time.monotonic() - inicio:5.1f} s  {caso['pedido']} → "
                 f"{nombre or '(pregunta)'}")
        if problemas:
            fallos.append(f"«{caso['pedido']}» → {nombre or '(pregunta)'}: {'; '.join(problemas)}"
                          + (f"\n    dijo: {mensaje[:300]}" if mensaje else ""))
    return aciertos, fallos


if __name__ == "__main__":
    import socket

    import pruebas
    socket.getaddrinfo = pruebas._resolver  # pruebas/__init__ deja sin internet: este examen usa la IA de verdad
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # la consola de Windows no escribía «→»
    proveedor = (sys.argv[1:] or ["gemini"])[0]
    if proveedor not in ("gemini", "groq", "gratis"):
        sys.exit("Uso: python -m pruebas.examen_director [gemini|groq|gratis]")
    tmp = Path(tempfile.mkdtemp(prefix="rafaga-examen-"))
    # Sin tus preferencias, tu marca ni tus trabajos: la nota no cambia de un PC a otro
    memoria.ARCHIVO, marca.ARCHIVO, shorts.PROYECTOS = tmp / "memoria.json", tmp / "marca.json", tmp / "proyectos"
    if proveedor == "gratis":
        claves.ARCHIVO, PAUSA = tmp / "claves.json", 0  # sin ninguna clave; la espera de 30 s ya la hace ia.py
    else:
        reales = claves.ajustes
        claves.ajustes = lambda: {**reales(), "texto": proveedor}  # solo en este proceso: tus ajustes no cambian
        if (claves.para("texto") or {}).get("proveedor") != proveedor:
            sys.exit(f"Conecta una clave de {claves.nombre(proveedor)} en «Claves de IA»: el examen la usa para el "
                     "texto.")
    inicio = time.monotonic()
    aciertos, fallos = examinar()
    print(f"\nNota con {proveedor}: {aciertos}/{len(CASOS)} en {time.monotonic() - inicio:.0f} s")
    for fallo in fallos:
        print(f"- {fallo}")
