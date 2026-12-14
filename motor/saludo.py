"""El saludo del servidor MCP, al instante. Claude corta la conexión si un servidor tarda más de 30 segundos en
contestar, y cargar el estudio entero (con la librería del MCP) llegó a pasar de 40 en un PC ocupado. Aquí se contesta
el primer mensaje («initialize») antes de cargar nada pesado; después el servidor de verdad arranca, recibe ese mismo
mensaje y sigue él. Lo que Claude mande mientras tanto espera en la tubería.

Solo se contesta un saludo normal, de una versión conocida del protocolo: cualquier otra cosa la atiende entera la
librería, como siempre. pruebas/tienda.py comprueba que las dos respuestas son iguales."""
import json
import os
import sys

VERSIONES = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")


def respuesta(linea: bytes, nombre: str, instrucciones: str) -> dict | None:
    """Lo que contestaría la librería a ese «initialize», o None si no es uno normal."""
    try:
        m = json.loads(linea)
        p = m["params"]
        if (m["jsonrpc"] != "2.0" or m["method"] != "initialize" or type(m["id"]) not in (int, str)
                or p["protocolVersion"] not in VERSIONES or not isinstance(p["capabilities"], dict)
                or not all(isinstance(p["clientInfo"][c], str) for c in ("name", "version"))):
            return None
    except (ValueError, KeyError, TypeError):
        return None
    return {"jsonrpc": "2.0", "id": m["id"], "result": {
        "protocolVersion": p["protocolVersion"],
        "capabilities": {"prompts": {"listChanged": False}, "tools": {"listChanged": False},
                         "resources": {"subscribe": False, "listChanged": False}},
        "serverInfo": {"name": nombre, "version": ""}, "instructions": instrucciones}}


def recibir(nombre: str, instrucciones: str) -> tuple[bytes, bool]:
    """Lee el primer mensaje y lo contesta si puede. Devuelve el mensaje y si ya se contestó, para servir()."""
    linea = b""
    while not linea.endswith(b"\n") and (byte := os.read(0, 1)):  # de uno en uno: lo que siga lo lee la librería
        linea += byte
    linea = linea.decode("utf-8-sig", "replace").encode()  # como la lee la librería, y sin la marca de UTF-8 de .NET
    if contestado := respuesta(linea, nombre, instrucciones):
        sys.stdout.buffer.write(json.dumps(contestado).encode() + b"\n")
        sys.stdout.buffer.flush()
    return linea, bool(contestado)


async def servir(mcp, primera: bytes, contestada: bool) -> None:
    """Como mcp.run(), pero con el primer mensaje ya leído; si ya se contestó, su respuesta no se manda otra vez."""
    import anyio
    import mcp_types
    from mcp.server.stdio import stdio_server
    from mcp.shared.message import SessionMessage

    servidor = mcp._lowlevel_server
    async with stdio_server() as (lectura, escritura), anyio.create_task_group() as tareas:
        entra, entrada = anyio.create_memory_object_stream(0)
        salida, sale = anyio.create_memory_object_stream(0)

        async def leer():
            async with entra:
                try:
                    await entra.send(SessionMessage(
                        mcp_types.jsonrpc_message_adapter.validate_json(primera, by_name=False)))
                except ValueError as e:  # no era un mensaje: la librería contesta el error, como con los demás
                    await entra.send(e)
                async for mensaje in lectura:
                    await entra.send(mensaje)

        async def escribir():
            falta, saludo = contestada, json.loads(primera)["id"] if contestada else None
            async with escritura:
                async for mensaje in sale:
                    if falta and not hasattr(mensaje.message, "method") and \
                            getattr(mensaje.message, "id", None) == saludo:
                        falta = False
                    else:
                        await escritura.send(mensaje)

        tareas.start_soon(leer)
        tareas.start_soon(escribir)
        await servidor.run(entrada, salida, servidor.create_initialization_options())
