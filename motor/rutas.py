"""Dónde guarda Ráfaga Studio lo que es tuyo y lo que es solo de este PC. Todos los módulos lo toman de aquí.

En la versión del instalador y en la copia de git, todo va en la carpeta «datos» de la app, como siempre. En la de
Microsoft Store (la reconoce el archivo tienda.json que pone instalador/msix.py) esa carpeta es de solo lectura, y lo
que una app de la tienda escribe en AppData se borra al desinstalarla. Por eso ahí hay dos sitios:
- DATOS, en Documentos\\Ráfaga Studio: tus proyectos, series, diseños, conversaciones, marca y memoria. Nunca se borran
  solos, tampoco al desinstalar.
- PRIVADO, en AppData\\Local: tus claves cifradas, los ajustes, los contadores del día y los modelos descargados. Son de
  este PC (las claves solo las abre tu cuenta de Windows), no se suben a OneDrive con tus documentos y se van al
  desinstalar."""
import ctypes
import os
import uuid
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TIENDA = (RAIZ / "tienda.json").is_file()


def _carpeta_de_windows(guid: str, si_no: Path) -> Path:
    """Una carpeta conocida de Windows (Documentos puede estar en OneDrive o en otro disco: no basta con el perfil)."""
    texto = ctypes.c_wchar_p()
    try:
        ok = ctypes.windll.shell32.SHGetKnownFolderPath(
            (ctypes.c_ubyte * 16)(*uuid.UUID(guid).bytes_le), 0, None, ctypes.byref(texto)) == 0
        ruta = texto.value if ok else None
        ctypes.windll.ole32.CoTaskMemFree(texto)
    except (AttributeError, OSError):  # no es Windows
        ruta = None
    return Path(ruta) if ruta else si_no


def _en_red(ruta: Path) -> bool:
    """Si está en otro PC: \\\\servidor\\…, o una unidad de red con letra (H:)."""
    try:
        return str(ruta).startswith("\\\\") or ctypes.windll.kernel32.GetDriveTypeW(ruta.anchor) == 4
    except AttributeError:  # no es Windows
        return False


def carpetas(tienda: bool) -> tuple[Path, Path]:
    """(DATOS, PRIVADO) de la versión de la tienda o de las demás."""
    if not tienda:
        return RAIZ / "datos", RAIZ / "datos"
    documentos = _carpeta_de_windows("FDD39AD0-238F-46AF-ADB4-6C85480369C7", Path.home() / "Documents")
    if _en_red(documentos):  # en un servidor (empresas, escuelas): la app rechaza las rutas de red
        documentos = Path.home()
    local = _carpeta_de_windows("F1B32785-6FBA-4FCF-9D55-7B8E7F157091",
                                Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"))
    return documentos / "Ráfaga Studio", local / "Ráfaga Studio"


DATOS, PRIVADO = carpetas(TIENDA)


def familia() -> str | None:
    """El nombre con el que Windows conoce a este proceso si corre como app de la tienda (sus permisos de cámara y
    micrófono van a ese nombre), o None en las demás versiones."""
    texto, largo = ctypes.create_unicode_buffer(256), ctypes.c_uint32(256)
    try:
        ok = ctypes.windll.kernel32.GetCurrentPackageFamilyName(ctypes.byref(largo), texto) == 0
    except (AttributeError, OSError):  # no es Windows
        return None
    return texto.value if ok else None


def es_de_la_app(ruta) -> bool:
    """Si una ruta (ya resuelta) es del programa y no tuya: sus ejemplos, iconos y código."""
    raiz, ruta = RAIZ.resolve(), Path(ruta)
    return ruta.is_relative_to(raiz) and not ruta.is_relative_to(DATOS.resolve())
