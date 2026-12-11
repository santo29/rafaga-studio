"""Dibujos animados: una serie capítulo por capítulo, con personajes que se mantienen iguales.

Cada serie vive en datos/series/<nombre>/:
- serie.json: título, sinopsis, estilo visual, formato, voz del narrador y personajes (nombre, apariencia fija en
  inglés, personalidad y voz). La lámina de cada personaje está en personajes/<id>.png.
- episodios/<NN>/: guion.json, episodio.json, los planos y el video del capítulo.

Para que los personajes no cambien, cada plano repite su apariencia fija y, si la IA de imágenes sabe editar con
referencia, parte de su lámina. Cada plano se oye con la voz de quien habla. El capítulo queda además como proyecto
del editor de video, para retocarlo a mano, y sus cuadros se pueden sacar para OpenToonz, Pencil2D o Krita."""
import json
import os
import re
import shutil
import time
import traceback
import unicodedata
from pathlib import Path
from typing import Callable

from . import claves, desde_prompt, diseno, edicion, ia, memoria, nubes, revision, seguro, video
from .idioma import IDIOMAS, actual, t, texto_de_error

CARPETA = Path(__file__).resolve().parent.parent / "datos" / "series"
MAX_PERSONAJES, MAX_PLANOS, MAX_EPISODIOS = 6, 40, 200
MAX_SAGA, MAX_LETRAS_SAGA = 12, 400  # capítulos del plan de una saga y letras de cada uno
# Para tu IA, al mirar un plano dibujado con la lámina: lo que lleva aposta no es un fallo
LAMINAS_APOSTA = ("Lleva aposta a los personajes de sus láminas de referencia, con su ropa, sus colores y lo que "
                  "lleven escrito: eso no es un fallo.")


_CIERRES = (".", "!", "?", "…", "»", '"', "”", ")", "。")


def _partida(plan: list[str]) -> bool:
    """Una saga que la IA de la app escribió en un solo texto y no con un capítulo por elemento (ia._normalizar ya la
    partió por sus comas): entera en un solo «capítulo», o en trozos de frase. Se nota en que solo el último cierra la
    frase: con su punto, o con un gancho que sigue la frase («¿podrá escapar?») o va tras otra («Brutus lo captura.
    ¿Podrá escapar?»). Un último que solo es un gancho («¿Quién lo vigila?», «…») es un plan de títulos sin punto. O
    en que casi todos siguen al anterior sin punto y en minúscula (un nombre como «iPhone» tras un punto no cuenta).
    Sin plan, no."""
    if len(plan) < 2:
        return len(plan) == 1
    cerrado = [c.endswith(_CIERRES) for c in plan]
    trozos = sum(_sigue(c) and not cerrado[k] for k, c in enumerate(plan[1:]))
    ultimo = plan[-1]
    fin = (ultimo.endswith("。") or ultimo.endswith(".") and not ultimo.endswith("..")
           or cerrado[-1] and (_sigue(ultimo) or "。" in ultimo[:-1] or any(m + " " in ultimo for m in ".?!…")))
    return fin and not any(cerrado[:-1]) or trozos * 2 > len(plan) - 1


def _sigue(trozo: str) -> bool:
    """Si sigue la frase del anterior: empieza en minúscula (tras «¿», «¡» o comillas también)."""
    return trozo.lstrip("¿¡«\"“'(")[:1].islower()
LAMINA = (832, 1248)  # cuerpo entero, de pie
# Las voces de desde_prompt.VOCES que son de mujer
MUJERES = {"Ramona", "Karina", "Belkys", "Dalia", "Elvira", "Ava", "Francisca", "Denise"}
ESTILOS = {
    t("Anime 90s (estilo samurái)"): "90s anime cel animation style, bold ink lines, dramatic cel shading, cinematic "
                                     "composition, high contrast",
    t("Anime moderno"): "modern anime style, vibrant colors, detailed painted backgrounds, dynamic lighting",
    t("Cartoon 2D"): "2D cartoon style, clean thick outlines, flat bright colors, expressive characters",
    t("Animación 3D (tipo Pixar)"): "3D animated movie style, stylized expressive characters, soft cinematic lighting",
    t("Cine realista"): "cinematic film still, realistic, dramatic lighting, shallow depth of field",
    t("Cómic"): "comic book art style, bold ink outlines, halftone shading, vivid colors",
}
# Programas libres para retocar los cuadros a mano (dónde los deja su instalador en Windows)
PROGRAMAS = {
    "OpenToonz": (r"%ProgramFiles%\OpenToonz\OpenToonz.exe", "opentoonz", "https://opentoonz.github.io/"),
    "Pencil2D": (r"%ProgramFiles%\Pencil2D\pencil2d.exe", "pencil2d", "https://www.pencil2d.org/"),
    "Krita": (r"%ProgramFiles%\Krita (x64)\bin\krita.exe", "krita", "https://krita.org/"),
}

ESQUEMA_SERIE = {"type": "object", "properties": {
    "titulo": {"type": "string"}, "sinopsis": {"type": "string"},
    "personajes": {"type": "array", "items": {"type": "object", "properties": {
        "nombre": {"type": "string"}, "descripcion": {"type": "string"}, "personalidad": {"type": "string"},
        "genero": {"type": "string"}}, "required": ["nombre", "descripcion", "personalidad", "genero"],
        "additionalProperties": False}},
    "saga": {"type": "array", "items": {"type": "string"}}},
    # La saga no es obligatoria: la IA gratis sin clave corta las respuestas largas, y sin plan la serie sale igual
    # (cada capítulo sigue la historia, como antes de que existiera). Pasó en la revisión: obligatoria, una biblia de
    # 6 personajes que antes salía fallaba 4 veces y no se creaba
    "required": ["titulo", "sinopsis", "personajes"], "additionalProperties": False}
ESQUEMA_BIBLIA_FUERA = ESQUEMA_SERIE  # la que escribe un agente (MCP): igual

ESQUEMA_EPISODIO = {"type": "object", "properties": {
    "titulo": {"type": "string"}, "resumen": {"type": "string"},
    "planos": {"type": "array", "items": {"type": "object", "properties": {
        "descripcion": {"type": "string"}, "personajes": {"type": "array", "items": {"type": "string"}},
        "habla": {"type": "string"}, "texto": {"type": "string"}},
        "required": ["descripcion", "personajes", "habla", "texto"], "additionalProperties": False}}},
    "required": ["titulo", "resumen", "planos"], "additionalProperties": False}

# La misma regla en todas las instrucciones de la app (contrato D del plan)
FALTAS = ia.FALTAS  # la regla común de faltas de ortografía (una sola, en ia.py)
ESTADOS = ("listo", "incompleto", "sin_dibujos")  # de un capítulo, según cuántos planos tienen su dibujo

INSTRUCCIONES_SERIE = """Eres creador de series animadas. Con la idea del usuario crea la biblia de una serie ORIGINAL.
- titulo: corto y con gancho. sinopsis: 3 o 4 frases con el mundo, el conflicto y el tono.
- personajes: los que pide el usuario. Para cada uno:
  - nombre: original y fácil de recordar.
  - descripcion: su apariencia FIJA, en inglés, muy concreta (edad, cuerpo, cara, pelo, ropa, colores, accesorios,
    arma u objeto propio), de 50 a 80 palabras, para dibujarlo siempre igual. Sin nombres de obras ni de autores.
  - personalidad: 1 o 2 frases.
  - genero: hombre, mujer u otro.
- saga: el plan de la primera saga, de 6 a 10 capítulos en orden, uno por elemento, en una o dos frases cortas
  (como mucho 200 letras, terminadas en punto): lo que pasa en él y el giro con que termina. Que el conflicto crezca de capítulo en capítulo
  hasta un clímax y un cierre que resuelva la saga y deje abierta la siguiente. Ningún capítulo repite lo de otro.
- Si la idea se inspira en una obra que existe, toma su tono y su género, nunca sus personajes, nombres ni diseños.
- Título, sinopsis, nombres, personalidades y saga en {idioma}.
""" + FALTAS

INSTRUCCIONES_EPISODIO = """Eres guionista y director de storyboard de una serie animada. Escribe el capítulo {numero}.
Serie: {titulo}
Sinopsis: {sinopsis}
Personajes (usa SOLO estos nombres, escritos igual):
{personajes}
Lo que pasó en los capítulos anteriores:
{antes}
Cómo terminó el capítulo anterior (sus últimos planos, en orden):
{final}
Plan de la saga (→ es este capítulo):
{saga}

Divide el capítulo en planos, como un storyboard. Cada plano:
- descripcion: lo que se ve, en inglés y muy visual: lugar, acción, tipo de plano y cámara, luz. Nombra a los
  personajes que salen. NO describas la ropa ni el aspecto de los personajes (se añaden solos); estilo de la serie:
  {estilo}. Sin texto escrito en la imagen.
- personajes: los nombres de los que salen en el plano (puede estar vacío).
- habla: el nombre del personaje que habla en ese plano, o "Narrador".
- texto: lo que dice, 1 o 2 frases cortas, en {idioma}.
Empieza con un gancho y termina dejando ganas del siguiente capítulo. El primer plano retoma justo donde terminó el
anterior (el mismo momento o su consecuencia directa). Lo que pida la idea para este capítulo manda sobre el plan y
sobre cómo empieza; en lo que no diga, haz lo que el plan dice para este capítulo, sin adelantar lo de los siguientes
ni repetir lo que ya pasó. Cada personaje habla y actúa según su personalidad; un conflicto claro que avanza y un giro:
nada se resuelve por casualidad.
titulo y resumen (2 o 3 frases) en {idioma}.
""" + FALTAS


# ---------- Leer y guardar ----------

def _slug(texto: str) -> str:
    limpio = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", limpio).strip("-")[:40] or "serie"


def _texto(valor, maximo: int) -> str:
    return str(valor if isinstance(valor, (str, int, float)) else "").strip()[:maximo]


def _voz(valor, defecto: str) -> str:
    """Solo voces de la lista: un serie.json tocado a mano no puede meter otra cosa (va dentro de la API de voz)."""
    return valor if valor in desde_prompt.voces().values() else defecto


def _limpia(datos) -> dict:
    """serie.json validado: lo que falta toma su valor por defecto y lo raro se quita (el archivo se puede editar)."""
    if not isinstance(datos, dict):
        raise ValueError(t("El archivo de la serie está dañado."))
    narrador = _voz(datos.get("narrador"), desde_prompt.voz_por_defecto())
    crudos = [p for p in datos.get("personajes") if isinstance(p, dict) and _texto(p.get("nombre"), 60)] \
        if isinstance(datos.get("personajes"), list) else []
    # Cada uno conserva su id (su lámina es personajes/<id>.png): si se reordena la lista a mano, no se cruzan
    usados = {p["id"] for p in crudos if isinstance(p.get("id"), str) and re.fullmatch(r"p\d{1,2}", p["id"])}
    libres = (f"p{n}" for n in range(1, 100) if f"p{n}" not in usados)
    personajes, vistos = [], set()
    for p in crudos[:MAX_PERSONAJES]:
        id_ = p.get("id") if p.get("id") in usados and p.get("id") not in vistos else next(libres)
        vistos.add(id_)
        personajes.append({"id": id_, "nombre": _texto(p.get("nombre"), 60),
                           "descripcion": _texto(p.get("descripcion"), 800),
                           "personalidad": _texto(p.get("personalidad"), 400), "voz": _voz(p.get("voz"), narrador)})
    formato = datos.get("formato")
    return {"titulo": _texto(datos.get("titulo"), 80) or t("Mi serie"), "sinopsis": _texto(datos.get("sinopsis"), 1500),
            "idea": _texto(datos.get("idea"), 2000), "estilo": _texto(datos.get("estilo"), 300) or next(iter(ESTILOS.values())),
            "formato": formato if isinstance(formato, str) and formato in video.FORMATOS else "16:9",
            "narrador": narrador, "personajes": personajes,
            "saga": [x for x in (_texto(c, MAX_LETRAS_SAGA) for c in datos.get("saga") or [] if isinstance(c, str))
                     if x][:MAX_SAGA]
            if isinstance(datos.get("saga"), list) else []}


def _llano(texto) -> str:
    """Para comparar nombres como los escribe la gente o la IA: sin tildes, sin mayúsculas y sin espacios de más. Las
    letras de otros alfabetos se quedan: antes se borraban, y «猫の海賊 2» y «犬の話 2» (o «ケンジ» y «ユキ») eran iguales.
    Los signos y emojis cuentan como espacios, como antes: «¡Al abordaje!» es «al abordaje», «👑 Reina Lola» es «reina
    lola» y «Кот-пират» es «кот пират». Un nombre que solo es signos («???») se compara tal cual."""
    letras = ("" if "\u0300" <= c <= "\u036f" else " " if unicodedata.category(c)[0] in "PS" else c
              for c in unicodedata.normalize("NFKD", str(texto)))
    llano = " ".join(unicodedata.normalize("NFC", "".join(letras)).casefold().split())
    return llano or " ".join(str(texto).casefold().split())


def _abrir(serie: str) -> tuple[Path, dict]:
    """(carpeta, datos) de una serie por el nombre de su carpeta o por su título, tal cual o, si no hay una así, la
    única escrita igual sin tildes ni mayúsculas; si no, la única cuyo título contiene lo buscado («gato pirata» → «El
    gato pirata»). Nunca una dudosa entre dos: el error dice cuáles hay."""
    buscada = str(serie or "").strip()
    llana, series = _llano(buscada), []
    for archivo in sorted(CARPETA.glob("*/serie.json")):
        try:
            series.append((archivo.parent, _limpia(json.loads(archivo.read_text(encoding="utf-8")))))
        except (OSError, ValueError, TypeError, AttributeError):  # un archivo tocado a mano
            continue
    if buscada:  # sin nombre, ninguna
        iguales = [s for s in series if buscada in (s[0].name, s[1]["titulo"])]
        llanas = [s for s in series if llana and llana == _llano(s[1]["titulo"])]
        for mismas in (iguales, llanas):
            if len(mismas) == 1:
                return mismas[0]
            if mismas:  # dos con el mismo título: antes se abría la más vieja; se dice cómo elegir
                raise ValueError(t("Hay más de una serie «{serie}». Elige una por su nombre: {nombres}.",
                                   serie=buscada[:80], nombres="; ".join(s[0].name for s in mismas[:10])))
        # palabras enteras: «rata» no abre «El gato pirata»
        parecidas = [s for s in series
                     if llana and re.search(rf"(?<!\w){re.escape(llana)}(?!\w)", _llano(s[1]["titulo"]))]
        if len(parecidas) == 1:
            return parecidas[0]
    raise ValueError(t("No encuentro la serie «{serie}». Créala primero o elige una de la lista.", serie=buscada[:80])
                     + (" " + t("Hay: {series}.", series="; ".join(f"«{s[1]['titulo']}»" for s in series[:10]))
                        if series else ""))


def lamina(carpeta: Path, personaje: dict) -> Path:
    return carpeta / "personajes" / f"{personaje['id']}.png"


def _imagen(ep: Path, i: int) -> Path:
    return ep / f"video_final_imagen_{i:02d}.png"  # el nombre que le da desde_prompt.montar


def _leer_guion(ep: Path, numero) -> dict:
    try:
        guion = json.loads((ep / "guion.json").read_text(encoding="utf-8"))
        if not isinstance(guion, dict) or not isinstance(guion.get("planos"), list):
            raise ValueError
    except (OSError, ValueError):
        raise ValueError(t("El guion del capítulo {n} está dañado.", n=numero)) from None
    return guion


def _planos(guion: dict) -> list[dict]:
    """Los planos que se montan (los que son planos de verdad): el índice de cada uno es el de su imagen y su escena."""
    return [p for p in guion["planos"] if isinstance(p, dict)][:MAX_PLANOS]


def _capitulo(episodio: str) -> Path:
    """La carpeta de un capítulo de una serie: nunca otra ruta que llegue de fuera."""
    ep = diseno._local(episodio).resolve()
    if CARPETA.resolve() not in ep.parents or not (ep / "episodio.json").is_file():
        raise ValueError(t("Eso no es un capítulo de una serie."))
    return ep


POR_MONTAR = ".por_montar"  # un plano rehecho que aún no está en el video: el capítulo no está listo


def _estado(ep: Path, planos: int) -> str:
    """Uno de ESTADOS, contando los dibujos que hay de verdad (también en los capítulos de antes de guardarlo)."""
    dibujos = sum(_imagen(ep, i).is_file() for i in range(planos))
    if not planos:  # guion ilegible: sin planos no hay nada que dé el capítulo por bueno
        return "sin_dibujos"
    if _por_montar(ep, planos):
        return "incompleto"
    return "listo" if dibujos == planos else "incompleto" if dibujos else "sin_dibujos"


def _por_montar(ep: Path, planos: int) -> bool:
    """Están todos sus dibujos, pero el video no los lleva todos: un montaje que se cortó (la marca) o un plano sin su
    escena al día (_montada), como el que una versión anterior dejaba al fallar «Rehacer plano»."""
    return planos > 0 and all(_imagen(ep, i).is_file() for i in range(planos)) and (
        (ep / POR_MONTAR).is_file() or not all(_montada(ep, i, True) for i in range(planos)))


def _episodios(carpeta: Path) -> list[dict]:
    lista = []
    for archivo in sorted((carpeta / "episodios").glob("*/episodio.json"),  # por número: «100» no va tras «10»
                          key=lambda a: (not a.parent.name.isdigit(), int(a.parent.name) if a.parent.name.isdigit()
                                         else 0, a.parent.name)):
        try:
            e = json.loads(archivo.read_text(encoding="utf-8"))
            try:
                planos = len(_planos(_leer_guion(archivo.parent, archivo.parent.name)))
            except ValueError:
                planos = 0
            miniatura = min(archivo.parent.glob("video_final_imagen_*.png"), default="")
            lista.append({"numero": int(archivo.parent.name), "titulo": _texto(e.get("titulo"), 120),
                          "resumen": _texto(e.get("resumen"), 1000), "carpeta": str(archivo.parent),
                          "video": str(archivo.parent / "video_final.mp4"), "estado": _estado(archivo.parent, planos),
                          "planos": planos, "miniatura": str(miniatura),
                          "por_montar": _por_montar(archivo.parent, planos)})
        except (OSError, ValueError, TypeError, AttributeError):
            continue  # uno roto no impide ver los demás
    return lista


def guion_grafico(episodio: str) -> list[dict]:
    """El guion gráfico de un capítulo: lo que se ve, quién habla, qué dice y su dibujo ("" si no salió)."""
    ep = _capitulo(episodio)
    try:
        lista = _planos(_leer_guion(ep, ep.name))
    except ValueError:
        return []
    return [{"descripcion": _texto(p.get("descripcion"), 1000), "habla": _texto(p.get("habla"), 60),
             "texto": _texto(p.get("texto"), 400), "imagen": str(_imagen(ep, i)) if _imagen(ep, i).is_file() else ""}
            for i, p in enumerate(lista)]


def resumen(carpeta: Path, datos: dict) -> dict:
    return {"tipo": "serie", "nombre": carpeta.name, "carpeta": str(carpeta), "titulo": datos["titulo"],
            "sinopsis": datos["sinopsis"], "saga": datos["saga"], "formato": datos["formato"],
            "personajes": [{"nombre": p["nombre"], "personalidad": p["personalidad"], "voz": p["voz"],
                            "lamina": str(lamina(carpeta, p)) if lamina(carpeta, p).is_file() else ""}
                           for p in datos["personajes"]],
            "episodios": _episodios(carpeta)}


def listar() -> list[dict]:
    """Las series creadas, de la más nueva a la más vieja."""
    series = []
    for archivo in sorted(CARPETA.glob("*/serie.json"), reverse=True):
        try:
            series.append(resumen(archivo.parent, _limpia(json.loads(archivo.read_text(encoding="utf-8")))))
        except (OSError, ValueError, TypeError, AttributeError):
            continue
    return series


# ---------- Crear ----------

def _asignar_eleven(personajes: list[dict], generos: list[str], narrador: str) -> None:
    """Como _asignar_voces, con las voces de la cuenta de ElevenLabs. ponytail: una voz sin género en ElevenLabs (las
    clonadas) puede tocarle a cualquiera; se arreglaría dejando elegir la voz de cada personaje."""
    info = claves.cargar().get("elevenlabs") or {}
    lista = info.get("voces", [])
    if not any(v.get("genero") for v in lista):  # conectada antes de que se guardara: leerlo no cobra nada
        try:  # solo el género: una voz que no esté en la lista guardada, _limpia la quitaría de la serie
            generos_cuenta = {v["id"]: v.get("genero", "") for v in claves.voces_elevenlabs(info["clave"])}
            lista = [{**v, "genero": generos_cuenta.get(v["id"], "")} for v in lista]
        except Exception:  # noqa: BLE001  sin saber el género la serie sale igual
            traceback.print_exc()
    if not lista:  # sin voces en la cuenta se quedan con la del narrador (ver _limpia)
        return
    usadas = {True: 0, False: 0}
    for p, genero in zip(personajes, generos):
        mujer = genero.strip().lower().startswith(("mujer", "woman", "female", "f"))
        ids = [f"eleven:{v['id']}" for v in lista if v.get("genero") == ("female" if mujer else "male")] or \
            [f"eleven:{v['id']}" for v in lista]
        ids = [i for i in ids if i != narrador] or ids  # el narrador no se confunde con un personaje
        p["voz"] = ids[usadas[mujer] % len(ids)]
        usadas[mujer] += 1


def _asignar_voces(personajes: list[dict], generos: list[str], idioma: str = "") -> list[str]:
    """Una voz distinta para cada uno mientras haya, de mujer o de hombre según el personaje y en el idioma de la app,
    en el orden de desde_prompt.VOCES: en español, las dominicanas y luego las del Caribe. Devuelve los avisos de a
    quién le tocó una voz de otro país (pasó: Don Tito, colmadero dominicano, hablaba con la voz de México sin aviso)."""
    propias = [v for v in desde_prompt.VOCES.values() if v.startswith(f"{idioma or actual()}-")] or list(desde_prompt.VOCES.values())
    nombres = {v: k for k, v in desde_prompt.VOCES.items()}
    usadas, avisos = {True: 0, False: 0}, []
    for p, genero in zip(personajes, generos):
        mujer = genero.strip().lower().startswith(("mujer", "woman", "female", "f"))
        opciones = [v for v in propias if (v.split("-")[2].removesuffix("Neural") in MUJERES) == mujer] or propias
        p["voz"] = opciones[usadas[mujer] % len(opciones)]
        usadas[mujer] += 1
        if p["voz"].split("-")[1] != opciones[0].split("-")[1]:  # su país no es el de la primera voz
            pais = re.search(r"\((.+)\)", nombres[opciones[0]])
            avisos.append(t("No quedan más voces de {pais}: {nombre} habla con la voz {voz}.",
                            pais=pais[1] if pais else nombres[opciones[0]], nombre=p["nombre"], voz=nombres[p["voz"]]))
    return avisos


def crear_serie(titulo: str, idea: str, estilo: str = "", personajes: int = 3, formato: str = "16:9",
                aviso: Callable[[str, float], None] = lambda t, f: None, biblia: dict | None = None,
                voz: str = "") -> dict:
    """La biblia de la serie (con la IA de texto) y la lámina de cada personaje (con la IA de imágenes).
    biblia: ya escrita (forma de ESQUEMA_SERIE) por quien maneja el estudio; entonces no se usa la IA de texto.
    voz: la del narrador; si es de ElevenLabs, los personajes también usan voces de ElevenLabs."""
    titulo, idea = _texto(titulo, 80), _texto(idea, 2000)
    recortes = []
    if biblia is not None:
        if isinstance(biblia, str):  # como texto JSON: se lee aquí para ver cómo vino su saga (si no vale, lo dice
            try:                     # de_fuera)
                biblia = json.loads(biblia)
            except ValueError:
                pass
        saga = biblia.get("saga") if isinstance(biblia, dict) else None
        biblia = ia.de_fuera(biblia, ESQUEMA_BIBLIA_FUERA, t("La biblia de la serie"))
        plan = [c.strip() for c in biblia.get("saga") or [] if isinstance(c, str) and c.strip()]
        # un texto de una línea (se partiría por sus comas en trozos de frase) o un solo capítulo: no es un plan; con
        # saltos de línea, uno por línea
        if plan and (len(plan) == 1 or isinstance(saga, str) and "\n" not in saga.strip()):
            biblia = {**biblia, "saga": []}
            recortes.append(t("El plan de la saga llegó roto (la respuesta se cortó, o vino en un solo texto y no con "
                              "un capítulo por elemento): la serie se guardó sin plan y cada capítulo sigue la "
                              "historia."))
    elif not titulo and not idea:
        raise ValueError(t("Cuéntame de qué trata la serie."))
    if formato not in video.FORMATOS:
        raise ValueError(t("Formato desconocido: {formato!r:.20}.", formato=formato))
    cuantos = max(1, min(int(personajes), MAX_PERSONAJES))
    # el nombre del estilo en cualquier idioma de la app (el MCP lo manda en español)
    estilo = ESTILOS.get(estilo) or ESTILOS.get(t(str(estilo))) or _texto(estilo, 300)
    if biblia is None:
        aviso(t("La IA está creando la serie y sus personajes…"), 0.05)
        # con el estilo, la apariencia que escribe encaja con el dibujo (un gato de caricatura no es uno de cine)
        with ia.vigilar_corte() as cortada:
            biblia = ia.texto_json(INSTRUCCIONES_SERIE.replace("{idioma}", IDIOMAS[desde_prompt.idioma_codigo(voz)]),
                                   f"Título: {titulo or '(elígelo tú)'}\nIdea: {idea or titulo}\nPersonajes: {cuantos}"
                                   + (f"\nEstilo de dibujo: {estilo}" if estilo else "") + memoria.para("dibujos"),
                                   ESQUEMA_SERIE)
        # Una respuesta cortada (la IA gratis corta las largas, y la saga va al final) deja el plan sin su clímax o
        # con el último capítulo a medias: el capítulo siguiente al plan empezaba otra saga sin acabar esta. Mejor sin
        # plan (la serie sigue la historia, como las de antes), y dicho. Si el servicio no dice que cortó: el último
        # sin punto donde los otros lo llevan
        plan = [c.strip() for c in biblia.get("saga") or [] if isinstance(c, str) and c.strip()]
        cerrado = [c.endswith(_CIERRES) for c in plan]
        if plan and (cortada or _partida(plan) or not cerrado[-1] and sum(cerrado[:-1]) * 2 > len(plan) - 1):
            biblia["saga"] = []
            recortes.append(t("El plan de la saga llegó roto (la respuesta se cortó, o vino en un solo texto y no con "
                              "un capítulo por elemento): la serie se guardó sin plan y cada capítulo sigue la "
                              "historia."))
    else:
        cuantos = MAX_PERSONAJES  # los que escribió el agente, con el tope de siempre
    # Lo que pasa del tope (el usuario pidió 15 capítulos, o los escribió un agente) se queda fuera: dicho
    plan = [c for c in biblia.get("saga") or [] if isinstance(c, str) and c.strip()]
    if len(plan) > MAX_SAGA or any(len(c.strip()) > MAX_LETRAS_SAGA for c in plan):
        recortes.append(t("El plan de la saga se guardó con sus {n} primeros capítulos y {letras} letras como mucho "
                          "en cada uno; lo demás no se usa, y el capítulo siguiente al plan empieza una saga nueva.",
                          n=MAX_SAGA, letras=MAX_LETRAS_SAGA))
    crudos = [p for p in biblia["personajes"] if _texto(p.get("nombre"), 60)][:cuantos]
    if not crudos:
        raise RuntimeError(t("La IA no inventó ningún personaje. Inténtalo de nuevo."))
    datos = _limpia({"titulo": titulo or biblia["titulo"], "sinopsis": biblia["sinopsis"], "idea": idea,
                     "estilo": estilo, "formato": formato, "personajes": crudos, "saga": biblia.get("saga")})
    generos, voces_de_fuera = [str(p.get("genero", "")) for p in crudos], []
    if desde_prompt.es_eleven(voz):
        _asignar_eleven(datos["personajes"], generos, voz)
    else:
        voces_de_fuera = _asignar_voces(datos["personajes"], generos, desde_prompt.idioma_codigo(voz))
    datos["narrador"] = _voz(voz, datos["narrador"])
    CARPETA.mkdir(parents=True, exist_ok=True)
    base = CARPETA / f"{time.strftime('%Y%m%d-%H%M%S')}-{_slug(datos['titulo'])}"
    carpeta, n = base, 1
    while carpeta.exists():
        n += 1
        carpeta = base.with_name(f"{base.name}-{n}")
    (carpeta / "personajes").mkdir(parents=True)
    diseno.escribir_json(carpeta / "serie.json", datos)
    avisos, faltan = voces_de_fuera + recortes, []
    def dibujar(p):  # de este módulo: la actividad de la IA la apunta en «Dibujos animados» también desde un hilo
        return ia.imagen(_prompt_lamina(p, datos["estilo"]), *LAMINA, lamina(carpeta, p))
    # Gratis, de 3 en 3 (antes, una tras otra: hasta 6); de pago, una a una como siempre
    dibujos = nubes.Adelantos([(i, (p,)) for i, p in enumerate(datos["personajes"])], dibujar) \
        if desde_prompt._imagenes_gratis() else None
    try:
        for i, p in enumerate(datos["personajes"]):
            aviso(t("Dibujando a {nombre}…", nombre=p["nombre"]), 0.2 + 0.75 * i / len(datos["personajes"]))
            try:
                dibujos.recoger(i) if dibujos else dibujar(p)
            except Exception as e:  # sin cuota hoy: la serie queda creada y la lámina se dibuja o se elige después
                faltan.append(p["nombre"])
                avisos.append(t("No salió la lámina de {nombre} ({causa}).", nombre=p["nombre"],
                                causa=texto_de_error(e).replace("\n", " · ")[:300]))
    finally:
        if dibujos:
            dibujos.parar()
    aviso(t("¡Listo!"), 1.0)
    return {**resumen(carpeta, datos), "avisos": avisos, "faltan_laminas": faltan, "resultados": []}


def usa_eleven(serie: str) -> bool:
    """Si esa serie narra con ElevenLabs (cada capítulo se paga por letra). Una que no existe, no: la herramienta lo dirá."""
    try:
        _, datos = _abrir(serie)
    except ValueError:
        return False
    return any(desde_prompt.es_eleven(v) for v in (datos["narrador"], *(p["voz"] for p in datos["personajes"])))


def _por_narrar(ep: Path, datos: dict, guion: dict) -> int:
    """Las letras de un capítulo ya escrito que aún hay que pagar: lo ya narrado con ElevenLabs no se paga otra vez,
    y el plano montado (_montada) no se vuelve a narrar."""
    return sum(len(e["narracion"]) for i, e in enumerate(_escenas(datos, guion))
               if desde_prompt.es_eleven(e["voz"]) and not _montada(ep, i, True)
               and desde_prompt.ya_narrada(e["narracion"], e["voz"], ep / f"video_final_voz_{i:02d}.mp3") is None)


def letras_capitulo(serie: str, planos: int, numero: int = 0, guion: dict | None = None) -> int:
    """Lo más que se paga de voz en un capítulo de una serie con ElevenLabs: lo que falte de uno ya escrito o, si no, el
    tope de cada plano (lo escribirá la IA después de preguntar). 0 si sus voces son gratis."""
    if not usa_eleven(serie):
        return 0
    try:
        carpeta, datos = _abrir(serie)
        if isinstance(guion, dict) and isinstance(guion.get("planos"), list):
            return _por_narrar(carpeta / "sin-capitulo", datos, {**guion, "planos": guion["planos"][:planos]})
        if numero and (carpeta / "episodios" / f"{int(numero):02d}" / "guion.json").is_file():
            return _por_narrar(carpeta / "episodios" / f"{int(numero):02d}", datos, _leer_guion(
                carpeta / "episodios" / f"{int(numero):02d}", numero))
    except (ValueError, TypeError, KeyError, AttributeError, OSError):  # un guion raro: la herramienta dirá qué le pasa
        pass
    return planos * desde_prompt.MAX_LETRAS_ESCENA


def _montada(ep: Path, i: int, dibujar: bool) -> bool:
    """Si el plano se queda como está al rehacer el capítulo: su escena se montó con su dibujo de ahora (no es más
    vieja que él). Sin dibujar, también la del plano sin dibujo: esos son de «Dibujar lo que falta»."""
    escena, dibujo = ep / f"video_final_escena_{i:02d}.mp4", _imagen(ep, i)
    try:
        return escena.stat().st_mtime >= dibujo.stat().st_mtime
    except OSError:
        return not dibujar and escena.is_file() and not dibujo.is_file()


def por_hacer(serie: str, numero, rehecho: int | None = None) -> tuple[int, int]:
    """Lo que hará «Dibujar lo que falta» en un capítulo ya escrito (con `rehecho`, «Rehacer plano» en ese plano):
    cuántos planos dibuja y cuántos anima. Como crear_episodio, deja como está el plano montado (_montada); de los
    demás anima los que no tienen un clip de IA hecho desde su dibujo de ahora (sin dibujar, solo los que lo tienen).
    El tope si no se puede leer."""
    try:
        carpeta, _ = _abrir(serie)
        ep = carpeta / "episodios" / f"{int(numero):02d}"
        planos = len(_planos(_leer_guion(ep, numero)))
    except (ValueError, TypeError, KeyError, AttributeError, OSError):
        return MAX_PLANOS, MAX_PLANOS
    dibujar = rehecho is None

    def anima(i: int) -> bool:
        dibujo = _imagen(ep, i)
        if i == rehecho:  # su dibujo nuevo es más nuevo que su clip
            return True
        if _montada(ep, i, dibujar):
            return False
        return (dibujo.is_file() or dibujar) and not desde_prompt._ya_animada(
            ep / f"video_final_clip_ia_{i:02d}.mp4", dibujo)
    return sum(dibujar and not _imagen(ep, i).is_file() for i in range(planos)), sum(map(anima, range(planos)))


def letras_plano(episodio: str, i: int) -> int:
    """Lo que se paga de voz al rehacer ese plano: nada si su audio de ElevenLabs sigue siendo el mismo. También los
    planos que no están montados (_montada, como al rehacer sin dibujar): se narran en el mismo trabajo."""
    try:
        ep = _capitulo(episodio)
        _, datos = _abrir(ep.parent.parent.name)
        escenas, i = _escenas(datos, _leer_guion(ep, ep.name)), int(i)
    except (ValueError, TypeError, KeyError, IndexError, OSError):
        return 0
    if not 0 <= i < len(escenas):
        return 0
    return sum(len(e["narracion"]) for k, e in enumerate(escenas)
               if (k == i or not _montada(ep, k, False))
               and desde_prompt.es_eleven(e["voz"])
               and desde_prompt.ya_narrada(e["narracion"], e["voz"], ep / f"video_final_voz_{k:02d}.mp3") is None)


def _prompt_lamina(p: dict, estilo: str) -> str:
    return (f"character reference sheet of {p['nombre']}: {p['descripcion']}. Full body, front view, standing, "
            f"neutral pose, plain light grey background, single character only, centered, no text, no letters, {estilo}")


def _personaje(datos: dict, personaje: str) -> dict:
    p = next((x for x in datos["personajes"] if personaje in (x["id"], x["nombre"])), None)
    if p is None:
        raise ValueError(t("Esa serie no tiene el personaje «{nombre}».", nombre=str(personaje)[:60]))
    return p


def dibujar_lamina(serie: str, personaje: str, aviso: Callable[[str, float], None] = lambda t, f: None) -> dict:
    """Dibuja con la IA la lámina de un personaje (la que no salió al crear la serie, o una nueva versión)."""
    carpeta, datos = _abrir(serie)
    p = _personaje(datos, personaje)
    aviso(t("Dibujando a {nombre}…", nombre=p["nombre"]), 0.1)
    lamina(carpeta, p).parent.mkdir(exist_ok=True)
    ia.imagen(_prompt_lamina(p, datos["estilo"]), *LAMINA, lamina(carpeta, p))
    aviso(t("¡Listo!"), 1.0)
    return {**resumen(carpeta, datos), "resultados": []}


def cambiar_lamina(serie: str, personaje: str, archivo: str) -> str:
    """La lámina de un personaje desde tu imagen o un fotograma de tu video (p. ej. de un capítulo que ya tenías)."""
    carpeta, datos = _abrir(serie)
    p = _personaje(datos, personaje)
    real = seguro.archivo_medio(archivo, seguro.IMAGENES | seguro.VIDEOS, t("imagen del personaje"))
    momento = video.duracion(real) / 3 if real.suffix.lower() in seguro.VIDEOS - seguro.IMAGENES else 0
    destino = lamina(carpeta, p)
    destino.parent.mkdir(exist_ok=True)
    video.ffmpeg("-ss", f"{momento:.2f}", "-i", real, "-frames:v", "1", "-vf", "scale='min(1280,iw)':-2", destino)
    return str(destino)


def _escenas(datos: dict, guion: dict) -> list[dict]:
    """Cada plano como escena de desde_prompt.montar: su voz y su dibujo, con la apariencia fija de quien sale."""
    personajes = datos["personajes"]
    llanos = [_llano(p["nombre"]) for p in personajes]
    nombres = {n: p for n, p in zip(llanos, personajes) if llanos.count(n) == 1}  # «Gato 🐱» y «Gato 🐶»: por su nombre

    def quien(nombre):
        """El personaje aunque la IA escriba su nombre con otra tilde o mayúscula, o solo el primero («Rafa» de «Rafa
        el Pirata»): si no, perdía su aspecto fijo y su voz (hablaba el narrador). Nunca uno dudoso entre dos."""
        exacto = [p for p in personajes if p["nombre"] == str(nombre).strip()]
        if exacto:
            return exacto[0]
        buscado = _llano(nombre)
        if buscado and buscado in nombres:
            return nombres[buscado]
        empiezan = [p for n, p in nombres.items() if buscado and (n.startswith(buscado + " ") or buscado.startswith(n + " "))]
        return empiezan[0] if len(empiezan) == 1 else None
    # Las imágenes salen cuadradas y se recortan a 16:9: que nadie quede con la cabeza o los pies fuera
    encuadre = ", characters fully inside the central band, no text" if datos["formato"] == "16:9" else ", no text"
    escenas = []
    for plano in _planos(guion):
        salen = [p for n in plano.get("personajes", []) if isinstance(n, str) and (p := quien(n))]
        habla = quien(plano.get("habla", ""))
        fijas = "; ".join(f"{p['nombre']}: {p['descripcion']}" for p in salen)
        escenas.append({"narracion": _texto(plano.get("texto"), 400) or "…",
                        "imagen": _texto(plano.get("descripcion"), 1000) + (f". Characters: {fijas}" if fijas else "")
                        + encuadre, "voz": habla["voz"] if habla else datos["narrador"],
                        "ref": salen[0] if salen else None})
    return escenas


def _dibujar(carpeta: Path, escena: dict, prompt: str, ancho: int, alto: int, destino: Path,
             sin_lamina: dict | None = None, plano: int = 0) -> Path:
    """El dibujo de un plano, con la lámina de quien sale como referencia si la IA de imágenes sabe editar.
    sin_lamina: si se pasa y la edición con lámina falla, el plano se dibuja igual sin ella con la IA de imágenes normal
    (gratis primero) y se apunta ahí el motivo y el plano; los planos siguientes ya no la intentan. Pasó: Pollinations
    Kontext sin saldo (402) en el plano 6 dejaba ese plano con el dibujo del 5, sin el personaje que habla."""
    ref = escena["ref"]
    con_lamina = bool(ref and lamina(carpeta, ref).is_file() and ia.puede_referencia())
    if con_lamina and not (sin_lamina or {}).get("motivo"):
        try:
            return ia.imagen_con_producto(prompt, lamina(carpeta, ref), ancho, alto, destino, realista=False,
                                          respaldo=False)
        except Exception as error:
            if sin_lamina is None or isinstance(error, ia.Cobrado):  # Cobrado: otro dibujo se pagaría dos veces
                raise
            sin_lamina["motivo"] = texto_de_error(error)
    hecho = ia.imagen(prompt, ancho, alto, destino)
    if con_lamina and sin_lamina is not None and plano not in sin_lamina.setdefault("planos", []):
        sin_lamina["planos"].append(plano)
    return hecho


def _edicion(ep: Path, nombre: str) -> Path:
    """La carpeta del editor del capítulo: al rehacerlo se pone al día la misma (no se llena Mis proyectos de copias),
    salvo que la retocaras a mano después: entonces va a otra y tu retoque se queda."""
    try:
        ed = diseno._local(json.loads((ep / "episodio.json").read_text(encoding="utf-8"))["edicion"]).resolve()
        if ed.parent == edicion.CARPETA.resolve() and \
                (ed / "proyecto.json").stat().st_mtime <= (ep / "episodio.json").stat().st_mtime:
            return ed
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return edicion.nueva_carpeta(nombre)


def _final(anteriores: list[dict], numero: int, cuantos: int = 6) -> str:
    """Los últimos planos del capítulo de antes de `numero` (quién habla, qué dice y qué se ve), para que este retome
    justo ahí: con el resumen solo, el capítulo siguiente empezaba en otro sitio. Sin capítulo anterior, "".
    Si no caben, se quitan los primeros: el último plano es desde donde se retoma."""
    previos = [e for e in anteriores if e["numero"] < numero]
    if not previos:
        return ""
    ultimo = max(previos, key=lambda e: e["numero"])
    try:
        planos = _planos(_leer_guion(Path(ultimo["carpeta"]), ultimo["numero"]))
    except ValueError:
        return f"(el guion del capítulo {ultimo['numero']} no se pudo leer: sigue desde su resumen)"
    lineas = [f"- {_texto(p.get('habla'), 60) or 'Narrador'}: «{_texto(p.get('texto'), 300)}» "
              f"({_texto(p.get('descripcion'), 200)})" for p in planos[-cuantos:]]
    while len(lineas) > 1 and len("\n".join(lineas)) > 2500:
        lineas.pop(0)
    return f"(del capítulo {ultimo['numero']})\n" + "\n".join(lineas)


def _plan(datos: dict, numero: int, cerca: int | None = None) -> str:
    """El plan de la saga con este capítulo marcado. El primero después del plan empieza la saga siguiente; los de
    después la siguen (sin esto, cada uno empezaba otra). cerca: solo los capítulos a esa distancia de este (para la
    IA gratis, que no admite pedidos largos)."""
    saga = datos["saga"]
    if not saga:
        return "(sin plan: sigue la historia)"
    lineas = [f"{'→' if i == numero else '-'} Capítulo {i}: {x}" for i, x in enumerate(saga, 1)
              if cerca is None or abs(i - numero) <= cerca]
    if numero == len(saga) + 1:
        lineas.append(f"→ Capítulo {numero}: el plan ya terminó; empieza la saga siguiente sin repetir lo resuelto.")
    elif numero > len(saga):
        lineas.append(f"→ Capítulo {numero}: sigue la saga nueva que empezó en el capítulo {len(saga) + 1}, sin "
                      "empezar otra ni repetir lo resuelto.")
    return "\n".join(lineas)


def crear_episodio(serie: str, idea: str = "", planos: int = 12, numero: int = 0,
                   aviso: Callable[[str, float], None] = lambda t, f: None, guion: dict | None = None,
                   dibujar: bool = True, notas_previas: list | None = None) -> dict:
    """Escribe el capítulo siguiente (o rehace el `numero` que ya existe, con su mismo guion y las imágenes que ya
    salieron) y lo convierte en video: imagen, animación y voz de cada plano. Queda también como proyecto del editor.
    Si no sale ningún dibujo no hay video: el guion queda guardado (estado «sin_dibujos») y se avisa con un error.
    guion: ya escrito (forma de ESQUEMA_EPISODIO) por quien maneja el estudio; entonces no se usa la IA de texto.
    dibujar=False: al rehacer no pide ningún dibujo; solo vuelve a montar los planos que no tienen escena."""
    escrito = ia.de_fuera(guion, ESQUEMA_EPISODIO, t("El guion del capítulo")) if guion is not None else None
    pago = ia.video_de_pago()  # fijado al empezar: lo que se preguntó (ver desde_prompt.montar)
    carpeta, datos = _abrir(serie)
    planos = max(3, min(int(planos), MAX_PLANOS))
    anteriores = _episodios(carpeta)
    numero = int(numero or 0)
    if numero < 0 or numero > MAX_EPISODIOS:
        raise ValueError(t("El número de capítulo va de 1 a {n}.", n=MAX_EPISODIOS))
    ep = carpeta / "episodios" / f"{numero:02d}" if numero else None
    rehacer = bool(ep and (ep / "guion.json").is_file() and escrito is None)
    notas = list(notas_previas or [])  # lo que vio tu IA en un plano rehecho: en la misma lista, sin repetir
    if rehacer:
        guion = _leer_guion(ep, numero)
    else:
        numero = numero or max([e["numero"] for e in anteriores] + [0]) + 1
        ep = carpeta / "episodios" / f"{numero:02d}"
        if escrito is not None:
            guion = escrito
        else:
            aviso(t("La IA está escribiendo el capítulo {n}…", n=numero), 0.03)
            lista = "\n".join(f"- {p['nombre']}: {p['personalidad']}" for p in datos["personajes"])
            # solo los de antes de este (al hacer uno que falta en medio, los de después no son «lo que pasó»)
            previos = sorted((e for e in anteriores if e["numero"] < numero), key=lambda e: e["numero"])

            def armar(cuantos=10, finales=6, cerca=None):
                antes = "\n".join(f"Capítulo {e['numero']}: {e['titulo']}. {e['resumen']}" for e in previos[-cuantos:])
                instrucciones = INSTRUCCIONES_EPISODIO
                for clave, valor in (("{numero}", str(numero)), ("{titulo}", datos["titulo"]),
                                     ("{sinopsis}", datos["sinopsis"]), ("{personajes}", lista),
                                     ("{antes}", antes or "(es el primero)"),
                                     ("{idioma}", IDIOMAS[desde_prompt.idioma_codigo(datos["narrador"])]),
                                     ("{estilo}", datos["estilo"]),
                                     # los últimos: lo que traen (textos de la IA o del usuario) no se vuelve a sustituir
                                     ("{final}", _final(anteriores, numero, finales) or "(es el primero)"),
                                     ("{saga}", _plan(datos, numero, cerca))):
                    instrucciones = instrucciones.replace(clave, valor)
                return instrucciones
            pedido = (f"Idea para este capítulo: {_texto(idea, 2000) or 'sigue la historia'}\nPlanos: unos {planos}."
                      + memoria.para("dibujos"))

            def corto():  # la IA gratis sin clave no admite pedidos largos: menos pasado y solo el plan cercano
                for medida in ((10, 6, None), (5, 4, 3), (3, 3, 2), (1, 2, 1)):
                    if ia.cabe_gratis(instrucciones := armar(*medida), pedido, ESQUEMA_EPISODIO):
                        break
                return instrucciones, pedido
            with ia.si_gratis(corto):
                guion = ia.texto_json(armar(), pedido, ESQUEMA_EPISODIO)
        guion["planos"] = guion["planos"][:planos]  # nadie decide por su cuenta cuánto se gasta en imágenes y voces
        if not guion["planos"]:
            raise RuntimeError(t("La IA no escribió ningún plano. Inténtalo de nuevo."))
        # La ortografía de lo que se dice y sale escrito («RAFA NO DOUBLES», «Miren que bien»), antes de narrar. El
        # guion de un agente no: se le prometió que con su guion no se usa la IA de texto de la app
        if escrito is None:
            ia.repasar([guion, *[p for p in guion["planos"] if isinstance(p, dict)]], ("titulo", "resumen", "texto"),
                       notas=notas)
        ep.mkdir(parents=True, exist_ok=True)
        for vieja in ep.glob("video_final_imagen_*.png"):  # un guion nuevo pide imágenes nuevas (si no, se reusarían)
            vieja.unlink()
        if revision.apagada_ahora():  # el guion de un agente MCP: al rehacerlo tampoco se revisa (revision.apagada)
            guion["sin_revision"] = True
        diseno.escribir_json(ep / "guion.json", guion)
    escenas = _escenas(datos, guion)
    if not escenas:
        raise ValueError(t("El guion del capítulo {n} está dañado.", n=numero))
    # Al rehacer, el plano montado con su dibujo de ahora se queda como está (ni se vuelve a narrar ni a montar)
    hechas = {i: ep / f"video_final_escena_{i:02d}.mp4" for i in range(len(escenas))
              if rehacer and _montada(ep, i, dibujar)}

    sin_lamina = {}  # si la edición con lámina deja de funcionar a mitad: el motivo y los planos dibujados sin ella

    def crear_imagen(prompt, ancho, alto, destino):
        if destino.is_file():  # al rehacer el capítulo, lo que ya salió no se vuelve a pedir
            return destino
        if not dibujar:
            raise RuntimeError(t("se dibuja con «Dibujar lo que falta»"))
        i = int(destino.stem.rsplit("_", 1)[1])
        return _dibujar(carpeta, escenas[i], prompt, ancho, alto, destino, sin_lamina, i + 1)
    (ep / POR_MONTAR).touch()  # si montar se corta (o cierras la app), «Dibujar lo que falta» lo termina
    try:
        with revision.apagada(revision.apagada_ahora() or bool(guion.get("sin_revision"))):
            # tu IA mira cada plano antes de animarlo; el que lleva la lámina se edita con ella, y eso puede cobrar.
            # Si la llevó se mira ya dibujado: si la edición falla en ese plano, sale sin ella (y gratis)
            def con_su_lamina(destino):
                i = int(Path(destino).stem.rsplit("_", 1)[1])
                ref = escenas[i]["ref"]
                return bool(ref and lamina(carpeta, ref).is_file() and ia.puede_referencia()
                            and i + 1 not in sin_lamina.get("planos", []))
            def rehacer_mirado(prompt, ancho, alto, destino):  # con lámina, sin plan B: si falla, queda el primero
                i = int(Path(destino).stem.rsplit("_", 1)[1])
                return _dibujar(carpeta, escenas[i], prompt, ancho, alto, destino,
                                None if con_su_lamina(destino) else sin_lamina, i + 1)
            revisado = revision.imagenes(
                crear_imagen, notas, lambda d: revision.imagenes_gratis(con_referencia=con_su_lamina(d)),
                rehacer=rehacer_mirado, a_proposito=lambda d: LAMINAS_APOSTA if con_su_lamina(d) else "")
            final = desde_prompt.montar({"escenas": escenas, "estilo_visual": datos["estilo"]}, ep,
                                        datos["formato"], datos["narrador"], aviso, crear_imagen=revisado,
                                        notas=notas, hablados=hechas, pago=pago)
    except Exception as error:  # lo ya pagado no se pierde de vista (al rehacer, lo ya animado no se paga otra vez)
        desde_prompt.relanzar_con_gasto(error, notas, ep)
    (ep / POR_MONTAR).unlink(missing_ok=True)  # montado con todo lo que hay
    if sin_lamina.get("planos"):  # una sola nota, en claro: el motivo es el mismo para todos
        notas.append(t("Planos dibujados sin la lámina de referencia porque la edición falló ({causa}): {lista}. Los "
                       "personajes pueden verse algo distintos; rehazlos cuando vuelva a funcionar.",
                       causa=sin_lamina["motivo"], lista=", ".join(map(str, sin_lamina["planos"]))))
    dibujos = sum(_imagen(ep, i).is_file() for i in range(len(escenas)))
    estado = _estado(ep, len(escenas))
    capitulo = {"numero": numero, "titulo": _texto(guion.get("titulo"), 120),
                "resumen": _texto(guion.get("resumen"), 1000), "estado": estado, "avisos": notas}
    if estado == "sin_dibujos":  # un video de manchas de color no es un capítulo: queda el guion para dibujarlo luego
        final.unlink(missing_ok=True)
        diseno.escribir_json(ep / "episodio.json", capitulo)
        raise RuntimeError(t("No salió ningún dibujo: seguramente se acabó la cuota gratis de imágenes de hoy. El guion "
                             "quedó guardado; pulsa «Dibujar lo que falta» más tarde o conecta Pollinations gratis en "
                             "«Claves de IA»."))
    if estado == "incompleto":
        notas.append(t("Faltan {n} dibujos: pulsa «Dibujar lo que falta» para hacerlos.", n=len(escenas) - dibujos))
    nombre = f"{datos['titulo']} · {t('Capítulo {n}', n=numero)}"
    proyecto = edicion.nuevo(nombre[:80], datos["formato"])
    for i in range(len(escenas)):  # para retocarlo a mano: cada plano es un clip en el editor de video
        proyecto = edicion.anadir_medio(proyecto, str(ep / f"video_final_escena_{i:02d}.mp4"))
    ed = _edicion(ep, proyecto["nombre"])
    edicion.guardar(proyecto, ed)
    diseno.escribir_json(ep / "episodio.json", {**capitulo, "edicion": str(ed)})
    aviso(t("¡Listo!"), 1.0)
    return {"tipo": "episodio", "formato": datos["formato"], "carpeta": str(ep), "edicion": str(ed),
            "titulo": nombre, "avisos": notas, "estado": estado,
            "resultados": [{"archivo": str(final), "titulo": f"{nombre}: {_texto(guion.get('titulo'), 120)}",
                            "descripcion": _texto(guion.get("resumen"), 1000), "hashtags": []}]}


# ---------- Retocar ----------

def rehacer_plano(episodio: str, i: int, descripcion: str | None = None, texto: str | None = None,
                  aviso: Callable[[str, float], None] = lambda t, f: None) -> dict:
    """Vuelve a dibujar el plano `i` (desde 0) de un capítulo, si se pasa con otra descripción (en inglés) u otro
    texto, y monta otra vez el video: los demás planos se quedan como están. Gasta 1 imagen, aunque falten otras (y
    otra si tu IA ve un fallo y rehacerla es gratis)."""
    ep = _capitulo(episodio)
    carpeta, datos = _abrir(ep.parent.parent.name)
    guion = _leer_guion(ep, ep.name)
    lista, i = _planos(guion), int(i)
    if not 0 <= i < len(lista):
        raise ValueError(t("Ese capítulo no tiene el plano {n}.", n=i + 1))
    if descripcion:
        lista[i]["descripcion"] = _texto(descripcion, 1000)
    if texto:
        lista[i]["texto"] = _texto(texto, 400)
    # Primero el dibujo nuevo, aparte: sin cuota, el plano bueno (y su guion) se quedan como estaban. Con el número
    # del plano en el nombre: la revisión dice cuál es
    escena, nuevo, notas = _escenas(datos, guion)[i], ep / f"plano_nuevo_{i:02d}.png", []
    nuevo.unlink(missing_ok=True)  # uno que sobró de otra vez: la revisión lo daría por hecho y no lo miraría
    aviso(t("Escena {n} de {total}: imagen…", n=i + 1, total=len(lista)), 0.05)
    # Con la lámina, aquí no hay plan B (sin_lamina): si la edición falla, el plano se queda como estaba
    con_lamina = bool(escena["ref"] and lamina(carpeta, escena["ref"]).is_file() and ia.puede_referencia())
    try:  # el mismo prompt que le pondría desde_prompt.montar; tu IA lo mira, como al hacer el capítulo
        with revision.apagada(revision.apagada_ahora() or bool(guion.get("sin_revision"))):
            revision.imagenes(lambda p, w, h, d: _dibujar(carpeta, escena, p, w, h, d), notas,
                              lambda d: revision.imagenes_gratis(con_referencia=con_lamina),
                              a_proposito=LAMINAS_APOSTA if con_lamina else "")(
                f"{escena['imagen']}, {datos['estilo']}", *video.FORMATOS[datos["formato"]], nuevo)
    except Exception as e:
        nuevo.unlink(missing_ok=True)
        raise RuntimeError(t("El plano {n} no se pudo dibujar ({causa}). Se quedó como estaba.", n=i + 1,
                             causa=texto_de_error(e).replace("\n", " · ")[:300])) from None
    (ep / POR_MONTAR).touch()
    diseno.escribir_json(ep / "guion.json", guion)
    os.replace(nuevo, _imagen(ep, i))
    (ep / f"video_final_escena_{i:02d}.mp4").unlink(missing_ok=True)
    try:
        return crear_episodio(carpeta.name, numero=int(ep.name), aviso=aviso, dibujar=False, notas_previas=notas)
    except Exception as e:
        if not (ep / POR_MONTAR).is_file():  # ya montado: falló otra cosa
            raise
        raise RuntimeError(t("El plano {n} ya está dibujado, pero el capítulo no se pudo montar ({causa}). "
                             "Pulsa «Dibujar lo que falta» para terminarlo sin volver a dibujar ese plano.", n=i + 1,
                             causa=texto_de_error(e).replace("\n", " · "))) from e


def exportar_cuadros(episodio: str, fps: int = 12) -> str:
    """Los cuadros de cada plano en PNG (cuadros/plano_NN/0001.png…), a 12 por segundo como la animación a mano:
    se importan como secuencia de imágenes en OpenToonz, Pencil2D o Krita."""
    ep = _capitulo(episodio)
    fps = max(1, min(int(fps), 30))
    planos = sorted(ep.glob("video_final_escena_*.mp4"))
    cuadros = sum(video.duracion(p) for p in planos) * fps
    if shutil.disk_usage(ep).free < cuadros * 2 * 1024 ** 2:  # un PNG de 1280 px pesa hasta ~2 MB
        raise ValueError(t("Hacen falta unos {mb} MB libres en el disco para sacar los cuadros.",
                           mb=int(cuadros * 2)))
    salida = ep / "cuadros"
    shutil.rmtree(salida, ignore_errors=True)
    for i, plano in enumerate(planos):
        carpeta = salida / f"plano_{i:02d}"
        carpeta.mkdir(parents=True)
        video.ffmpeg("-i", plano, "-vf", f"fps={fps},scale='min(1280,iw)':-2", carpeta / "%04d.png")
    return str(salida)


def programas() -> dict[str, str]:
    """Los programas libres de animación que están instalados: {nombre: ruta}."""
    hallados = {}
    for nombre, (ruta, orden, _) in PROGRAMAS.items():
        ruta = os.path.expandvars(ruta)
        encontrada = ruta if os.path.isfile(ruta) else shutil.which(orden)
        if encontrada:
            hallados[nombre] = encontrada
    return hallados
