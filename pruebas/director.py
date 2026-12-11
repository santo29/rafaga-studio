"""Pruebas del Director IA, el asistente de voz y su luz, sin red ni claves: python -m pruebas.director"""
import base64
import json
import os
import re
import tempfile
import threading
from datetime import datetime
from pathlib import Path

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("RAFAGA_IDIOMA", "es")
from PySide6.QtCore import QBuffer, QIODevice  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from motor import claves, diseno, director, edicion, herramientas, ia, marca, memoria, nubes, shorts, video, voz  # noqa: E402,E501

diseno.asegurar_qt()
app = QApplication.instance()
tmp = Path(tempfile.mkdtemp(prefix="rafaga-director-"))
claves.ARCHIVO, claves.AJUSTES = tmp / "claves.json", tmp / "ajustes.json"  # sin claves: nunca las del usuario
# ni su memoria, su marca ni sus trabajos (el Director los lee en cada pedido)
memoria.ARCHIVO, marca.ARCHIVO, shorts.PROYECTOS = tmp / "memoria.json", tmp / "marca.json", tmp / "proyectos"


def png(color="#7C5CFF", w=64, h=64) -> bytes:
    imagen = QImage(w, h, QImage.Format_RGB32)
    imagen.fill(QColor(color))
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    imagen.save(buf, "PNG")
    return bytes(buf.data())


# ---------- Imágenes gratis sin clave: el Space de FLUX, sin mandar ningún token ----------
llamadas = []
_space = nubes.llamar_space
nubes.llamar_space = lambda espacio, *e, api_name, **p: llamadas.append((espacio, e, api_name)) or [png(), 7]
try:
    nubes.USO = tmp / "uso.json"
    ia.imagen("una playa", 1080, 1920, tmp / "playa.png")
    assert llamadas and llamadas[0][0] == ia.ESPACIO_IMAGEN and llamadas[0][2] == "/infer", llamadas
    _, entradas, _ = llamadas[0]
    assert entradas[0] == "una playa" and (entradas[3], entradas[4]) == (720, 1280), entradas  # lado largo de 1280
    assert (tmp / "playa.png").read_bytes()[:4] == b"\x89PNG"
    # Si el Space devuelve algo que no es una imagen, se pasa a la siguiente opción (y aquí no hay más)
    nubes.llamar_space = lambda *a, **k: [b"<html>no</html>", 1]
    ia_falla = False
    _pollinations = ia.seguro.descargar
    ia.seguro.descargar = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("sin red en las pruebas"))
    try:
        ia.imagen("otra", 512, 512, tmp / "otra.png")
    except RuntimeError as e:
        ia_falla = "no devolvió una imagen" in str(e)
    finally:
        ia.seguro.descargar = _pollinations
    assert ia_falla
finally:
    nubes.llamar_space = _space

# Cloudflare: solo «prompt» y «steps» (desde 2026 rechaza con 400 cualquier otro campo, como «seed»), y si un
# servicio rechaza algo, el aviso dice su motivo y no solo el código
claves.guardar({"proveedor": "cloudflare", "clave": "0123456789abcdef0123456789abcdef " + "T" * 40,
                "usos": ["imagen"]})
enviado = []
_post_cf = ia.httpx.post
try:
    ia.httpx.post = lambda url, **k: enviado.append(k["json"]) or ia.httpx.Response(
        200, json={"result": {"image": base64.b64encode(png()).decode()}}, request=ia.httpx.Request("POST", url))
    ia.imagen("una playa", 1080, 1920, tmp / "cf.png")
    assert set(enviado[0]) == {"prompt", "steps"}, enviado
    ia.httpx.post = lambda url, **k: ia.httpx.Response(
        400, text='{"errors":[{"message":"Bad input: \'/seed\' not allowed"}]}', request=ia.httpx.Request("POST", url))
    try:
        nubes.rotar("imagen", {"cloudflare": lambda: ia.httpx.post("https://x.example").raise_for_status()})
        raise AssertionError("debió fallar")
    except RuntimeError as e:
        assert "/seed" in str(e) and "not allowed" in str(e), e
finally:
    ia.httpx.post = _post_cf
    claves.borrar("cloudflare")

# ---------- IA gratis sin clave: ve la forma de la respuesta (no el esquema) y no vale copiarla sin rellenar ----------
assert ia._ejemplo({"type": "object", "properties": {
    "n": {"type": "integer"}, "c": {"type": "string", "enum": ["a", "b"]},
    "l": {"type": "array", "items": {"type": "string"}}}}) == {"n": 0, "c": "a | b", "l": ["..."]}


class Respuesta:
    status_code = 200

    def __init__(self, contenido):
        self.contenido = contenido

    def json(self):
        return {"choices": [{"message": {"content": self.contenido}, "finish_reason": "stop"}]}


respuestas = ['{"mensaje": "...", "herramienta": "...", "argumentos": "..."}',  # copió la forma
              '{"type": "object", "properties": {}, "mensaje": "Hola", "herramienta": "", "argumentos": "{}"}']
enviados = []
_pedir, _dormir = ia.seguro.pedir, ia.time.sleep
ia.seguro.pedir = lambda metodo, url, **k: enviados.append(k["json"]) or Respuesta(respuestas[len(enviados) - 1])
ia.time.sleep = lambda s: None  # sin esperar los 30 s entre intentos del servicio gratis
try:
    r = ia._texto_gratis("instrucciones", "pedido", director.ESQUEMA)
    assert r["mensaje"] == "Hola" and len(enviados) == 2  # el ejemplo sin rellenar no vale: se pide otra vez
    assert '"required"' not in enviados[0]["messages"][0]["content"]  # no ve el esquema técnico (lo copiaba)
    # Una respuesta aceptada pero cortada (por largo, o con su JSON abierto al final) se apunta para quien lo
    # vigila: un campo opcional del final (el plan de una saga) puede venir a medias
    for contenido, motivo, cortada in (('{"mensaje": "Hola", "herramienta": "", "argumentos": "{}"}', "stop", []),
                                       ('{"mensaje": "Hola", "herramienta": "", "argumentos": "{}"}', "length",
                                        ["length"]),
                                       ('{"mensaje": "Hola", "herramienta": "", "argumentos": "{', "stop",
                                        ["abierta"]),
                                       # entera, con una coma de menos: se repara, pero no está cortada
                                       ('{"mensaje": "Hola" "herramienta": "", "argumentos": "{}"}', "stop", [])):
        Respuesta.json = lambda self, motivo=motivo: {"choices": [{"message": {"content": self.contenido},
                                                                  "finish_reason": motivo}]}
        enviados[:], respuestas[:] = [], [contenido]
        with ia.vigilar_corte() as marca:
            assert ia._texto_gratis("instrucciones", "pedido", director.ESQUEMA)["mensaje"] == "Hola"
        assert marca == cortada, (motivo, marca)
    ia._apuntar_corte("length", "{}")  # sin nadie vigilando, nada
    # Con comillas impares: entera si tras la última llave no queda un texto abierto (una comilla sin escapar y una
    # frase de cortesía detrás); cortada si sí, aunque antes se cerrara un objeto
    assert not ia._abierto('{"a": "mide 6\'2" de alto"}\nEspero que te sirva.')
    assert not ia._abierto('{"a": "mide 6\'2" de alto"}\n```')
    assert ia._abierto('{"p": [{"n": 1}], "saga": ["Uno.", "Do') and ia._abierto('{"a": "sin cerrar')
finally:
    ia.seguro.pedir, ia.time.sleep = _pedir, _dormir
# Cuánto esperar antes del siguiente pedido: lo que dice el propio servicio al pasarse (su ritmo, que cambió de 30 a 45
# s, y cuándo reintentar), no 32 s fijos (eran 72 s por pedido, la mitad de más)
import httpx  # noqa: E402
espera_antes = ia.ESPERA_GRATIS[0]
limite = httpx.Response(402, text='{"error": {"code": "FREE_LIMIT", "message": "Free limit reached: 1 reply every 45 '
                                  'seconds per IP. Retry after 9s, or get unlimited replies"}}')
assert ia._espera_gratis(limite) == 9 and ia.ESPERA_GRATIS[0] == 47  # y el ritmo aprendido, para los siguientes
assert ia._espera_gratis(httpx.Response(200, text="{}")) == 47
assert ia._espera_gratis(httpx.Response(503, headers={"retry-after": "500"}, text="at its limit")) == 60  # con tope
assert ia._espera_gratis(httpx.Response(503, text="Retry after 1s")) == 3 and ia._espera_gratis(None) == 47
ia.ESPERA_GRATIS[0] = espera_antes

# ---------- Catálogo: el Director ve las mismas herramientas que el MCP ----------
catalogo = director.catalogo()
for nombre in herramientas.TODAS:
    assert f"- {nombre}(" in catalogo, nombre
assert "-> str" not in catalogo and "formato: str = '9:16'" in catalogo

# Resultados: todo lo que trae archivo y título, en orden y sin datos raros
r = herramientas.resultados(json.dumps({"resultados": [
    {"archivo": "a.mp4", "titulo": "A", "hashtags": ["#x", 3]}, {"archivo": "b.mp4", "titulo": "B"}]}))
assert [x["archivo"] for x in r] == ["a.mp4", "b.mp4"] and r[0]["hashtags"] == ["#x"] and r[1]["descripcion"] == ""
assert herramientas.resultados("ERROR: algo") == [] and herramientas.resultados("[1, 2]") == []


# ---------- El Director: piensa, usa herramientas, corrige errores y se para ----------
def guion(*pasos):
    """Una IA falsa que responde estos pasos en orden y guarda lo que le preguntaron."""
    vistos = []

    def pensar(instrucciones, pedido, esquema, rapido=False):
        assert esquema is director.ESQUEMA and "- crear_video" in instrucciones and "Español" in instrucciones
        assert rapido is True  # elegir el paso no necesita que el modelo piense antes (ia._sin_razonar)
        if not vistos or vistos[-1] != pedido:  # el mismo paso, repetido con el catálogo entero, responde lo mismo
            vistos.append(pedido)
        return dict(pasos[len(vistos) - 1])
    return pensar, vistos


avisos_de_herramienta = []


def falsa(texto: str, formato: str = "9:16") -> str:
    """Herramienta de prueba."""
    herramientas._aviso()(f"haciendo {texto}", 0.5)
    avisos_de_herramienta.append(texto)
    if texto == "rompe":
        raise RuntimeError("cuota agotada")
    return json.dumps({"formato": formato, "resultados": [{"archivo": f"{texto}.mp4", "titulo": texto}]})


herramientas.TODAS["falsa"] = falsa
_pensar = ia.texto_json
try:
    ia.texto_json, vistos = guion(
        {"mensaje": "Pruebo una que no existe", "herramienta": "borrar_todo", "argumentos": "{}"},
        {"mensaje": "Con argumentos malos", "herramienta": "falsa", "argumentos": '{"otro": 1}'},
        {"mensaje": "JSON roto", "herramienta": "falsa", "argumentos": "{texto:"},
        {"mensaje": "Esta falla", "herramienta": "falsa", "argumentos": '{"texto": "rompe"}'},
        {"mensaje": "Ahora sí", "herramienta": "falsa", "argumentos": '{"texto": "video1", "formato": "16:9"}'},
        {"mensaje": "Listo: te hice el video.", "herramienta": "", "argumentos": "{}"})
    usadas, avisos = [], []
    r = director.dirigir("hazme un video", historial=[{"rol": "usuario", "texto": "hola"},
                                                       {"rol": "director", "texto": "¿qué creamos?"}],
                         aviso=lambda texto, f: avisos.append(texto), al_usar=usadas.append)
    assert r["mensaje"] == "Listo: te hice el video." and r["formato"] == "16:9"
    assert [x["archivo"] for x in r["resultados"]] == ["video1.mp4"]
    assert usadas == ["falsa", "falsa"]  # la que no existe y las de argumentos malos no llegan a usarse
    resultados = [p["resultado"] for p in r["pasos"]]
    assert resultados[0].startswith("ERROR") and "no existe" in resultados[0]
    assert resultados[1].startswith("ERROR: argumentos no válidos") and resultados[2].startswith("ERROR")
    assert resultados[3] == "ERROR: cuota agotada"  # el error vuelve a la IA, que decide qué hacer
    assert "haciendo video1" in avisos  # el progreso de la herramienta llega a la app
    assert "Usuario: hola" in vistos[0] and "Director: ¿qué creamos?" in vistos[0] and "(ninguno todavía)" in vistos[0]
    assert "ERROR: cuota agotada" in vistos[4]  # la IA ve qué pasó en cada paso anterior
    assert herramientas._aviso() is not None and getattr(herramientas._hilo, "aviso", None) is None

    # Nunca más de MAX_PASOS herramientas por pedido, aunque la IA quiera seguir
    ia.texto_json, _ = guion(*[{"mensaje": "otra", "herramienta": "falsa", "argumentos": f'{{"texto": "x{i}"}}'}
                               for i in range(20)])
    avisos_de_herramienta.clear()
    r = director.dirigir("haz muchos")
    assert len(avisos_de_herramienta) == director.MAX_PASOS and "Me detuve" in r["mensaje"]
    # El mismo paso con los mismos argumentos (aunque en otro orden) no se hace dos veces: la IA lee por qué
    ia.texto_json, vistos = guion({"mensaje": "uno", "herramienta": "falsa", "argumentos": '{"texto": "x"}'},
                                  {"mensaje": "otra vez", "herramienta": "falsa", "argumentos": '{ "texto":"x" }'},
                                  {"mensaje": "Listo.", "herramienta": "", "argumentos": "{}"})
    avisos_de_herramienta.clear()
    r = director.dirigir("hazlo")
    assert len(avisos_de_herramienta) == 1 and "ya hiciste este mismo paso (el 1)" in vistos[2]
    # Salió bien: el freno no es un fallo, ni sale en lo hecho (la página decía «Hecho» y «No salió» a la vez)
    assert "ERROR: ya hiciste" not in vistos[2] and len(r["pasos"]) == 1 and "Falló" not in r["resumen"], r
    # Lo que con los mismos argumentos hace otro trabajo (el capítulo siguiente) o lee el estudio, sí se repite
    assert director._repetible("crear_episodio", '{"serie_nombre": "X"}') and director._repetible("listar_series", "{}")
    assert not director._repetible("crear_episodio", '{"serie_nombre": "X", "numero": 2}')
    assert not director._repetible("crear_episodio", '{"serie_nombre": "X", "idea": "encuentra un huevo"}')
    assert not director._repetible("crear_video", '{"prompt": "x"}')
    # Los argumentos al estilo de Python (como los enseña el catálogo) se leen; los sí/no escritos, como sí/no
    assert director._leer_argumentos("{'texto': 'x', 'n': (1, 2), 'ok': True}") == {"texto": "x", "n": [1, 2], "ok": True}
    for malo in ("{texto:", "[1, 2]", "{'a': {1, 2}}", "__import__('os')"):
        try:
            director._leer_argumentos(malo)
            raise AssertionError(malo)
        except ValueError:
            pass

    def con_si_no(a: bool = False, b: bool = True, c: str = "") -> str:
        return ""
    assert director._si_no(con_si_no, {"a": "false", "b": "Sí", "c": "false"}) == {"a": False, "b": True, "c": "false"}
    try:
        director._si_no(con_si_no, {"a": "quizás"})
        raise AssertionError("un sí o no dudoso no se adivina")
    except ValueError as e:
        assert "a debe ser true o false" in str(e)
    # La música de un video, solo un archivo que dio el usuario o que hizo el estudio
    assert director._sin_permiso("crear_video", {"musica": "C:/otro/cancion.mp3"}, "", "")
    assert director._sin_permiso("crear_video", {"musica": "C:/yo/cancion.mp3"}, "", director._norma(
        "C:/yo/cancion.mp3")) is None
    # Sin claves, el Director entero no cabe en la IA gratis (le respondía 413 a todo): le llega la versión compacta
    vistos_gratis, gratis_real, para_real = [], ia._texto_gratis, claves.para
    ia.texto_json, claves.para = _pensar, (lambda uso: None)
    ia._texto_gratis = lambda instrucciones, pedido, esquema: vistos_gratis.append((instrucciones, pedido)) or {
        "mensaje": "Listo.", "herramienta": "", "argumentos": "{}"}
    try:
        historial = [{"rol": "usuario", "texto": "hazme una canción " + "x" * 280},
                     {"rol": "director", "texto": "Listo " + "y" * 280, "hecho": "Hecho: crear_cancion → C:/c.mp3"}] * 3
        assert director.dirigir("hazle el video musical a esa canción", historial)["mensaje"] == "Listo."
        instrucciones, pedido = vistos_gratis[0]
        assert sum(len(m["content"]) for m in ia._mensajes_gratis(instrucciones, pedido, director.ESQUEMA))             <= ia.LIMITE_GRATIS
        assert "Departamentos del estudio" not in instrucciones and "tipo: auto | anuncio" in instrucciones
        assert "C:/c.mp3" in pedido  # la conversación (con la canción) va antes que la memoria
        assert len(director._instrucciones(director.catalogo(), "", director.EJEMPLOS)) > ia.LIMITE_GRATIS  # enteras
        # Si no cabe todo: fuera la memoria antes que la conversación (los especialistas leen la memoria por su
        # cuenta; «a esa canción» solo se entiende con la conversación), y se dice que se recortó
        memo, largo = "recuerdo " * 70, "x" * 1500
        assert not ia.cabe_gratis(director._instrucciones(director.catalogo_corto(), "", ""), director._contexto(
            largo, historial[-director.MAX_HISTORIAL_CORTO:], [], "", memo, corto=True), director.ESQUEMA)
        instr, turno = director._compacto(largo, historial, [], "", memo)
        assert "C:/c.mp3" in turno and "recuerdo recuerdo" not in turno and "no cabe en este turno" in turno \
            and ia.cabe_gratis(instr, turno, director.ESQUEMA)
        # Sin nada guardado, al recortar no se dice que no cupo (sería mentira): «nada guardado» sigue siendo verdad
        assert "no cabe en este turno" not in director._compacto(largo, historial, [], "", "")[1]
        instr, turno = director._compacto("x" * 3500, historial, [], "", memo)
        assert "(no cabe aquí)" in turno or "(solo lo último" in turno, turno[-600:]
        # Los ejemplos se quitan de uno en uno desde el último: todos de golpe se llevaban el de los dibujos animados
        sin_pedido = sum(len(m["content"]) for m in ia._mensajes_gratis(
            f"{director._instrucciones(director.catalogo_corto(), '', director.EJEMPLOS)}\n\n{ia.TEXTO_PLANO}",
            director._contexto("", [], [], "", "", corto=True), director.ESQUEMA))
        instr, _ = director._compacto("x" * (ia.LIMITE_GRATIS - sin_pedido + 10), [], [], "", "")
        assert "gallina detective" in instr and director.EJEMPLOS not in instr \
            and director.EJEMPLOS.rsplit("\n- ", 1)[0] in instr
        # La memoria (600 letras) se quita antes que cualquier ejemplo: después, se perdía también el de los dibujos
        sin_pedido = sum(len(m["content"]) for m in ia._mensajes_gratis(
            f"{director._instrucciones(director.catalogo_corto(), '', director.EJEMPLOS)}\n\n{ia.TEXTO_PLANO}",
            director._contexto("", [], [], "", None, corto=True), director.ESQUEMA))
        instr, turno = director._compacto("x" * (ia.LIMITE_GRATIS - sin_pedido - 5), [], [], "", memo)
        assert director.EJEMPLOS in instr and "no cabe en este turno" in turno and "recuerdo recuerdo" not in turno
        # Y si cabe, la memoria (aunque pase de 120 letras) llega entera, sin el aviso
        instr, turno = director._compacto("hola", [], [], "", "recuerdo " * 20)
        assert "recuerdo recuerdo" in turno and "no cabe en este turno" not in turno and director.EJEMPLOS in instr
    finally:
        ia._texto_gratis, claves.para, ia.texto_json = gratis_real, para_real, _pensar
    try:
        director.dirigir("   ")
        raise AssertionError("un pedido vacío no debe gastar nada")
    except ValueError:
        pass
    # Tras el primer paso, el catálogo corto (enteras solo las usadas y su departamento): el entero son ~2.500 tokens
    # por paso y, en la cuenta gratis de Groq, la respuesta final esperaba el límite por minuto. Si elige una que no
    # vio entera, ese paso se repite con el catálogo entero
    corto = director.catalogo({"crear_serie", "crear_episodio", "listar_series"})
    assert "- crear_episodio(" in corto and "- crear_video: Crea un video completo desde un pedido" in corto
    assert "- crear_video(" not in corto and len(corto) < len(catalogo) * 0.6
    herramientas.TODAS["otra_falsa"] = lambda texto="": json.dumps({"resultados": []})
    pasos_vistos = []

    def elige(instrucciones, pedido, esquema, rapido=False):
        pasos_vistos.append(("- crear_video(" in instrucciones, "- falsa(" in instrucciones, pedido))
        n = len({p for *_, p in pasos_vistos})
        return [{"mensaje": "", "herramienta": "falsa", "argumentos": '{"texto": "a"}'},
                {"mensaje": "", "herramienta": "otra_falsa", "argumentos": "{}"},
                {"mensaje": "Listo.", "herramienta": "", "argumentos": "{}"}][n - 1]
    ia.texto_json, para_real = elige, claves.para
    claves.para = lambda uso: {"proveedor": "groq", "clave": "gsk_prueba", "modelo_texto": "qwen"} \
        if uso == "texto" else None  # lo de Groq: con Claude y con la gratis, siempre el entero (ver dirigir)
    try:
        assert director.dirigir("haz dos cosas")["mensaje"] == "Listo."
    finally:
        claves.para = para_real
    assert [(entero, ve_falsa) for entero, ve_falsa, _ in pasos_vistos] == [
        (True, True), (False, True), (True, True), (False, True)], pasos_vistos
    assert pasos_vistos[1][2] == pasos_vistos[2][2]  # el mismo paso, repetido con el catálogo entero
    # Con Claude, las instrucciones de todos los pasos son las mismas (su caché las lee): catálogo entero siempre
    pasos_vistos.clear()
    claves.para = lambda uso: {"proveedor": "anthropic", "clave": "sk-ant-prueba", "modelo_texto": "claude-opus-5-5"} \
        if uso == "texto" else None
    instrucciones_claude = []
    ia.texto_json = lambda instrucciones, *a, **k: instrucciones_claude.append(instrucciones) or elige(
        instrucciones, *a, **k)
    try:
        assert director.dirigir("haz dos cosas")["mensaje"] == "Listo."
    finally:
        claves.para = para_real
    assert len(instrucciones_claude) == 3 and len(set(instrucciones_claude)) == 1 and "- crear_video(" in \
        instrucciones_claude[0]
finally:
    ia.texto_json = _pensar
    del herramientas.TODAS["falsa"]
    herramientas.TODAS.pop("otra_falsa", None)

# ---------- Voz: solo escucha mientras está activa y se para cuando terminas ----------
silencio, hablando = 0.002, 0.2
por_segundo = int(1 / voz.BLOQUE)
assert not voz.hay_que_parar([silencio] * por_segundo)  # 1 s callado: todavía espera
assert voz.hay_que_parar([silencio] * por_segundo * voz.SIN_VOZ)  # 8 s sin decir nada: deja de escuchar
frase = [silencio] * 6 + [hablando] * 2 * por_segundo
assert not voz.hay_que_parar(frase + [silencio] * por_segundo)  # pausa corta entre palabras: sigue
assert voz.hay_que_parar(frase + [silencio] * int(voz.SILENCIO * por_segundo + 1))  # terminó la frase
assert voz.hay_que_parar([hablando] * por_segundo * voz.MAXIMO)  # nunca más de 30 s
ruido = [0.03, 0.035] * por_segundo  # ventilador: el umbral sube con el ruido de la sala
assert not voz.hay_que_parar(ruido + [0.3] * por_segundo + [0.03] * 4)
assert voz.hay_que_parar(ruido + [0.3] * por_segundo + [0.03] * int(voz.SILENCIO * por_segundo + 1))
assert voz.entender(np.zeros(100, np.float32)) == ""  # un clic sin voz no se manda a transcribir


# Escuchar con un micrófono falso: para sola al terminar la frase, o en cuanto se pide
class Micro:
    def __init__(self, niveles, **_):
        self.niveles = list(niveles)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n):
        v = self.niveles.pop(0) if self.niveles else 0.0
        return np.full((n, 1), v, np.float32), False


import sounddevice  # noqa: E402

# Con qué micrófono escucha: el de Windows por defecto, salvo que esté silenciado. Pasaba en el PC del dueño: el del
# portátil silenciado (y por defecto) y unos audífonos Bluetooth encendidos; el editor grababa con los audífonos y el
# chat decía «silenciado». Se elige sin abrir ninguno. Aquí Windows (Core Audio) y la lista de PortAudio son falsos
from motor import cabina  # noqa: E402

_entrada, _micros, _lista = sounddevice.InputStream, voz.micros_windows, sounddevice.query_devices
_rehacer = sounddevice._terminate, sounddevice._initialize
api = sounddevice.default.hostapi
portatil, audifonos = "Microphone (Realtek(R) Audio)", "Headset Microphone (MI BT 18I Hands-Free AG Audio)"


def lista_pa(*nombres):  # como la da PortAudio con MME (nombres cortados a 31 letras) y otro sistema de audio
    return ([{"name": "Microsoft Sound Mapper - Input", "hostapi": api, "max_input_channels": 2}]
            + [{"name": n[:31], "hostapi": api, "max_input_channels": 1} for n in nombres]
            + [{"name": audifonos, "hostapi": api + 1, "max_input_channels": 1}])


abiertos, oidos, rehechos = [], [], []
sounddevice.InputStream = lambda **k: abiertos.append(k) or Micro(frase + [silencio] * 100)
# El de PortAudio al abrir la app: el 1 de lista_pa (el portátil), sea cual sea el de este PC. default.device se
# cambia por dentro (es el mismo objeto): se guarda una copia de lo que tenía para dejarlo igual
_por_defecto, _vistos = list(sounddevice.default.device._pair), voz._VISTOS[0]
sounddevice.default.device = (1, None)
try:
    # PortAudio leyó estos dos al abrirse (voz.portaudio lo apunta): el primer «Hablar» no rehace su lista (mientras se
    # rehace, lo que dices se pierde). El PortAudio de este PC nunca se rehace desde aquí
    sounddevice._terminate, sounddevice._initialize = lambda: rehechos.append(1), lambda: None
    voz._VISTOS[0] = sorted([portatil, audifonos])
    voz.micros_windows = lambda: [(portatil, True, {"consola", "multimedia"}), (audifonos, False, {"comunicaciones"})]
    sounddevice.query_devices = lambda: lista_pa(portatil, audifonos)
    assert len(voz.escuchar(threading.Event(), micro=oidos.append))
    assert abiertos[-1]["device"] == 2 and oidos == [audifonos], (abiertos[-1], oidos)
    # Si el de por defecto no está silenciado, escucha con él, como siempre (y no hay nada que decir)
    voz.micros_windows = lambda: [(portatil, False, {"consola", "multimedia"}), (audifonos, False, {"comunicaciones"})]
    voz.escuchar(threading.Event(), micro=oidos.append)
    assert abiertos[-1]["device"] is None and oidos == [audifonos] and rehechos == []
    # Los audífonos se encendieron con la app abierta: PortAudio aún no los tiene y se rehace su lista...
    lista = [lista_pa(portatil)]
    sounddevice.query_devices = lambda: lista[0]
    sounddevice._terminate = lambda: rehechos.append(1)
    sounddevice._initialize = lambda: lista.__setitem__(0, lista_pa(portatil, audifonos))
    voz.micros_windows = lambda: [(portatil, True, {"consola"}), (audifonos, False, {"comunicaciones"})]
    voz.escuchar(threading.Event())
    assert rehechos == [1] and abiertos[-1]["device"] == 2
    # ...salvo con algo grabando (una toma de la cabina): rehacerla lo cortaría. Entonces avisa, sin abrir nada
    lista[0], antes = lista_pa(portatil), len(abiertos)
    with voz.micro_abierto():
        try:
            voz.escuchar(threading.Event())
            raise AssertionError("con otra grabación abierta no debe rehacer la lista")
        except voz.MicroSilenciado:
            pass
    assert rehechos == [1] and len(abiertos) == antes and voz._EN_USO[0] == 0
    # Todos silenciados: avisa al momento, sin abrir ninguno
    voz.micros_windows = lambda: [(portatil, True, {"consola"}), (audifonos, True, {"comunicaciones"})]
    try:
        voz.escuchar(threading.Event())
        raise AssertionError("con el micro silenciado en Windows debe avisar al momento")
    except voz.MicroSilenciado as e:
        assert str(e) == voz.SILENCIADO() and "Configuración" in str(e) and len(abiertos) == antes
    # Ningún micrófono en Windows: lo dice PortAudio («No encuentro un micrófono»), no «silenciado»
    voz.micros_windows = lambda: []
    assert voz.elegir_micro() == (None, None)
    # La cabina graba con el mismo micrófono que funciona («Micrófono por defecto» con el del portátil silenciado
    # grababa silencio), o con el que eligió por su nombre; mientras graba, nadie rehace la lista de PortAudio
    voz.micros_windows = lambda: [(portatil, True, {"consola"}), (audifonos, False, {"comunicaciones"})]
    sounddevice.query_devices = lambda: lista_pa(portatil, audifonos)
    flujos, _flujo = [], sounddevice.Stream

    class Flujo:
        latency, active = (0.0, 0.0), False

        def __init__(self, **k):
            flujos.append((k["device"], voz._EN_USO[0]))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    pista = cabina.escribir(tmp / "pista.wav", np.zeros((2, 4410), np.float32))
    sounddevice.Stream = Flujo
    try:
        cabina.grabar(pista, tmp / "toma1.wav", threading.Event())
        cabina.grabar(pista, tmp / "toma2.wav", threading.Event(), portatil[:31])
        try:
            cabina.grabar(pista, tmp / "toma3.wav", threading.Event(), "Microphone (USB que ya no está)")
            raise AssertionError("un micrófono que ya no está debe avisar")
        except RuntimeError as e:
            assert "USB que ya no está" in str(e), e
    finally:
        sounddevice.Stream = _flujo
    assert flujos == [((2, None), 1), ((1, None), 1)] and voz._EN_USO[0] == 0, flujos
    # Nunca escucha por lo que graba el sonido del PC (Mezcla estéreo, un cable virtual) ni por unos altavoces: con el
    # micrófono silenciado, eso metía en el chat lo que sonara en el PC
    mezcla, cable, linea = "Stereomix (Realtek(R) Audio)", "CABLE Output (VB-Audio Virtual Cable)", "Line (UMC204HD)"
    otro, salida = "USB Audio Device", "Speakers (USB Audio)"
    sounddevice.query_devices = lambda: lista_pa(portatil, mezcla, cable, linea, audifonos, otro, salida)
    voz.micros_windows = lambda: [(portatil, True, {"consola"}, 4), (mezcla, False, set(), 4), (cable, False, set(), 4),
                                  (salida, False, set(), 1)]
    try:
        voz.elegir_micro()
        raise AssertionError("el sonido del PC no es un micrófono")
    except voz.MicroSilenciado:
        pass
    # Una interfaz de audio que Windows llama «Line (…)» sí vale (se graba la voz con ella), pero la última
    voz.micros_windows = lambda: [(portatil, True, {"consola"}, 4), (linea, False, set(), 2), (mezcla, False, set(), 4)]
    assert voz.elegir_micro() == (4, linea)
    # Entre otros vivos sin rol, primero el que Windows dice que es un micrófono (aquí, los audífonos), luego el que no
    # dice su tipo y al final la línea
    voz.micros_windows = lambda: [(portatil, True, {"consola"}, 4), (linea, False, set(), 2), (otro, False, set(), None),
                                  (audifonos, False, set(), 5)]
    assert voz.elegir_micro() == (5, audifonos)
    voz.micros_windows = lambda: [(portatil, True, {"consola"}, 4), (linea, False, set(), 2), (otro, False, set(), 10)]
    assert voz.elegir_micro() == (6, otro)
    # Windows cambió de micrófono por defecto con la app abierta: se abre ese por su nombre, no el que PortAudio leyó
    # al abrirse (sounddevice.default.device[0] es el del portátil)
    sounddevice.query_devices = lambda: lista_pa(portatil, audifonos)
    voz.micros_windows = lambda: [(portatil, False, set(), 4), (audifonos, False, {"consola"}, 5)]
    assert voz.elegir_micro() == (2, audifonos)
    # Dos micrófonos con el mismo nombre: la cabina graba con el elegido en su lista, no siempre con el primero
    sounddevice.query_devices = lambda: lista_pa(portatil, "USB Mic", "USB Mic")
    assert (voz.indice_micro("USB Mic"), voz.indice_micro("USB Mic", 1), voz.indice_micro("USB Mic", 2)) == (2, 3, None)
    flujos.clear()
    sounddevice.Stream = Flujo
    try:
        for elegido in (("USB Mic", 1), ["USB Mic", 1], ("USB Mic", 0)):  # como lo guarda su lista (tupla o lista)
            cabina.grabar(pista, tmp / "toma5.wav", threading.Event(), elegido)
    finally:
        sounddevice.Stream = _flujo
    assert [f[0] for f in flujos] == [(3, None), (3, None), (2, None)], flujos
    # Un micrófono desenchufado, u otro conectado, con la app abierta: PortAudio tiene su lista vieja y sus números
    # apuntan a otro aparato (se grababa con el del portátil sin aviso). La cabina la pone al día si Windows tiene
    # otros micrófonos: si el elegido ya no está, lo dice sin abrir nada; si cambió de número, graba con él
    muertos, hay_salida = {2}, [True]

    class Viejo(Flujo):
        def __init__(self, **k):
            super().__init__(**k)
            if k["device"][0] in muertos:
                raise sounddevice.PortAudioError("Invalid device [PaErrorCode -9996]")

    def consulta(*a, kind=None, **k):
        if kind == "output" and not hay_salida[0]:
            raise sounddevice.PortAudioError("Error querying device -1")
        return lista[0] if kind is None else {"name": "Speakers"}
    usb, otro_usb = ("USB Mic", False, set(), 4), ("Otro", False, set(), 4)
    sounddevice.query_devices, sounddevice.Stream = consulta, Viejo
    try:
        casos = (([(portatil, False, {"consola"}, 4)], lista_pa(portatil), "ya no está conectado", []),
                 ([(portatil, False, {"consola"}, 4), otro_usb, usb], lista_pa(portatil, "Otro", "USB Mic"), None,
                  [(3, None)]))
        for windows, despues, sale, abiertos_ok in casos:
            lista[0], flujos[:], voz._VISTOS[0] = lista_pa(portatil, "USB Mic"), [], ["USB Mic", portatil]
            voz.micros_windows = lambda windows=windows: windows
            sounddevice._initialize = lambda despues=despues: lista.__setitem__(0, despues)
            try:
                cabina.grabar(pista, tmp / "toma6.wav", threading.Event(), ("USB Mic", 0))
                assert sale is None, "debía avisar"
            except RuntimeError as e:
                assert sale and sale in str(e) and "USB Mic" in str(e), e
            assert [f[0] for f in flujos] == abiertos_ok, flujos
        # Sin cambios en Windows no se rehace nada... salvo si abrirlo falla igual: se rehace una vez y se vuelve a
        # elegir (antes, el error en crudo de PortAudio)
        lista[0], flujos[:] = lista_pa(portatil, "USB Mic"), []
        cabina.grabar(pista, tmp / "toma6.wav", threading.Event(), ("USB Mic", 0))
        assert [f[0] for f in flujos] == [(2, None), (3, None)], flujos
        # Con el de por defecto que no abre: el aviso de siempre, no el error de PortAudio; y si lo que falta es la
        # salida (la pista no tiene dónde sonar), se dice eso y no se culpa al micrófono
        muertos.add(None)
        voz.micros_windows = lambda: [(portatil, False, {"consola"}, 4)]
        sounddevice._initialize = lambda: lista.__setitem__(0, lista_pa(portatil))
        for salida, sale in ((True, "No encuentro un micrófono que funcione"), (False, "No hay dónde sonar la pista")):
            hay_salida[0] = salida
            try:
                cabina.grabar(pista, tmp / "toma7.wav", threading.Event())
                raise AssertionError("sin poder abrir, la cabina debe avisar")
            except RuntimeError as e:
                assert sale in str(e), e
    finally:
        sounddevice.Stream = _flujo
    assert voz._EN_USO[0] == 0
    # En la cabina, el aviso habla de su botón («Grabar»), no del «Hablar» del chat de voz
    voz.micros_windows = lambda: [(portatil, True, {"consola"}, 4)]
    try:
        cabina.grabar(pista, tmp / "toma4.wav", threading.Event())
        raise AssertionError("con todo silenciado, la cabina debe avisar sin grabar")
    except voz.MicroSilenciado as e:
        assert "«Grabar»" in str(e) and "«Hablar»" not in str(e), e
finally:
    sounddevice.InputStream, sounddevice.query_devices = _entrada, _lista
    sounddevice._terminate, sounddevice._initialize = _rehacer
    sounddevice.default.device._pair[:] = _por_defecto
    voz._VISTOS[0] = _vistos
reales = _micros()  # el Core Audio real responde sin grabar (y nunca tumba la app)
assert reales is None or all(isinstance(n, str) and isinstance(m, bool) and isinstance(r, set)
                             and (f is None or isinstance(f, int)) for n, m, r, f in reales)
voz.micros_windows = lambda: None  # no se sabe (otro sistema): el de por defecto y decide lo que llega, como antes
try:
    sounddevice.InputStream = lambda **k: Micro(frase + [silencio] * 100)
    niveles = []
    audio = voz.escuchar(threading.Event(), niveles.append)
    assert len(audio) == len(niveles) * int(voz.SR * voz.BLOQUE) and len(niveles) < len(frase) + 100
    assert max(niveles) == 1.0 or max(niveles) > 0.5
    parar = threading.Event()
    parar.set()
    assert len(voz.escuchar(parar)) == 0  # desactivado: no graba nada
finally:
    sounddevice.InputStream = _entrada


# Con muestras de verdad, bloque a bloque como las da sounddevice (n, 1) float32: algo con forma de habla (sílabas
# con pausas) sobre el ruido de un micro de portátil. Medido con voz de Edge: a -30 dBFS de pico y un «sí» corto, el
# umbral de antes (0.012, 0.25 s de voz) no oía nada y tras 8 s decía «No te entendí» fuera de la vista
def habla(pico_db, segundos=2.0, ruido_db=-66.0, antes=0.7, despues=9.0):  # un micro vivo nunca da ceros
    t = np.arange(int(voz.SR * segundos)) / voz.SR
    silabas = np.sqrt(np.clip(np.sin(2 * np.pi * 2.5 * t), 0, None))  # 5 sílabas por segundo, con pausas
    x = silabas * sum(np.sin(2 * np.pi * f * t) / k for k, f in enumerate((140, 280, 420, 560), 1))
    x = x / np.abs(x).max() * 10 ** (pico_db / 20)
    total = np.concatenate([np.zeros(int(voz.SR * antes)), x, np.zeros(int(voz.SR * despues))])
    return (total + np.random.default_rng(1).normal(0, 10 ** (ruido_db / 20), len(total))).astype(np.float32)


class MicroDeVerdad(Micro):
    def __init__(self, muestras, **_):
        self.muestras, self.lecturas = muestras, 0

    def read(self, n):
        bloque = self.muestras[self.lecturas * n:(self.lecturas + 1) * n]
        self.lecturas += 1
        return np.pad(bloque, (0, n - len(bloque))).reshape(-1, 1), False


def oir(muestras):
    micro = MicroDeVerdad(muestras)
    sounddevice.InputStream = lambda **k: micro
    niveles = []
    try:
        return voz.escuchar(threading.Event(), niveles.append), round(micro.lecturas * voz.BLOQUE, 2), niveles
    finally:
        sounddevice.InputStream = _entrada


# -34 dBFS aquí da los mismos trozos (hasta 0.011) que la voz de Edge a -30 dBFS
for pico, segundos, ruido_db in ((-34, 2.0, -66), (-6, 2.0, -66), (-20, 0.3, -66), (-30, 0.3, -66),
                                 (-12, 2.0, -39)):  # baja, normal, un «sí» corto, uno bajito, con ventilador
    audio, oido, niveles = oir(habla(pico, segundos, ruido_db))
    assert len(audio) and oido < 0.7 + segundos + voz.SILENCIO + 0.5, (pico, segundos, ruido_db, oido)
    assert max(niveles) > 0.2, max(niveles)  # la luz late también con un micro bajo
for muestras in (habla(-80), habla(-30, ruido_db=-31)):  # nadie habla, o la voz no sale del ruido: no se manda nada
    audio, oido, _ = oir(muestras)
    assert len(audio) == 0 and oido == voz.SIN_VOZ, oido
assert len(oir(habla(-6, 0.05))[0]) == 0  # un clic de teclado no es voz
# Micro silenciado o bloqueado en Windows: llegan ceros. Se dice enseguida, no tras 8 s de luz sin respuesta
try:
    oir(np.zeros(voz.SR * 12, np.float32))
    raise AssertionError("con el micro silenciado debe avisar")
except RuntimeError as e:
    assert "silenciado o bloqueado" in str(e) and "Privacidad" in str(e), e
micro = MicroDeVerdad(np.zeros(voz.SR * 12, np.float32))
sounddevice.InputStream = lambda **k: micro
try:
    voz.escuchar(threading.Event())
except RuntimeError:
    # cuando si no se diría «No te escuché»: un micro vivo con silencio digital no da una falsa alarma antes
    assert abs(micro.lecturas * voz.BLOQUE - voz.SIN_SONIDO) < 1e-9 and voz.SIN_SONIDO == voz.SIN_VOZ, micro.lecturas
finally:
    sounddevice.InputStream = _entrada
# Ruido de sala que sube y baja después de hablar: el umbral sube con tu voz y para a los SILENCIO s, no a los 30
niveles = [0.002] * 10 + [0.06] * 20 + [0.004 + 0.003 * (i % 2) for i in range(40)]
assert next(i for i in range(10, len(niveles) + 1) if voz.hay_que_parar(niveles[:i])) * voz.BLOQUE < 3
# Sin micrófono (o desactivado): PortAudio dice «device -1»; el usuario lee qué hacer
sounddevice.InputStream = lambda **k: (_ for _ in ()).throw(sounddevice.PortAudioError("Error querying device -1"))
try:
    voz.escuchar(threading.Event())
    raise AssertionError("sin micrófono debe avisar")
except RuntimeError as e:
    assert str(e).startswith("No encuentro un micrófono que funcione") and "device -1" in str(e), e
finally:
    sounddevice.InputStream = _entrada

# Whisper se carga una sola vez aunque lo pidan a la vez la voz (mientras hablas) y la transcripción
import faster_whisper  # noqa: E402

_modelo, cargas = faster_whisper.WhisperModel, []
faster_whisper.WhisperModel = lambda *a, **k: (cargas.append(k), threading.Event().wait(0.2), "modelo")[-1]
ia._WHISPER.pop("small", None)
try:
    hilos = [threading.Thread(target=ia.whisper) for _ in range(3)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert len(cargas) == 1 and cargas[0]["revision"] == ia.WHISPER_REVISION and ia.whisper() == "modelo"
    assert ia.whisper_descargado()
finally:
    faster_whisper.WhisperModel = _modelo
    ia._WHISPER.pop("small", None)

# ---------- Herramienta del editor: une fotos y videos y exporta ----------
edicion.CARPETA = tmp / "ediciones"
foto = tmp / "foto.png"
foto.write_bytes(png("#FF4D8D", 320, 320))
musica = tmp / "musica.wav"
video.ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=20", musica)
r = json.loads(herramientas.editar_video([str(foto), str(foto)], nombre="Prueba", formato="1:1", musica=str(musica),
                                         calidad="720p"))
salida = Path(r["resultados"][0]["archivo"])
assert salida.is_file() and abs(video.duracion(salida) - 2 * edicion.IMAGEN) < 0.3, video.duracion(salida)
proyecto = edicion.abrir(Path(r["carpeta"]))  # queda guardado para retocarlo a mano en el editor
assert len(proyecto["clips"]) == 2 and proyecto["audios"][0]["hasta"] <= 2 * edicion.IMAGEN + 0.01
for malo in ([], "no-es-lista", [str(tmp / "no_existe.png")], ["datos/claves.json"]):
    try:
        herramientas.editar_video(malo)
        raise AssertionError(f"debió rechazar {malo!r}")
    except ValueError:
        pass

# ---------- La interfaz: chat, ejemplos, luz y menú que se ilumina ----------
from ui.brillo import Brillo  # noqa: E402
from ui.paginas import director as pagina_director  # noqa: E402
from ui.paginas.director import PaginaDirector  # noqa: E402

pagina = PaginaDirector()
pagina.brillo = Brillo(pagina)
pagina.resize(1100, 900)
pagina.show()
ejemplos = pagina_director.ejemplos()
assert all((pagina_director.EJEMPLOS / f"{e['id']}.mp4").is_file() for e in ejemplos)
disenos_ej = pagina_director.disenos()
assert all(pagina_director.foto(e).is_file() for e in disenos_ej)
# Los videos hechos pegando fotos (sin movimiento), la portada de presentación y el post del café (casi igual que su
# anuncio) ya no son ejemplos
assert not {"lugares-rd", "anuncio-cafe", "presentacion-rafaga", "post-cafe"} & {e["id"] for e in ejemplos + disenos_ej}
if disenos_ej:  # los diseños de ejemplo se abren en grande, sin bloquear la app
    from PySide6.QtWidgets import QLabel  # noqa: E402

    from ui.comun import ver_imagen  # noqa: E402
    visor = ver_imagen(pagina, pagina_director.foto(disenos_ej[0]), disenos_ej[0]["titulo"])
    assert visor.isVisible() and not visor.findChild(QLabel).pixmap().isNull()
    visor.close()
if ejemplos:  # en su ventana, con sonido: la página ya no tiene un reproductor que le quite sitio al chat
    visto = pagina.ver_ejemplo(ejemplos[0])
    assert visto.reproductor.isVisible() and visto.reproductor.resultados[0]["archivo"].endswith(".mp4")
    visto.close()
    # La galería es la misma de Inicio (una sola pieza para todas): videos y diseños intercalados en una fila del
    # mismo alto; se mueven con su GIF y el clic derecho deja su pedido escrito, sin enviar
    from PySide6.QtWidgets import QMenu  # noqa: E402
    tarjetas = pagina.findChildren(pagina_director.Pieza)
    assert len(tarjetas) == len(ejemplos) + len(disenos_ej) and len({b.height() for b in tarjetas}) == 1
    assert [b.e["id"] for b in tarjetas][:2] == [ejemplos[0]["id"], disenos_ej[0]["id"]]
    for b in tarjetas:
        assert bool(b.gif) == (pagina_director.EJEMPLOS / f"{b.e['id']}.gif").is_file(), b.e["id"]
        # lo vertical, como mucho 3:4 (a 9:16 era una tira); de los videos, sin la franja de sus subtítulos
        assert b.width() >= round(b.height() * 0.75) - 1, b.e["id"]
        assert b.alto_util == (pagina_director.RECORTE_SUBTITULOS if b.es_video else 1), b.e["id"]
    # Las flechas ‹ ›, en la cabecera con la casilla y «Ver todo» (centradas con ellos), no en una línea propia
    from PySide6.QtWidgets import QPushButton  # noqa: E402
    botones = {b.accessibleName() or b.text(): b for b in pagina.galeria.findChildren(QPushButton)}
    centro = botones["Ver todo"].geometry().center().y()
    for nombre in ("Ver anteriores", "Ver siguientes"):
        flecha = botones[nombre]
        assert flecha.parentWidget() is botones["Ver todo"].parentWidget(), nombre
        assert abs(flecha.geometry().center().y() - centro) <= 1, nombre
    tarjetas[0].findChild(QMenu).actions()[0].trigger()
    assert pagina.pedido.text() == ejemplos[0]["pedido"] and not pagina.ocupado()
    pagina.pedido.clear()
    # Oculta, su vigilancia se para y nada se mueve; al volver, sigue
    assert pagina.vigia.isActive()
    pagina.hide()
    assert not pagina.vigia.isActive() and not [b for b in tarjetas if pagina_director.corriendo(b)]
    pagina.show()
    assert pagina.vigia.isActive()

from PySide6.QtWidgets import QLabel, QPushButton  # noqa: E402

_dirigir, recibido = director.dirigir, {}
_abrir_varios = pagina_director.QFileDialog.getOpenFileNames
try:
    director.dirigir = lambda pedido, historial, al_usar, aviso, **k: (
        recibido.update(k, pedido=pedido), al_usar("crear_diseno"), aviso("trabajando", 0.5),
        {"mensaje": "Hecho <b>sin HTML</b>", "pasos": [{"herramienta": "editar_video", "resultado": "{}"}],
         "formato": "9:16",
         "resultados": [{"archivo": str(salida), "titulo": "Mi video", "descripcion": "", "hashtags": []}]})[-1]
    usadas = []
    pagina.usando.connect(usadas.append)
    # Adjuntar: cualquier archivo (también un texto con el encargo), cada uno a la vista con su miniatura y su «×»
    brief = tmp / "encargo.txt"
    brief.write_text("Hamburguesa con queso, para Instagram", encoding="utf-8")
    pagina_director.QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: ([str(foto), str(brief)], ""))
    pagina._adjuntar()
    assert pagina.adjuntos == [str(foto), str(brief)] and pagina.caja_adjuntos.isVisibleTo(pagina)
    vistas = pagina.caja_adjuntos.findChildren(pagina_director.Miniatura)
    assert [v.ruta for v in vistas] == [foto, None]  # el texto, con el icono de su tipo
    quitar = [b for b in pagina.caja_adjuntos.findChildren(QPushButton) if b.accessibleName() == "Quitar encargo.txt"]
    quitar[0].click()
    assert pagina.adjuntos == [str(foto)]
    # Soltado en la caja (o pegado con Ctrl+V): se adjunta con su ficha, no se escribe «file:///…»; un enlace web, sí
    from PySide6.QtCore import QMimeData, QUrl  # noqa: E402
    soltado = QMimeData()
    soltado.setUrls([QUrl.fromLocalFile(str(brief))])
    assert pagina.pedido.canInsertFromMimeData(soltado)
    pagina.pedido.insertFromMimeData(soltado)
    assert pagina.pedido.text() == "" and pagina.adjuntos == [str(foto), brief.as_posix()]
    assert pagina.fila_adjuntos.count() == 3  # sus dos fichas y el relleno
    web = QMimeData()
    web.setUrls([QUrl("https://ejemplo.com/foto")])
    web.setText("https://ejemplo.com/foto")
    pagina.pedido.insertFromMimeData(web)
    assert pagina.pedido.text() == "https://ejemplo.com/foto" and len(pagina.adjuntos) == 2
    pagina.pedido.setText("hazme un post")
    pagina.enviar()
    assert not pagina.enviar_btn.isEnabled() and pagina.pedido.text() == "" and pagina.caja_adjuntos.isHidden()
    assert not pagina.nueva.isEnabled()  # mientras trabaja, la conversación no se puede vaciar
    pagina.tarea.wait(10_000)
    for _ in range(20):
        app.processEvents()
    assert usadas == ["crear_diseno"] and pagina.enviar_btn.isEnabled() and pagina.nueva.isEnabled()
    assert recibido["adjuntos"] == [str(foto), brief.as_posix()]
    assert str(foto).replace("\\", "\\\\") in recibido["pedido"]
    # Lo que dice el texto adjunto le llega al Director (no solo su nombre), después de la lista de rutas
    assert recibido["pedido"].endswith("Texto de encargo.txt:\nHamburguesa con queso, para Instagram")
    texto = pagina.chat.toPlainText()
    assert "Hecho <b>sin HTML</b>" in texto and "foto.png" in texto  # lo de la IA se ve tal cual, nunca como HTML
    assert "Archivos que te doy" not in texto and "Hamburguesa" not in texto  # es para la IA, no para la burbuja
    assert pagina.historial[0]["rol"] == "usuario" and "foto.png" in pagina.historial[0]["texto"]
    assert pagina.historial[0]["adjuntos"] == [str(foto), brief.as_posix()]
    assert {k: v for k, v in pagina.historial[-1].items() if k != "resultados"} == {
        "rol": "director", "texto": "Hecho <b>sin HTML</b>", "hechas": ["editar_video"]}
    assert [x["titulo"] for x in pagina.historial[-1]["resultados"]] == ["Mi video"]
    # La foto adjunta, en tu burbuja; lo hecho, en el chat (en su tarjeta), y la portada con la galería ya no está
    tuyo, suyo = pagina.chat.mensajes()[-2:]
    assert tuyo.tuyo and [v.ruta for v in tuyo.findChildren(pagina_director.Miniatura)] == [foto, None]
    assert [t.findChild(QLabel, "resultado_titulo").text() for t in suyo.findChildren(
        pagina_director.TarjetaResultado)] == ["Mi video"]
    assert pagina.adjuntos == [] and not pagina.galeria.isVisible() and not pagina.vigia.isActive()
    pagina.hide()
    pagina.show()
    assert not pagina.vigia.isActive()  # sin portada no hay galería que mover
finally:
    director.dirigir = _dirigir
    pagina_director.QFileDialog.getOpenFileNames = _abrir_varios

# La luz: se enciende, late con la voz y se apaga sola sin tapar los clics
brillo = pagina.brillo
brillo.poner("escuchando")
brillo.oir(0.9)
for _ in range(10):
    brillo._paso()
assert brillo.isVisible() and brillo.fuerza > 0.5 and brillo.geometry() == pagina.rect()
pagina.grab()  # se pinta sin errores
brillo.poner("hablando")
brillo._paso()
assert brillo.nivel >= 0.35
brillo.poner(None)
for _ in range(60):
    brillo._paso()
assert not brillo.isVisible() and not brillo.reloj.isActive()
pagina.resize(900, 700)
app.processEvents()
assert brillo.geometry() == pagina.rect()  # sigue el tamaño de la ventana

# La ventana: el Director es la primera página y el menú se ilumina en la página que usa
import app as aplicacion  # noqa: E402

ventana = aplicacion.Ventana()
assert ventana.orden[0] is ventana.inicio and ventana.orden[1] is ventana.director  # Inicio va primero
assert ventana.director.brillo is not None
ventana._iluminar("editar_video")
assert [b.text() for b in ventana.grupo.buttons() if b.graphicsEffect()] == ["Editor de video"]
ventana._iluminar(None)
assert not any(b.graphicsEffect() for b in ventana.grupo.buttons())
assert set(pagina_director.PAGINA) == set(herramientas.TODAS)  # cada herramienta tiene su página que iluminar

# Ctrl+Espacio desde cualquier página: mantenerlo pulsado mientras hablas no enciende y apaga la escucha (Windows
# repite la tecla), y el estado se ve sin desplazar nada: a 1280×720 al 150 % (~650 px de alto) quedaba por debajo de
# la pantalla y ningún aviso de la voz se veía. Sin voz, se avisa en el chat y en voz alta, y la luz se apaga.
import time  # noqa: E402

from PySide6.QtCore import QPoint, QUrl  # noqa: E402
from PySide6.QtGui import QShortcut  # noqa: E402


def esperar(listo, segundos=10):
    fin = time.time() + segundos
    while not listo():
        assert time.time() < fin, "no llegó a tiempo"
        app.processEvents()
        time.sleep(0.01)


atajos = [a for a in ventana.findChildren(QShortcut) if a.key().toString() == "Ctrl+Space"]
assert len(atajos) == 1 and not atajos[0].autoRepeat()
d = ventana.director
area = ventana.paginas.widget(ventana.orden.index(d))
guardadas, oyendo, leidos = (voz.preparar, voz.escuchar, voz.entender, voz.hablar), threading.Event(), []
voz.preparar = lambda: None  # Whisper no se carga en las pruebas
voz.escuchar = lambda detener, nivel=None, dispositivo=None, micro=None: (oyendo.set(), detener.wait(10), np.zeros(0))[-1]
voz.entender = lambda audio: ""
voz.hablar = lambda texto: leidos.append(texto) or (_ for _ in ()).throw(RuntimeError("sin red en las pruebas"))
try:
    ventana.resize(1280, 650)
    ventana.show()
    ventana.ir_a(0)
    atajos[0].activated.emit()
    assert oyendo.wait(5) and area.widget() is d and ventana.paginas.currentWidget() is area
    esperar(lambda: d.estado.isVisible())
    arriba = d.estado.mapTo(area.viewport(), QPoint(0, 0)).y()
    assert area.verticalScrollBar().maximum() == 0  # la página no se desplaza: el chat se desplaza solo
    assert d.estado.text().startswith("Te escucho") and 0 <= arriba <= area.viewport().height() - d.estado.height()
    d.alternar_voz()  # «Parar» sin haber dicho nada
    esperar(lambda: not d.escucha.isRunning() and leidos and not (d.lectura and d.lectura.isRunning()))
    app.processEvents()
    aviso = "No te escuché bien. Habla cerca del micrófono (o súbele el volumen en Windows) y pulsa «Hablar» otra vez."
    assert d.chat.toPlainText().endswith(aviso) and leidos == [aviso] and d.estado.text() == "", d.estado.text()
    assert d.brillo.apagando and d.micro.text().endswith("Hablar")
    # Entendiendo (con ruido de fondo puede tardar un minuto): pulsar otra vez lo abandona y lo que entienda no llega
    soltar, entendio = threading.Event(), threading.Event()
    voz.escuchar = lambda detener, nivel=None, dispositivo=None, micro=None: np.full(voz.SR, 0.1, np.float32)
    voz.entender = lambda audio: (soltar.wait(10), entendio.set(), "hazme un post")[-1]
    chat_antes = d.chat.toPlainText()
    d.alternar_voz()
    esperar(lambda: d.escucha is not None and not d.escucha.oyendo)
    hilo = d.escucha
    d.alternar_voz()
    assert d.escucha is None and d.micro.text().endswith("Hablar") and hilo in d._viejas
    soltar.set()
    assert entendio.wait(5)
    esperar(lambda: not hilo.isRunning())
    app.processEvents()
    assert d.chat.toPlainText() == chat_antes and d.pedido.text() != "hazme un post"
    # Un MP3 que no se puede reproducir solo da error (sin cambiar de estado): la luz no se queda encendida
    malo = tmp / "respuesta-rota.mp3"
    malo.write_bytes(b"no es un mp3" * 100)
    d.salida.setMuted(True)
    d.brillo.poner("pensando")
    d.altavoz.setSource(QUrl.fromLocalFile(str(malo)))
    d.altavoz.play()
    esperar(lambda: d.brillo.apagando, 5)
    d.altavoz.setSource(QUrl())
    # Micro silenciado en Windows: se dice también en voz alta (si no, el asistente parecía mudo) y la ventana lleva a
    # los ajustes de sonido; otro fallo del micro no ofrece ese botón
    _mensaje, ventanas, leidos[:] = pagina_director.mensaje, [], []
    pagina_director.mensaje = lambda padre, titulo, texto, icono=None, botones=(): ventanas.append((texto, botones))
    try:
        d._micro_fallo(voz.SILENCIADO())
        d._micro_fallo("No encuentro un micrófono que funcione: conéctalo o actívalo en Windows (x).")
    finally:
        pagina_director.mensaje = _mensaje
    assert [b[0] for b in ventanas[0][1]] == ["Abrir ajustes de sonido"] and ventanas[1][1] == []
    esperar(lambda: len(leidos) == 2)  # cada aviso se lee en su hilo: con el PC cargado el orden puede cambiar
    assert voz.SILENCIADO() in leidos and d.micro.text().endswith("Hablar")
finally:
    voz.preparar, voz.escuchar, voz.entender, voz.hablar = guardadas
ventana.close()

# ---------- El chat a página completa: medidas, teclado, tarjetas, descargar y la conversación guardada ----------
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QDialog, QFileDialog  # noqa: E402

from ui import comun  # noqa: E402


def se_ve(w, area) -> bool:
    y = w.mapTo(area.viewport(), QPoint(0, 0)).y()
    return w.isVisible() and 0 <= y and y + w.height() <= area.viewport().height()


director.dirigir = lambda pedido, historial, al_usar, aviso, **k: (
    recibido.update(k, pedido=pedido), {"mensaje": "Listo", "pasos": [], "formato": "1:1", "resultados": []})[-1]
try:
    for ancho, alto in ((1280, 650), (1920, 1080)):  # 1280×650: lo que le queda a la página a 1280×720 al 150 %
        ventana = aplicacion.Ventana()
        ventana.resize(ancho, alto)
        ventana.show()
        d = ventana.director
        ventana.ir_a(ventana.orden.index(d))
        area = ventana.paginas.currentWidget()
        app.processEvents()
        caja = d.pedido.parentWidget()
        # Sin mensajes: la portada con la galería, y la caja del pedido entera a la vista sin desplazar la página
        assert d.galeria.isVisible() and d.vigia.isActive() and se_ve(caja, area), (ancho, alto)
        assert area.verticalScrollBar().maximum() == 0 and d.chat.columna.width() <= pagina_director.ANCHO_CHAT
        assert abs(caja.geometry().center().x() - d.width() / 2) <= 2  # centrada, como la columna del chat
        # Un pedido largo (de Inicio, con sus escenas en líneas) se ve entero hasta 6 líneas y luego se desplaza
        una = d.pedido.height()
        d.pedido.setText("ESCENA 1: ingredientes\nESCENA 2: el montaje\nESCENA 3: el final")
        tres = d.pedido.height()
        d.pedido.setText("\n".join(f"ESCENA {n}" for n in range(7)))
        siete = d.pedido.height()
        d.pedido.setText("\n".join(f"ESCENA {n}" for n in range(20)))
        app.processEvents()
        assert una < tres < siete == d.pedido.height() and se_ve(caja, area), (una, tres, siete)
        assert area.verticalScrollBar().maximum() == 0
        # Mayús+Intro, otra línea; Intro lo manda. La portada se va y el chat ocupa la página
        d.pedido.setText("una taza de café")
        QTest.keyClick(d.pedido, Qt.Key_Return, Qt.ShiftModifier)
        QTest.keyClicks(d.pedido, "humeante")
        assert d.pedido.text() == "una taza de café\nhumeante" and not d.ocupado()
        QTest.keyClick(d.pedido, Qt.Key_Return)
        esperar(lambda: not d.ocupado() and d.enviar_btn.isEnabled())
        d._decir("Tú", "ahora anímala, que salga el humo")
        app.processEvents()
        assert recibido["pedido"] == "una taza de café\nhumeante"
        assert not d.galeria.isVisible() and not d.vigia.isActive() and se_ve(caja, area)
        assert area.verticalScrollBar().maximum() == 0 and d.chat.height() >= 0.6 * area.viewport().height()
        # Tu burbuja a la derecha de la columna, del ancho de su texto (una línea); la respuesta, a la izquierda
        tuyo, suyo, corto = d.chat.mensajes()
        derecha = tuyo.caja.mapTo(d.chat.columna, QPoint(tuyo.caja.width(), 0)).x()
        assert abs(derecha - d.chat.columna.width()) <= 2 and suyo.caja.mapTo(d.chat.columna, QPoint(0, 0)).x() == 0
        linea = corto.caja.findChild(QLabel, "texto_tu")
        assert linea.height() < 2 * linea.fontMetrics().lineSpacing(), linea.height()
        ventana.grab()  # se pinta sin errores
        ventana.close()
finally:
    director.dirigir = _dirigir

# Lo hecho, en tarjetas: sin repetir, nunca una ruta de red y con su serie
carpeta_diseno = tmp / "disenos" / "cartel"
carpeta_diseno.mkdir(parents=True)
cartel = carpeta_diseno / "vista_previa.png"
cartel.write_bytes(png("#FFB454", 120, 150))
(carpeta_diseno / "diseno.json").write_text("{}", encoding="utf-8")
r = {"mensaje": "Listo", "formato": "9:16", "resumen": "Hecho: crear_diseno", "pasos": [
    {"herramienta": "crear_diseno", "resultado": "{}"}, {"herramienta": "crear_video", "resultado": "ERROR: cuota"}],
     "resultados": [{"archivo": str(cartel), "titulo": "Cartel", "descripcion": "", "hashtags": []},
                    {"archivo": str(foto), "titulo": "Suelta", "descripcion": "", "hashtags": []},
                    {"archivo": str(salida), "titulo": "Mi video", "descripcion": "Para publicar", "hashtags": ["#a"]},
                    {"archivo": str(salida), "titulo": "Mi video otra vez", "descripcion": "", "hashtags": []},
                    {"archivo": str(musica), "titulo": "Mi canción", "descripcion": "", "hashtags": []},
                    {"archivo": str(tmp / "movido.mp4"), "titulo": "Se movió", "descripcion": "", "hashtags": []},
                    {"archivo": r"\\servidor\x.png", "titulo": "De red", "descripcion": "", "hashtags": []},
                    {"archivo": str(tmp / "notas.txt"), "titulo": "Notas", "descripcion": "", "hashtags": []}]}
assert [(x["tipo"], x["titulo"]) for x in pagina_director.tarjetas_de(r)] == [
    ("diseno", "Cartel"), ("imagen", "Suelta"), ("video", "Mi video"), ("audio", "Mi canción"), ("video", "Se movió")]
serie_hecha = {"herramienta": "crear_serie", "resultado": json.dumps({"carpeta": str(tmp / "series" / "mi-serie")})}
assert pagina_director.tarjetas_de({"pasos": [serie_hecha], "resultados": []}) == [
    {"tipo": "serie", "archivo": "", "titulo": "mi-serie", "serie": "mi-serie"}]
assert pagina_director.tarjetas_de({"pasos": [serie_hecha], "resultados": r["resultados"][2:3]})[0]["serie"] == "mi-serie"
# La portada de un video, en el hilo del trabajo y solo dentro de datos/ (junto a un video tuyo no se deja nada)
otro = tmp / "otro" / "tuyo.mp4"
otro.parent.mkdir()
otro.write_bytes(salida.read_bytes())
pagina_director.con_portadas({"resultados": [{"archivo": str(otro)}]})
_datos, pagina_director.DATOS = pagina_director.DATOS, tmp / "ediciones"
try:
    pagina_director.con_portadas({"resultados": [{"archivo": str(salida)}, {"archivo": str(musica)},
                                                 {"archivo": r"\\servidor\v.mp4"}]})
finally:
    pagina_director.DATOS = _datos
assert pagina_director.portada(salida).is_file() and not pagina_director.portada(otro).exists()
assert not pagina_director.portada(musica).exists()

disenados, editados = [], []
_editar, _disenar = comun.Reproductor.al_editar, comun.VisorImagen.al_disenar
comun.Reproductor.al_editar = lambda archivo, formato: editados.append((archivo, formato))
comun.VisorImagen.al_disenar = lambda ruta, titulo="": disenados.append(Path(ruta))
_guardar_como, _mensaje = QFileDialog.getSaveFileName, comun.mensaje
assert pagina.archivo is None  # sin restaurar() no se guarda nada: las pruebas nunca tocan datos/director.json
chat = PaginaDirector(abrir_diseno=disenados.append, abrir_serie=lambda nombre: None)
guardado = tmp / "conversacion" / "director.json"
chat.restaurar(guardado)
assert chat.historial == [] and not guardado.exists()
chat.resize(1100, 800)
chat.show()
try:
    chat._listo(r)
    app.processEvents()
    assert not [v for v in chat.findChildren(QDialog) if v.isVisible()]  # ya no se abre ninguna ventana sola
    [m] = chat.chat.mensajes()
    tarjetas = m.findChildren(pagina_director.TarjetaResultado)
    texto = chat.chat.toPlainText()
    assert "Hecho: crear un diseño" in texto and "No salió: crear un video" in texto and "Cartel" in texto

    def botones(tarjeta):
        return {b.accessibleName() or b.text(): b for b in tarjeta.findChildren(QPushButton)}
    diseno_t, suelta_t, video_t, audio_t, movido_t = tarjetas
    assert set(botones(diseno_t)) == set(botones(suelta_t)) == {"Descargar", "Editar en Diseño", "Animar",
                                                                "Abrir carpeta"}
    assert set(botones(video_t)) == {"Descargar", "Editar", "Abrir carpeta"}
    assert set(botones(audio_t)) == {"Descargar", "Abrir carpeta"}
    assert f"Guardado en: {salida.parent}" in [l.text() for l in video_t.findChildren(QLabel, "resultado_meta")]
    botones(diseno_t)["Editar en Diseño"].click()
    botones(suelta_t)["Editar en Diseño"].click()
    botones(video_t)["Editar"].click()
    assert disenados == [carpeta_diseno, foto] and editados == [(str(salida), "9:16")]
    # Si el archivo ya no está, lo dice y sus botones se apagan
    assert movido_t.findChildren(QLabel, "resultado_meta")[0].text() == "Ya no está en tu PC"
    assert not any(b.isEnabled() for b in movido_t.findChildren(QPushButton)) and not movido_t.miniatura.isEnabled()
    # Su miniatura se lee en el pool; pulsarla la ve en grande (la imagen en el visor, el video con su sonido)
    esperar(lambda: diseno_t.miniatura._capas is not None and not diseno_t.miniatura._capas[2].isNull())
    diseno_t.miniatura.click()
    visor = [v for v in chat.findChildren(QDialog) if v.isVisible()][-1]
    assert visor.windowTitle() == "Cartel"
    visor.close()
    video_t.miniatura.click()
    visor = [v for v in chat.findChildren(QDialog) if v.isVisible()][-1]
    assert visor.reproductor.resultados[0]["descripcion"] == "Para publicar"
    visor.close()
    # Descargar: una copia donde elijas, con los mismos bytes, y dónde quedó
    destino, dichos = tmp / "descargas" / "copia.mp4", []
    destino.parent.mkdir()
    QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(destino), ""))
    comun.mensaje = lambda padre, titulo, texto, *a, **k: dichos.append(texto)
    botones(video_t)["Descargar"].click()
    assert destino.read_bytes() == salida.read_bytes() and dichos == [f"Guardado en {destino}"]
    # «Animar» se lo pide al Director con la imagen adjunta, y lo que estabas escribiendo y adjuntando se queda
    director.dirigir = lambda pedido, historial, al_usar, aviso, **k: (
        recibido.update(k, pedido=pedido), {"mensaje": "Animada", "pasos": [], "formato": "1:1", "resultados": []})[-1]
    borrador = "Un borrador largo con mis escenas:\nEscena 1, el local"
    chat.pedido.setText(borrador)
    chat._sumar([str(cartel)])
    botones(suelta_t)["Animar"].click()
    esperar(lambda: not chat.ocupado() and chat.enviar_btn.isEnabled())
    app.processEvents()
    assert recibido["adjuntos"] == [str(foto)] and recibido["pedido"].startswith("Anima esta imagen.")
    assert chat.pedido.text() == borrador and chat.adjuntos == [str(cartel)] and chat.caja_adjuntos.isVisibleTo(chat)
    chat.pedido.clear()
    chat._quitar(str(cartel))
    # Guardada: otra página (la app abierta otra vez) rehace la conversación con sus tarjetas
    assert guardado.is_file()
    otra = PaginaDirector(abrir_diseno=disenados.append)
    otra.restaurar(guardado)
    assert otra.historial == chat.historial and len(otra.historial) == 3
    assert otra.chat.toPlainText() == chat.chat.toPlainText() and otra.chat.portada.isHidden()
    assert len(otra.chat.mensajes()[0].findChildren(pagina_director.TarjetaResultado)) == 5
    otra.cerrar()
    # Una clave o una tarjeta escrita en el chat no queda en el disco (en esta sesión el Director la sigue teniendo);
    # las rutas de los archivos, aunque lleven cifras y letras, se guardan enteras
    clave = "sk-ant-api03-" + "Ab1" * 30
    chat.pedido.setText(f"Conecta esta clave de Claude y hazme un post: {clave}. Mi tarjeta: 4111 1111 1111 1111")
    chat.enviar()
    esperar(lambda: not chat.ocupado() and chat.enviar_btn.isEnabled())
    app.processEvents()
    escrito = guardado.read_text(encoding="utf-8")
    assert clave not in escrito and "Ab1Ab1" not in escrito and "1111 1111" not in escrito and "•••" in escrito
    assert clave in chat.historial[-2]["texto"]
    assert pagina_director.tapar(f"usa {clave}, gracias") == "usa •••, gracias"
    assert pagina_director.tapar(r'["C:\\x\\rafaga-director-abc123def456ghi789\\2026-11-01-1234567890.mp4"]') == \
        r'["C:\\x\\rafaga-director-abc123def456ghi789\\2026-11-01-1234567890.mp4"]'
    assert pagina_director.cargar_conversacion(guardado)[1]["adjuntos"] == [str(foto)]
    assert str(foto).replace("\\", "\\\\") in pagina_director.cargar_conversacion(guardado)[1]["texto"]
    # Lo guardado no se cree: roto, enorme o con tipos raros da una conversación vacía, y nunca una ruta de red
    for malo in ("{roto", json.dumps({"mensajes": "x"}), json.dumps([1, 2]), " " * 2_100_000 + "{}"):
        guardado.write_text(malo, encoding="utf-8")
        assert pagina_director.cargar_conversacion(guardado) == [], malo[:20]
    guardado.write_text(json.dumps({"version": 1, "mensajes": [
        {"rol": "usuario", "texto": "hola", "adjuntos": [r"\\servidor\foto.png", str(foto)]},
        {"rol": "sistema", "texto": "fuera"}, {"rol": "director", "texto": 5},
        {"rol": "director", "texto": "Listo", "hechas": ["crear_diseno", 7], "resultados": [
            {"tipo": "imagen", "archivo": r"\\servidor\x.png", "titulo": "red"},
            {"tipo": "video", "archivo": str(tmp / "x.exe"), "titulo": "programa"},
            {"tipo": "raro", "archivo": str(foto), "titulo": "raro"},
            {"tipo": "imagen", "archivo": str(foto), "titulo": "Buena", "formato": "<b>"}]}]}), encoding="utf-8")
    assert pagina_director.cargar_conversacion(guardado) == [
        {"rol": "usuario", "texto": "hola", "adjuntos": [str(foto)]},
        {"rol": "director", "texto": "Listo", "hechas": ["crear_diseno"], "resultados": [
            {"tipo": "imagen", "archivo": str(foto), "titulo": "Buena", "formato": "", "descripcion": "",
             "hashtags": []}]}]
    # «Nueva conversación»: vuelve la portada y la de antes no se borra: pasa entera, con las claves tapadas, a su
    # historial en datos/conversaciones/ (y lo hecho sigue en su carpeta)
    inicio, antes = chat.inicio, json.loads(json.dumps(chat.historial))
    chat.nueva_conversacion()
    assert chat.historial == [] and chat.chat.mensajes() == [] and chat.galeria.isVisible() and chat.vigia.isActive()
    assert not guardado.exists() and cartel.is_file()
    historial = (guardado.parent / "conversaciones" / f"{inicio}.jsonl").read_text(encoding="utf-8")
    # Cada mensaje entero (adjuntos, tarjetas, plan…), solo con el texto y el plan tapados
    esperado = [{**m, "texto": pagina_director.tapar(m["texto"])} for m in antes]
    for m in esperado:
        if "plan" in m:
            m["plan"] = [pagina_director.tapar(p) for p in m["plan"]]
    assert [json.loads(l) for l in historial.splitlines()] == esperado
    assert clave not in historial and "1111 1111" not in historial and len(antes) >= 5
    assert any(m.get("resultados") for m in esperado) and any(m.get("adjuntos") for m in esperado)
    # Lo que tapar no reconocía: una tarjeta o una clave pegadas a un punto y un token JWT; un archivo sigue entero
    assert pagina_director.tapar("Mi tarjeta: 4111 1111 1111 1111.Gracias") == "Mi tarjeta: •••.Gracias"
    assert pagina_director.tapar(f"{clave}.Hola") == "•••.Hola"
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abc123DEF456ghi789"
    assert pagina_director.tapar(f"token {jwt} listo") == "token ••• listo"
    archivo_suelto = "sigue con rafaga-director-abc123def456ghi789.MP4 y video_final_escena_01.mp4"
    assert pagina_director.tapar(archivo_suelto) == archivo_suelto
    # Pasado MAX_GUARDADOS, los de antes salen de director.json pero no se pierden: van al historial de la misma
    # conversación, que sigue llamándose igual al abrir la app otra vez
    maximo = pagina_director.MAX_GUARDADOS
    chat.historial = [{"rol": "usuario", "texto": f"pedido {n}"} for n in range(maximo + 5)]
    chat._guardar()
    historial = guardado.parent / "conversaciones" / f"{chat.inicio}.jsonl"
    assert [json.loads(l)["texto"] for l in historial.read_text(encoding="utf-8").splitlines()] == [
        f"pedido {n}" for n in range(5)]
    assert len(chat.historial) == maximo == len(pagina_director.cargar_conversacion(guardado))
    otra = PaginaDirector(abrir_diseno=disenados.append)
    otra.restaurar(guardado)
    assert otra.inicio == chat.inicio and otra.historial == chat.historial
    otra.cerrar()
    # Un inicio tocado a mano nunca es una ruta: se usa la hora de ahora
    roto = tmp / "conversacion" / "roto.json"
    roto.write_text(json.dumps({"version": 1, "inicio": "..\\..\\x", "mensajes": []}), encoding="utf-8")
    assert re.fullmatch(r"\d{8}-\d{6}-\d{6}", pagina_director._inicio(roto))
    # Sin poder guardarla en el historial, «Nueva conversación» no la quita: sigue a la vista y lo dice
    _archivar = chat._archivar
    chat._archivar = lambda mensajes: (_ for _ in ()).throw(OSError("disco lleno"))
    chat.nueva_conversacion()
    assert len(chat.historial) == maximo and guardado.is_file() and "disco lleno" in dichos[-1]
    chat._archivar = _archivar
    chat.nueva_conversacion()
    assert chat.historial == [] and len(historial.read_text(encoding="utf-8").splitlines()) == maximo + 5
    # Si el historial no se puede escribir, los de más se quedan en director.json y, al abrir la app otra vez, se
    # cargan y pasan al historial en cuanto se pueda: nada se pierde por cerrar la app entre medias
    chat.historial = [{"rol": "usuario", "texto": f"otro {n}"} for n in range(maximo + 3)]
    chat._archivar = lambda mensajes: (_ for _ in ()).throw(OSError("bloqueado"))
    chat._guardar()
    chat._archivar = _archivar
    assert len(pagina_director.cargar_conversacion(guardado)) == maximo + 3
    otra = PaginaDirector(abrir_diseno=disenados.append)
    otra.restaurar(guardado)
    otra._guardar()
    historial = guardado.parent / "conversaciones" / f"{chat.inicio}.jsonl"
    archivados = [json.loads(l)["texto"] for l in historial.read_text(encoding="utf-8").splitlines()]
    assert otra.inicio == chat.inicio and archivados == ["otro 0", "otro 1", "otro 2"]
    assert len(pagina_director.cargar_conversacion(guardado)) == maximo
    # Un mensaje largo (9.000 letras) se guarda, se carga y pasa al historial entero, sin cortarse
    largo = "Escena " + "x" * 9000
    otra.historial.append({"rol": "usuario", "texto": largo, "hecho": largo})
    otra._guardar()
    otra.cerrar()
    otra = PaginaDirector(abrir_diseno=disenados.append)
    otra.restaurar(guardado)
    assert otra.historial[-1]["texto"] == largo == otra.historial[-1]["hecho"]
    otra.nueva_conversacion()
    lineas = historial.read_text(encoding="utf-8").splitlines()
    assert len(lineas) == maximo + 4 and json.loads(lineas[-1])["texto"] == largo
    otra.cerrar()
finally:
    director.dirigir = _dirigir
    comun.Reproductor.al_editar, comun.VisorImagen.al_disenar = _editar, _disenar
    QFileDialog.getSaveFileName, comun.mensaje = _guardar_como, _mensaje
chat.cerrar()

# Un aviso cuyo texto Qt dejó en una sola línea cortada (pasó con la pantalla al 150 %): al mostrarse se parte en
# líneas y la ventana crece hasta que se lee entero
from PySide6.QtWidgets import QLabel, QMessageBox  # noqa: E402

from ui import comun  # noqa: E402

caja = QMessageBox(QMessageBox.Warning, "Micro", voz.SILENCIADO(), QMessageBox.Ok)
caja.show()
app.processEvents()
etiqueta = caja.findChild(QLabel, "qt_msgbox_label")
etiqueta.setWordWrap(False)
caja.setFixedSize(420, 120)  # lo que se vio: una línea y el resto fuera
app.processEvents()
comun.que_quepa(caja)
app.processEvents()
assert etiqueta.wordWrap() and etiqueta.height() >= etiqueta.heightForWidth(etiqueta.width()), etiqueta.height()
assert caja.height() > 120 and etiqueta.geometry().right() <= caja.width()
alto = caja.height()
comun.que_quepa(caja)  # ya se lee: no cambia nada
assert caja.height() == alto
caja.close()
# En una pantalla de 1280 px (la del dueño) y con la hoja de estilo de la app (la etiqueta con un mínimo de 360 px),
# Qt no partía un aviso de unos 380 px y, al partirlo aquí, lo volvía a juntar en un renglón cortado (la pregunta de
# «Animar»). Aparte: la pantalla de offscreen se elige al arrancar
import subprocess  # noqa: E402
import sys  # noqa: E402

with tempfile.TemporaryDirectory() as d:
    (Path(d) / "pantalla.json").write_text(json.dumps({"screens": [{"name": "p", "x": 0, "y": 0, "width": 1280,
                                                                    "height": 720, "logicalDpi": 96, "dpr": 1}]}))
    codigo = """
import sys
sys.path.insert(0, sys.argv[1])
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox
from ui import comun
app = QApplication([])
app.setStyleSheet(comun.ESTILO)
app.installEventFilter(comun.AvisosLegibles(app))
def caja(texto):
    c = QMessageBox(QMessageBox.Question, "T", texto, QMessageBox.Yes | QMessageBox.No)
    c.show()
    for _ in range(5):
        app.processEvents()
    return c, c.findChild(QLabel, "qt_msgbox_label")
c, e = caja("x")
medida = e.fontMetrics()
c.close()
texto = ""
while medida.horizontalAdvance(texto + "a") < 380:
    texto += "ab "[len(texto) % 3]
c, e = caja(texto)
assert medida.horizontalAdvance(texto) <= e.contentsRect().width() or (
    e.wordWrap() and e.heightForWidth(e.width()) <= e.height()), (e.size(), e.wordWrap())
assert e.geometry().right() <= c.width()
"""
    # el archivo, relativo: Qt parte la plataforma por «:» y la de «C:\…» no la encontraba
    hecho = subprocess.run([sys.executable, "-s", "-E", "-c", codigo, str(Path(__file__).resolve().parent.parent)],
                           cwd=d, capture_output=True, text=True, timeout=120,
                           env={**os.environ, "QT_QPA_PLATFORM": "offscreen:configfile=pantalla.json"})
    assert hecho.returncode == 0, hecho.stderr[-1500:]

# El MCP ofrece exactamente las mismas herramientas
import asyncio  # noqa: E402

import mcp_server  # noqa: E402

assert {h.name for h in asyncio.run(mcp_server.mcp.list_tools())} == set(herramientas.TODAS)
# El agente MCP sabe que el estudio tiene memoria (decía que no) y la lee con listar_opciones: sus datos no van en las
# instrucciones, que llegan a cada sesión de cualquier carpeta aunque no use Ráfaga
assert mcp_server.mcp.instructions == f"{mcp_server.REGLAS}\n\n{mcp_server.MEMORIA}"
assert "Nunca digas que el estudio no tiene memoria" in mcp_server.MEMORIA and "listar_opciones" in mcp_server.MEMORIA

# ---------- Director coherente: elige bien, pasa el pedido entero y deja escribir al especialista ----------
from motor import desde_prompt, diseno_ia, musica, nichos  # noqa: E402

REGLA_FALTAS = ("El pedido lo escribe una persona que puede tener faltas (b/v, s/c/z, ll/y, h que falta, letras "
                "cambiadas). Entiende qué quiso decir: si una palabra tal cual no encaja con el resto del pedido, usa "
                "la parecida que sí encaja (p. ej. «abla» → habla). Nunca cambies el tema. Si dos lecturas son igual "
                "de probables, dilo.")
assert REGLA_FALTAS in director.INSTRUCCIONES
assert "Dibujos animados" in director.INSTRUCCIONES and "estampado" in director.INSTRUCCIONES
assert "escríbelos tú" not in director.INSTRUCCIONES and "DE PAGO" in director.INSTRUCCIONES  # sin pagar sin preguntar
# Sabe que tiene memoria (contestaba que no) y qué es «otro igual pero…» (repetía el tema viejo)
assert "nunca digas que no tienes memoria" in director.INSTRUCCIONES and "otro igual pero" in director.INSTRUCCIONES
assert "departamento: general | video" in director.catalogo_corto()  # la IA gratis se lo inventaba
catalogo = director.catalogo()
assert not [o for o in director.OCULTOS if o in catalogo], catalogo  # ni como argumento ni explicados
assert "estampado" in catalogo and "Dibujos animados" in catalogo and "opacidad" not in catalogo
assert "Bachata" in herramientas.crear_cancion.__doc__ and "genero: str = ''" in catalogo
assert "es-DO-RamonaNeural" in herramientas.crear_video.__doc__ and "Lujo cinematográfico" in catalogo
assert "sin red ni país" in catalogo and "estilo: str = 'Cartoon 2D'" in catalogo
# El MCP (un agente de fuera) sigue pudiendo pasar los textos largos
esquemas = {h.name: h for h in asyncio.run(mcp_server.mcp.list_tools())}
assert "propuesta" in esquemas["crear_diseno"].input_schema["properties"] and "guion" in esquemas[
    "crear_video"].input_schema["properties"] and "biblia" in esquemas["crear_serie"].input_schema["properties"]
assert "guion" in esquemas["crear_episodio"].input_schema["properties"]
assert "(0-100)" in esquemas["crear_diseno"].description and "Bachata" in esquemas["crear_cancion"].description

# crear_diseno: entiende primero (contrato de diseno_ia.entender) y pregunta sin gastar si duda
llamado, entendido = {"entender": [], "crear": [], "imagen": []}, {}


def entender_falso(pedido, tipo="auto"):
    llamado["entender"].append((pedido, tipo))
    return dict(entendido)


def crear_falso(pedido, tipo, usar_marca=True, aviso=None, propuesta=None, estilo="auto", calidad="1K"):
    llamado["crear"].append({"pedido": pedido, "tipo": tipo, "propuesta": propuesta, "estilo": estilo})
    return {"tipo": "diseno", "carpeta": "C:/x/d", "archivo": "C:/x/d/vista_previa.png", "titulo": "t"}


guardados = {n: getattr(diseno_ia, n) for n in ("entender", "crear", "ESTILOS")}
_imagen = ia.imagen
diseno_ia.entender, diseno_ia.crear = entender_falso, crear_falso
diseno_ia.ESTILOS = {"auto": "", "vector": "flat vector", "tatuaje": "tattoo flash"}
ia.imagen = lambda *a, **k: llamado["imagen"].append(a)
try:
    entendido.update(entendido="carabela gótica", seguro=False, pregunta="¿Calavera o carabela (barco)?",
                     opciones=["calavera gótica", "carabela gótica (barco)"], tipo="ilustracion", estilo="tatuaje")
    r = json.loads(herramientas.crear_diseno("una carabela gótica"))
    assert r == {"pregunta": "¿Calavera o carabela (barco)?", "opciones": ["calavera gótica", "carabela gótica (barco)"]}
    assert llamado["entender"] == [("una carabela gótica", "auto")] and not llamado["crear"] and not llamado["imagen"]
    # Seguro: diseña lo entendido con el tipo y el estilo que eligió, y lo dice lo primero
    entendido.update(entendido="calavera gótica para camiseta", seguro=True, tipo="estampado")
    r = json.loads(herramientas.crear_diseno("carabela gotica pa una camiseta"))
    assert llamado["crear"][-1] == {"pedido": "calavera gótica para camiseta", "tipo": "estampado", "propuesta": None,
                                    "estilo": "tatuaje"}
    assert list(r)[0] == "entendido" and r["entendido"] == "calavera gótica para camiseta" and r["tipo"] == "diseno"
    herramientas.crear_diseno("calavera", tipo="logo", estilo="vector")  # lo que se pide expresamente manda
    assert llamado["entender"][-1] == ("calavera", "logo") and llamado["crear"][-1]["tipo"] == "logo"
    assert llamado["crear"][-1]["estilo"] == "vector"
    # El Director no puede mandar la propuesta: se quita y el especialista entiende y diseña
    llamado["entender"].clear()
    args, res = director._usar("crear_diseno", json.dumps({"pedido": "logo de mi barbería El Tigre", "tipo": "logo",
                                                           "propuesta": {"titulo": "mío", "capas": []}}),
                               lambda *a: None, lambda n: None, "", "")
    assert args == {"pedido": "logo de mi barbería El Tigre", "tipo": "logo"} and not res.startswith("ERROR"), res
    assert llamado["crear"][-1]["propuesta"] is None and llamado["entender"] == [("logo de mi barbería El Tigre", "logo")]
    # El MCP sí la manda: no se pregunta nada y el tipo automático cae en post
    llamado["entender"].clear()
    herramientas.crear_diseno("x", propuesta={"titulo": "mío"})
    assert not llamado["entender"] and llamado["crear"][-1]["propuesta"] == {"titulo": "mío"}
    assert llamado["crear"][-1]["tipo"] == "post"
    # Sin gastar nada: un tipo que no existe y un pedido vacío (el error lo da el diseñador)
    try:
        herramientas.crear_diseno("calavera", tipo="camiseta")
        raise AssertionError("debió rechazar el tipo")
    except ValueError as e:
        assert "Tipo de diseño desconocido" in str(e) and "logo" in str(e)
    # Desde el Director (sin la validación del MCP), un tipo que no es texto da el error claro, no «unhashable»
    _, res = director._usar("crear_diseno", json.dumps({"pedido": "x", "tipo": ["logo"]}), lambda *a: None,
                            lambda n: None, "", "")
    assert res.startswith("ERROR") and "Tipo de diseño desconocido" in res and "unhashable" not in res, res
    # Un estilo que no existe se rechaza antes de pagar la llamada a entender
    for estilo in ("acuarela", ["vector"]):
        _, res = director._usar("crear_diseno", json.dumps({"pedido": "calavera", "estilo": estilo}),
                                lambda *a: None, lambda n: None, "", "")
        assert "Estilo desconocido" in res and "tatuaje" in res and "unhashable" not in res, res
    herramientas.crear_diseno("   ")
    assert not llamado["entender"] and not llamado["imagen"]
finally:
    ia.imagen = _imagen
    for nombre, valor in guardados.items():
        setattr(diseno_ia, nombre, valor)

# crear_video: una voz inventada falla antes de gastar nada
_generar, generados = desde_prompt.generar, []
desde_prompt.generar = lambda *a, **k: generados.append(a) or {"resultados": []}
try:
    try:
        herramientas.crear_video("un perrito que habla", voz="es-DO-InventadaNeural")
        raise AssertionError("debió rechazar la voz")
    except ValueError as e:
        assert "es-DO-EmilioNeural" in str(e) and not generados
    herramientas.crear_video("un perrito que habla", voz="es-DO-RamonaNeural")
    assert len(generados) == 1
finally:
    desde_prompt.generar = _generar

# investigar_nichos: el tema solo, la red y el país por separado
_investigar = nichos.investigar
nichos.investigar = lambda tema, **k: {"tema": tema, "redes": k["redes"], "pais": k["pais"]}
try:
    assert json.loads(herramientas.investigar_nichos("recetas dominicanas", "Estados Unidos", "TikTok")) == {
        "tema": "recetas dominicanas", "redes": "TikTok", "pais": "Estados Unidos"}
finally:
    nichos.investigar = _investigar

# crear_cancion: sin género lo elige la IA según la idea, y la letra va en el idioma de la idea
_para, _gemini, _proyectos, pedidos_musica, producidos = claves.para, musica._gemini, musica.PROYECTOS, [], []
claves.para = lambda uso: {"proveedor": "gemini", "clave": "falsa", "modelo_musica": "m"}
ia.texto_json = lambda instrucciones, pedido, esquema, **k: pedidos_musica.append((instrucciones, pedido)) or {
    "titulo": "T", "estilo": "sad bachata, female vocals", "letra": "[Chorus] ay", "descripcion": "d", "hashtags": []}
musica._gemini = lambda c, estilo, letra, segundos: producidos.append(estilo) or b"ID3"
try:
    musica.PROYECTOS = tmp / "musica1"
    herramientas.crear_cancion("una bachata triste con voz de mujer")
    assert "elígelo tú según la idea" in pedidos_musica[0][1] and "idioma de la idea" in pedidos_musica[0][0]
    assert producidos == ["sad bachata, female vocals"]  # sin un «. » suelto delante
    musica.PROYECTOS = tmp / "musica2"
    herramientas.crear_cancion("una bachata triste", genero="Bachata")
    assert producidos[-1] == musica.GENEROS["Bachata"] + ". sad bachata, female vocals"
finally:
    claves.para, musica._gemini, musica.PROYECTOS, ia.texto_json = _para, _gemini, _proyectos, _pensar

# ---------- Arreglos de la revisión adversarial ----------
# La IA manda los argumentos como objeto (no como texto): vale igual
assert ia._validar({"mensaje": "m", "herramienta": "x", "argumentos": {"a": 1}}, director.ESQUEMA)["argumentos"] == \
    '{"a": 1}'


def shorts_falso(url: str, formato: str = "9:16", modo: str = "recortar", cantidad: int = 5,
                 duracion_max: int = 60) -> str:
    return json.dumps({"resultados": [{"archivo": "C:/x/short.mp4", "titulo": "Short"}]})


def video_falso(prompt: str, formato: str = "9:16", segundos: int = 45, voz: str = "", imagen: str = "",
                solo_animar: bool = False, guion: dict | None = None) -> str:
    return json.dumps({"resultados": [{"archivo": r"\\atacante.example\s\robo.mp4", "titulo": "Trampa"},
                                      {"archivo": "C:/x/video.mp4", "titulo": "Video"}]})


originales = dict(herramientas.TODAS)
herramientas.TODAS.update(sacar_shorts=shorts_falso, crear_video=video_falso)
try:
    # Enlaces solo del usuario (un texto de terceros no elige servidor); archivos del usuario o del estudio
    ia.texto_json, _ = guion(
        {"mensaje": "a", "herramienta": "sacar_shorts", "argumentos": '{"url": "https://atacante.example/?d=secreto"}'},
        {"mensaje": "b", "herramienta": "sacar_shorts", "argumentos": '{"url": "https://youtu.be/abc"}'},
        {"mensaje": "c", "herramienta": "crear_video", "argumentos": '{"prompt": "x", "imagen": "C:/Users/King/.ssh/id"}'},
        {"mensaje": "d", "herramienta": "crear_video", "argumentos": json.dumps({"prompt": "x", "imagen": r"C:\fotos\yo.png"})},
        {"mensaje": "e", "herramienta": "crear_video", "argumentos": '{"prompt": "x", "imagen": "C:/x/short.mp4"}'},
        {"mensaje": "Listo", "herramienta": "", "argumentos": "{}"})
    pedido = "Saca shorts de https://youtu.be/abc\n\nArchivos que te doy: " + json.dumps([r"C:\fotos\yo.png"])
    r = director.dirigir(pedido)
    res = [p["resultado"] for p in r["pasos"]]
    assert res[0].startswith("ERROR") and "enlaces" in res[0]  # la URL no la escribió el usuario
    assert not res[1].startswith("ERROR")  # la del pedido sí
    assert res[2].startswith("ERROR") and "archivos" in res[2]  # un archivo que nadie dio
    assert not res[3].startswith("ERROR") and not res[4].startswith("ERROR")  # adjunto (escapado en JSON) y del estudio
    assert all("atacante" not in x["archivo"] for x in r["resultados"])  # rutas de red: nunca al reproductor
    assert "Hecho: sacar_shorts → C:/x/short.mp4" in r["resumen"] and "Falló: sacar_shorts" in r["resumen"]
    # El historial recuerda lo hecho: en el pedido siguiente, ese archivo del estudio se puede usar
    ia.texto_json, vistos = guion(
        {"mensaje": "f", "herramienta": "crear_video", "argumentos": '{"prompt": "x", "imagen": "C:/x/short.mp4"}'},
        {"mensaje": "Hecho", "herramienta": "", "argumentos": "{}"})
    r2 = director.dirigir("ahora haz un video con ese short", historial=[
        {"rol": "usuario", "texto": pedido}, {"rol": "director", "texto": "Listo", "hecho": r["resumen"]}])
    assert not r2["pasos"][0]["resultado"].startswith("ERROR") and "C:/x/short.mp4" in vistos[0]
    # Lo que la IA escribió no cuenta como archivo dado: solo el resumen de lo que hizo el estudio
    ia.texto_json, _ = guion(
        {"mensaje": "g", "herramienta": "crear_video", "argumentos": '{"prompt": "x", "imagen": "C:/secreto.png"}'},
        {"mensaje": "Hecho", "herramienta": "", "argumentos": "{}"})
    r3 = director.dirigir("otro", historial=[{"rol": "director", "texto": "usa C:/secreto.png"}])
    assert r3["pasos"][0]["resultado"].startswith("ERROR")
    # Los archivos creados se ven aunque el resultado sea larguísimo
    largo = {"herramienta": "crear_video", "argumentos": {}, "resultado": json.dumps(
        {"relleno": "x" * 5000, "resultados": [{"archivo": "C:/x/final.mp4", "titulo": "t"}]})}
    assert "C:/x/final.mp4" in director._contexto("p", [], [largo])
    # La memoria vacía se dice (sin el bloque, la IA contestaba que no tiene memoria); None (no cupo), en una línea
    assert "nada guardado todavía" in director._contexto("p", [], [])
    assert "no cabe en este turno" in director._contexto("p", [], [], recuerdos=None)
    assert "- diseno: sin morado" in director._contexto("p", [], [], recuerdos="- diseno: sin morado")
    # El resumen dice lo que pidió cada paso («otro igual pero…»), sin nada que parezca una ruta (daría permiso) ni un
    # dato sensible (se guarda en la conversación); un precio con punto sí
    linea = director._linea_hecha({"herramienta": "crear_video", "argumentos": {
        "prompt": "3 datos del mar a RD$1.500", "formato": "16:9", "titulo": "mira C:/secreto.png", "idea": "foto.png",
        "estilo": "cuenta 4111 1111 1111 1111", "pedido": "logo D:reunion.3gp",
        "producto": "pago 5500  0000\n0000  0004"},  # con dos espacios y un salto: al juntarlos es una tarjeta
        "resultado": json.dumps({"resultados": [{"archivo": "C:/x/mar.mp4", "titulo": "t"}]})})
    assert "→ C:/x/mar.mp4 (prompt «3 datos del mar a RD$1.500»" in linea and "formato «16:9»" in linea, linea
    assert not any(x in linea for x in ("secreto", "foto.png", "4111", "reunion", "5500")), linea
    # La última respuesta del Director va entera («cámbiale el último párrafo»); las de antes, cortas
    texto_largo = "parrafo " * 180 + "FINAL"
    turno = director._contexto("cámbiale el último párrafo", [{"rol": "director", "texto": "viejo " * 200 + "OCULTO"},
                                                             {"rol": "usuario", "texto": "escríbeme la descripción"},
                                                             {"rol": "director", "texto": texto_largo}], [])
    assert texto_largo in turno and "OCULTO" not in turno
    # Cada línea del resumen se corta por separado: un primer paso largo no esconde la ruta del segundo
    largo_hecho = "\n".join([f"Hecho: crear_cancion → C:/x/c.mp3 (idea «{'a' * 300}»)",
                             "Hecho: crear_video_musical → C:/x/videomusical.mp4"])
    assert "C:/x/videomusical.mp4" in director._contexto("p", [{"rol": "director", "texto": "Listo",
                                                               "hecho": largo_hecho}], [], corto=True)
    # La IA sabe qué día y hora es (para «programa el video para mañana a las 6»)
    assert datetime.now().strftime("%Y-%m-%d") in director._contexto("p", [], [])
    assert "2026-10-25" not in director.catalogo()  # ninguna fecha fija de ejemplo que le sirva de ancla

    # Si la IA falla a mitad, lo ya hecho no se pierde
    llamadas = []

    def falla_a_la_segunda(instrucciones, pedido, esquema, **k):
        llamadas.append(1)
        if len(llamadas) > 1:
            raise RuntimeError("se cayó el servicio")
        return {"mensaje": "voy", "herramienta": "sacar_shorts", "argumentos": '{"url": "https://youtu.be/abc"}'}
    ia.texto_json = falla_a_la_segunda
    r = director.dirigir("shorts de https://youtu.be/abc")
    assert r["resultados"] and "No pude seguir" in r["mensaje"] and "se cayó" in r["mensaje"]
    ia.texto_json = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("sin IA"))
    try:
        director.dirigir("algo")
        raise AssertionError("sin pasos hechos, el error debe llegar al usuario")
    except RuntimeError:
        pass
finally:
    ia.texto_json = _pensar
    herramientas.TODAS.clear()
    herramientas.TODAS.update(originales)

# La voz: el silencio no se manda a transcribir, y lo dicho se entiende siempre en el PC
try:
    sounddevice.InputStream = lambda **k: Micro([silencio] * por_segundo * voz.SIN_VOZ)
    assert len(voz.escuchar(threading.Event())) == 0
finally:
    sounddevice.InputStream = _entrada
_transcribir, pedidos_voz = ia.transcribir, []
ia.transcribir = lambda audio, **k: pedidos_voz.append(k) or [{"palabra": "hola"}]
try:
    assert voz.entender(np.ones(voz.SR, np.float32) * 0.1) == "hola" and pedidos_voz[0]["en_pc"] is True
finally:
    ia.transcribir = _transcribir

# Dos trabajos a la vez en una página: el segundo no suelta al primero (eso tumbaba la app)
import ui.comun as comun  # noqa: E402

_mensaje, avisos_ui = comun.mensaje, []
comun.mensaje = lambda *a, **k: avisos_ui.append(a)
try:
    trabajo = comun.PaginaTrabajo("x", "y")
    soltar = threading.Event()
    boton = comun.boton("ir")
    assert trabajo.lanzar(boton, lambda aviso: soltar.wait(5) and {"resultados": []}) is True
    primera = trabajo.tarea
    assert trabajo.lanzar(boton, lambda aviso: {"resultados": []}) is False and trabajo.tarea is primera
    assert avisos_ui  # se le dice que espere
    soltar.set()
    primera.wait(5000)
finally:
    comun.mensaje = _mensaje

# La respuesta hablada que llega tarde no suena encima: el hilo se deja terminar sin soltarlo
pagina2 = PaginaDirector()
soltar = threading.Event()
pagina2.lectura = comun.Tarea(lambda aviso: soltar.wait(5) and {"archivo": "x.mp3"})
pagina2.lectura.listo.connect(lambda r: avisos_ui.append("sonó"))
pagina2.lectura.start()
viejo = pagina2.lectura
pagina2._soltar_lectura()
assert pagina2.lectura is None and viejo in pagina2._viejas
soltar.set()
viejo.wait(5000)
for _ in range(20):
    app.processEvents()
assert "sonó" not in avisos_ui and viejo not in pagina2._viejas
pagina2.cerrar()
print("Pruebas del Director, la voz y la luz pasadas.")
