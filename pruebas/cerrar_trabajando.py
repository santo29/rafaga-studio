"""Cerrar la app con un trabajo en marcha en Crear con IA (o Anuncios, Música, Dibujos animados, Shorts, la Cabina):
antes no preguntaba y el trabajo seguía solo después de cerrar, pidiendo y cobrando lo que faltaba, y la app no se
dejaba abrir hasta acabar (su candado). Ahora pregunta; con «Sí», una señal (guardia.cerrando) corta lo que falta: cada
llamada de pago, cada servicio que se probaría después y cada escena siguiente. Sin red ni claves.
python -m pruebas.cerrar_trabajando"""
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("RAFAGA_IDIOMA", "es")
import httpx  # noqa: E402
from PySide6.QtCore import QThread  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from motor import (actividad, claves, desde_prompt, diseno, guardia, ia, kling, marca, memoria, musica,  # noqa: E402
                   nubes, render_edicion, seedance)
from ui.comun import ESTILO, Tarea  # noqa: E402

app = QApplication.instance() or QApplication(["pruebas"])
app.setStyleSheet(ESTILO)
diseno.asegurar_qt()
tmp = Path(tempfile.mkdtemp(prefix="rafaga-cerrar-"))
claves.ARCHIVO, claves.AJUSTES, claves.CONEXIONES = tmp / "claves.json", tmp / "ajustes.json", tmp / "conexiones.json"
actividad.ARCHIVO, memoria.ARCHIVO, diseno.CARPETA = tmp / "actividad.json", tmp / "memoria.json", tmp / "disenos"
marca.ARCHIVO, marca.CARPETA_LOGO = tmp / "marca.json", tmp / "marca"
nubes.USO = tmp / "uso_nubes.json"  # el contador de hoy, fuera de datos/
avisos, preguntas, respuesta = [], [], [QMessageBox.No]
QMessageBox.exec = lambda caja: avisos.append(caja.text()) or QMessageBox.Ok  # sin ventana no hay quien pulse
QMessageBox.question = staticmethod(lambda padre, titulo, texto, *a: preguntas.append(texto) or respuesta[0])
CANCELADO = "Cancelado: la app se está cerrando."


def falla(funcion, *a, **k) -> str:
    try:
        funcion(*a, **k)
    except RuntimeError as e:
        return str(e)
    raise AssertionError(f"{funcion.__name__} debió fallar")


def sin_red(*a, **k):
    raise AssertionError(f"salió a la red: {a[:2]}")


# ---------- El motor: una sola señal, la de siempre del editor ----------
red = socket.socket.connect, socket.create_connection
socket.socket.connect = socket.create_connection = sin_red  # si un corte falta, la prueba falla sin pedir nada
assert render_edicion._cerrando is guardia.cerrando  # cancelar() y el cierre del proceso la ponen también
guardia.sin_cerrar()
guardia.sin_bloqueo()  # sin cerrar ni bloquear: no dice nada
probadas = []
tareas = {p: (lambda p=p: probadas.append(p) or "hecho") for p in ("replicate", "pollinations", "gratis_sin_clave")}
guardia.cerrando.set()
try:
    assert falla(guardia.sin_bloqueo) == CANCELADO  # cada llamada de pago (video, imagen, música, voz, publicar)
    # Cerrando, ni la opción gratis se prueba: seguiría trabajando para nadie y la app no se dejaría abrir
    assert falla(nubes.rotar, "imagen", tareas) == CANCELADO and probadas == [], probadas
    # Montar un video: la escena siguiente ya no se hace (ni su voz ni su imagen)
    narradas, dibujadas = [], []
    real = desde_prompt._narrar_pagada
    desde_prompt._narrar_pagada = lambda texto, *a, **k: narradas.append(texto) or []
    try:
        guion = {"estilo_visual": "cartoon", "escenas": [{"narracion": f"frase {i}", "imagen": f"escena {i}"}
                                                         for i in range(3)]}
        assert falla(desde_prompt.montar, guion, tmp, "9:16", "es-ES-ElviraNeural", lambda *a: None,
                     crear_imagen=lambda *a: dibujadas.append(a) or a[-1]) == CANCELADO
    finally:
        desde_prompt._narrar_pagada = real
    assert narradas == [], narradas
    # La IA de texto (el guion, el plan, el paso siguiente del Director), transcribir (OpenAI cobra por minuto) y la
    # canción (Lyria o ElevenLabs, y su respaldo): ni se piden
    assert falla(ia.texto_json, "instrucciones", "pedido", {"type": "object"}) == CANCELADO
    assert falla(ia._pedir, {"proveedor": "anthropic", "clave": "x"}, "i", "p", {"type": "object"}) == CANCELADO
    assert falla(ia.transcribir, tmp / "no_existe.wav") == CANCELADO
    assert falla(musica._gemini, {"clave": "x"}, "pop", None, 30) == CANCELADO
    # Lo que ya se pagó y aún se hace (Kling, Seedance): no se espera, y la ventana y su candado no esperan 12 min
    inicio = time.monotonic()
    assert kling._esperar("https://ejemplo.invalid/tarea", {}) == {} == seedance._esperar("https://ejemplo.invalid", {})
    assert time.monotonic() - inicio < 1
    # Su servicio dice «demasiados pedidos, prueba en un momento»: cerrando, no se vuelve a pedir (crearía una tarea
    # de pago)
    pedidos, real_post = [], httpx.post
    for modulo, ocupado in ((kling, httpx.Response(200, json={"code": 1303})), (seedance, httpx.Response(429))):
        httpx.post = lambda url, **k: pedidos.append(url) or ocupado
        try:
            assert falla(modulo._crear, *(["https://ejemplo.invalid"] if modulo is kling else []), {}, {}) == CANCELADO
        finally:
            httpx.post = real_post
    assert len(pedidos) == 2, pedidos  # uno por servicio
    # El modelo que funcionó no se guarda en claves.json: otra copia ya abierta podría estar cambiándolo
    guardadas, real_guardar, real_cargar = [], claves.guardar, claves.cargar
    claves.guardar = guardadas.append
    claves.cargar = lambda: {"kling": {"proveedor": "kling", "clave": "x", "modelo_voz": "kling-2.6"}}
    try:
        ia._recordar_modelo("kling", "modelo_voz", "kling-3.0")
    finally:
        claves.guardar, claves.cargar = real_guardar, real_cargar
    assert guardadas == [], guardadas
finally:
    guardia.cerrando.clear()
assert nubes.rotar("imagen", tareas)[0] == "hecho"  # sin cerrar, todo como siempre


def voz_cortada(texto, quien, *a, **k):
    """ElevenLabs cuando cierras mientras narra: su llamada sale con «Cancelado» (guardia.sin_bloqueo)."""
    narradas.append(quien)
    guardia.cerrando.set()
    raise RuntimeError(CANCELADO)


# Si cierras mientras ElevenLabs narra una escena, no se hace esa escena con la voz gratis en su lugar
narradas, desde_prompt._narrar_pagada = [], voz_cortada
try:
    assert falla(desde_prompt.montar, guion, tmp, "9:16", "eleven:prueba", lambda *a: None,
                 crear_imagen=lambda *a: a[-1]) == CANCELADO
    assert narradas == ["eleven:prueba"], narradas
finally:
    desde_prompt._narrar_pagada = real
    guardia.cerrando.clear()


class Respuesta:
    """La de un servicio que no tiene ese modelo (Kling 1103, Seedance ModelNotOpen): se prueba el siguiente."""
    is_error = False

    def __init__(self, cuerpo):
        self.cuerpo = cuerpo

    def json(self):
        return self.cuerpo


# Kling y Seedance: si cierras mientras se pide el primer modelo, no se crea otra tarea (de pago) con el siguiente
foto = tmp / "foto.png"
foto.write_bytes(b"\x89PNG")
for modulo, cuerpo in ((kling, {"code": 1103}), (seedance, {"error": {"code": "ModelNotOpen"}})):
    pedidos, real_crear = [], modulo._crear
    modulo._crear = lambda *a, cuerpo=cuerpo: pedidos.append(a) or guardia.cerrando.set() or Respuesta(cuerpo)
    try:
        assert len(modulo._modelos({}, False)) > 1
        assert falla(modulo._generar, {"clave": "x"}, foto, "un perro", tmp / "clip.mp4", 5, False) == CANCELADO
        assert len(pedidos) == 1, (modulo.__name__, len(pedidos))
    finally:
        modulo._crear = real_crear
        guardia.cerrando.clear()
# Y si cierras mientras se espera su video (ya pagado): se deja de esperar, se cuenta como cobrado y el motivo es el
# cierre, no «no terminó el video a tiempo» (así queda en la actividad de la IA)
borrados, real_borrar = [], httpx.delete
httpx.delete = lambda url, **k: borrados.append(url)  # Seedance borra la tarea en su servicio al acabar, salga o no
for modulo, cuerpo in ((kling, {"code": 0, "data": {"id": "tarea1"}}), (seedance, {"id": "tarea1"})):
    real_crear = modulo._crear
    modulo._crear = lambda *a, cuerpo=cuerpo: guardia.cerrando.set() or Respuesta(cuerpo)
    try:
        try:
            modulo._generar({"clave": "x"}, foto, "un perro", tmp / "clip.mp4", 5, False)
            raise AssertionError(f"{modulo.__name__} debió fallar")
        except ia.Cobrado as e:
            assert str(e) == CANCELADO, (modulo.__name__, str(e))
    finally:
        modulo._crear = real_crear
        guardia.cerrando.clear()
httpx.delete = real_borrar
assert len(borrados) == 1, borrados
socket.socket.connect, socket.create_connection = red

# Al terminar la app tras «Cerrar igual»: sus hilos (aquí uno de Python y uno de Qt, de 60 s) no se esperan y el candado
# se suelta enseguida, así se puede volver a abrir. Solo se espera, ya sin candado, al video de pago a medias
# (guardia.hasta_acabar), para que borre lo guardado en su servicio y apunte su gasto. Sin «Cerrar igual», la salida de
# siempre. En otro proceso: sale
hijo = """
import os, sys, threading, time
from pathlib import Path
from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication
import pruebas  # lo de guardia, la actividad y las conexiones, a una carpeta temporal (no a datos/)
import app as aplicacion
from motor import guardia
q = QApplication([])
carpeta = Path(sys.argv[1])
candado = aplicacion.una_sola_copia(carpeta)
assert candado is not None
threading.Thread(target=time.sleep, args=(60,)).start()

@guardia.hasta_acabar
def video_a_medias():
    time.sleep(6)  # la llamada que no se puede cortar; luego borra lo guardado en el servicio
    (carpeta / "borrado.txt").write_text("hecho")

class Hilo(QThread):
    def __init__(self, trabajo):
        super().__init__()
        self.trabajo = trabajo
    def run(self):
        self.trabajo()
hilos = [Hilo(lambda: time.sleep(60)), Hilo(video_a_medias)]
for hilo in hilos:
    hilo.start()
time.sleep(0.3)
if sys.argv[2] == "cerrando":
    guardia.cerrando.set()
print("a salir", flush=True)
try:
    aplicacion.salir(7, candado)
except SystemExit as e:
    print("salida de siempre", e.code, flush=True)
    os._exit(0)
"""
raiz = Path(__file__).resolve().parent.parent
carpeta = tmp / "datos_cerrando"
inicio = time.monotonic()
proceso = subprocess.Popen([sys.executable, "-s", "-E", "-c", hijo, str(carpeta), "cerrando"], cwd=raiz,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
try:
    assert proceso.stdout.readline().strip() == "a salir", proceso.stderr.read()[-1500:]
    suelto = time.monotonic() + 3
    while (carpeta / ".abierta.lock").exists() and time.monotonic() < suelto:
        time.sleep(0.05)
    # El candado ya está suelto mientras el video a medias aún acaba: la app se puede volver a abrir
    assert not (carpeta / ".abierta.lock").exists() and proceso.poll() is None
    assert not (carpeta / "borrado.txt").exists()
    proceso.wait(60)
finally:
    proceso.kill()
assert proceso.returncode == 7, (proceso.returncode, proceso.stderr.read()[-1500:])
assert (carpeta / "borrado.txt").read_text() == "hecho"  # se le esperó: borró lo suyo
assert time.monotonic() - inicio < 50, time.monotonic() - inicio  # sin esperar los 60 s de los demás hilos
r = subprocess.run([sys.executable, "-s", "-E", "-c", hijo, str(tmp / "datos_normal"), "normal"], capture_output=True,
                   text=True, encoding="utf-8", errors="replace", timeout=120, cwd=raiz)
assert r.returncode == 0 and "salida de siempre 7" in r.stdout, (r.returncode, r.stdout, r.stderr[-1500:])

# ---------- La ventana ----------
import app as aplicacion  # noqa: E402
from ui.paginas.cabina import PaginaCabina  # noqa: E402


class Espera(QThread):
    """Un hilo de otra página (la revisión de Ráfaga Guardia al abrir la app): termina solo, sin preguntar nada."""

    def run(self):
        time.sleep(0.5)


# Solo con la revisión de Ráfaga Guardia en marcha (la de cada vez que se abre la app): cerrar no pregunta ni corta nada
ventana = aplicacion.Ventana()
ventana.show()
ventana.guardia.tarea = Espera()
ventana.guardia.tarea.start()
assert ventana.close() and preguntas == [] and not guardia.cerrando.is_set(), preguntas

ventana = aplicacion.Ventana()
ventana.show()
pasos, fallos = [], []


def trabajo(aviso):
    """Como Crear con IA: escena tras escena, cada una con su llamada de pago."""
    while True:
        guardia.sin_bloqueo()
        pasos.append(time.monotonic())
        time.sleep(0.05)


crear = ventana.crear
crear.tarea = Tarea(trabajo)
crear.tarea.fallo.connect(fallos.append)  # en la app, «No se pudo terminar»
crear.tarea.start()
cabina = next(p for p in ventana.orden if isinstance(p, PaginaCabina))
grabada = []


def grabar(aviso):
    """La Cabina grabando: hasta que pulses «Parar» (su señal detener); entonces guarda la toma."""
    cabina.detener.wait(30)
    grabada.append(cabina.detener.is_set())
    return {}


cabina.detener.clear()
cabina.tarea = Tarea(grabar)
cabina.tarea.start()
time.sleep(0.2)
# «No»: la app sigue abierta y el trabajo también, sin cortar nada
assert not ventana.close() and ventana.isVisible(), preguntas
assert preguntas == ["Hay un trabajo en marcha en Crear con IA, Cabina de grabación. Si cierras, se pierde lo que lleva y "
                     "lo que falta ya no se pide. Lo que ya se estaba haciendo en un servicio de pago puede cobrarse "
                     "igual. ¿Cerrar igual?"], preguntas
time.sleep(0.2)
assert crear.tarea.isRunning() and cabina.tarea.isRunning() and not guardia.cerrando.is_set()
# «Sí»: se corta enseguida (no espera el plazo de 10 s), sin el aviso de error y sin pedir nada más
respuesta[0] = QMessageBox.Yes
inicio = time.monotonic()
try:
    assert ventana.close()
    cerrada = time.monotonic()
    assert cerrada - inicio < 5, cerrada - inicio
    assert not crear.tarea.isRunning() and not cabina.tarea.isRunning() and guardia.cerrando.is_set()
    assert grabada == [True]  # la toma se paró y se guardó, como con «Parar»
    antes = len(pasos)
    time.sleep(0.3)
    app.processEvents()
    assert len(pasos) == antes and all(p <= cerrada for p in pasos) and fallos == [], (len(pasos), antes, fallos)
    assert avisos == [], avisos
finally:
    guardia.cerrando.clear()
print("Pruebas de cerrar la app con un trabajo en marcha pasadas.", flush=True)  # os._exit no vacía la salida
os._exit(0)  # sin esperar los hilos de fondo de la ventana (Ráfaga Guardia revisa la app al abrirla)
