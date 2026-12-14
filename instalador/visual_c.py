"""Deja en dist/visual-c las librerías de Visual C++ de Microsoft que piden PyTorch, Whisper y la Cabina, y que Windows
no siempre trae (dos de ellas no las trae ninguna librería). Van al lado de python.exe, donde las encuentra cualquiera.
Son las de este PC: firmadas por Microsoft y todas de la misma versión.

rafaga.iss lo ejecuta al compilar, e instalador/msix.py usa la misma lista. A mano:
    .venv\\Scripts\\python.exe -s -E instalador\\visual_c.py"""
import os
import re
import shutil
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SISTEMA = Path(os.environ["SystemRoot"]) / "System32"
VISUAL_C = ("concrt140", "msvcp140", "msvcp140_1", "msvcp140_2", "msvcp140_atomic_wait", "vcomp140", "vcruntime140",
            "vcruntime140_1", "vcruntime140_threads")
# Sin PSModulePath: lanzado desde PowerShell 7, el de Windows cogería los módulos de la 7, que no puede cargar
ENTORNO = {k: v for k, v in os.environ.items() if k != "PSMODULEPATH"}


def pedidas(site: Path) -> dict[str, str]:
    """Las que nombra algún binario de las librerías y no están en su misma carpeta: {nombre: quién la pide}."""
    quien = {}
    for p in site.rglob("*"):
        if p.suffix.lower() in (".dll", ".pyd"):
            for n in set(re.findall(rb"(?i)\b(?:msvcp|vcruntime|concrt|vcomp|vcamp)140(?:_\w+)?(?=\.dll\0)",
                                    p.read_bytes())):
                nombre = n.decode().lower()
                if not (p.parent / f"{nombre}.dll").is_file():
                    quien.setdefault(nombre, str(p.relative_to(site)))
    return quien


def copiar(destino: Path) -> None:
    destino.mkdir(parents=True, exist_ok=True)
    for n in VISUAL_C:
        shutil.copy2(SISTEMA / f"{n}.dll", destino / f"{n}.dll")
    ver = ("Get-ChildItem $env:CARPETA -Filter *140*.dll | ForEach-Object { "
           "$f = Get-AuthenticodeSignature $_.FullName; "
           "\"$($_.BaseName)|$($f.Status)|$($f.SignerCertificate.Subject)|$($_.VersionInfo.FileVersionRaw)\" }")
    r = subprocess.run([SISTEMA / "WindowsPowerShell" / "v1.0" / "powershell.exe", "-NoProfile", "-Command", ver],
                       capture_output=True, text=True, env={**ENTORNO, "CARPETA": str(destino)})
    datos = {x[0].lower(): x[1:] for x in (linea.split("|") for linea in r.stdout.splitlines()) if len(x) == 4}
    mal = [n for n in VISUAL_C if n not in datos or datos[n][0] != "Valid"
           or "O=Microsoft Corporation" not in datos[n][1]]
    if mal or len({datos[n][2] for n in VISUAL_C}) != 1:
        raise SystemExit("Visual C++: sin la firma de Microsoft o de versiones distintas: "
                         f"{mal or datos} {r.stderr[-400:]}")


if __name__ == "__main__":
    if faltan := {n: q for n, q in pedidas(RAIZ / ".venv" / "Lib" / "site-packages").items() if n not in VISUAL_C}:
        raise SystemExit(f"Visual C++: alguna librería pide una que no está en la lista: {faltan}")
    carpeta = RAIZ / "dist" / "visual-c"
    shutil.rmtree(carpeta, ignore_errors=True)
    copiar(carpeta)
    print(f"dist/visual-c: {len(VISUAL_C)} librerías")
