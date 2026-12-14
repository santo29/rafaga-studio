"""La versión de Microsoft Store (motor/rutas.py, conexión y Guardia) y el saludo rápido del servidor MCP. Sin el
paquete instalado: python -m pruebas.tienda"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("RAFAGA_IDIOMA", "es")

import pruebas  # noqa: E402, F401  sin internet ni datos de verdad
from motor import conexion_mcp, edicion, guardia, ia, rutas, saludo  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="rafaga-tienda-"))

# ---------- Dónde van los datos ----------
assert not rutas.TIENDA and rutas.familia() is None  # esta copia no es la de la tienda
assert rutas.carpetas(False) == (rutas.RAIZ / "datos",) * 2 == (rutas.DATOS, rutas.PRIVADO)
datos, privado = rutas.carpetas(True)
assert datos.name == privado.name == "Ráfaga Studio" and datos != privado
assert not datos.is_relative_to(rutas.RAIZ) and not privado.is_relative_to(rutas.RAIZ)
if os.name == "nt":
    assert privado.parent == Path(os.environ["LOCALAPPDATA"]) and not datos.is_relative_to(privado.parent)
real = rutas._carpeta_de_windows
try:  # Documentos en un servidor de la empresa: la app no acepta rutas de red, así que van al perfil
    rutas._carpeta_de_windows = lambda guid, si_no: Path(r"\\servidor\gente\ana\Documentos")
    assert rutas.carpetas(True)[0] == Path.home() / "Ráfaga Studio"
    if os.name == "nt":  # o en una unidad de red con letra
        tipo, rutas.ctypes = rutas.ctypes, SimpleNamespace(windll=SimpleNamespace(kernel32=SimpleNamespace(
            GetDriveTypeW=lambda unidad: 4 if unidad == "H:\\" else 3)))
        for unidad, sitio in (("H:", Path.home()), ("D:", Path("D:/Documentos"))):
            rutas._carpeta_de_windows = lambda guid, si_no, unidad=unidad: Path(unidad + "/Documentos")
            assert rutas.carpetas(True)[0] == sitio / "Ráfaga Studio"
        rutas.ctypes = tipo
finally:
    rutas._carpeta_de_windows = real
assert rutas.es_de_la_app(rutas.RAIZ / "ejemplos" / "x.mp4") and not rutas.es_de_la_app(rutas.DATOS / "x.mp4")
assert not rutas.es_de_la_app(datos / "x.mp4")

# La caché del editor, junto al proyecto; en la tienda no: los proyectos están en Documentos y la subiría OneDrive
proyecto = edicion.CARPETA / "20260101-000000-prueba"
assert edicion.cache_de(proyecto) == proyecto / "cache"
assert ia._carpeta_whisper() is None  # Whisper, en la caché de siempre; en la tienda, donde se borra al desinstalar
rutas.TIENDA = True
try:
    assert edicion.cache_de(proyecto) == rutas.PRIVADO / "cache" / proyecto.name
    assert Path(ia._carpeta_whisper()).is_relative_to(rutas.PRIVADO)
finally:
    rutas.TIENDA = False
print("Tienda: los proyectos van a Documentos y lo privado a AppData; las demás versiones, como siempre.")

# ---------- La conexión con Claude ----------
tienda, normal = conexion_mcp.TIENDA, conexion_mcp.SERVIDOR
assert tienda["command"].endswith(r"Microsoft\WindowsApps\rafaga-mcp.exe") and Path(tienda["command"]).is_absolute()
assert tienda["args"] == [*conexion_mcp.SEGURO, "-P", "-m", "rafaga_mcp"] and tienda["env"] == normal["env"]
# El .exe de la tienda tiene que ser un alias de Windows: en esa carpeta puede escribir cualquier programa de tu cuenta
assert guardia._alias(tmp / "no-esta.exe") is None
(tmp / "rafaga-mcp.exe").write_bytes(b"MZ")
assert guardia._alias(tmp / "rafaga-mcp.exe") is False
alias = guardia._alias
guardia._alias = lambda ruta: False
assert guardia._registro(tienda) == "peligro"
guardia._alias = lambda ruta: None
assert guardia._registro(tienda) == "apagado" and guardia._registro(normal) == "ok"
guardia._alias = lambda ruta: True
# Cada versión reconoce a la otra como otra copia suya (aviso), no como un programa ajeno (peligro)
assert guardia._registro(normal) == "ok" and guardia._registro(tienda) == "otra"
assert str(guardia._otra_copia(tienda)) == tienda["command"]
for malo in ({**tienda, "command": r"C:\malo\rafaga-mcp.exe"}, {**tienda, "args": ["rafaga_mcp"]},
             {**tienda, "args": [*tienda["args"][:-1], "otro"]}, {**tienda, "args": [*conexion_mcp.SEGURO, "-P"]},
             {**tienda, "env": {"HTTPS_PROXY": "http://127.0.0.1:8888"}}, {**tienda, "args": []}):
    assert guardia._registro(malo) == "peligro", malo
copia = tmp / "instalada"
for f in ("app.py", "mcp_server.py", "motor/guardia.py", "python/tools/python.exe"):
    (copia / f).parent.mkdir(parents=True, exist_ok=True)
    (copia / f).write_text("", encoding="utf-8")
instalada = {"command": str(copia / "python" / "tools" / "python.exe"),
             "args": [*conexion_mcp.SEGURO, str(copia / "mcp_server.py")]}
appdata = os.environ.get("APPDATA")
rutas.TIENDA, conexion_mcp.SERVIDOR, os.environ["APPDATA"] = True, tienda, str(tmp / "Roaming")
try:
    assert guardia._registro(tienda) == "ok" and guardia._registro(instalada) == "otra"
    # La configuración de Claude Desktop está en AppData: se escribe dentro del archivo que ya existe (uno nuevo iría
    # a la copia privada del paquete y Claude no lo vería). Si no existe, se dice cómo crearlo
    escritorio = tmp / "Roaming" / "Claude" / "claude_desktop_config.json"
    try:
        conexion_mcp._escribir(escritorio, {"mcpServers": {}})
        raise AssertionError("escribió una configuración que Claude no vería")
    except ValueError as e:
        assert "Editar configuración" in str(e) and not escritorio.exists()
    escritorio.parent.mkdir(parents=True)
    escritorio.write_text(json.dumps({"otro": "x" * 500}), encoding="utf-8")
    antes = escritorio.stat().st_ino
    conexion_mcp._escribir(escritorio, {"mcpServers": {"rafaga-studio": {"command": "ñ"}}})
    assert json.loads(escritorio.read_text(encoding="utf-8")) == {"mcpServers": {"rafaga-studio": {"command": "ñ"}}}
    assert escritorio.stat().st_ino == antes and [p.name for p in escritorio.parent.iterdir()] == [escritorio.name]
    # Claude Desktop instalado como paquete desde cero: su configuración es la de su copia privada de AppData
    local, os.environ["LOCALAPPDATA"] = os.environ.get("LOCALAPPDATA"), str(tmp / "Local")
    try:
        assert conexion_mcp._config_de_escritorio() == escritorio
        suya = tmp / "Local" / "Packages" / "Claude_x" / "LocalCache" / "Roaming" / "Claude" / escritorio.name
        suya.parent.mkdir(parents=True)
        suya.write_text("{}", encoding="utf-8")
        assert conexion_mcp._config_de_escritorio() == suya
        conexion_mcp._escribir(suya, {"a": "más largo que antes"})
        assert json.loads(suya.read_text(encoding="utf-8")) == {"a": "más largo que antes"}
        assert [p.name for p in suya.parent.iterdir()] == [suya.name]
        conexion_mcp._escribir(tmp / ".claude.json", {"a": 1})  # fuera de AppData, como siempre
        assert json.loads((tmp / ".claude.json").read_text(encoding="utf-8")) == {"a": 1}
    finally:
        os.environ.pop("LOCALAPPDATA") if local is None else os.environ.update(LOCALAPPDATA=local)
finally:
    rutas.TIENDA, conexion_mcp.SERVIDOR = False, normal
    os.environ.pop("APPDATA") if appdata is None else os.environ.update(APPDATA=appdata)
    guardia._alias = alias
# Desinstalar la versión del instalador solo quita su registro: la de la tienda, si te pasaste a ella, sigue conectada
clientes = dict(conexion_mcp.CLIENTES)
conexion_mcp.CLIENTES.clear()
conexion_mcp.CLIENTES["Claude Code"] = tmp / "claude.json"
try:
    for servidor, sigue in ((tienda, True), (instalada, True), (normal, False)):
        conexion_mcp._escribir(tmp / "claude.json", {"mcpServers": {"rafaga-studio": servidor}})
        conexion_mcp.desconectar_todo()
        assert conexion_mcp.estado() == {"Claude Code": sigue}, servidor
    conexion_mcp._escribir(tmp / "claude.json", {"mcpServers": {"rafaga-studio": tienda}})
    conexion_mcp.desconectar("Claude Code")  # el botón «Desconectar» quita cualquiera
    assert conexion_mcp.estado() == {"Claude Code": False}
finally:
    conexion_mcp.CLIENTES.clear()
    conexion_mcp.CLIENTES.update(clientes)
print("Tienda: Claude arranca el alias, y cada versión reconoce a la otra.")

# ---------- El saludo del servidor, al instante e igual que el de la librería ----------


def pedir(version="2025-06-18", **cambios) -> bytes:
    return json.dumps({"jsonrpc": "2.0", "id": 7, "method": "initialize", "params": {
        "protocolVersion": version, "capabilities": {}, "clientInfo": {"name": "x", "version": "1"}},
        **cambios}).encode() + b"\n"


for raro in (b"", b"{roto", b"[]", b"7", pedir("1999-01-01"), pedir("2026-07-28"), pedir(method="tools/list"),
             pedir(id=None), pedir(id=True), pedir(params={}), pedir(params=None), pedir(jsonrpc="1.0")):
    assert saludo.respuesta(raro, "n", "i") is None, raro  # esos los contesta entera la librería

import anyio  # noqa: E402
import mcp_types  # noqa: E402
from mcp.shared.message import SessionMessage  # noqa: E402

import mcp_server  # noqa: E402


async def libreria(linea: bytes) -> dict:
    servidor = mcp_server.mcp._lowlevel_server
    entra, entrada = anyio.create_memory_object_stream(1)
    salida, sale = anyio.create_memory_object_stream(1)
    async with anyio.create_task_group() as tareas:
        tareas.start_soon(servidor.run, entrada, salida, servidor.create_initialization_options())
        await entra.send(SessionMessage(mcp_types.jsonrpc_message_adapter.validate_json(linea, by_name=False)))
        contestado = await sale.receive()
        entra.close()
    return json.loads(contestado.message.model_dump_json(by_alias=True, exclude_unset=True))


for version in saludo.VERSIONES:
    rapida = saludo.respuesta(pedir(version), mcp_server.NOMBRE, mcp_server.INSTRUCCIONES)
    assert rapida == anyio.run(libreria, pedir(version)), version  # si la librería cambia, esto lo dice

# El servidor de verdad, como lo arranca Claude: saluda antes de cargar, y después sigue él (sin saludar dos veces)
proc = subprocess.Popen([sys.executable, *conexion_mcp.SEGURO, str(rutas.RAIZ / "mcp_server.py")],
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=tmp)
t0 = time.perf_counter()
# Con la marca de UTF-8 delante (clientes .NET) y un nombre que no está en UTF-8: la librería lee lo mismo que el saludo
proc.stdin.write(b"\xef\xbb\xbf" + pedir().replace(b'"x"', b'"Ram\xf3n"'))
proc.stdin.write(b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
                 b'{"jsonrpc":"2.0","id":8,"method":"tools/list"}\n')
proc.stdin.flush()
primero, t1 = json.loads(proc.stdout.readline()), time.perf_counter() - t0
segundo, t2 = json.loads(proc.stdout.readline()), time.perf_counter() - t0
proc.stdin.close()
assert proc.stdout.read() == b"" and proc.wait(60) == 0  # al irse Claude, termina solo
assert primero == saludo.respuesta(pedir(), mcp_server.NOMBRE, mcp_server.INSTRUCCIONES)
assert segundo["id"] == 8 and len(segundo["result"]["tools"]) == len(mcp_server.herramientas.TODAS)
assert t1 < t2 / 2, (t1, t2)
print(f"Servidor MCP: saluda en {t1:.1f} s (todo cargado en {t2:.1f} s), igual que la librería.")
