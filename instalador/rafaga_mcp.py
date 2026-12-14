"""Abre el servidor MCP en la versión de Microsoft Store. instalador/msix.py lo pone entre las librerías del Python del
paquete, porque Claude lo arranca como «rafaga-mcp.exe -P -m rafaga_mcp»: la carpeta de la app cambia de nombre con cada
versión y así no hace falta saberla (ver motor/conexion_mcp.py). No cambia la carpeta de trabajo: mcp_server.py
necesita la de Claude."""
import runpy
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[4]  # <app>\python\tools\Lib\site-packages\rafaga_mcp.py

if __name__ == "__main__":
    sys.path.insert(0, str(APP))
    runpy.run_path(str(APP / "mcp_server.py"), run_name="__main__")
