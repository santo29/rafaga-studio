"""Una sola copia de Ráfaga abierta a la vez (app.una_sola_copia): con dos, cada una guardaba encima de la otra la
conversación del Director. Sin red y sin tocar tus datos: todo en una carpeta temporal. python -m pruebas.una_copia"""
import inspect
import os
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("RAFAGA_IDIOMA", "es")
from PySide6.QtCore import QLockFile  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

qt = QApplication.instance() or QApplication(["pruebas"])
import app as aplicacion  # noqa: E402

RAIZ = Path(aplicacion.__file__).resolve().parent
# Otra copia de la app de verdad: otro proceso que toma el candado, avisa con su número y lo suelta pasado un rato
OTRA = ("import os, sys, time\n"
        "from PySide6.QtCore import QCoreApplication, QLockFile\n"
        "app = QCoreApplication(['otra'])\n"
        "candado = QLockFile(sys.argv[1])\n"
        "assert candado.tryLock(0)\n"
        "print('abierta', os.getpid(), flush=True)\n"
        "time.sleep(float(sys.argv[2]))\n"
        "candado.unlock()\n")
# La app cerrando con un trabajo a medias: la ventana ya se cerró (sys.exit), pero Python espera a los hilos que siguen
# (las escenas que hablan van en hilos así) y el proceso, vivo, aún escribe en datos/
CERRANDO = ("import sys, threading, time\n"
            "from PySide6.QtWidgets import QApplication\n"
            "qt = QApplication(['cerrando'])\n"
            "import app\n"
            "assert app.una_sola_copia(__import__('pathlib').Path(sys.argv[1])) is not None\n"
            "threading.Thread(target=time.sleep, args=(4,)).start()\n"
            "print('abierta', flush=True)\n"
            "sys.exit(0)\n")


def otra_copia(candado, segundos):
    """Devuelve el proceso y el número del que de verdad tiene el candado (el python del .venv lanza otro)."""
    proc = subprocess.Popen([sys.executable, "-s", "-E", "-c", OTRA, str(candado), str(segundos)],
                            stdout=subprocess.PIPE, text=True)
    linea = proc.stdout.readline().split()
    assert linea[:1] == ["abierta"], linea
    return proc, int(linea[1])


def matar(proc, pid):
    """Se cierra de golpe (se cuelga, se va la luz): sin soltar nada. Solo si sigue vivo (el lanzador del .venv lo
    espera): el número de uno que ya terminó podría ser ahora el de otro programa."""
    if proc.poll() is None:
        try:
            os.kill(pid, signal.SIGTERM)  # en Windows, TerminateProcess
        except OSError:
            pass
    proc.kill()
    proc.wait(30)


with tempfile.TemporaryDirectory(prefix="rafaga-una-copia-", ignore_cleanup_errors=True) as d:
    datos = Path(d) / "datos"  # aún no existe, como en la primera vez que se abre la app
    archivo = datos / ".abierta.lock"

    # La primera copia se lo queda; una segunda (aquí, en el mismo proceso) no abre
    primera = aplicacion.una_sola_copia(datos)
    assert primera is not None and primera.isLocked() and archivo.is_file()
    inicio = time.monotonic()
    assert aplicacion.una_sola_copia(datos) is None
    assert 0.5 < time.monotonic() - inicio < 5  # espera un momento (dos clics seguidos), no los 15 s del reinicio
    primera.unlock()
    assert not archivo.exists()  # al cerrarse la app lo suelta: la siguiente abre sin más
    otra = aplicacion.una_sola_copia(datos)
    assert otra is not None and otra.isLocked()
    otra.unlock()

    # Abierta en otro proceso: tampoco. Ni aunque el candado parezca viejo, ni aunque sea de solo lectura: Windows no
    # deja borrar un archivo abierto, así que ni el aviso de «candado viejo» de Qt (más de 30 s) ni quitarle el solo
    # lectura quitan el de una copia que sigue abierta
    proc, pid = otra_copia(archivo, 60)
    try:
        assert aplicacion.una_sola_copia(datos) is None
        viejo = QLockFile(str(archivo))
        viejo.setStaleLockTime(1)
        time.sleep(0.05)
        assert not viejo.tryLock(500) and archivo.is_file()
        archivo.chmod(stat.S_IREAD)
        assert aplicacion.una_sola_copia(datos) is None and archivo.is_file()
        archivo.chmod(stat.S_IREAD | stat.S_IWRITE)
    finally:
        matar(proc, pid)
    # Se cerró de golpe: el archivo se queda, pero su proceso ya no existe, y la siguiente abre
    assert archivo.is_file()
    tras_golpe = aplicacion.una_sola_copia(datos)
    assert tras_golpe is not None and tras_golpe.isLocked()
    tras_golpe.unlock()
    # Igual si ese candado que quedó es de solo lectura (la carpeta marcada así, una copia restaurada): Qt no lo puede
    # borrar y la app diría «ya está abierta» para siempre
    proc, pid = otra_copia(archivo, 60)
    matar(proc, pid)
    archivo.chmod(stat.S_IREAD)
    de_solo_lectura = aplicacion.una_sola_copia(datos)
    assert de_solo_lectura is not None and de_solo_lectura.isLocked()
    de_solo_lectura.unlock()

    # Tras cambiar de idioma la copia vieja tarda un poco en cerrarse: con el reinicio se la espera...
    proc, pid = otra_copia(archivo, 2)
    try:
        inicio = time.monotonic()
        nueva = aplicacion.una_sola_copia(datos, reinicio=True)
        assert nueva is not None and nueva.isLocked() and 1 < time.monotonic() - inicio < 14
        nueva.unlock()
    finally:
        matar(proc, pid)
    # ...y sin él no: abrir la app a mano mientras sigue abierta avisa enseguida
    proc, pid = otra_copia(archivo, 4)
    try:
        assert aplicacion.una_sola_copia(datos) is None
    finally:
        matar(proc, pid)
    aplicacion.una_sola_copia(datos).unlock()  # el que dejó al morir

    # Cerrando con un trabajo a medias: mientras el proceso siga vivo el candado es suyo (no se suelta al cerrar la
    # ventana), y al terminar de verdad lo suelta solo
    proc = subprocess.Popen([sys.executable, "-s", "-E", "-c", CERRANDO, str(datos)], cwd=RAIZ, stdout=subprocess.PIPE,
                            text=True, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    try:
        assert proc.stdout.readline().strip() == "abierta"
        assert aplicacion.una_sola_copia(datos) is None and proc.poll() is None
        assert proc.wait(60) == 0
    finally:
        proc.kill()
    assert not archivo.exists()  # lo borró al salir (atexit), no lo dejó para que lo limpie la siguiente

    # Sin poder escribir el candado (aquí «datos» es un archivo, no una carpeta) la app abre igual, como antes
    roto = Path(d) / "roto"
    roto.write_text("no es una carpeta", encoding="utf-8")
    assert aplicacion.una_sola_copia(roto) is not None

# El reinicio por idioma lo pide, justo detrás de app.py (delante, Python no arranca: «Unknown option»)
assert 'str(Path(__file__).resolve()), "--reinicio"]' in inspect.getsource(aplicacion.Ventana._cambiar_idioma)
# app.py lo toma al arrancar, antes del aviso legal, sobre la carpeta datos de verdad; si otra copia lo tiene, avisa y
# sale; y no lo suelta a mano al cerrar la ventana (lo hace al terminar el proceso)
principal = (RAIZ / "app.py").read_text(encoding="utf-8").split('if __name__ == "__main__":')[1]
assert 'una_sola_copia(rutas.PRIVADO, reinicio="--reinicio" in sys.argv[1:])' in principal
assert principal.index("una_sola_copia(rutas.PRIVADO") < principal.index("legal.aviso_inicial()")
assert "sys.exit(0)" in principal[principal.index("if candado is None:"):principal.index("legal.aviso_inicial()")]
assert "candado.unlock" not in principal
print("Pruebas de una sola copia abierta pasadas.", flush=True)
os._exit(0)  # sin esperar hilos de fondo de los módulos de la app
