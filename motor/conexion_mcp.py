"""Gestiona la conexión MCP: registra Ráfaga Studio en Claude Code y Claude Desktop, y comprueba que responde."""
import json
import os
import subprocess
import sys
from pathlib import Path

from . import rutas
from .idioma import t

RAIZ = rutas.RAIZ
NOMBRE = "rafaga-studio"
PYTHON = str(Path(sys.executable).with_name("python.exe"))  # pythonw no sirve para stdio
# -s -E: un PYTHONPATH, un PYTHONHOME o las librerías de la cuenta de Windows no se meten en el servidor (Claude lo
# arranca con su propio entorno). -E también ignora PYTHONIOENCODING: -X utf8 hace lo mismo. Nunca -I: quitaría la
# carpeta de la app de sys.path y no encontraría «motor».
SEGURO = ["-s", "-E", "-X", "utf8"]
SERVIDOR = {
    "type": "stdio",
    "command": PYTHON,
    "args": [*SEGURO, str(RAIZ / "mcp_server.py")],
    "env": {"HF_HUB_DISABLE_SYMLINKS_WARNING": "1"},
}
# En la versión de Microsoft Store la carpeta de la app cambia de nombre con cada versión y Windows no deja arrancar
# desde fuera lo que hay dentro: se usa su alias (rafaga-mcp.exe, el python.exe del paquete: instalador/msix.py), que
# no cambia. El módulo rafaga_mcp solo abre mcp_server.py; -P: no carga módulos de la carpeta donde lo arranque Claude.
TIENDA = {
    **SERVIDOR,
    "command": str(Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WindowsApps" / "rafaga-mcp.exe"),
    "args": [*SEGURO, "-P", "-m", "rafaga_mcp"],
}
if rutas.TIENDA:
    SERVIDOR = TIENDA



def _config_de_escritorio() -> Path:
    """La configuración de Claude Desktop. Él también es un paquete de Windows: si se instaló así desde cero, la guarda
    en su copia privada de AppData, y esa es la que lee."""
    suya = sorted(Path(os.environ.get("LOCALAPPDATA") or "?").glob(
        "Packages/Claude_*/LocalCache/Roaming/Claude/claude_desktop_config.json"))
    return suya[0] if suya else Path(os.environ.get("APPDATA", "")) / "Claude" / "claude_desktop_config.json"


CLIENTES = {"Claude Code": Path.home() / ".claude.json", "Claude Desktop (chat)": _config_de_escritorio()}


def _leer(archivo: Path) -> dict:
    try:
        datos = json.loads(archivo.read_text(encoding="utf-8-sig"))  # -sig: acepta archivos guardados con BOM
    except FileNotFoundError:
        return {}
    # Formato inesperado: mejor no tocarla que machacar la config del usuario.
    if not isinstance(datos, dict) or not isinstance(datos.get("mcpServers") or {}, dict):
        raise ValueError(t("La configuración de Claude tiene un formato inesperado: {archivo}", archivo=archivo))
    return datos


def _escribir(archivo: Path, datos: dict) -> None:
    texto = json.dumps(datos, indent=2, ensure_ascii=False)
    if rutas.TIENDA and any(archivo.is_relative_to(os.environ.get(v) or "?") for v in ("APPDATA", "LOCALAPPDATA")):
        # Lo que una app de la tienda crea en AppData va a una copia suya que Claude no ve; lo que ya existe, en cambio,
        # se cambia de verdad. Así que aquí se escribe dentro del archivo de Claude, sin uno temporal al lado
        try:
            with open(archivo, "r+b") as f:
                nuevo, antes = texto.encode("utf-8"), f.seek(0, os.SEEK_END)
                f.seek(0)
                f.write(nuevo.ljust(antes))  # con espacios hasta el final: un corte aquí no lo deja a medias
                f.flush()
                f.truncate(len(nuevo))
        except FileNotFoundError:
            raise ValueError(t("Claude Desktop todavía no tiene su archivo de configuración. Ábrelo, entra en "
                               "Configuración → Desarrollador → Editar configuración y vuelve a pulsar "
                               "«Conectar».")) from None
        return
    archivo.parent.mkdir(parents=True, exist_ok=True)
    temporal = archivo.with_name(archivo.name + ".tmp-rafaga")  # atómico: nunca deja la config de Claude a medias
    temporal.write_text(texto, encoding="utf-8")
    os.replace(temporal, archivo)
    # Sin copias: la config de Claude lleva los tokens de otros servidores MCP, y una copia en claro los guardaría
    # aunque el usuario los quite. Se borra la que dejaban las versiones anteriores.
    archivo.with_name(archivo.name + ".bak-rafaga").unlink(missing_ok=True)


def estado() -> dict[str, bool]:
    resultado = {}
    for cliente, archivo in CLIENTES.items():
        try:  # una config de Claude ilegible cuenta como «sin conectar»; no debe impedir abrir la app
            resultado[cliente] = NOMBRE in (_leer(archivo).get("mcpServers") or {})
        except Exception:  # cualquier fallo al leerla (incluso JSON absurdo): «sin conectar», nunca tumba la app
            resultado[cliente] = False
    return resultado


def conectar(cliente: str) -> None:
    archivo = CLIENTES[cliente]
    datos = _leer(archivo)
    servidor = SERVIDOR if cliente == "Claude Code" else {k: v for k, v in SERVIDOR.items() if k != "type"}
    datos["mcpServers"] = {**(datos.get("mcpServers") or {}), NOMBRE: servidor}
    _escribir(archivo, datos)


def _es_de_esta(servidor) -> bool:
    """Si un registro arranca esta copia de la app, y no otra (la de Microsoft Store, la instalada o la de git)."""
    if not isinstance(servidor, dict):
        return False
    args = servidor.get("args") if isinstance(servidor.get("args"), list) else []
    return any(os.path.normcase(str(x)).startswith(os.path.normcase(str(RAIZ) + os.sep))
               for x in (servidor.get("command"), *args))


def desconectar(cliente: str, solo_esta: bool = False) -> None:
    archivo = CLIENTES[cliente]
    datos = _leer(archivo)
    # También el ámbito local de cada proyecto de Claude Code (~/.claude.json → projects), que gana al de usuario:
    # así «Desconectar» y «Conectar» arreglan un registro cambiado ahí (Ráfaga Guardia lo revisa)
    proyectos = datos.get("projects") if isinstance(datos.get("projects"), dict) else {}
    registros = [datos.get("mcpServers") or {},
                 *(p.get("mcpServers") for p in proyectos.values() if isinstance(p, dict))]
    if [r.pop(NOMBRE) for r in registros if isinstance(r, dict) and NOMBRE in r
            and (not solo_esta or _es_de_esta(r[NOMBRE]))]:
        _escribir(archivo, datos)


def desconectar_todo() -> None:
    """Al desinstalar (rafaga.iss): ningún Claude sigue arrancando el python.exe de una carpeta que ya no es de la app.
    Lo que apunta a otra copia (la de Microsoft Store, si te pasaste a ella) se queda."""
    for cliente in CLIENTES:
        try:
            desconectar(cliente, solo_esta=True)
        except Exception:  # una config ilegible no impide limpiar la otra
            pass


def probar() -> list[str]:
    """Arranca el servidor como lo haría Claude y devuelve los nombres de sus herramientas."""
    proc = subprocess.Popen([SERVIDOR["command"], *SERVIDOR["args"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, encoding="utf-8", env={**os.environ, **SERVIDOR["env"]},
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        def enviar(m):
            proc.stdin.write(json.dumps(m) + "\n")
            proc.stdin.flush()
        enviar({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "rafaga", "version": "1"}}})
        json.loads(proc.stdout.readline())
        enviar({"jsonrpc": "2.0", "method": "notifications/initialized"})
        enviar({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        return [t["name"] for t in json.loads(proc.stdout.readline())["result"]["tools"]]
    finally:
        proc.kill()


def comando_manual() -> str:
    """Para otros clientes MCP (Cursor, Windsurf…): el comando que deben ejecutar."""
    return " ".join(f'"{a}"' for a in (SERVIDOR["command"], *SERVIDOR["args"]))
