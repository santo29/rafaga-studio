"""Asistente de voz del Director: escucha SOLO mientras lo activas (botón del micro o Ctrl+Espacio) y se para solo
cuando terminas de hablar. Entiende con Whisper en este PC (gratis; tu voz no sale de aquí, aunque tengas Groq u
OpenAI conectados) y contesta con las voces gratis de Edge. Sin ElevenLabs ni servicios de pago."""
import math
import os
import re
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from . import desde_prompt, ia
from .idioma import actual, t

SR = 16000  # lo que usa Whisper
BLOQUE = 0.05  # segundos por trozo del micrófono
SILENCIO = 1.2  # callado este rato después de hablar: terminó la frase
MAXIMO = 30  # nadie dicta un pedido más largo: se para igual
SIN_VOZ = 8  # si en este rato no dijo nada, se deja de escuchar
# Silenciado o bloqueado en Windows, el micro da ceros. Se avisa a los SIN_VOZ s, cuando si no se diría «No te escuché»:
# algunos micros vivos también dan silencio digital mientras nadie habla, y avisar antes sería una falsa alarma
MUDO, SIN_SONIDO = 1e-4, SIN_VOZ
CARPETA = Path(tempfile.gettempdir()) / "rafaga-voz"


def _con_voz(niveles: list[float]) -> list[int]:
    """Los trozos que suenan a voz. El umbral sale del ruido de la sala (los momentos más callados), así funciona
    igual con ventilador que sin él. El mínimo es bajo: una voz que llega bajita al micro de un portátil (-30 dBFS de
    pico, trozos de hasta 0.011, medido con voz de Edge) con el 0.012 de antes nunca se oía, ni un «sí» corto."""
    # y con tu voz: el ruido de la sala que queda 15 dB por debajo de ti no cuenta como voz (si no, no paraba hasta los
    # 30 s); p90 y no el máximo, para que un clic suelto no lo suba
    umbral = max(0.003, 2.5 * float(np.percentile(niveles, 10)), 0.15 * float(np.percentile(niveles, 90)))
    return [i for i, v in enumerate(niveles) if v > umbral]


def hubo_voz(niveles: list[float]) -> bool:
    # 0.15 s de voz: un «sí» corto suena unos 0.25 s, y un clic de teclado solo 0.05
    return len(niveles) * BLOQUE >= 0.5 and len(_con_voz(niveles)) * BLOQUE >= 0.15


def hay_que_parar(niveles: list[float]) -> bool:
    """Con el volumen de cada trozo: ¿ya terminó de hablar?"""
    segundos = len(niveles) * BLOQUE
    if segundos >= MAXIMO:
        return True
    if segundos < 0.5:
        return False
    if not hubo_voz(niveles):  # todavía nada que parezca voz
        return segundos >= SIN_VOZ
    return (len(niveles) - 1 - _con_voz(niveles)[-1]) * BLOQUE >= SILENCIO


def escuchar(detener: threading.Event, nivel=lambda v: None, dispositivo=None, micro=lambda nombre: None) -> np.ndarray:
    """Graba el micrófono hasta que terminas de hablar (o hasta `detener`). nivel(0..1) es el volumen, para la luz.
    Si no se oyó ninguna voz, devuelve audio vacío: Whisper se inventa frases con el silencio. Si no llega ningún
    sonido (micro silenciado o bloqueado en Windows: el audio llega en ceros), lo dice en vez de esperar callado.
    micro(nombre) dice con cuál escucha cuando no es el de Windows por defecto (ese estaba silenciado)."""
    sd = portaudio()
    if dispositivo is None:  # Windows dice al momento cuál está silenciado: no hace falta esperar 8 s de ceros
        dispositivo, nombre = elegir_micro()
        if dispositivo is not None:
            micro(nombre)
    trozos, niveles, tamano = [], [], int(SR * BLOQUE)
    with micro_abierto():
        try:
            flujo = sd.InputStream(samplerate=SR, channels=1, dtype="float32", blocksize=tamano, device=dispositivo)
        except (sd.PortAudioError, ValueError) as e:  # sin micrófono o desactivado: que se entienda, no «device -1»
            raise RuntimeError(t("No encuentro un micrófono que funcione: conéctalo o actívalo en Windows ({error}).",
                                 error=e)) from e
        with flujo:
            _grabar(flujo, detener, nivel, tamano, trozos, niveles)
    return np.concatenate(trozos) if trozos and hubo_voz(niveles) else np.zeros(0, np.float32)


def _grabar(flujo, detener, nivel, tamano, trozos, niveles):
    while not detener.is_set():
        datos, _ = flujo.read(tamano)
        trozos.append(datos[:, 0].copy())
        niveles.append(float(np.sqrt(np.mean(np.square(datos)))))
        nivel(min(float(np.sqrt(niveles[-1])) * 2.5, 1.0))  # con raíz, la luz late también con un micro bajo
        if len(niveles) * BLOQUE >= SIN_SONIDO and max(niveles) < MUDO:
            raise MicroSilenciado(SILENCIADO())
        if hay_que_parar(niveles):
            break


# Micrófonos de PortAudio abiertos ahora (la voz o una toma de la cabina): con alguno abierto no se rehace su lista
_EN_USO, _CANDADO = [0], threading.Lock()


@contextmanager
def micro_abierto():
    """Mientras dura, nadie rehace la lista de micrófonos de PortAudio (cerraría lo que se está grabando)."""
    with _CANDADO:
        _EN_USO[0] += 1
    try:
        yield
    finally:
        with _CANDADO:
            _EN_USO[0] -= 1


def _rehacer_lista() -> bool:
    """PortAudio lee los micrófonos una sola vez, al abrir la app: unos audífonos encendidos después no están en su
    lista. Rehacerla cierra todo lo que grabe, así que no se hace si hay algo abierto."""
    sd = portaudio()
    with _CANDADO:
        if _EN_USO[0]:
            return False
        sd._terminate()  # ponytail: API privada de sounddevice (0.5.6); si cambia, la prueba de la voz lo dice
        sd._initialize()
        return True


_VISTOS = [None]  # los micrófonos activos de Windows la última vez que se rehízo la lista (None: aún no se sabe)


def portaudio():
    """sounddevice. La primera vez, PortAudio lee su lista en ese momento: se apuntan los micrófonos que Windows tiene
    entonces, para no rehacerla sin falta en el primer «Hablar» (mientras se rehace, lo que dices se pierde)."""
    nuevo = "sounddevice" not in sys.modules
    import sounddevice as sd
    if nuevo and _VISTOS[0] is None and (lista := micros_windows()):
        _VISTOS[0] = sorted(m[0] for m in lista)
    return sd


def al_dia(lista: list | None = None) -> None:
    """Rehace la lista de PortAudio si Windows tiene otros micrófonos que cuando se rehízo, o si aún no se sabe:
    PortAudio la lee al abrir la app y, con uno conectado o desenchufado después, sus números apuntan a otro aparato
    (un micrófono desenchufado se grababa con el del portátil, sin aviso). Con algo grabando, se queda como está."""
    lista = micros_windows() if lista is None else lista
    if not lista:
        return
    nombres = sorted(m[0] for m in lista)
    if nombres != _VISTOS[0] and _rehacer_lista():
        _VISTOS[0] = nombres


def _coincide(corto: str, nombre: str) -> bool:
    """Si el nombre de PortAudio es el de ese micrófono: MME corta los nombres a 31 letras."""
    return bool(corto) and nombre.startswith(corto) and len(corto) >= min(len(nombre), 31)


def _indice(nombre: str, cual: int = 0) -> int | None:
    """El micrófono de PortAudio con ese nombre; cual: cuál de los que se llaman igual (dos micrófonos iguales)."""
    sd = portaudio()
    api = sd.default.hostapi
    iguales = [i for i, d in enumerate(sd.query_devices())
               if d["max_input_channels"] > 0 and d["hostapi"] == api and _coincide(d["name"], nombre)]
    return iguales[cual] if 0 <= cual < len(iguales) else None


def indice_micro(nombre: str, cual: int = 0) -> int | None:
    """Dónde está ese micrófono en la lista de PortAudio (si se conectó con la app abierta, la rehace). None: no está."""
    indice = _indice(nombre, cual)
    if indice is None and _rehacer_lista():
        indice = _indice(nombre, cual)
    return indice


# Entradas que graban el sonido del propio PC, no una voz: con el micrófono de Windows silenciado, escuchar por ellas
# metía en el chat lo que sonara en el PC (una llamada, un video). Por su nombre y por su tipo en Windows
_NO_ES_MICRO = re.compile(r"stereo ?mix|mezcla est[eé]reo|mixage st[eé]r[eé]o|mixagem est[eé]reo|what u hear|wave out|"
                          r"loopback|cable output|voicemeeter|vb-audio|steam streaming", re.I)
_FORMAS_NO_MICRO = {1, 3, 7, 8, 9}  # altavoces, auriculares sin micro y salidas digitales (EndpointFormFactor)
_FORMAS_MICRO = {4, 5, 6}  # micrófono, audífonos con micro, auricular de teléfono
# La línea (2) va detrás de esos, pero vale: muchas interfaces USB de grabar voz salen en Windows como «Line (…)»


def _forma(m) -> int | None:
    return m[3] if len(m) > 3 else None


def _de_windows(nombre: str) -> tuple[int | None, str]:
    """El micrófono de Windows por defecto. PortAudio lee el suyo al abrir la app: si Windows cambió de micrófono
    después (unos audífonos que se conectan), se abre por su nombre; si PortAudio no lo tiene, el suyo, como antes."""
    sd = portaudio()
    lista, i = sd.query_devices(), sd.default.device[0]
    suyo = lista[i]["name"] if isinstance(i, int) and 0 <= i < len(lista) else ""
    if _coincide(suyo, nombre):
        return None, nombre
    return indice_micro(nombre), nombre


def elegir_micro() -> tuple[int | None, str | None]:
    """Con qué micrófono escuchar, sin abrir ninguno: el de Windows por defecto; si está silenciado, el que Windows usa
    para llamadas u otro activo que no lo esté (en el PC del dueño: el del portátil silenciado y unos audífonos
    Bluetooth encendidos). (índice de sounddevice, nombre); índice None = el de por defecto. Si todos están
    silenciados, MicroSilenciado. Si Windows no lo dice o no tiene ninguno, (None, None): decide PortAudio, como antes."""
    lista = micros_windows()
    if not lista:
        return None, None
    al_dia(lista)
    vivos = [m for m in lista if not m[1]]
    defecto = next((m for m in vivos if "consola" in m[2]), None)
    if defecto:
        return _de_windows(defecto[0])
    # Otro que grabe una voz (nunca el sonido del PC): primero el de llamadas, luego los de tipo micrófono y al final
    # una línea (una interfaz de audio)
    vivos = sorted((m for m in vivos if not _NO_ES_MICRO.search(m[0]) and _forma(m) not in _FORMAS_NO_MICRO),
                   key=lambda m: ("comunicaciones" not in m[2], _forma(m) not in _FORMAS_MICRO, _forma(m) == 2))
    for rehacer in (False, True):
        if rehacer and not (vivos and _rehacer_lista()):
            break
        for m in vivos:
            indice = _indice(m[0])
            if indice is not None:
                return indice, m[0]
    raise MicroSilenciado(SILENCIADO())


class MicroSilenciado(RuntimeError):
    """El micrófono de Windows está silenciado o bloqueado: la ventana ofrece abrir los ajustes de sonido."""


def SILENCIADO() -> str:  # noqa: N802 (una función y no una constante: el texto sale en el idioma de ese momento)
    return t("No me llega sonido del micrófono: está silenciado o bloqueado en Windows. Actívalo (tecla del micrófono "
             "del portátil, o Configuración › Sonido › Entrada y Privacidad › Micrófono) y pulsa «Hablar» otra vez.")


def micros_windows() -> list[tuple[str, bool, set[str], int | None]] | None:
    """Los micrófonos activos de Windows (Core Audio, solo lectura: no graba ni cambia nada): (nombre, silenciado, para
    qué es el de por defecto: «consola», «multimedia», «comunicaciones», y su tipo: EndpointFormFactor, 4 micrófono,
    5 audífonos, 2 línea…; None si no lo dice). None si no se puede saber (otro sistema o un fallo): entonces decide
    lo que llega del micrófono, como antes."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import POINTER, byref, c_int, c_uint, c_void_p, wintypes

    class Guid(ctypes.Structure):
        _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

    class Clave(ctypes.Structure):  # PROPERTYKEY
        _fields_ = [("fmtid", Guid), ("pid", wintypes.DWORD)]

    class Valor(ctypes.Structure):  # PROPVARIANT (el nombre llega como texto; el tipo, como número: VT_UI4)
        _fields_ = [("vt", wintypes.USHORT), ("r1", wintypes.WORD), ("r2", wintypes.WORD), ("r3", wintypes.WORD),
                    ("texto", c_void_p), ("resto", c_void_p)]

    def guid(texto):
        g = Guid()
        ctypes.oledll.ole32.CLSIDFromString(ctypes.c_wchar_p("{" + texto + "}"), byref(g))
        return g

    def metodo(objeto, indice, *tipos):  # el método `indice` de la tabla virtual del objeto COM
        tabla = ctypes.cast(objeto, POINTER(POINTER(c_void_p))).contents
        return ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, *tipos)(tabla[indice])

    ole32, libre, objetos = ctypes.oledll.ole32, ctypes.windll.ole32, []  # libre: las que no devuelven HRESULT

    def nuevo():
        objetos.append(c_void_p())
        return objetos[-1]

    def ident(dispositivo):
        texto = c_void_p()
        metodo(dispositivo, 5, POINTER(c_void_p))(dispositivo, byref(texto))  # IMMDevice::GetId
        try:
            return ctypes.wstring_at(texto.value)
        finally:
            libre.CoTaskMemFree(texto)

    try:
        ole32.CoInitialize(None)  # en el hilo que escucha COM aún no está iniciado
        iniciado = True
    except OSError:  # el hilo ya lo tiene, de otro modo: sirve igual
        iniciado = False
    try:
        enumerador = nuevo()
        ole32.CoCreateInstance(byref(guid("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 23,
                               byref(guid("A95664D2-9614-4F35-A746-DE8DB63617E6")), byref(enumerador))
        roles = {}
        for rol, uso in enumerate(("consola", "multimedia", "comunicaciones")):
            dispositivo = nuevo()
            try:  # IMMDeviceEnumerator::GetDefaultAudioEndpoint(captura, rol)
                metodo(enumerador, 4, c_int, c_int, POINTER(c_void_p))(enumerador, 1, rol, byref(dispositivo))
            except OSError:  # ninguno para ese uso
                continue
            roles.setdefault(ident(dispositivo), set()).add(uso)
        coleccion, cuantos, lista = nuevo(), c_uint(), []
        metodo(enumerador, 3, c_int, wintypes.DWORD, POINTER(c_void_p))(enumerador, 1, 1, byref(coleccion))  # activos
        metodo(coleccion, 3, POINTER(c_uint))(coleccion, byref(cuantos))
        for i in range(cuantos.value):
            dispositivo, propiedades, volumen, mudo, valor = nuevo(), nuevo(), nuevo(), wintypes.BOOL(), Valor()
            metodo(coleccion, 4, c_uint, POINTER(c_void_p))(coleccion, i, byref(dispositivo))
            metodo(dispositivo, 4, wintypes.DWORD, POINTER(c_void_p))(dispositivo, 0, byref(propiedades))  # leer
            metodo(propiedades, 5, POINTER(Clave), POINTER(Valor))(  # PKEY_Device_FriendlyName
                propiedades, byref(Clave(guid("A45C254E-DF1C-4EFD-8020-67D146A850E0"), 14)), byref(valor))
            try:
                nombre = ctypes.wstring_at(valor.texto) if valor.texto else ""
            finally:
                libre.PropVariantClear(byref(valor))
            forma = Valor()
            try:  # PKEY_AudioEndpoint_FormFactor
                metodo(propiedades, 5, POINTER(Clave), POINTER(Valor))(
                    propiedades, byref(Clave(guid("1DA5D803-D492-4EDD-8C23-E0C0FFEE7F0E"), 0)), byref(forma))
                tipo = (forma.texto or 0) & 0xFFFFFFFF if forma.vt == 19 else None
            except OSError:
                tipo = None
            finally:
                libre.PropVariantClear(byref(forma))
            metodo(dispositivo, 3, POINTER(Guid), wintypes.DWORD, c_void_p, POINTER(c_void_p))(
                dispositivo, byref(guid("5CDF2C82-841E-4546-9722-0CF74078229A")), 23, None, byref(volumen))
            metodo(volumen, 15, POINTER(wintypes.BOOL))(volumen, byref(mudo))  # IAudioEndpointVolume::GetMute
            lista.append((nombre, bool(mudo.value), roles.get(ident(dispositivo), set()), tipo))
        return lista
    except (OSError, ValueError):  # Core Audio que no responde: no se sabe
        return None
    finally:
        for objeto in reversed(objetos):
            if objeto:
                ctypes.WINFUNCTYPE(ctypes.c_ulong, c_void_p)(
                    ctypes.cast(objeto, POINTER(POINTER(c_void_p))).contents[2])(objeto)  # Release
        if iniciado:
            libre.CoUninitialize()


def preparar():
    """Va cargando Whisper mientras hablas (no toca el micrófono): al terminar de hablar ya está listo, y si es la
    primera vez, la descarga empieza antes. En un portátil de 4 hilos, cargarlo cuesta ~4 s de los ~17 s de la primera
    orden; transcribir, ~8 s."""
    threading.Thread(target=ia.whisper, daemon=True).start()


def entender(audio: np.ndarray) -> str:
    """Lo que dijo, en texto («» si no se entendió nada). Siempre en este PC."""
    if len(audio) < SR * 0.3:
        return ""
    import soundfile as sf
    with tempfile.TemporaryDirectory() as d:
        wav = Path(d) / "voz.wav"
        sf.write(str(wav), audio, SR)
        palabras = ia.transcribir(wav, idioma=actual(), en_pc=True)
    return " ".join(p["palabra"] for p in palabras).strip()


# Un sí claro es corto y solo dice que sí: «dale un segundo», «ok, espérate» o «sí, pero ¿cuánto?» no lo son
SI_CLARO = re.compile(r"[\s¡]*(s[ií]|claro|dale|hazlo|adelante|acepto|yes|sim|oui)"
                      r"([\s,]+(s[ií]|claro|dale|hazlo|adelante|por favor))*[\s.!,]*")
SI = {"si", "sí", "claro", "dale", "hazlo", "vale", "ok", "okay", "adelante", "acepto", "yes", "yeah", "sure", "sim",
      "oui"}
NO = {"no", "nop", "nope", "cancela", "cancelar", "para", "espera", "espérate", "esperate", "aguanta", "momento",
      "déjame", "dejame", "pensar", "pensarlo", "nunca", "non", "não", "nao"}


def si_o_no(texto: str) -> bool | None:
    """La respuesta a «¿Lo hago?»: True solo con un sí claro, False con un no (o un «espera») sin ningún sí, y None
    si no está clara. Sin un sí claro no se gasta."""
    texto = str(texto).lower()
    if SI_CLARO.fullmatch(texto):
        return True
    palabras = set(re.findall(r"\w+", texto))
    return False if palabras & NO and not palabras & SI else None


_RUTA = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\|…)(?:[^\n«»\"\\/]*[\\/])+([^\\/\n«»\"]+?\.[A-Za-z0-9]{2,4})"
                   r"(?=[\s«»\".,;:)]|$)")
_DOLARES = re.compile(r"US\$\s?(\d+)[.,](\d\d)|(\d+)[.,](\d\d)\s?\$\s?US")


def para_decir(texto: str) -> str:
    """Lo que se lee en voz alta de una pregunta o respuesta del Director: de una ruta, solo el nombre del archivo
    (se leía «C dos puntos barra Users barra…» entero), y los dólares como se dicen («unos 36 centavos de dólar», no
    «U S dólar cero punto treinta y seis»). En la ventana sigue todo tal cual."""
    def dolares(m):
        usd = int(m[1] or m[3]) + int(m[2] or m[4]) / 100
        if usd < 1:
            return t("{n} centavos de dólar", n=round(usd * 100))
        return t("un dólar") if usd == 1 else t("{n} dólares", n=math.ceil(usd))  # por lo alto, como la ventana
    return _DOLARES.sub(dolares, _RUTA.sub(lambda m: m[1], str(texto)))


def hablar(texto: str) -> Path:
    """La respuesta en voz alta (MP3 con la voz gratis del idioma de la app)."""
    texto = para_decir(texto)
    CARPETA.mkdir(exist_ok=True)
    for viejo in CARPETA.glob("respuesta-*.mp3"):  # las de antes; la que suena ahora puede estar abierta
        try:
            viejo.unlink()
        except OSError:
            pass
    destino = CARPETA / f"respuesta-{time.time_ns()}.mp3"
    # Hasta lo que puede medir una respuesta del Director (director.MAX_RESPUESTA), sin partir palabras
    desde_prompt.narrar(ia.recortar(texto, 2000), desde_prompt.voz_por_defecto(), destino)
    return destino
