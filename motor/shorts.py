"""Función mágica: pega el enlace de un video largo y saca los mejores shorts."""
import base64
import json
import re
import shutil
import tempfile
import time
from pathlib import Path
from typing import Callable

from . import claves, guardia, ia, memoria, rutas, seguro, video
from .idioma import actual, IDIOMAS, porcentaje, t, texto_de_error

PROYECTOS = rutas.DATOS / "proyectos"

ESQUEMA = {
    "type": "object",
    "properties": {"clips": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "inicio": {"type": "number"}, "fin": {"type": "number"},
            "titulo": {"type": "string"}, "descripcion": {"type": "string"},
            "hashtags": {"type": "array", "items": {"type": "string"}},
            "puntuacion": {"type": "integer"}, "motivo": {"type": "string"},
        },
        "required": ["inicio", "fin", "titulo", "descripcion", "hashtags", "puntuacion", "motivo"],
        "additionalProperties": False,
    }}},
    "required": ["clips"],
    "additionalProperties": False,
}

INSTRUCCIONES = """Eres editor experto en contenido viral para Shorts, TikTok y Reels.
Recibes la transcripción de un video largo con marcas de tiempo en segundos.
Elige los momentos que funcionarían solos como short: gancho fuerte en los primeros 3 segundos,
una idea completa (no cortes a mitad de frase), emoción, sorpresa, humor o un dato valioso.
Usa los tiempos exactos de la transcripción para inicio y fin. Puntúa cada clip de 0 a 100 según su potencial viral.
Cada clip dura entre el mínimo y el máximo pedidos, empieza al principio de una frase y termina al final de otra, y no
se solapa con otro clip.
Escribe título, descripción y hashtags en el idioma que diga el pedido, aunque el video hable otro."""


def proyectos() -> list[dict]:
    """Los proyectos guardados, del más nuevo al más viejo. Un proyecto.json roto o incompleto se salta."""
    lista = []
    for archivo in sorted(PROYECTOS.glob("*/proyecto.json"), reverse=True):
        try:
            p = json.loads(archivo.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        if isinstance(p, dict) and isinstance(p.get("resultados"), list):
            lista.append(p)
    return lista


def _lineas(palabras: list[dict]) -> str:
    """Agrupa las palabras en frases con su tiempo, para que la IA las lea."""
    lineas, actual = [], []
    for p in palabras:
        actual.append(p)
        if p["palabra"][-1:] in ".?!" or p["fin"] - actual[0]["inicio"] > 12:
            lineas.append(f"[{actual[0]['inicio']:.1f}-{p['fin']:.1f}] " + " ".join(x["palabra"] for x in actual))
            actual = []
    if actual:
        lineas.append(f"[{actual[0]['inicio']:.1f}-{actual[-1]['fin']:.1f}] " + " ".join(x["palabra"] for x in actual))
    return "\n".join(lineas)


def _ajustar(clip: dict, palabras: list[dict], total: float) -> dict:
    """Pega el inicio y el fin al borde de palabra más cercano, para no cortar sílabas."""
    ini = min(palabras, key=lambda p: abs(p["inicio"] - clip["inicio"]))["inicio"]
    fin = min(palabras, key=lambda p: abs(p["fin"] - clip["fin"]))["fin"]
    return {**clip, "inicio": max(ini - 0.15, 0), "fin": min(fin + 0.35, total)}


def _a_medida(clip: dict, dur_min: float, dur_max: float) -> bool:
    return dur_min * 0.8 <= clip["fin"] - clip["inicio"] <= dur_max * 1.2


def _medir(ini: float, fin: float, dur_min: float, dur_max: float, palabras: list[dict], libre: tuple) -> tuple:
    """El tramo alargado o recortado a la duración pedida dentro del hueco libre (sin pisar otro clip): el final se
    mueve al fin de una frase (o de una palabra) si lo hay; si el hueco no da para el mínimo, también el principio."""
    desde, hasta = libre
    ini, fin = max(ini, desde), min(fin, hasta)
    finales = [p["fin"] for p in palabras if p["palabra"][-1:] in ".?!"] or [p["fin"] for p in palabras]

    def corte(lo, hi, cerca):  # el fin de frase entre lo y hi más cercano a «cerca» (+0,3 s: sin comerse la última
        dentro = [f for f in finales if lo <= f <= hi]  # sílaba); si no hay ninguno, «cerca»
        return min(dentro, key=lambda f: abs(f - cerca)) + 0.3 if dentro else cerca
    if fin - ini > dur_max:
        fin = corte(ini + dur_min, ini + dur_max - 0.3, ini + dur_max)
    if fin - ini < dur_min:
        fin = min(hasta, corte(ini + dur_min, ini + dur_max - 0.3, ini + dur_min))
        ini = max(desde, min(ini, fin - dur_min))
    return ini, min(fin, hasta)


def _elegir(clips: list[dict], cantidad: int, dur_min: float, dur_max: float, palabras: list[dict],
            total: float) -> list[dict]:
    """Los mejores clips, alargados o recortados a la duración pedida (ver _medir) y sin pisarse nunca: el que repite
    el mismo momento que uno ya elegido (más de la mitad dentro, tal como lo dio la IA) se salta, y el que solo lo roza
    va en el hueco libre de al lado. La IA los daba de 12,9 s con 20 a 45 pedidos, y seguidos se pisaban medio
    segundo."""
    elegidos, momentos = [], []  # momentos: lo que dio la IA de cada elegido, antes de alargarlo
    for c in sorted(clips, key=lambda c: c["puntuacion"], reverse=True):
        if len(elegidos) == cantidad:
            break
        if any(min(c["fin"], fin) - max(c["inicio"], ini) > 0.5 * (c["fin"] - c["inicio"]) for ini, fin in momentos):
            continue
        libre = (max([o["fin"] for o in elegidos if o["inicio"] <= c["inicio"]] + [0.0]),
                 min([o["inicio"] for o in elegidos if o["inicio"] > c["inicio"]] + [total]))
        ini, fin = _medir(c["inicio"], c["fin"], dur_min, dur_max, palabras, libre)
        # En su hueco tiene que quedar al menos la mitad de su propio momento (el resto ya sale en el short que se
        # alargó hasta aquí: con solo algo, salía uno que empezaba a mitad de lo suyo) y dar para un short; el primero
        # sale siempre (un video más corto que lo pedido). Mejor menos shorts que uno así.
        if min(fin, c["fin"]) - max(ini, c["inicio"]) >= 0.5 * (c["fin"] - c["inicio"]) and \
                (fin - ini >= dur_min * 0.8 or not elegidos):
            elegidos.append({**c, "inicio": ini, "fin": fin})
            momentos.append((c["inicio"], c["fin"]))
    return elegidos


def momentos_visuales(original: Path, total: float, dur_min: float, dur_max: float) -> list[dict]:
    """Para un video sin voz (pasó con Big Buck Bunny: «No se encontró voz»): los tramos con más cambios de escena
    (la detección de escenas de FFmpeg, a 5 fotogramas por segundo y en pequeño para que sea rápida), que empiezan y
    acaban en un corte. La puntuación son los cortes por minuto (más cortes, más acción): solo ordena, no es una nota
    de 0 a 100. Título, descripción y hashtags, después (_textos_sin_voz)."""
    salida = video._leer_ffmpeg("-i", original, "-an", "-vf", "fps=5,scale=160:-2,select='gt(scene,0.3)',showinfo",
                                "-f", "null", "-")
    cortes = sorted({round(float(x), 2) for x in re.findall(r"pts_time:([\d.]+)", salida)})
    # también cada dur_max segundos: un video casi sin cortes da igual varios shorts
    inicios = sorted({0.0, *cortes, *(k * dur_max for k in range(1, int(total // dur_max)))})
    clips = []
    for s in inicios:
        if total - s < min(dur_min, total) * 0.8:
            continue
        fines = [c for c in cortes if s + dur_min <= c <= s + dur_max]
        fin = fines[-1] if fines else min(s + dur_max, total)
        dentro = sum(s < c < fin for c in cortes)
        clips.append({"inicio": s, "fin": fin, "puntuacion": round(60 * dentro / max(fin - s, 1)),
                      "motivo": t("Muchos cambios de escena")})
    return clips


INSTRUCCIONES_SIN_VOZ = """Eres editor experto en contenido viral para Shorts, TikTok y Reels.
Recibes el título de un video sin voz y 3 fotogramas de cada momento elegido para un short, en orden.
Para cada momento, en el mismo orden, escribe: un título corto que diga lo que se ve en ESE momento (distinto en cada
uno y sin copiar el título del video), una descripción de una o dos frases y de 3 a 6 hashtags.
Describe solo lo que se ve en los fotogramas, sin inventar. Escribe todo en el idioma del título del video."""
_TEXTOS = {"titulo": {"type": "string"}, "descripcion": {"type": "string"},
           "hashtags": {"type": "array", "items": {"type": "string"}}}
ESQUEMA_SIN_VOZ = {"type": "object", "properties": {"momentos": {"type": "array", "items": {
    "type": "object", "properties": _TEXTOS, "required": list(_TEXTOS), "additionalProperties": False}}},
    "required": ["momentos"], "additionalProperties": False}
INSTRUCCIONES_TITULO = """Recibes el título de un video sin voz. Escribe una descripción corta (una o dos frases) para
publicar sus shorts, de 3 a 6 hashtags y un tema de 2 a 5 palabras que resuma el video, sin copiar el título; todo
sacado SOLO del título (no se sabe qué se ve en cada momento). Escribe todo en el idioma del título."""
ESQUEMA_TITULO = {"type": "object", "properties": {**{k: _TEXTOS[k] for k in ("descripcion", "hashtags")},
                                                   "tema": {"type": "string"}},
                  "required": ["descripcion", "hashtags", "tema"], "additionalProperties": False}


def _fotogramas(original: Path, clips: list[dict], titulo: str, proveedor: str) -> list[dict]:
    """El pedido para la IA de texto que ve imágenes: el título y 3 fotogramas pequeños (JPEG, 512 px como mucho) de
    cada momento. Claude los quiere como bloque «image»; OpenAI y Gemini (por su API compatible), como «image_url»."""
    contenido = [{"type": "text", "text": f"Título del video: {titulo}"}]
    with tempfile.TemporaryDirectory() as carpeta:
        for n, c in enumerate(clips, 1):
            contenido.append({"type": "text", "text": f"Momento {n}:"})
            for k in (1, 2, 3):  # a 1/4, 1/2 y 3/4 del momento
                foto = Path(carpeta) / f"{n}_{k}.jpg"
                video.ffmpeg("-ss", f"{c['inicio'] + (c['fin'] - c['inicio']) * k / 4:.2f}", "-i", original,
                             "-frames:v", "1", "-vf", "scale=512:512:force_original_aspect_ratio=decrease",
                             "-q:v", "5", foto)
                b64 = base64.b64encode(foto.read_bytes()).decode()
                contenido.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                              "data": b64}} if proveedor == "anthropic" else
                                 {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    return contenido


def _textos_sin_voz(original: Path, clips: list[dict], titulo: str, avisos: list) -> None:
    """Título, descripción y hashtags de cada short de un video sin voz (salían los cinco con el título del video y
    la hora). Con una IA de texto que ve imágenes (Claude, OpenAI o Gemini): de lo que se ve en 3 fotogramas de cada
    momento. Si no: numerados en el orden de la lista (el primero, el de más cortes), como sus archivos
    («Momento 2 de 5: …»), con el tema, la descripción y los hashtags que salen del título."""
    c = claves.para("texto")
    if c and c.get("clave") and c["proveedor"] in ia.VEN_IMAGENES:
        try:
            hechos = ia._pedir(c, f"{INSTRUCCIONES_SIN_VOZ}\n\n{ia.TEXTO_PLANO}",
                               _fotogramas(original, clips, titulo, c["proveedor"]), ESQUEMA_SIN_VOZ)["momentos"]
        except Exception as error:  # noqa: BLE001  sin saldo, sin red…: los shorts salen igual, numerados
            if isinstance(error, ia.SinServicio):  # _texto_con deja apuntar el «no atendió» a quien llama
                ia._no_atendio(c, error, "")
            hechos = []
            avisos.append(t("{ia} no pudo ver los momentos ({causa}): los shorts van numerados.",
                            ia=claves.nombre(c["proveedor"]), causa=texto_de_error(error)))
        if len(hechos) == len(clips) and len({h["titulo"].strip().lower() for h in hechos}) == len(hechos):
            for clip, h in zip(clips, hechos):
                clip.update(titulo=h["titulo"], descripcion=h["descripcion"], hashtags=h["hashtags"])
            return
    try:  # la IA de texto (o la gratis) solo con el título: la misma descripción y hashtags para todos
        datos = ia.texto_json(INSTRUCCIONES_TITULO, f"Título del video: {titulo}", ESQUEMA_TITULO, rapido=True)
    except Exception:  # noqa: BLE001  sin IA que responda: la descripción es el título
        datos = {"descripcion": titulo, "hashtags": [], "tema": ""}
    # El tema, no el título tal cual (salía igual en los cinco); sin IA, su primera frase
    corto = ((datos.get("tema") or "").strip()
             or ia.recortar(re.split(r"(?<=[.!?…])\s+|\s+[|·–—-]\s+", titulo.strip())[0], 60))
    # El número es el de la lista y el de short_0n.mp4 (la lista ya dice dónde empieza cada uno en el video)
    for n, clip in enumerate(clips, 1):
        clip.update(titulo=t("Momento {n} de {total}: {titulo}", n=n, total=len(clips), titulo=corto),
                    descripcion=datos["descripcion"], hashtags=list(datos["hashtags"]))


LIMITE_DESCARGA = 4 * 1024 ** 3  # 4 GB: protege el disco


# Lista de sitios PERMITIDOS (no «todos menos el genérico»): algunos extractores de yt-dlp aceptan cualquier
# dirección (p. ej. Mediasite) y servirían para pedir páginas de la red local. Estos solo aceptan su propio sitio.
SITIOS = re.compile(r"^(Youtube|TikTok|Facebook|Instagram|Vimeo|Twitter|Twitch|Dailymotion|Reddit|Kick|Soundcloud)",
                    re.IGNORECASE)


def _extractores() -> list:
    from yt_dlp.extractor import gen_extractor_classes
    return [ie for ie in gen_extractor_classes() if SITIOS.match(ie.ie_key())]


def _tiene_extractor(url: str) -> bool:
    return any(ie.suitable(url) for ie in _extractores())


def _seguir_enlace_compartido(url: str) -> str:
    """Los enlaces de «Compartir» (fb.watch, facebook.com/share/…, instagram.com/share/…) solo redirigen al video.
    Se siguen aquí, paso a paso y comprobando que cada salto va a un sitio público, porque el extractor genérico de
    yt-dlp (que lo hacía solo) está desactivado: también serviría para pedir páginas de la red local."""
    from urllib.parse import urlsplit
    for _ in range(6):
        if _tiene_extractor(url):
            return url
        siguiente = seguro.redireccion(url)  # http(s) y conexión solo a una IP pública, en CADA salto
        if not siguiente:
            break
        url = siguiente
    if not _tiene_extractor(url):
        raise RuntimeError(t("Ese enlace no es de un sitio de video conocido (YouTube, TikTok, Facebook, Instagram, "
                             "Vimeo…)."))
    if urlsplit(url).scheme not in ("http", "https"):
        raise RuntimeError(t("Ese enlace no lleva a una página web."))
    return url


def descargar(url: str, carpeta: Path, progreso: Callable[[float], None] = lambda f: None) -> tuple[Path, str]:
    import yt_dlp  # aquí y no arriba: tarda en cargar y Claude espera a que el servidor MCP arranque

    def gancho(d):
        if d.get("downloaded_bytes", 0) > LIMITE_DESCARGA:  # tope real: también en streams sin tamaño conocido
            raise yt_dlp.utils.DownloadError(t("el video pasa de 4 GB"))
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if d.get("status") == "downloading" and total:
            progreso(d.get("downloaded_bytes", 0) / total)
    def filtro(info, *, incomplete=False):  # antes de bajar nada: nada de directos ni videos larguísimos
        if info.get("is_live") or (info.get("duration") or 0) > 4 * 3600:
            return t("Solo se aceptan videos grabados de hasta 4 horas (no directos).")
        return None

    opciones = {
        # Solo los sitios de SITIOS (ver arriba): nada que pueda pedir páginas de la red local ni archivos sueltos.
        "allowed_extractors": [re.escape(ie.IE_NAME.lower()) for ie in _extractores()],
        "match_filter": filtro,
        "max_filesize": LIMITE_DESCARGA,
        "progress_hooks": [gancho],
        # SDR primero (YouTube siempre lo da): un HDR (PQ/HLG) pasado a BT.709 sin convertir su curva sale lavado
        "format": "bv*[height<=1080][dynamic_range=SDR]+ba/bv*[height<=1080]+ba/b[height<=1080]/b",
        "merge_output_format": "mp4",
        "outtmpl": str(carpeta / "original.%(ext)s"),
        "ffmpeg_location": video.FFMPEG,
        "noplaylist": True, "quiet": True, "no_warnings": True, "noprogress": True,  # quiet no calla su barra
        # YouTube exige un motor JS (en este PC, Node). Sus scripts vienen del paquete yt-dlp-ejs, que se actualiza
        # junto con yt-dlp (ver app.py), y yt-dlp los compara con sus propias huellas antes de dárselos a Node: nada
        # se baja de GitHub en cada descarga.
        "js_runtimes": {"deno": {}, "node": {}},
    }
    url = _seguir_enlace_compartido(url)
    try:
        with yt_dlp.YoutubeDL(opciones) as ydl:
            info = ydl.extract_info(url, download=True)
    except yt_dlp.utils.DownloadError as e:
        texto = t("No se pudo descargar ese enlace (solo sitios conocidos como YouTube, TikTok, Facebook o "
                  "Vimeo): {error}", error=str(e).replace("ERROR: ", "")[:300])
        if "youtu" in url and not any(shutil.which(p) for p in opciones["js_runtimes"]):
            texto += "\n\n" + t("Además, en este PC falta Node.js, un programa gratis que YouTube suele exigir. Si el "
                                "enlace funciona en tu navegador, instálalo desde nodejs.org, cierra y abre Ráfaga "
                                "Studio, y vuelve a intentarlo.")
        raise RuntimeError(texto)
    archivo = next(carpeta.glob("original.*"), None)
    if archivo is None:  # el filtro lo rechazó o pasaba del tamaño máximo: yt-dlp no avisa con un error
        raise RuntimeError(t("No se descargó el video: solo se aceptan videos grabados (no directos) de hasta 4 horas "
                             "y 4 GB."))
    return archivo, (info or {}).get("title", t("video"))


def generar(url: str, formato: str = "9:16", modo: str = "recortar", cantidad: int = 5,
            dur_min: int = 20, dur_max: int = 60, aviso: Callable[[str, float], None] = lambda t, f: None,
            enfoque: str = "") -> dict:
    """enfoque: qué momentos busca el usuario (p. ej. «los consejos de dinero»); vacío = los más virales."""
    url = seguro.enlace_web(url)  # el host se comprueba en cada salto (ver _seguir_enlace_compartido)
    carpeta = PROYECTOS / time.strftime("%Y%m%d-%H%M%S-shorts")
    carpeta.mkdir(parents=True)

    aviso(t("Descargando el video…"), 0.02)
    original, titulo = descargar(url, carpeta,
                                 lambda f: aviso(t("Descargando el video… {p}", p=porcentaje(f)), 0.02 + 0.12 * f))
    total = video.duracion(original)

    aviso(t("Sacando el audio…"), 0.15)
    audio = carpeta / "audio.mp3"
    video.ffmpeg("-i", original, "-vn", "-ac", "1", "-ar", "16000", "-b:a", "32k", audio)

    transcribiendo = t("Transcribiendo en la nube…") if (claves.para("transcripcion") or {}).get("clave") else \
        t("Transcribiendo en tu PC (lento; con Groq gratis es mucho más rápido)…")
    aviso(transcribiendo, 0.2)
    palabras = ia.transcribir(audio, progreso=lambda f: aviso(f"{transcribiendo} {porcentaje(f)}", 0.2 + 0.3 * f))
    (carpeta / "transcripcion.json").write_text(json.dumps(palabras, ensure_ascii=False), encoding="utf-8")

    avisos = []
    if palabras:
        aviso(t("La IA está eligiendo los mejores momentos…"), 0.5)
        pedido = (f"Título del video: {titulo}\nDuración total: {total:.0f} s\n"
                  f"Quiero {cantidad} clips de entre {dur_min} y {dur_max} segundos, del mejor al peor.\n"
                  + (f"El usuario busca: {enfoque.strip()[:300]}. Elige SOLO momentos de eso.\n" if enfoque.strip()
                     else "")
                  # en el idioma de quien usa la app, aunque el video hable otro («Pesadelos» en un video en inglés)
                  + f"Título, descripción y hashtags en {IDIOMAS[actual()]}.\n"
                  + f"\nTranscripción:\n{_lineas(palabras)}")
        clips = ia.texto_json(INSTRUCCIONES, pedido + memoria.para("edicion"), ESQUEMA)["clips"]
        clips = [_ajustar(c, palabras, total) for c in clips if 0 <= c["inicio"] < c["fin"] <= total + 1]
    else:  # sin voz (música, animación, deporte): los momentos con más cambios de escena, sin subtítulos
        aviso(t("El video no tiene voz: buscando los momentos con más acción…"), 0.5)
        clips = momentos_visuales(original, total, dur_min, dur_max)
        avisos.append(t("El video no tiene voz: los momentos se eligieron por los cambios de escena (primero, los que "
                        "más tienen) y van sin subtítulos."))
    clips = _elegir(clips, cantidad, dur_min, dur_max, palabras, total)
    if not clips:
        raise RuntimeError(t("No se encontró ningún momento que sirva como short en este video."))
    if not palabras:  # los cortes por minuto solo ordenan: como «11/100» parecía una nota (y muy mala)
        for c in clips:
            c.pop("puntuacion")
        aviso(t("Escribiendo el título de cada momento…"), 0.53)
        _textos_sin_voz(original, clips, titulo, avisos)
    if not _a_medida(clips[0], dur_min, dur_max):  # solo si el video entero es más corto que lo pedido
        avisos.append(t("Ningún momento del video duraba entre {minimo} y {maximo} s: estos shorts tienen otra "
                        "duración.", minimo=dur_min, maximo=dur_max))
    ia.repasar(clips, ("titulo", "descripcion", "hashtags"), notas=avisos)  # lo que se publica, sin faltas

    for i, c in enumerate(clips, 1):
        guardia.sin_cerrar()  # cerrando la app: el short siguiente ya no se monta
        aviso(t("Montando short {n} de {total}…", n=i, total=len(clips)), 0.55 + 0.43 * (i - 1) / max(len(clips), 1))
        c["archivo"] = str(video.recortar(original, c["inicio"], c["fin"], formato, modo, palabras,
                                          carpeta / f"short_{i:02d}.mp4"))

    proyecto = {"tipo": "shorts", "url": url, "titulo": titulo, "formato": formato,
                "carpeta": str(carpeta), "resultados": clips, "avisos": avisos}
    (carpeta / "proyecto.json").write_text(json.dumps(proyecto, ensure_ascii=False, indent=2), encoding="utf-8")
    aviso(t("¡Listo!"), 1.0)
    return proyecto
