"""Fabrica el paquete de Microsoft Store: dist/tienda/RafagaStudio-<versión>.msix, con la app, Python y las librerías
dentro (una app de la tienda no puede bajarlos al instalarse). Sin firmar: lo firma la tienda al publicarlo.

    .venv\\Scripts\\python.exe -s -E instalador\\msix.py [carpeta del Python instalado]

Toma Python y las librerías de la copia instalada con rafaga.iss (python\\tools; solo la lee), que bajó las versiones y
huellas de requirements*.lock. Antes de usarla comprueba que siguen siendo esas y que nadie cambió un archivo. No hace
falta el SDK de Windows: el .msix lo escribe la herramienta de paquetes que trae el propio Windows (AppxPackaging.dll).

De la app solo entra lo que está en git: en la carpeta del proyecto puede haber claves, proyectos y archivos personales.
Con tu versión de una librería: cambia su línea en requirements.lock, instálala en la copia instalada y pon en
AppxManifest.xml el Publisher del certificado con el que firmes el paquete."""
import base64
import csv
import ctypes as C
import fnmatch
import hashlib
import importlib.metadata
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import uuid
import zipfile
from pathlib import Path
from urllib.parse import unquote

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402

from motor import guardia  # noqa: E402

ISS = (RAIZ / "instalador" / "rafaga.iss").read_text("utf-8-sig")
VERSION = re.search(r'#define Version "([\d.]+)"', ISS)[1]
VERSION_PYTHON = re.search(r'#define PythonVersion "([\d.]+)"', ISS)[1]
VERSION_TIENDA = f"{VERSION}.0"  # cuatro números, y la tienda se guarda el último
SALIDA = RAIZ / "dist" / "tienda"
APP = SALIDA / "app"
WINDOWS = Path(os.environ["SystemRoot"])

# Los documentos, los que abre la app (ui/legal.py): los README hablan de la versión del instalador
SUELTOS = ("app.py", "mcp_server.py", "modal_app.py", "PRIVACIDAD.md", "TERMINOS.md", "AVISOS_DE_TERCEROS.md",
           "LICENSE", "SECURITY.md")
CARPETAS = {  # carpeta: lo que se queda fuera
    "motor": (), "ui": (), "idiomas": (),
    "assets": ("LEEME.md", "captura-app.jpg", "portada-github.png"),
    # la presentación y el anuncio de la app dicen «gratis»: el precio en la tienda lo dice su ficha
    "ejemplos": ("*.py", "calidad-*", "presentacion-app*", "anuncio-rafaga*")}

# De Python y sus librerías (rutas desde python\tools): herramientas de programador, cabeceras y pruebas
SP = "Lib/site-packages/"
FUERA = ("Scripts/*", "include/*", "libs/*", "share/*", "Lib/ensurepip/*", "*/__pycache__/*", "*.lib", "*.obj", "*.pdb",
         "Lib/venv/scripts/*", SP + "README.txt", SP + "pip/*", SP + "pip-*.dist-info/*",
         SP + "setuptools/*.exe", SP + "pythonwin/*", SP + "PyWin32.chm",
         SP + "torch/include/*", SP + "torch/bin/*", SP + "torch/share/*",
         SP + "_sounddevice_data/*.dylib", SP + "_sounddevice_data/*32bit*", SP + "_sounddevice_data/*arm64*",
         SP + "_sounddevice_data/*asio*",
         *(f"{SP}{x}/*tests/*" for x in ("networkx", "pandas", "scipy", "sklearn", "statsmodels", "sympy")))
# De PySide6 (680 MB, con un navegador entero) solo lo que usa la app; QtPdf y QtTest, para pasar las pruebas con él
QT = ("Core", "Gui", "Multimedia", "MultimediaWidgets", "Network", "Pdf", "Svg", "Test", "Widgets")
PYSIDE = ("*.py", "py.typed", "support/*", "pyside6.abi3.dll", "opengl32sw.dll", "msvcp140*.dll", "vcruntime140*.dll",
          "av*-*.dll", "sw*-*.dll", "translations/qtbase_*.qm", *(f"Qt{m}.pyd" for m in QT),
          *(f"Qt6{m}.dll" for m in QT),
          *(f"plugins/{c}/*" for c in ("iconengines", "imageformats", "multimedia", "networkinformation", "platforms",
                                       "styles", "tls")))
# torch las pide y Windows no siempre las trae: al lado de python.exe, donde las encuentra cualquier librería
VISUAL_C = ("concrt140", "msvcp140", "msvcp140_1", "msvcp140_2", "msvcp140_atomic_wait", "vcomp140", "vcruntime140",
            "vcruntime140_1", "vcruntime140_threads")
SE_ACTUALIZAN = {"yt-dlp", "yt-dlp-ejs"}  # la copia instalada los renueva sola (app.py)
# Los tres archivos de Python 3.14.9 que sus autores no metieron en su catálogo firmado (leídos: son los suyos). Con
# otra versión de Python hay que mirarlos otra vez
SIN_CATALOGO = {"ce147c3d11824bdc89b1817aabc520958fca4bdd363a65ec03eccf7401d8ea1d",  # Lib/sysconfig/__init__.py
                "0fa584c18c4885ee97069e391098676f5b0189766aac05b8f66a92989458c1d0",  # Lib/zipfile/__init__.py
                "8e7bc2b8a9974751e0bf0be8e8fd3c116fb0ed2ff2e372f693a7e3659a46f8dc"}  # Lib/xml/__init__.py


def fallar(texto: str):
    raise SystemExit(f"No se hizo el paquete: {texto}")


def entra(ruta: str) -> bool:
    """Si un archivo del Python instalado (ruta desde python\\tools, con «/») va en el paquete."""
    if ruta.startswith(SP + "PySide6/"):
        return any(fnmatch.fnmatch(ruta, SP + "PySide6/" + p) for p in PYSIDE) and "__pycache__" not in ruta
    return not any(fnmatch.fnmatch(ruta, p) for p in FUERA)


def de_git(*opciones: str) -> list[str]:
    r = subprocess.run(["git", "ls-files", "-z", *opciones, "--", *SUELTOS, *CARPETAS], cwd=RAIZ, capture_output=True,
                       check=True)
    return [x for x in r.stdout.decode("utf-8").split("\0") if x]


def copiar_app() -> None:
    if sueltos := de_git("--others", "--exclude-standard"):
        fallar(f"hay archivos que no están en git (añádelos o quítalos de ahí): {', '.join(sueltos[:5])}")
    for ruta in de_git():
        carpeta, _, nombre = ruta.rpartition("/")
        if not any(fnmatch.fnmatch(nombre, p) for p in CARPETAS.get(ruta.split("/")[0], ())):
            (APP / carpeta).mkdir(parents=True, exist_ok=True)
            shutil.copy2(RAIZ / ruta, APP / ruta)
    (APP / "tienda.json").write_text('{"tienda": "Microsoft Store"}\n', encoding="utf-8")  # lo mira motor/rutas.py


def librerias(site: Path) -> list:
    return list(importlib.metadata.distributions(path=[str(site)]))


def comprobar_versiones(site: Path) -> None:
    """Que las librerías sean las de los .lock, ni una de más."""
    def igual(n):
        return re.sub(r"[-_.]+", "-", n).lower()
    fijadas = dict(p for lock in ("requirements.lock", "requirements-torch.lock") for p in
                   re.findall(r"^([\w.\-]+)==([^\s\\]+)", (RAIZ / lock).read_text(encoding="utf-8"), re.M))
    fijadas = {igual(n): v for n, v in fijadas.items()}
    tiene = {igual(d.name): d.version for d in librerias(site)}
    def numeros(version):
        return [int(x) for x in re.findall(r"\d+", version)]
    mal = [f"{n} {tiene.get(n, 'falta')} (en el .lock, {fijadas.get(n, 'no está')})" for n in sorted({*fijadas, *tiene})
           if tiene.get(n) != fijadas.get(n)
           and not (n in SE_ACTUALIZAN and numeros(tiene.get(n, "0")) > numeros(fijadas.get(n, "0")))]
    if mal:
        fallar("las librerías instaladas no son las de los .lock: " + ", ".join(mal))


def copiar_python(origen: Path) -> None:
    destino = APP / "python" / "tools"
    for base, _, archivos in os.walk(origen):
        rel = Path(base).relative_to(origen).as_posix()
        dentro = [a for a in archivos if entra(a if rel == "." else f"{rel}/{a}")]
        if dentro:
            (destino / rel).mkdir(parents=True, exist_ok=True)
            for a in dentro:
                shutil.copy2(Path(base) / a, destino / rel / a)
    for dll in VISUAL_C:
        shutil.copy2(WINDOWS / "System32" / f"{dll}.dll", destino / f"{dll}.dll")


def comprobar_copia(site: Path) -> None:
    """Cada archivo de las librerías, igual que como lo instaló pip (su huella está en el RECORD de cada una), y que no
    falte ninguno (un antivirus puede haber apartado una .dll)."""
    conocidos, mal = set(), []
    for d in librerias(site):
        for ruta, huella, _ in csv.reader((d.read_text("RECORD") or "").splitlines()):
            archivo = (site / ruta).resolve()
            conocidos.add(os.path.normcase(archivo))
            if huella and not archivo.is_file():
                if entra(os.path.relpath(archivo, site.parent.parent).replace("\\", "/")):
                    mal.append(f"{ruta} (falta)")
            elif huella:
                tipo, valor = huella.split("=", 1)
                real = base64.urlsafe_b64encode(hashlib.new(tipo, archivo.read_bytes()).digest()).rstrip(b"=").decode()
                if real != valor:
                    mal.append(ruta)
    mal += [str(p.relative_to(site)) for p in site.rglob("*")
            if "__pycache__" not in p.parts and p.is_file() and os.path.normcase(p.resolve()) not in conocidos]
    if mal:
        fallar(f"{len(mal)} archivos de las librerías están cambiados o no son de ninguna: {', '.join(mal[:8])}")


def comprobar_python(tools: Path) -> None:
    """La biblioteca estándar, archivo por archivo, con el catálogo que firman los autores de Python."""
    catalogo, mal = (tools / "DLLs" / "python.cat").read_bytes(), []
    for p in tools.rglob("*"):
        rel = p.relative_to(tools).as_posix()
        firmado = "/" not in rel.removeprefix("DLLs/") and p.suffix in (".exe", ".dll", ".pyd", ".cat")
        if p.is_file() and not firmado and not rel.startswith(SP) and "__pycache__" not in rel and p.stat().st_size:
            huella = hashlib.sha256(p.read_bytes())
            if huella.digest() not in catalogo and huella.hexdigest() not in SIN_CATALOGO and rel != "LICENSE.txt":
                mal.append(rel)
    if mal:
        fallar(f"{len(mal)} archivos de Python están cambiados o no son suyos: {', '.join(mal[:8])}")


def comprobar_ejecutables() -> None:
    """Todo de 64 bits (la tienda rechaza un .exe de ARM en un paquete x64), y Python y Visual C++ con la firma de sus
    autores: no tienen RECORD."""
    for p in (APP / "python").rglob("*"):
        if p.suffix.lower() in (".exe", ".dll", ".pyd"):
            b = p.read_bytes()
            if struct.unpack_from("<H", b, struct.unpack_from("<I", b, 0x3C)[0] + 4)[0] != 0x8664:
                fallar(f"{p.relative_to(APP)} no es de 64 bits")
    ver = ("$m = Get-ChildItem $env:CARPETA, (Join-Path $env:CARPETA 'DLLs') -File | Where-Object { $_.Extension -in "
           "'.exe', '.dll', '.pyd', '.cat' } | Get-AuthenticodeSignature | Where-Object { $_.Status -ne 'Valid' -or "
           "$_.SignerCertificate.Subject -notmatch 'O=(Microsoft Corporation|Python Software Foundation)' }; "
           "$m | ForEach-Object { Split-Path $_.Path -Leaf }; 'fin'")
    r = subprocess.run([WINDOWS / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe", "-NoProfile",
                        "-Command", ver], capture_output=True, text=True,
                       env={**os.environ, "CARPETA": str(APP / "python" / "tools")})
    if r.stdout.split() != ["fin"]:
        fallar(f"sin la firma de Python o de Microsoft: {r.stdout.strip()} {r.stderr.strip()[:300]}")


def licencias(site: Path) -> None:
    """Los textos que piden las licencias de las librerías que no los traen en su carpeta."""
    carpeta = APP / "licencias"
    carpeta.mkdir()
    (carpeta / "MIT-ctranslate2.txt").write_text(MIT, encoding="utf-8")
    todas = sorted(librerias(site), key=lambda d: d.name.lower())
    for nombre, de, dice in (("LGPL-3.0.txt", "edge-tts", "GNU LESSER GENERAL PUBLIC LICENSE"),
                             ("Apache-2.0.txt", "aiohttp", "Apache License")):
        archivo = next(f for d in todas if d.name == de for f in d.files if f.name.startswith("LICENSE")).locate()
        if dice not in archivo.read_text(encoding="utf-8"):
            fallar(f"la licencia de {de} no es la que se esperaba")
        shutil.copy2(archivo, carpeta / nombre)
    lineas = ["Librerías del paquete que no traen su licencia, o no la completa, en python\\tools\\Lib\\site-packages "
              "(las demás la llevan en su carpeta .dist-info). Los textos están en esta carpeta; el de la GPL-3.0 es "
              "el archivo LICENSE de la app.", ""]
    for d in todas:
        nombres = [f.name.upper() for f in d.files or [] if f.locate().is_file()]
        if d.name.lower().startswith(("pyside6", "shiboken6")) or not any(
                n.startswith(("LICEN", "COPYING", "NOTICE")) for n in nombres):
            licencia = d.metadata.get("License-Expression") or next(
                (c.split(" :: ")[-1] for c in d.metadata.get_all("Classifier") or [] if c.startswith("License")),
                d.metadata.get("License") or "ver su página")
            lineas.append(f"{d.name} {d.version}: {licencia.splitlines()[0]}. https://pypi.org/project/{d.name}/")
    (carpeta / "LEEME.txt").write_text("\n".join(lineas) + "\n", encoding="utf-8")


MIT = """CTranslate2 (https://github.com/OpenNMT/CTranslate2)

MIT License

Copyright (c) 2018-     SYSTRAN.
Copyright (c) 2019-     The OpenNMT Authors.

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit
persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""


def lanzador_y_logos() -> None:
    fuente = SALIDA / "Rafaga.cs"
    codigo = (RAIZ / "instalador" / "Rafaga.cs").read_text(encoding="utf-8")
    # sin la marca de UTF-8, el compilador de Windows lee mal la á
    fuente.write_text(codigo.replace("{VERSION}", VERSION_TIENDA), encoding="utf-8-sig")
    r = subprocess.run([WINDOWS / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe", "/nologo",
                        "/target:winexe", "/platform:x64", "/optimize+", f"/win32icon:{RAIZ / 'assets' / 'icono.ico'}",
                        f"/out:{APP / 'Rafaga.exe'}", str(fuente)], capture_output=True)
    if r.returncode:
        fallar(f"Rafaga.exe no compiló: {r.stdout.decode('mbcs', 'replace')}")
    icono = QImage(str(RAIZ / "assets" / "icono.png"))
    (APP / "assets" / "tienda").mkdir()
    for nombre, lado in (("StoreLogo", 50), ("Square44x44Logo", 44), ("Square150x150Logo", 150)):
        if not icono.scaled(lado, lado, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(
                str(APP / "assets" / "tienda" / f"{nombre}.png")):
            fallar(f"no se pudo guardar el logo {nombre}")


def compilar(*rutas: Path) -> None:
    """Los .pyc, hechos ya: en una carpeta de solo lectura Python no puede guardarlos y cada arranque sería lento. De
    los que no miran la fecha del .py (en el paquete nadie puede cambiarlo)."""
    subprocess.run([APP / "python" / "tools" / "python.exe", "-s", "-E", "-m", "compileall", "-q", "-j", "2",
                    "--invalidation-mode", "unchecked-hash", "-s", str(APP), *map(str, rutas)],
                   stdout=subprocess.DEVNULL)


def comprobar_compilado(codigo) -> None:
    faltan = [p.name for p in codigo if not list(p.parent.glob(f"__pycache__/{p.stem}.*.pyc"))]
    if faltan:
        fallar(f"no se compilaron {len(faltan)}: {', '.join(faltan[:5])}")


def manifiesto_de_integridad() -> int:
    archivos = guardia.huellas(APP)
    (APP / "integridad.json").write_text(json.dumps({"version": 1, "archivos": archivos}, indent=1, ensure_ascii=False),
                                         encoding="utf-8")
    if guardia.huellas(APP, sueltos=True) != archivos or not {"app.py", "mcp_server.py", "tienda.json"} <= {*archivos}:
        fallar("Ráfaga Guardia vería el código del paquete como cambiado")
    return len(archivos)


# ---------- El .msix, con AppxPackaging.dll (COM, sin librerías) ----------

def _guid(texto: str):
    return (C.c_ubyte * 16)(*uuid.UUID(texto).bytes_le)


def _metodo(objeto, i: int, *tipos):
    """El método número i de un objeto COM (0 a 2 son los de IUnknown). Lanza OSError si Windows dice que no."""
    tabla = C.cast(objeto, C.POINTER(C.POINTER(C.c_void_p)))[0]
    return lambda *a: C.WINFUNCTYPE(C.HRESULT, C.c_void_p, *tipos)(tabla[i])(objeto, *a)


def _soltar(objeto) -> None:
    tabla = C.cast(objeto, C.POINTER(C.POINTER(C.c_void_p)))[0]
    C.WINFUNCTYPE(C.c_ulong, C.c_void_p)(tabla[2])(objeto)


def _flujo(ruta: Path, escribir: bool = False):
    flujo = C.c_void_p()
    C.OleDLL("shlwapi").SHCreateStreamOnFileEx(C.c_wchar_p(str(ruta)), 0x1011 if escribir else 0x20, 0x80, escribir,
                                               None, C.byref(flujo))
    return flujo


def _motivo() -> str:
    """Lo que explica Windows de su último «no» (el número solo no dice nada)."""
    error, texto = C.c_void_p(), C.c_wchar_p()
    C.OleDLL("oleaut32").GetErrorInfo(0, C.byref(error))
    if error:
        _metodo(error, 5, C.c_void_p)(C.byref(texto))
    return texto.value or ""


class _Ajustes(C.Structure):
    _fields_ = [("zip32", C.c_int), ("huella", C.c_void_p)]


def empaquetar(msix: Path) -> None:
    manifiesto = SALIDA / "AppxManifest.xml"
    manifiesto.write_text((RAIZ / "instalador" / "AppxManifest.xml").read_text(encoding="utf-8").replace(
        "{VERSION}", VERSION_TIENDA), encoding="utf-8")
    C.OleDLL("ole32").CoInitializeEx(None, 0)
    fabrica, uri, paquete, leido = C.c_void_p(), C.c_void_p(), C.c_void_p(), C.c_void_p()
    C.OleDLL("ole32").CoCreateInstance(_guid("5842a140-ff9f-4166-8f5c-62f5b7b0c781"), None, 1,
                                       _guid("beb94909-e451-438b-b5a7-d79e767b75d8"), C.byref(fabrica))
    C.OleDLL("urlmon").CreateUri("http://www.w3.org/2001/04/xmlenc#sha256", 1, 0, C.byref(uri))
    archivo = "el manifiesto"
    try:
        salida = _flujo(msix, escribir=True)
        _metodo(fabrica, 3, C.c_void_p, C.c_void_p, C.c_void_p)(salida, C.byref(_Ajustes(0, uri)), C.byref(paquete))
        for p in sorted(p for p in APP.rglob("*") if p.is_file()):
            archivo, flujo = str(p.relative_to(APP)), _flujo(p)
            _metodo(paquete, 3, C.c_wchar_p, C.c_wchar_p, C.c_int, C.c_void_p)(
                archivo, "image/png" if p.suffix == ".png" else "application/octet-stream", 1, flujo)
            _soltar(flujo)
        archivo, flujo = "el manifiesto", _flujo(manifiesto)
        _metodo(paquete, 4, C.c_void_p)(flujo)  # aquí Windows comprueba el manifiesto y lo que nombra
        for objeto in (flujo, paquete, salida):
            _soltar(objeto)
        archivo, flujo = "el paquete terminado", _flujo(msix)
        _metodo(fabrica, 4, C.c_void_p, C.c_void_p)(flujo, C.byref(leido))  # y lo vuelve a abrir
        for objeto in (leido, flujo):
            _soltar(objeto)
    except OSError as e:
        fallar(f"Windows rechazó {archivo}: {e} {_motivo()}")


def comprobar_paquete(msix: Path) -> None:
    """Lo que hay dentro es la carpeta preparada, entero, y cabe en las rutas de Windows (260 letras)."""
    with zipfile.ZipFile(msix) as z:
        dentro = {unquote(n) for n in z.namelist()} - {"AppxManifest.xml", "AppxBlockMap.xml", "[Content_Types].xml"}
        if roto := z.testzip():
            fallar(f"{roto} salió dañado")
    esperado = {p.relative_to(APP).as_posix() for p in APP.rglob("*") if p.is_file()}
    if dentro != esperado:
        fallar(f"no coincide con la carpeta: {sorted(dentro ^ esperado)[:5]}")
    prefijo = rf"C:\Program Files\WindowsApps\santomontilla.RfagaStudio_{VERSION_TIENDA}_x64__0123456789abc" + "\\"
    largas = [r for r in esperado if len(prefijo) + len(r) >= 260]
    if largas:
        fallar(f"rutas demasiado largas: {largas[:3]}")
    malas = [r for r in esperado if re.search(r"(^|/)(datos|nuevo equipo|\.git)/|claves\.json|\.env|video\.mp4|"
                                              r"\.nb[ci]$", r)]
    if malas:
        fallar(f"hay algo que no es del programa: {malas[:5]}")


def foto(carpeta: Path) -> dict:
    return {p.relative_to(carpeta).as_posix(): [p.stat().st_size, p.stat().st_mtime_ns] for p in carpeta.rglob("*")
            if p.is_file()}


def preparar_python(origen: Path) -> None:
    """Python y las librerías: casi todo el trabajo (40.000 archivos). Si no cambió nada, se usa lo de la última vez; lo
    que dejara ahí una prueba (las cachés de numba llevan rutas de este PC) se quita."""
    python, marca = APP / "python", SALIDA / "python.json"
    tools, en_origen = python / "tools", origen / "Lib" / "site-packages"
    receta = repr((str(origen), VERSION_PYTHON, FUERA, PYSIDE, VISUAL_C,
                   sorted((d.name, d.version) for d in librerias(en_origen))))
    antes = json.loads(marca.read_text(encoding="utf-8")) if marca.is_file() else {}
    if antes.get("receta") == receta:
        for sobra in foto(python).keys() - antes["archivos"].keys():
            (python / sobra).unlink()
        if foto(python) == antes["archivos"]:
            return
    if SALIDA.exists():
        shutil.rmtree(SALIDA)
    for aviso, paso in (("Copio Python y las librerías", lambda: copiar_python(origen)),
                        ("Compruebo las huellas de las librerías", lambda: comprobar_copia(tools / SP)),
                        ("Compruebo Python y los ejecutables",
                         lambda: (comprobar_python(tools), comprobar_ejecutables())),
                        ("Compilo", lambda: compilar(python))):
        print(f"{aviso}…", flush=True)
        paso()
    comprobar_compilado(python.rglob("*.py"))
    marca.write_text(json.dumps({"receta": receta, "archivos": foto(python)}), encoding="utf-8")


def main() -> None:
    origen = Path(sys.argv[1] if len(sys.argv) > 1 else
                  Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Ráfaga Studio" / "python" / "tools")
    if not (origen / "python.exe").is_file():
        fallar(f"no está el Python instalado en {origen}: instala antes Ráfaga Studio con rafaga.iss")
    comprobar_versiones(origen / "Lib" / "site-packages")
    tiene = subprocess.run([origen / "python.exe", "-I", "-c", "import platform; print(platform.python_version())"],
                           capture_output=True, text=True).stdout.strip()
    if tiene != VERSION_PYTHON:
        fallar(f"el Python instalado es el {tiene} y rafaga.iss pide el {VERSION_PYTHON}")
    preparar_python(origen)
    for p in APP.iterdir():
        if p.name != "python":
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    print("Copio la app…", flush=True)
    copiar_app()
    site = APP / "python" / "tools" / SP
    shutil.copy2(RAIZ / "instalador" / "rafaga_mcp.py", site / "rafaga_mcp.py")
    licencias(site)
    lanzador_y_logos()
    codigo = [*APP.glob("*.py"), *(APP / "motor").rglob("*.py"), *(APP / "ui").rglob("*.py"), site / "rafaga_mcp.py"]
    compilar(*codigo)
    comprobar_compilado(codigo)
    n = manifiesto_de_integridad()
    msix = SALIDA / f"RafagaStudio-{VERSION}.msix"
    print(f"Empaqueto ({n} archivos de código comprobados)…", flush=True)
    empaquetar(msix)
    comprobar_paquete(msix)
    print(f"{msix.relative_to(RAIZ)}: {msix.stat().st_size / 1e6:.0f} MB, versión {VERSION_TIENDA}")


if __name__ == "__main__":
    main()
