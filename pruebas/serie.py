"""Pruebas de la serie animada, sin red ni claves: python -m pruebas.serie"""
import json
import os
import shutil
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("RAFAGA_IDIOMA", "es")
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from motor import (claves, desde_prompt, director, diseno, edicion, herramientas, ia, revision,  # noqa: E402
                   serie, video)

diseno.asegurar_qt()
app = QApplication.instance()
tmp = Path(tempfile.mkdtemp(prefix="rafaga-serie-"))
claves.ARCHIVO, claves.AJUSTES = tmp / "claves.json", tmp / "ajustes.json"  # sin claves: nunca las del usuario
claves.elegir_por_defecto("video", "ninguno")  # nada de animar con IA (sería red)
serie.CARPETA, edicion.CARPETA = tmp / "series", tmp / "ediciones"


def falla(funcion, *args, error=ValueError, **kw):
    try:
        funcion(*args, **kw)
    except error as e:
        return str(e)
    raise AssertionError(f"debió fallar: {funcion.__name__}{args!r:.200}")


# La IA, las imágenes y las voces, falsas
pedidos, imagenes, voces = [], [], []


def pensar(instrucciones, pedido, esquema):
    pedidos.append((instrucciones, pedido))
    if esquema is serie.ESQUEMA_SERIE:
        return {"titulo": "La IA eligió", "sinopsis": "Un guerrero busca a los traidores.", "personajes": [
            {"nombre": "Kaito", "descripcion": "young swordsman, blue haori", "personalidad": "Callado", "genero": "hombre"},
            {"nombre": "Yara", "descripcion": "archer, red scarf", "personalidad": "Valiente", "genero": "mujer"},
            {"nombre": "Brutus", "descripcion": "giant, iron mask", "personalidad": "Cruel", "genero": "hombre"},
            {"nombre": "Sobra", "descripcion": "x", "personalidad": "x", "genero": "otro"}],
            "saga": ["Kaito llega al pueblo y descubre la traición.", "Yara le muestra el camino; Brutus ataca.",
                     "  ", "Huyen al bosque y pierden a su guía.", "Brutus captura a Yara.",
                     "Kaito entrena con el viejo maestro.", "El duelo final en la torre."]}
    return {"titulo": f"Capítulo de prueba {len(pedidos)}", "resumen": "Kaito encuentra a Yara.", "planos": [
        {"descripcion": "storm over a field", "personajes": [], "habla": "Narrador", "texto": "Llega la tormenta."},
        {"descripcion": "Kaito draws his sword", "personajes": ["kaito"], "habla": "Kaito", "texto": "Ya vienen."},
        {"descripcion": "Yara aims", "personajes": ["Yara", "Nadie"], "habla": "Yara", "texto": "Estoy lista."},
        {"descripcion": "extra", "personajes": [], "habla": "", "texto": "Sobra."}]}


def dibujar(prompt, ancho, alto, destino):
    imagenes.append(prompt)
    imagen = QImage(ancho // 8, alto // 8, QImage.Format_RGB32)
    imagen.fill(QColor("#7C5CFF"))
    imagen.save(str(destino))
    return destino


def narrar(texto, voz, destino):
    voces.append(voz)
    video.ffmpeg("-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "1", "-c:a", "libmp3lame", destino)
    return [{"palabra": p, "inicio": i * 0.2, "fin": i * 0.2 + 0.2} for i, p in enumerate(texto.split()[:5])]


ia.texto_json, ia.imagen, desde_prompt.narrar = pensar, dibujar, narrar

# ---------- La serie: biblia, voces y láminas ----------
falla(serie.crear_serie, "", "  ")
falla(serie.crear_serie, "X", "idea", formato="3:2")
s = serie.crear_serie("", "Samurái caribeño", "Anime 90s (estilo samurái)", personajes=3)
assert s["titulo"] == "La IA eligió" and [p["nombre"] for p in s["personajes"]] == ["Kaito", "Yara", "Brutus"]
assert "Personajes: 3" in pedidos[-1][1] and "nunca sus personajes" in pedidos[-1][0]  # originales, no copias
assert "saga: el plan de la primera saga" in pedidos[-1][0]  # cada capítulo sabe qué le toca dentro de la saga
assert s["saga"] == ["Kaito llega al pueblo y descubre la traición.", "Yara le muestra el camino; Brutus ataca.",
                     "Huyen al bosque y pierden a su guía.", "Brutus captura a Yara.",
                     "Kaito entrena con el viejo maestro.", "El duelo final en la torre."], s["saga"]  # sin la vacía
assert all(p["lamina"] and Path(p["lamina"]).is_file() for p in s["personajes"])
assert all("character reference sheet" in i and "90s anime" in i for i in imagenes)
voz = {p["nombre"]: p["voz"] for p in s["personajes"]}
assert voz["Yara"] in ("es-DO-RamonaNeural", "es-MX-DaliaNeural", "es-ES-ElviraNeural")  # mujer, en español
assert voz["Kaito"] != voz["Brutus"] and "Ramona" not in voz["Kaito"]  # cada hombre con su voz de hombre
datos = json.loads((Path(s["carpeta"]) / "serie.json").read_text(encoding="utf-8"))
assert datos["formato"] == "16:9" and datos["estilo"].startswith("90s anime") and datos["saga"] == s["saga"]
assert serie.crear_serie("Mi serie", "x", "watercolor storybook style", 1)["titulo"] == "Mi serie"  # estilo propio
assert [x["titulo"] for x in serie.listar()] == ["Mi serie", "La IA eligió"]

# ---------- Capítulos: siguen la historia, cada personaje con su voz y su descripción fija ----------
imagenes.clear()
e1 = serie.crear_episodio("La IA eligió", "Kaito conoce a Yara", planos=3)
assert e1["titulo"] == "La IA eligió · Capítulo 1" and Path(e1["resultados"][0]["archivo"]).is_file()
assert "→ Capítulo 1: Kaito llega al pueblo" in pedidos[-1][0] and "- Capítulo 2: Yara" in pedidos[-1][0]
assert "Cómo terminó el capítulo anterior (sus últimos planos, en orden):\n(es el primero)" in pedidos[-1][0]
assert len(imagenes) == len(voces) == 3  # tope de planos: el 4º no se hace
assert voces == [datos["narrador"], voz["Kaito"], voz["Yara"]]
# Las imágenes gratis se adelantan 3 a la vez (nubes.Adelantos): llegan en cualquier orden, se buscan por su plano
tormenta, kaito, yara = (next(i for i in imagenes if i.startswith(d)) for d in ("storm", "Kaito draws", "Yara aims"))
assert "Kaito: young swordsman, blue haori" in kaito and "Yara: archer, red scarf" in yara
assert "Nadie" not in yara and tormenta.endswith(datos["estilo"])
assert abs(video.duracion(Path(e1["resultados"][0]["archivo"])) - 3 * 1.25) < 0.4  # 1 s de voz + 0,25 s por plano
proyecto = edicion.abrir(Path(e1["edicion"]))  # queda en el editor para retocarlo a mano
assert len(proyecto["clips"]) == 3 and proyecto["formato"] == "16:9"
voces.clear()
e2 = serie.crear_episodio(Path(s["carpeta"]).name, planos=12)
assert "Capítulo 1: Capítulo de prueba" in pedidos[-1][0] and "sigue la historia" in pedidos[-1][1]
# Retoma justo donde terminó el 1 (sus planos, no solo el resumen) y sabe que le toca el 2 del plan
assert "- Kaito: «Ya vienen.» (Kaito draws his sword)\n- Yara: «Estoy lista.» (Yara aims)" in pedidos[-1][0]
assert "→ Capítulo 2: Yara le muestra el camino" in pedidos[-1][0] and "- Capítulo 1: Kaito" in pedidos[-1][0]
assert "El primer plano retoma justo donde terminó el" in pedidos[-1][0]
assert e2["titulo"].endswith("Capítulo 2") and [e["numero"] for e in serie.listar()[1]["episodios"]] == [1, 2]
# Rehacer el 1: el mismo guion y sin volver a pedir las imágenes que ya salieron
antes, imagenes_antes = len(pedidos), len(imagenes)
(Path(e1["carpeta"]) / "video_final_imagen_01.png").unlink()
serie.crear_episodio("La IA eligió", numero=1)
assert len(pedidos) == antes and len(imagenes) == imagenes_antes + 1
falla(serie.crear_episodio, "No existe")
falla(serie.crear_episodio, "La IA eligió", numero=-3)
(Path(e1["carpeta"]) / "guion.json").write_text("[1, 2", encoding="utf-8")
falla(serie.crear_episodio, "La IA eligió", numero=1)

# ---------- Láminas propias (tu dibujo o un fotograma de tu video) ----------
mi_video = tmp / "samurai.mp4"
video.ffmpeg("-f", "lavfi", "-i", "testsrc=size=320x180:rate=10:duration=3", "-pix_fmt", "yuv420p", mi_video)
destino = Path(serie.cambiar_lamina("La IA eligió", "Kaito", str(mi_video)))
assert destino.read_bytes()[:4] == b"\x89PNG" and QImage(str(destino)).width() == 320
falla(serie.cambiar_lamina, "La IA eligió", "Nadie", str(mi_video))
falla(serie.cambiar_lamina, "La IA eligió", "Kaito", "datos/claves.json")
falla(serie.cambiar_lamina, "La IA eligió", "Kaito", r"\\atacante.example\s\a.png")

# ---------- Cuadros para OpenToonz / Pencil2D / Krita ----------
cuadros = Path(serie.exportar_cuadros(e2["carpeta"], fps=4))
planos = sorted(cuadros.iterdir())
assert [p.name for p in planos] == [f"plano_{i:02d}" for i in range(4)] and len(list(planos[0].glob("*.png"))) >= 3
falla(serie.exportar_cuadros, str(tmp))  # solo carpetas de capítulos
falla(serie.exportar_cuadros, r"\\atacante.example\s\ep")
assert isinstance(serie.programas(), dict)

# ---------- Serie tocada a mano: lo raro se ignora ----------
archivo = Path(s["carpeta"]) / "serie.json"
raro = json.loads(archivo.read_text(encoding="utf-8"))
raro["personajes"][0]["voz"] = "eleven:../../hack"
raro["formato"] = "99:1"
raro["personajes"].append("no soy un personaje")
archivo.write_text(json.dumps(raro), encoding="utf-8")
leida = next(x for x in serie.listar() if x["titulo"] == "La IA eligió")
assert leida["formato"] == "16:9" and leida["personajes"][0]["voz"] == raro["narrador"] and len(leida["personajes"]) == 3
# Reordenar los personajes a mano no cruza las láminas: cada uno conserva su id
raro["personajes"] = [raro["personajes"][2], raro["personajes"][0], raro["personajes"][1]]
archivo.write_text(json.dumps(raro), encoding="utf-8")
leida = next(x for x in serie.listar() if x["titulo"] == "La IA eligió")
assert [Path(p["lamina"]).name for p in leida["personajes"]] == ["p3.png", "p1.png", "p2.png"]
# Tipos raros en serie.json o episodio.json: se ignoran, nunca impiden abrir la app
for cambio in ({"formato": ["16:9"]}, {"personajes": 3}, {"personajes": [{"nombre": "A", "id": "p1"},
                                                                         {"nombre": "B", "id": "p1"}]}):
    archivo.write_text(json.dumps({**raro, **cambio}), encoding="utf-8")
    leida = next(x for x in serie.listar() if x["titulo"] == "La IA eligió")
    laminas = [p["lamina"] for p in leida["personajes"] if p["lamina"]]
    assert len(laminas) == len(set(laminas))  # un id repetido no hace que dos personajes compartan lámina
archivo.write_text(json.dumps(raro), encoding="utf-8")
(Path(e2["carpeta"]) / "episodio.json").write_text("[]", encoding="utf-8")
assert [e["numero"] for e in next(x for x in serie.listar() if x["titulo"] == "La IA eligió")["episodios"]] == [1]
diseno.escribir_json(Path(e2["carpeta"]) / "episodio.json", {"numero": 2, "titulo": "Dos", "resumen": "r"})

# ---------- El Director y el MCP la pueden usar ----------
for nombre in ("crear_serie", "crear_episodio", "listar_series"):
    assert nombre in herramientas.TODAS
assert json.loads(herramientas.listar_series())[0]["titulo"] == "Mi serie"
r = json.loads(herramientas.crear_episodio("Mi serie", "", 3))
assert Path(r["resultados"][0]["archivo"]).is_file()

# ---------- Guiones que escribe el agente (Claude por el MCP): se usan tal cual, sin la IA de texto ----------
desde_prompt.PROYECTOS = tmp / "proyectos"
mio = {"titulo": "Mi short", "descripcion": "d", "hashtags": ["#a"], "estilo_visual": "cinematic",
       "escenas": [{"narracion": "Hola.", "imagen": "a beach"}, {"narracion": "Adiós.", "imagen": "a sunset"}]}
antes = len(pedidos)
r = desde_prompt.generar("", "9:16", 15, "es-DO-EmilioNeural", guion=mio)
assert len(pedidos) == antes and r["titulo"] == "Mi short" and Path(r["resultados"][0]["archivo"]).is_file()
r = json.loads(herramientas.crear_video("", segundos=15, guion=json.dumps(mio)))  # también como texto JSON
assert r["titulo"] == "Mi short" and len(pedidos) == antes
for malo in ({"titulo": "x"}, {**mio, "escenas": []}, "no es json", ["lista"]):
    hechos = len(list(desde_prompt.PROYECTOS.iterdir()))
    falla(desde_prompt.generar, "", guion=malo)
    assert len(list(desde_prompt.PROYECTOS.iterdir())) == hechos  # se rechaza antes de crear nada
biblia = {"titulo": "Escrita por Claude", "sinopsis": "s", "personajes": [
    {"nombre": f"P{i}", "descripcion": "d", "personalidad": "p", "genero": "mujer"} for i in range(9)]}
s2 = serie.crear_serie("", "", biblia=biblia)
assert len(pedidos) == antes and s2["titulo"] == "Escrita por Claude"
assert len(s2["personajes"]) == serie.MAX_PERSONAJES  # el tope de siempre, aunque mande más
assert s2["saga"] == []  # la biblia de un agente sin plan de saga sigue valiendo
assert serie._plan({"saga": []}, 1) == "(sin plan: sigue la historia)"
assert serie._plan({"saga": ["a", "b"]}, 3) == ("- Capítulo 1: a\n- Capítulo 2: b\n→ Capítulo 3: el plan ya terminó; "
                                               "empieza la saga siguiente sin repetir lo resuelto.")
falla(serie.crear_serie, "", "", biblia={"titulo": "sin personajes"})
# La saga no es obligatoria ni para la IA de la app: la gratis corta las respuestas largas y la saga va al final
assert "saga" in serie.ESQUEMA_SERIE["properties"] and "saga" not in serie.ESQUEMA_SERIE["required"]
# Después del plan: el primero empieza la saga siguiente; los de después la siguen (no empieza otra cada vez)
assert serie._plan({"saga": ["a", "b"]}, 4) == ("- Capítulo 1: a\n- Capítulo 2: b\n→ Capítulo 4: sigue la saga nueva "
                                               "que empezó en el capítulo 3, sin empezar otra ni repetir lo resuelto.")
assert serie._plan({"saga": list("abcdefgh")}, 5, cerca=1) == "- Capítulo 4: d\n→ Capítulo 5: e\n- Capítulo 6: f"
# La saga de un agente en un solo texto: un capítulo por línea (por comas, cada trozo de frase era un capítulo). Lo
# que pasa del tope se dice. En su carpeta: la página de las series, más abajo, cuenta las de arriba
series_antes, serie.CARPETA = serie.CARPETA, tmp / "series_saga"
s3 = serie.crear_serie("", "", biblia={**biblia, "titulo": "Saga en texto",
                                       "saga": "Llegan, se pelean y huyen.\nSe reconcilian, por fin."})
assert s3["saga"] == ["Llegan, se pelean y huyen.", "Se reconcilian, por fin."]
assert not any("plan de la saga" in a for a in s3["avisos"]), s3["avisos"]
s4 = serie.crear_serie("", "", biblia={**biblia, "titulo": "Saga larga", "saga": [f"Capítulo {i}" for i in range(20)]})
assert len(s4["saga"]) == serie.MAX_SAGA and any("12 primeros capítulos" in a for a in s4["avisos"]), s4["avisos"]
# La IA de la app con la respuesta cortada (la gratis corta las largas, y la saga va al final): sin plan, no uno roto
# que empezaba otra saga sin cerrar esta, y dicho. Cortada: lo dice el servicio (vigilar_corte), o el último capítulo
# sin punto donde los otros lo llevan, o capítulos partidos a mitad de frase (una saga en un solo texto, por comas;
# con saltos de línea se parte por líneas en ia._normalizar: pruebas/textos). Un plan corto pero entero (el usuario
# pidió 4 capítulos) o escrito todo sin puntos, se queda
texto_antes = ia.texto_json


def con_saga(saga, cortar=False):
    def falsa(i, p, e, **k):
        if cortar:
            ia._CORTE.get().append("length")
        return {**pensar(i, p, e), "saga": saga}
    ia.texto_json = falsa
    try:
        return serie.crear_serie("Plan", "idea")
    finally:
        ia.texto_json = texto_antes


for saga, cortar, queda in ((["Uno.", "Dos.", "Tres."], True, False),
                            ([f"Paso {i}." for i in range(1, 7)] + ["Kaito descubre que la esp"], False, False),
                            (["Llegan al pueblo", "descubren la traición y huyen."], False, False),
                            (["Kaito llega al pueblo", "Yara lo traiciona y huyen al bosque."], False, False),
                            (["Kaito llega al pueblo y conoce a Yara. Yara lo traiciona",
                              "Brutus lo captura y Kaito escapa. En el bosque", "Kaito entrena con el ermitaño. Vuelve",
                              "derrota a Brutus y libera a Yara."], False, False),  # solo el último cierra la frase
                            (["Kaito llega", "Yara traiciona.", "Brutus ataca", "Final."], False,
                             True),  # con puntos sueltos: no es una frase partida
                            (["Kaito llega al pueblo", "Yara lo traiciona", "¿Quién lo vigila?"], False, True),
                            (["Kaito arrives", "Yara betrays him", "A new enemy rises..."], False, True),  # títulos
                            (["Kaito llega al pueblo y conoce a Yara", "pero ella lo traiciona",
                              "Brutus lo captura. ¿Podrá escapar?"], False, False),  # un solo texto con su gancho
                            (["Kaito llega", "Yara lo traiciona", "Brutus lo captura", "¿podrá escapar?"], False,
                             False),
                            (["Kaito llega al pueblo. Yara lo traiciona. Brutus ataca. Huyen al bosque."], False,
                             False),  # la saga entera en un solo texto: un solo «capítulo»
                            (["El iPhone de Ana desaparece en la escuela.", "iPhone despierta en casa de Leo.",
                              "iPhone vuelve con Ana."], False, True),  # un nombre en minúscula tras un punto
                            (["Uno.", "Dos.", "Tres.", "Cuatro."], False, True),
                            ([f"Paso {i}" for i in range(1, 7)], False, True)):
    hecha = con_saga(saga, cortar)
    rota = any("llegó roto" in a for a in hecha["avisos"])
    assert hecha["saga"] == (saga if queda else []) and rota != queda, (saga, hecha["saga"], hecha["avisos"])
# Más capítulos que el tope (el usuario pidió 15): los 12 primeros, y dicho
hecha = con_saga([f"Paso {i}." for i in range(1, 16)])
assert len(hecha["saga"]) == serie.MAX_SAGA and any("12 primeros capítulos" in a for a in hecha["avisos"]), hecha
# La saga de un agente: se mira cómo vino. En una sola línea (con o sin comas) o un solo capítulo, no se sigue; con
# saltos de línea, uno por línea; sus apuntes en minúscula y sin punto son una lista de verdad, y se quedan
for nombre, saga, queda in (("Una línea", "Llegan al pueblo, Kaito descubre la traición, Yara huye.", None),
                            ("Una línea JSON", "Llegan al pueblo, Kaito descubre la traición, Yara huye.", None),
                            ("Un capítulo", ["Kaito llega, Yara traiciona y huyen."], None),
                            ("Por líneas", "Kaito llega.\nYara traiciona.\nHuyen.",
                             ["Kaito llega.", "Yara traiciona.", "Huyen."]),
                            ("Apuntes", ["Kaito arrives in the village", "the elders reveal the curse",
                                         "Yara betrays him", "the final duel"], True)):
    escrita = {**biblia, "titulo": f"Saga {nombre}", "saga": saga}
    s6 = serie.crear_serie("", "", biblia=json.dumps(escrita) if nombre.endswith("JSON") else escrita)
    rota = any("llegó roto" in a for a in s6["avisos"])
    assert s6["saga"] == ([] if queda is None else saga if queda is True else queda) and rota == (queda is None), s6
# Los capítulos en orden de número: «100» no va entre «10» y «11» (el 101 retomaba desde el 99)
orden = tmp / "orden"
for n in (2, 10, 100, 11, 99):
    (orden / "episodios" / f"{n:02d}").mkdir(parents=True)
    diseno.escribir_json(orden / "episodios" / f"{n:02d}" / "episodio.json", {"titulo": f"C{n}", "resumen": "r"})
    diseno.escribir_json(orden / "episodios" / f"{n:02d}" / "guion.json", {"titulo": "t", "resumen": "r", "planos": [
        {"descripcion": f"plano final del {n}", "personajes": [], "habla": "Narrador", "texto": f"Fin del {n}."}]})
lista = serie._episodios(orden)
assert [e["numero"] for e in lista] == [2, 10, 11, 99, 100], lista
final = serie._final(lista, 101)
assert final.startswith("(del capítulo 100)\n") and "Fin del 100." in final and "Fin del 99." not in final, final
assert "Fin del 11." in serie._final(lista, 12)  # con un hueco, el de número más alto de antes, con su número
(orden / "episodios" / "100" / "guion.json").write_text("{roto", encoding="utf-8")
assert serie._final(lista, 101) == "(el guion del capítulo 100 no se pudo leer: sigue desde su resumen)"
assert serie._final(lista, 2) == ""  # el primero: «(es el primero)» lo pone quien lo usa
# Si se pasa de 2.500 letras, se pierden los planos más antiguos: el último es desde donde se retoma
largos = [{"descripcion": "d" * 200, "personajes": [], "habla": "Narrador", "texto": f"{i} " + "t" * 290}
          for i in range(6)]
diseno.escribir_json(orden / "episodios" / "99" / "guion.json", {"titulo": "t", "resumen": "r", "planos": largos})
final = serie._final(lista, 100)
assert len(final) <= 2500 + 30 and "5 ttt" in final and "0 ttt" not in final, len(final)
# Con la IA gratis sin clave (unas 15.000 letras por pedido) se le manda un pedido más corto: menos pasado y solo el
# plan de cerca. Las demás IA reciben el entero
cortos, cabe_real, texto_real = [], ia.cabe_gratis, ia.texto_json
ia.cabe_gratis = lambda instrucciones, pedido, esquema: "- Capítulo 1:" not in instrucciones  # solo el más corto
ia.texto_json = lambda i, p, e, **k: cortos.append((i, ia._CORTO.get()())) or pensar(i, p, e)
s5 = serie.crear_serie("", "", biblia={**biblia, "titulo": "Saga corta", "saga": [f"Paso {i}." for i in range(1, 9)]})
try:
    for _ in range(5):
        serie.crear_episodio("Saga corta", guion={"titulo": "Hecho", "resumen": "r", "planos": [  # 5 ya hechos
            {"descripcion": "P0 runs", "personajes": ["P0"], "habla": "P0", "texto": "¡Vamos!"}]})
    serie.crear_episodio("Saga corta", planos=2)  # el 6.º lo escribe la IA
finally:
    ia.cabe_gratis, ia.texto_json = cabe_real, texto_real
    serie.CARPETA = series_antes
entera, (corta, _) = cortos[-1][0], cortos[-1][1]
assert "- Capítulo 1: Paso 1." in entera and "→ Capítulo 6: Paso 6." in entera
assert "- Capítulo 1: Paso 1." not in corta and "- Capítulo 5: Paso 5.\n→ Capítulo 6: Paso 6.\n- Capítulo 7: Paso 7." \
    in corta and len(corta) < len(entera), corta
antes = len(pedidos)  # el capítulo del agente, sin pedir nada a la IA de la app
cap = {"titulo": "Uno", "resumen": "r", "planos": [
    {"descripcion": "P0 runs", "personajes": ["P0"], "habla": "P0", "texto": "¡Vamos!"}]}
e = serie.crear_episodio("Escrita por Claude", guion=cap)
assert len(pedidos) == antes and e["titulo"].endswith("Capítulo 1")
assert json.loads((Path(e["carpeta"]) / "guion.json").read_text(encoding="utf-8"))["titulo"] == "Uno"
imagenes.clear()
serie.crear_episodio("Escrita por Claude", numero=1, guion={**cap, "titulo": "Uno bis"})  # reescribe el 1
assert len(imagenes) == 1  # guion nuevo: imagen nueva (no la del guion anterior)
assert "sin_revision" not in json.loads((Path(e["carpeta"]) / "guion.json").read_text(encoding="utf-8"))
# El guion que trae un agente por MCP (con la revisión apagada) queda apuntado: al rehacer el capítulo tampoco se
# manda a la IA de texto de la app (se le prometió); el que escribe la app no lleva esa marca
with revision.apagada():
    serie.crear_episodio("Escrita por Claude", numero=1, guion={**cap, "titulo": "Uno MCP"})
assert json.loads((Path(e["carpeta"]) / "guion.json").read_text(encoding="utf-8"))["sin_revision"] is True
falla(serie.crear_episodio, "Escrita por Claude", guion={"planos": "no"})


# ---------- Video animado con voz (Gemini Omni), sin red ----------
assert claves.elegir_modelo_video_voz(["models/gemini-2.5-pro", "models/veo-3.1"]) is None
assert claves.elegir_modelo_video_voz(["models/gemini-omni-1.1-flash", "models/gemini-omni-2-flash",
                                       "models/gemini-omni-flash-preview"]) == "gemini-omni-2-flash"
# Solo Flash estable (el de precio conocido: el costo que se avisa es el real), y 1.10 es más nuevo que 1.9
assert claves.elegir_modelo_video_voz(["gemini-omni-2.0-flash", "gemini-omni-2.0-pro"]) == "gemini-omni-2.0-flash"
assert claves.elegir_modelo_video_voz(["gemini-omni-2.0-pro-preview", "gemini-omni-2.0-pro"]) is None
assert claves.elegir_modelo_video_voz(["gemini-omni-1.9-flash", "gemini-omni-1.10-flash"]) == "gemini-omni-1.10-flash"


class Respuesta:
    def __init__(self, datos, codigo=200):
        self.datos, self.status_code, self.is_error = datos, codigo, codigo >= 400
        self.text = json.dumps(datos)

    def json(self):
        return self.datos

    def raise_for_status(self):
        pass


red, bajadas = [], []
uri, estado_omni, rechazo = f"{ia.API_GEMINI}/files/abc-123:download?alt=media", "ACTIVE", None


def get(url, **k):
    red.append(("GET", url, k))
    if url.endswith("/models"):
        return Respuesta({"models": [{"name": f"models/{m}"} for m in (
            "gemini-flash-latest", "gemini-omni-1.1-flash", "gemini-omni-1.5-pro", "gemma-4")]})
    return Respuesta({"state": estado_omni})


def post(url, **k):
    red.append(("POST", url, k))
    if rechazo:
        return Respuesta(rechazo, 400)
    return Respuesta({"id": "int-7", "outputs": [{"type": "text", "text": "ok"}, {"type": "video", "uri": uri}]})


def bajar(url, cabeceras, **k):
    bajadas.append((url, cabeceras))
    return b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64


http_real = ia.httpx.get, ia.httpx.post, ia.httpx.delete, claves.cargar, ia.seguro.descargar
ia.httpx.get, ia.httpx.post, ia.seguro.descargar = get, post, bajar
ia.httpx.delete = lambda url, **k: red.append(("DELETE", url, k))
claves.cargar = lambda: {"gemini": {"proveedor": "gemini", "clave": "AIzaPrueba"}}
try:
    foto = tmp / "foto.png"
    dibujar("", 64, 64, foto)
    clip = ia.video_hablado("una manzana dice hola", "1:1", tmp / "omni.mp4", foto)
    assert clip.is_file() and red[0][1].endswith("/models")  # se pregunta qué modelos tiene la clave
    cuerpo = red[1][2]["json"]
    assert red[1][1] == f"{ia.API_GEMINI}/interactions" and cuerpo["model"] == "gemini-omni-1.1-flash"  # Pro no
    assert cuerpo["store"] and cuerpo["response_format"]["aspect_ratio"] == "16:9"  # 1:1 sale de 16:9 recortado
    assert cuerpo["input"][0]["type"] == "image" and cuerpo["input"][0]["mime_type"] == "image/png"
    assert bajadas == [(f"{ia.API_GEMINI}/files/abc-123:download?alt=media", {"x-goog-api-key": "AIzaPrueba"})]
    borrados = [u for m, u, _ in red if m == "DELETE"]  # ni el video ni la petición (con la foto) se quedan en Google
    assert borrados == [f"{ia.API_GEMINI}/files/abc-123", f"{ia.API_GEMINI}/interactions/int-7"]
    red.clear()
    ia.video_hablado("otra", "9:16", tmp / "omni2.mp4")
    assert not any(u.endswith("/models") for _, u, _ in red)  # el modelo se pregunta una vez por sesión
    assert red[0][2]["json"]["input"] == "otra" and red[0][2]["json"]["response_format"]["aspect_ratio"] == "9:16"
    red.clear()
    estado_omni = "FAILED"  # Google lo hizo y no se pudo bajar: se cobra igual, y lo guardado también se borra
    assert falla(ia.video_hablado, "x", "9:16", tmp / "omni4.mp4", error=ia.Cobrado)
    assert len([u for m, u, _ in red if m == "DELETE"]) == 2
    estado_omni, rechazo = "ACTIVE", {"error": {"message": "billing not enabled"}}
    assert "billing not enabled" in falla(ia.video_hablado, "x", "9:16", tmp / "omni5.mp4", error=RuntimeError)
    rechazo = None
    uri = "https://ladron.example/files/abc:download"  # la clave nunca viaja a una dirección de la respuesta
    bajadas.clear()
    assert "inesperada" in falla(ia.video_hablado, "x", "9:16", tmp / "omni3.mp4", error=RuntimeError)
    assert not bajadas
finally:
    ia.httpx.get, ia.httpx.post, ia.httpx.delete, claves.cargar, ia.seguro.descargar = http_real
assert not desde_prompt.con_voz_propia()  # sin clave de Gemini: imágenes con narración, como siempre
hechos = len(list(desde_prompt.PROYECTOS.iterdir()))
falla(desde_prompt.generar, "", guion=mio, animado=True, error=ia.SinClave)
assert len(list(desde_prompt.PROYECTOS.iterdir())) == hechos  # se avisa antes de crear (y gastar) nada

pedidos_omni = []


def omni(prompt, formato, destino, referencia=None, quien=None):
    pedidos_omni.append(prompt)
    if "sunset" in prompt:
        raise ia.Cobrado("se cortó la descarga")  # Google lo hizo (y lo cobró) pero no llegó
    video.ffmpeg("-f", "lavfi", "-i", "testsrc=s=360x640:d=3:r=24", "-f", "lavfi", "-i", "sine=f=440:d=3",
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", destino)
    return destino


omni_real, transcribir_real, animar_real = ia.video_hablado, ia.transcribir, ia.video_desde_imagen
ia.video_hablado, ia.video_desde_imagen = omni, lambda *a, **k: None  # la escena que falla: sin animar (sería red)
ia.transcribir = lambda audio, idioma=None, pista=None, **k: [{"palabra": "Hola.", "inicio": 0.2, "fin": 1.0}]
claves.cargar = lambda: {"gemini": {"proveedor": "gemini", "clave": "AIzaPrueba"}}
try:
    assert not desde_prompt.con_voz_propia()  # la IA de video en «No usar»: tampoco con voz
    claves.elegir_por_defecto("video", "auto")
    assert desde_prompt.con_voz_propia()  # con Gemini conectado, la casilla de Crear sale marcada (y avisa del costo)
    # Lo de pago solo pedido de verdad: sin decirlo, o con «"false"» o «1» que escriba una IA, va lo gratis
    for valor in (None, "false", 1):
        r = desde_prompt.generar("", "9:16", 16, guion=mio, **({} if valor is None else {"animado": valor}))
        assert not pedidos_omni and Path(r["resultados"][0]["archivo"]).is_file()
    json.loads(herramientas.crear_video("", segundos=15, guion=json.dumps(mio)))
    assert not pedidos_omni  # tampoco desde el Director o un agente MCP que no lo pida
    hechos = len(list(desde_prompt.PROYECTOS.iterdir()))
    falla(desde_prompt.generar, "", "3:4", 16, guion=mio, animado=True)  # formato raro: antes de pagar nada
    assert not pedidos_omni and len(list(desde_prompt.PROYECTOS.iterdir())) == hechos
    # Sobran escenas: se quitan las del medio y se conserva el cierre (la última)
    largo = {**mio, "escenas": mio["escenas"][:1] + [{"narracion": "Sobra.", "imagen": "extra"}] * 3
             + mio["escenas"][1:]}
    antes = len(voces)
    r = desde_prompt.generar("", "9:16", 16, guion=largo, animado=True)
    assert len(pedidos_omni) == 2 and "a sunset" in pedidos_omni[1]  # 16 s = 2 escenas de 8 s: ni una de más
    assert '"Hola."' in pedidos_omni[0] and "lip sync" in pedidos_omni[0] and "a beach" in pedidos_omni[0]
    assert len(voces) == antes + 1  # solo la escena que falló lleva narración
    final = Path(r["resultados"][0]["archivo"])
    assert final.is_file() and 2.8 < video.duracion(final) < 3.5  # el clip de 3 s se corta al acabar de hablar
    assert any("se usaron 2" in a for a in r["avisos"])
    assert any("2" in a and "se cortó la descarga" in a for a in r["avisos"])
    assert any("escenas animadas con voz (2)" in a and "US$" in a for a in r["avisos"])  # la que se cobró sin llegar también cuenta
    # Reintentar en la misma carpeta (ejemplos/crear.py): las escenas ya hechas no se vuelven a pagar
    pedidos_omni.clear()
    desde_prompt.clips_hablados(json.loads((Path(r["carpeta"]) / "guion.json").read_text(encoding="utf-8")),
                                Path(r["carpeta"]), "9:16", lambda *a: None, None, [])
    assert len(pedidos_omni) == 1 and "a sunset" in pedidos_omni[0]
    # Si el montaje falla después de pagar, el gasto no se pierde de vista
    pedidos_omni.clear()
    montar_real = desde_prompt.montar
    desde_prompt.montar = lambda *a, **k: (_ for _ in ()).throw(OSError("disco lleno"))
    try:
        error = falla(desde_prompt.generar, "", "9:16", 16, guion=mio, animado=True, error=RuntimeError)
        assert "disco lleno" in error and "US$" in error
    finally:
        desde_prompt.montar = montar_real
    escenas, costo = desde_prompt.costo_hablado(600)
    assert escenas == desde_prompt.MAX_HABLADAS and abs(costo - escenas) < 1e-6  # tope: ~US$1 por escena
finally:
    ia.video_hablado, ia.transcribir, ia.video_desde_imagen = omni_real, transcribir_real, animar_real
    claves.cargar = http_real[3]
    claves.elegir_por_defecto("video", "ninguno")

# ---------- La página ----------
from ui.paginas.serie import PaginaSerie  # noqa: E402

pagina = PaginaSerie()
pagina.resize(1100, 1000)
pagina.show()
assert pagina.series.count() == 4 and pagina.series.currentData() is None and pagina.nueva.isVisible()
la_ia = next(i for i in range(1, 4) if pagina.series.itemData(i)["titulo"] == "La IA eligió")
pagina.series.setCurrentIndex(la_ia)
assert pagina.elegida.isVisible() and not pagina.nueva.isVisible()
assert pagina.capitulos.count() == 2 and pagina.fila_personajes.count() == 4  # 3 personajes y el espacio
pagina.capitulos.setCurrentRow(0)
assert pagina.reproductor.isVisible() and pagina.reproductor.resultados[0]["archivo"].endswith("video_final.mp4")
pagina.reproductor.player.stop()
pagina.recargar()
assert pagina.series.currentIndex() == la_ia  # recargar no pierde la serie elegida
pagina.grab()
# Mientras saca cuadros, el botón no vuelve a activarse ni un segundo clic suelta el hilo (eso tumbaba la app)
import threading  # noqa: E402

from ui.comun import Tarea  # noqa: E402

soltar = threading.Event()
pagina.tarea_cuadros = enmarcha = Tarea(lambda aviso: soltar.wait(5) and {"carpeta": str(tmp)})
enmarcha.start()
pagina.recargar()
assert not pagina.cuadros_btn.isEnabled()
pagina.capitulos.setCurrentRow(0)
pagina._cuadros()
assert pagina.tarea_cuadros is enmarcha
pagina.reproductor.player.stop()
soltar.set()
enmarcha.wait(5000)
app.processEvents()

# ---------- Dibujos animados sin cuota de imágenes: nada de capítulos de manchas de color ----------
from PySide6.QtCore import QEvent, QPoint  # noqa: E402
from PySide6.QtWidgets import QLabel, QPushButton, QScrollArea  # noqa: E402


def sin_cuota(prompt, ancho, alto, destino):
    imagenes.append(prompt)
    raise RuntimeError("429 Too Many Requests: daily free allocation of 10,000 neurons")


ia.imagen = sin_cuota
imagenes.clear()
g = serie.crear_serie("Gato pirata", "Un gato pirata miedoso y su loro", "Cartoon 2D", personajes=2)
assert g["faltan_laminas"] == ["Kaito", "Yara"] and len(imagenes) == 2  # la serie queda; las láminas, para después
assert "Estilo de dibujo: 2D cartoon style" in pedidos[-1][1] and serie.FALTAS in pedidos[-1][0]
assert all("single character only, centered, no text, no letters" in i for i in imagenes)
imagenes.clear()
assert "cuota" in falla(serie.crear_episodio, "Gato pirata", "Encuentran un mapa", planos=4, error=RuntimeError)
instrucciones = pedidos[-1][0]
assert "NO describas la ropa" in instrucciones and serie.ESTILOS["Cartoon 2D"] in instrucciones
assert serie.FALTAS in instrucciones and "{estilo}" not in instrucciones
assert len(imagenes) == 4 and all("characters fully inside the central band, no text" in i for i in imagenes)
ep = Path(g["carpeta"]) / "episodios" / "01"
assert not (ep / "video_final.mp4").exists() and (ep / "guion.json").is_file()
assert json.loads((ep / "episodio.json").read_text(encoding="utf-8"))["estado"] == "sin_dibujos"


def la_serie(titulo):
    return next(x for x in serie.listar() if x["titulo"] == titulo)


cap = la_serie("Gato pirata")["episodios"][0]
assert (cap["estado"], cap["planos"], cap["miniatura"]) == ("sin_dibujos", 4, "")
assert [p["imagen"] for p in serie.guion_grafico(str(ep))] == [""] * 4
# Un capítulo de antes de guardar el estado y sin ningún dibujo no sale como «listo»: se cuentan los dibujos
viejo = Path(g["carpeta"]) / "episodios" / "07"
viejo.mkdir()
(viejo / "guion.json").write_text((ep / "guion.json").read_text(encoding="utf-8"), encoding="utf-8")
diseno.escribir_json(viejo / "episodio.json", {"numero": 7, "titulo": "Viejo", "resumen": ""})
assert next(e for e in la_serie("Gato pirata")["episodios"] if e["numero"] == 7)["estado"] == "sin_dibujos"
diseno.escribir_json(viejo / "episodio.json", {"numero": 7, "titulo": "Viejo", "resumen": "", "estado": "listo"})
assert next(e for e in la_serie("Gato pirata")["episodios"] if e["numero"] == 7)["estado"] == "sin_dibujos"
shutil.rmtree(viejo)

# La página lo enseña como «Sin dibujos», con su guion gráfico y sin video; y deja dibujar las láminas que faltan
pagina.recargar()
pagina.series.setCurrentIndex(next(i for i in range(1, pagina.series.count())
                                   if pagina.series.itemData(i)["titulo"] == "Gato pirata"))
QApplication.sendPostedEvents(None, QEvent.DeferredDelete)  # lo que se quitó al cambiar de serie


def botones(lay, texto):
    cajas = [lay.itemAt(k).widget() for k in range(lay.count()) if lay.itemAt(k).widget()]
    return [b for c in cajas for b in c.findChildren(QPushButton) if b.text() == texto], cajas


assert "Sin dibujos" in pagina.capitulos.item(0).text()
assert len(botones(pagina.fila_personajes, "Dibujar con IA")[0]) == 2
pagina.capitulos.setCurrentRow(0)
dibujar_btns, vinetas = botones(pagina.tablero, "Rehacer plano")
assert pagina.estudio.isVisible() and len(vinetas) == len(dibujar_btns) == 4 and not pagina.reproductor.isVisible()
assert pagina.rehacer_btn.isEnabled() and pagina.rehacer_btn.text() == "Dibujar lo que falta"
assert ["Dibujos animados"] == [w.text() for w in pagina.findChildren(QLabel) if w.objectName() == "titulo"]

# ---------- Vuelve la cuota: la lámina que falta, lo que falta del capítulo y un solo plano ----------
ia.imagen = dibujar
imagenes.clear()
botones(pagina.fila_personajes, "Dibujar con IA")[0][0].click()  # Kaito, con la IA y en segundo plano
pagina.tarea.wait(5000)
app.processEvents()
QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
assert len(imagenes) == 1 and "Kaito" in imagenes[0] and serie.lamina(Path(g["carpeta"]), {"id": "p1"}).is_file()
assert len(botones(pagina.fila_personajes, "Dibujar con IA")[0]) == 1  # solo le falta a Yara
assert pagina.capitulos.currentRow() == 0  # el capítulo sigue elegido
r = serie.dibujar_lamina("Gato pirata", "Yara")
assert len(imagenes) == 2 and all(p["lamina"] for p in r["personajes"])
falla(serie.dibujar_lamina, "Gato pirata", "Nadie")


def a_medias(prompt, ancho, alto, destino):
    return sin_cuota(prompt, ancho, alto, destino) if destino.name.endswith("_02.png") else dibujar(prompt, ancho,
                                                                                                    alto, destino)


ia.imagen = a_medias
antes = len(pedidos)
r = serie.crear_episodio("Gato pirata", numero=1)  # «Dibujar lo que falta»: el mismo guion, sin la IA de texto
assert len(pedidos) == antes and r["estado"] == "incompleto" and Path(r["resultados"][0]["archivo"]).is_file()
assert any("Dibujar lo que falta" in a for a in r["avisos"]) and la_serie("Gato pirata")["episodios"][0]["estado"] \
    == "incompleto"
ia.imagen = dibujar
imagenes.clear()
voces.clear()
r = serie.crear_episodio("Gato pirata", numero=1)
assert r["estado"] == "listo" and len(imagenes) == 1 and len(voces) == 1  # los planos que ya estaban, tal cual
assert [Path(p["imagen"]).name for p in serie.guion_grafico(str(ep))] == [f"video_final_imagen_{i:02d}.png"
                                                                          for i in range(4)]
assert la_serie("Gato pirata")["episodios"][0]["miniatura"].endswith("video_final_imagen_00.png")
# Sin cuota otra vez: el plano que no sale repite el dibujo anterior aunque ese se reuse, no un fondo de color
for i in (1, 2):
    (ep / f"video_final_imagen_{i:02d}.png").unlink()
ia.imagen = sin_cuota
r = serie.crear_episodio("Gato pirata", numero=1)
assert r["estado"] == "incompleto" and not any("fondo de color" in a for a in r["avisos"])
assert any("escena 2" in a and "la imagen anterior" in a for a in r["avisos"])
ia.imagen = dibujar
assert serie.crear_episodio("Gato pirata", numero=1)["estado"] == "listo"
# Rehacer un plano: 1 imagen nueva y las demás se conservan
otras = {i: (ep / f"video_final_imagen_{i:02d}.png").stat().st_mtime_ns for i in (0, 2, 3)}
proyectos = len(list(edicion.CARPETA.iterdir()))
imagenes.clear()
voces.clear()
r = serie.rehacer_plano(str(ep), 1, texto="¡Un mapa en el calcetín!")
assert len(imagenes) == 1 and len(voces) == 1 and r["estado"] == "listo"
assert Path(r["resultados"][0]["archivo"]).is_file()
assert {i: (ep / f"video_final_imagen_{i:02d}.png").stat().st_mtime_ns for i in (0, 2, 3)} == otras
assert serie.guion_grafico(str(ep))[1]["texto"] == "¡Un mapa en el calcetín!"
# ...y pone al día su proyecto del editor, sin dejar otro cada vez (salvo que lo retocaras: eso no se pisa)
assert len(list(edicion.CARPETA.iterdir())) == proyectos
retocado = Path(r["edicion"]) / "proyecto.json"
os.utime(retocado, (retocado.stat().st_mtime + 60,) * 2)
mio_ed = retocado.read_bytes()
r = serie.rehacer_plano(str(ep), 1)
assert len(list(edicion.CARPETA.iterdir())) == proyectos + 1 and retocado.read_bytes() == mio_ed
# Sin cuota: el plano bueno, su guion y el video se quedan como estaban
ia.imagen = sin_cuota
quietos = [ep / n for n in ("video_final_imagen_01.png", "video_final_escena_01.mp4", "video_final.mp4", "guion.json")]
fechas = [f.stat().st_mtime_ns for f in quietos]
assert "Se quedó como estaba" in falla(serie.rehacer_plano, str(ep), 1, texto="Otro", error=RuntimeError)
assert [f.stat().st_mtime_ns for f in quietos] == fechas and not list(ep.glob("plano_nuevo*"))
assert serie.guion_grafico(str(ep))[1]["texto"] == "¡Un mapa en el calcetín!"
assert la_serie("Gato pirata")["episodios"][0]["estado"] == "listo"
# Cerrando la app con el dibujo nuevo ya hecho: el plano, su guion y su escena se quedan como estaban (como avisa el
# diálogo de cerrar), y no sobra el dibujo aparte
from motor import guardia  # noqa: E402


def y_cerrar(prompt, ancho, alto, destino):
    dibujar(prompt, ancho, alto, destino)
    guardia.cerrando.set()
    raise RuntimeError("Cancelado")


ia.imagen = y_cerrar
try:
    assert "Se quedó como estaba" in falla(serie.rehacer_plano, str(ep), 1, texto="Al cerrar", error=RuntimeError)
finally:
    guardia.cerrando.clear()
    ia.imagen = dibujar
assert [f.stat().st_mtime_ns for f in quietos] == fechas and not list(ep.glob("plano_nuevo*"))
assert serie.guion_grafico(str(ep))[1]["texto"] == "¡Un mapa en el calcetín!"
# El plano nuevo ya está, pero montar falla (o se cierra la app a mitad): el capítulo queda «incompleto» y «Dibujar lo
# que falta» lo termina sin otro dibujo (antes salía «listo» con el video viejo, y solo otro «Rehacer» lo arreglaba)
montar_real = desde_prompt.montar
desde_prompt.montar = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("sin cuota de voz"))
imagenes.clear()
try:
    assert "Dibujar lo que falta" in falla(serie.rehacer_plano, str(ep), 1, error=RuntimeError)
finally:
    desde_prompt.montar = montar_real
capitulo = la_serie("Gato pirata")["episodios"][0]
assert capitulo["estado"] == "incompleto" and capitulo["por_montar"] and len(imagenes) == 1
# Su precio: nada que dibujar (no 40 imágenes), y solo se anima el plano sin su escena (los demás se quedan)
assert serie.por_hacer("Gato pirata", 1) == (0, 1) and director.FOTOS["crear_episodio"]({"serie": "Gato pirata",
                                                                                          "numero": 1}) == 0
assert director.a_animar("crear_episodio", {"serie_nombre": "Gato pirata", "numero": 1}) == 1
assert serie.por_hacer("Gato pirata", 1, rehecho=0) == (0, 2)  # «Rehacer plano» en otro: anima los dos
assert {"imagen", "video"} & set(director.usos("crear_episodio", {"serie": "Gato pirata", "numero": 1})) == {"video"}
assert serie.por_hacer("No existe", 1) == (serie.MAX_PLANOS, serie.MAX_PLANOS)
# Con un guion nuevo no se rehace con lo guardado: se dibuja todo lo que pida
assert director.FOTOS["crear_episodio"]({"serie": "Gato pirata", "numero": 1, "guion": {"planos": []}}) == 12
aparte = serie._imagen(ep, 0).rename(ep / "aparte.png")
assert not la_serie("Gato pirata")["episodios"][0]["por_montar"]  # le falta un dibujo: la lista dice eso
aparte.rename(serie._imagen(ep, 0))
imagenes.clear()
assert serie.crear_episodio("Gato pirata", numero=1)["estado"] == "listo" and not imagenes
capitulo = la_serie("Gato pirata")["episodios"][0]
assert capitulo["estado"] == "listo" and not capitulo["por_montar"] and not (ep / serie.POR_MONTAR).exists()
# Nada que dibujar ni animar: no usa esas IA (ni avisa de Modal por escena, ni la para un video de pago sin saldo)
assert not {"imagen", "video"} & set(director.usos("crear_episodio", {"serie": "Gato pirata", "numero": 1}))
# Gasta 1 imagen aunque al capítulo le falten otras (esas, con «Dibujar lo que falta»)
ia.imagen = dibujar
(ep / "video_final_imagen_02.png").unlink()  # sin dibujo, con su escena
(ep / "video_final_imagen_03.png").unlink()  # sin dibujo ni escena
(ep / "video_final_escena_03.mp4").unlink()
imagenes.clear()
r = serie.rehacer_plano(str(ep), 0)
assert len(imagenes) == 1 and r["estado"] == "incompleto" and Path(r["resultados"][0]["archivo"]).is_file()
assert any("escena 4" in a and "Dibujar lo que falta" in a for a in r["avisos"])
assert serie.crear_episodio("Gato pirata", numero=1)["estado"] == "listo"
# Una escena más vieja que su dibujo (llegó cuando el trabajo ya había fallado) no se queda: se monta otra vez
escena0 = ep / "video_final_escena_00.mp4"
viejo = serie._imagen(ep, 0).stat().st_mtime - 60
os.utime(escena0, (viejo, viejo))
assert serie.por_hacer("Gato pirata", 1) == (0, 1)
# «Dibujar lo que falta» que se corta al montar también lo deja por montar, no «listo» con el video de antes
desde_prompt.montar = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("sin cuota de voz"))
try:
    falla(serie.crear_episodio, "Gato pirata", numero=1, error=RuntimeError)
finally:
    desde_prompt.montar = montar_real
assert la_serie("Gato pirata")["episodios"][0]["por_montar"]
assert serie.crear_episodio("Gato pirata", numero=1)["estado"] == "listo" and not (ep / serie.POR_MONTAR).exists()
assert escena0.stat().st_mtime >= serie._imagen(ep, 0).stat().st_mtime and serie.por_hacer("Gato pirata", 1) == (0, 0)
# Una escena que falla a medias (disco lleno) no se queda: la vez siguiente se monta otra vez, no se da por hecha
os.utime(escena0, (viejo, viejo))
escena_real = video.escena_de_imagen


def a_medias(img, audio, formato, palabras, destino, i):
    destino.write_bytes(b"a medias")
    raise RuntimeError("disco lleno")


video.escena_de_imagen = a_medias
try:
    falla(serie.crear_episodio, "Gato pirata", numero=1, error=Exception)
finally:
    video.escena_de_imagen = escena_real
assert not escena0.exists() and la_serie("Gato pirata")["episodios"][0]["por_montar"]
assert serie.crear_episodio("Gato pirata", numero=1)["estado"] == "listo" and escena0.is_file()
# Uno que una versión anterior dejó roto, sin marca (el plano rehecho sin su escena): tampoco sale «listo»
escena0.unlink()
capitulo = la_serie("Gato pirata")["episodios"][0]
assert capitulo["estado"] == "incompleto" and capitulo["por_montar"] and not (ep / serie.POR_MONTAR).exists()
assert serie.crear_episodio("Gato pirata", numero=1)["estado"] == "listo" and escena0.is_file()
# Rehacer un plano que se monta bien y luego falla otra cosa: ese error, no «no se pudo montar»
guardar_real = edicion.guardar
edicion.guardar = lambda *a, **k: (_ for _ in ()).throw(OSError("disco lleno"))
try:
    error = falla(serie.rehacer_plano, str(ep), 0, error=OSError)
finally:
    edicion.guardar = guardar_real
assert "disco lleno" in error and not (ep / serie.POR_MONTAR).exists()
falla(serie.rehacer_plano, str(ep), 4)
falla(serie.rehacer_plano, str(tmp), 0)  # solo carpetas de capítulos
falla(serie.rehacer_plano, r"\\atacante.example\s\ep", 0)
# Cerrando la app con el dibujo ya guardado: su escena no se monta con la imagen de otro plano (al rehacer, por ser
# más nueva que su dibujo, se daría por montada con el suyo y saldría «listo» con el plano equivocado)
(ep / "video_final_imagen_02.png").unlink()
(ep / "video_final_escena_02.mp4").unlink()
# el dibujo en este hilo, no adelantado en otro (que podría cerrar antes y cortar por otro sitio)
ia.imagen, gratis_real, desde_prompt._imagenes_gratis = y_cerrar, desde_prompt._imagenes_gratis, lambda: False
try:
    falla(serie.crear_episodio, "Gato pirata", numero=1, error=Exception)
finally:
    guardia.cerrando.clear()
    ia.imagen, desde_prompt._imagenes_gratis = dibujar, gratis_real
assert (ep / "video_final_imagen_02.png").is_file() and not (ep / "video_final_escena_02.mp4").exists()
assert la_serie("Gato pirata")["episodios"][0]["por_montar"]
assert serie.crear_episodio("Gato pirata", numero=1)["estado"] == "listo"
# Igual si se cierra mientras se pide el clip: la escena no se monta quieta (al rehacer pasaría por animada, y ese
# plano no se volvería a animar nunca)
(ep / "video_final_escena_02.mp4").unlink()


def clip_y_cerrar(*a, **k):
    guardia.cerrando.set()
    raise RuntimeError("Cancelado")


animar_antes, ia.video_desde_imagen = ia.video_desde_imagen, clip_y_cerrar
try:
    falla(serie.crear_episodio, "Gato pirata", numero=1, error=Exception)
finally:
    guardia.cerrando.clear()
    ia.video_desde_imagen = animar_antes
assert not (ep / "video_final_escena_02.mp4").exists() and la_serie("Gato pirata")["episodios"][0]["por_montar"]
assert serie.crear_episodio("Gato pirata", numero=1)["estado"] == "listo"
# Todas las escenas al día y falla al unir el video: solo la marca dice que aún no está montado
unir_real = video.unir
video.unir = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("disco lleno"))
try:
    falla(serie.crear_episodio, "Gato pirata", numero=1, error=Exception)
finally:
    video.unir = unir_real
assert all(serie._montada(ep, i, True) for i in range(len(serie.guion_grafico(str(ep)))))
capitulo = la_serie("Gato pirata")["episodios"][0]
assert capitulo["estado"] == "incompleto" and capitulo["por_montar"] and (ep / serie.POR_MONTAR).is_file()
assert serie.crear_episodio("Gato pirata", numero=1)["estado"] == "listo"
# Otros alfabetos: «犬の話 2» no abre «猫の海賊 2» (al compararlos se quedaban en «2»), aunque esa sea más vieja; «»
# no abre ninguna (y dice cuáles hay), y dos escritas casi igual no se adivinan
carpeta_gato, datos_gato = serie._abrir("Gato pirata")
otras = {"a-neko": "猫の海賊 2", "b-inu": "犬の話 2", "c-kot": "Кот-пират", "d-pyos": "Пёс-детектив",
         "e-uno": "Duelo", "f-dos": "duelo"}
for carpeta_otra, titulo in otras.items():
    (carpeta_gato.parent / carpeta_otra).mkdir()
    (carpeta_gato.parent / carpeta_otra / "serie.json").write_text(json.dumps({**datos_gato, "titulo": titulo}),
                                                                    encoding="utf-8")
try:
    for carpeta_otra, titulo in otras.items():
        assert serie._abrir(titulo)[0].name == carpeta_otra, titulo
    assert serie._abrir("猫の海賊")[0].name == "a-neko" and serie._abrir("кот-пират")[0].name == "c-kot"
    assert "Hay:" in falla(serie._abrir, "") and "Hay:" in falla(serie._abrir, "犬の物語")
    assert "e-uno; f-dos" in falla(serie._abrir, "DUELO")  # «Duelo» o «duelo»: no se adivina, se dice cómo elegir
    assert serie._abrir("кот пират")[0].name == "c-kot" and serie._abrir("«犬の話 2»")[0].name == "b-inu"
finally:
    for carpeta_otra in otras:
        shutil.rmtree(carpeta_gato.parent / carpeta_otra)
# Personajes de otros alfabetos: cada uno con su aspecto y su voz (antes, todos con los del último)
kenji, yuki = ({**datos_gato["personajes"][0], "id": "kenji", "nombre": "ケンジ", "voz": "voz-kenji"},
               {**datos_gato["personajes"][0], "id": "yuki", "nombre": "ユキ", "voz": "voz-yuki"})
escena_ja = serie._escenas({**datos_gato, "personajes": [kenji, yuki]}, {"planos": [
    {"descripcion": "x", "personajes": ["ケンジ"], "habla": "ユキ", "texto": "こんにちは"},
    {"descripcion": "y", "personajes": [], "habla": "", "texto": "…"}]})
assert escena_ja[0]["voz"] == "voz-yuki" and escena_ja[0]["ref"]["id"] == "kenji"
assert escena_ja[1]["voz"] == datos_gato["narrador"]
# Un emoji delante se puede omitir, y un nombre que solo es signos se encuentra a sí mismo
lola, misterio = ({**kenji, "id": "lola", "nombre": "👑 Reina Lola", "voz": "voz-lola"},
                  {**kenji, "id": "nadie", "nombre": "???", "voz": "voz-misterio"})
escena_lola = serie._escenas({**datos_gato, "personajes": [lola, misterio]}, {"planos": [
    {"descripcion": "z", "personajes": ["reina lola"], "habla": "???", "texto": "…"}]})
assert escena_lola[0]["ref"]["id"] == "lola" and escena_lola[0]["voz"] == "voz-misterio"

# ---------- La página: guion gráfico de 4 planos y «Rehacer plano» con su número ----------
serie.crear_episodio("Gato pirata", planos=4)
pagina.recargar()
assert pagina.capitulos.count() == 2 and "·" not in pagina.capitulos.item(0).text()  # ya no le falta nada
pagina.capitulos.setCurrentRow(1)
QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
rehacer_btns, vinetas = botones(pagina.tablero, "Rehacer plano")
assert len(vinetas) == 4 and pagina.reproductor.isVisible() and not pagina.rehacer_btn.isEnabled()
llamadas, rehacer_real = [], serie.rehacer_plano
serie.rehacer_plano = lambda episodio, i, aviso: llamadas.append((episodio, i)) or {
    "tipo": "episodio", "carpeta": episodio, "formato": "16:9", "resultados": []}
try:
    rehacer_btns[1].click()
    pagina.tarea.wait(5000)
    app.processEvents()
finally:
    serie.rehacer_plano = rehacer_real
capitulo2 = la_serie("Gato pirata")["episodios"][1]["carpeta"]
assert llamadas == [(capitulo2, 1)] and pagina.capitulos.currentRow() == 1
# A 1366x728 (la página en el visor de 1106x728 de app.py), el guion gráfico y el video se ven sin bajar
visor = QScrollArea()
visor.setWidgetResizable(True)
visor.setWidget(pagina)
visor.resize(1106, 728)
visor.show()
pagina.capitulos.setCurrentRow(-1)  # se entra a la serie sin capítulo elegido: arriba del todo
for _ in range(3):  # la página ya está en su sitio (como en la app) cuando se elige el capítulo
    app.processEvents()
visor.verticalScrollBar().setValue(0)
assert not pagina.estudio.isVisible()
pagina.capitulos.setCurrentRow(0)
for _ in range(3):
    app.processEvents()
arriba = pagina.estudio.mapTo(visor.viewport(), QPoint(0, 0)).y()
assert arriba >= 0 and arriba + pagina.estudio.height() <= visor.viewport().height(), (arriba, pagina.estudio.height())
assert pagina.reproductor.isVisible() and visor.verticalScrollBar().value() > 0
pagina.reproductor.player.stop()
# Sin cuota, el capítulo nuevo queda «Sin dibujos» y elegido, con «Dibujar lo que falta» a mano (lo pide el error)
import ui.comun  # noqa: E402
errores, error_real = [], ui.comun.mensaje_error
ui.comun.mensaje_error = lambda padre, titulo, texto: errores.append(texto)
ia.imagen = sin_cuota
try:
    pagina._crear_capitulo()
    pagina.tarea.wait(60000)
    app.processEvents()
finally:
    ui.comun.mensaje_error, ia.imagen = error_real, dibujar
assert errores and "Dibujar lo que falta" in errores[0] and pagina.capitulos.count() == 3
assert pagina.capitulos.currentRow() == 2 and "Sin dibujos" in pagina.capitulos.item(2).text()
assert pagina.rehacer_btn.isEnabled() and pagina.estudio.isVisible()

# ---------- Encontrar la serie y a sus personajes como los escribe la IA ----------
guardadas = Path(tempfile.mkdtemp(prefix="rafaga-series-"))
carpeta_real, serie.CARPETA = serie.CARPETA, guardadas
for titulo in ("El gato pirata", "El gato chef", "La gallina detective"):
    (guardadas / titulo).mkdir()
    (guardadas / titulo / "serie.json").write_text(json.dumps({"titulo": titulo, "personajes": [
        {"nombre": "Rafa el Pirata", "descripcion": "un gato naranja", "voz": "es-DO-EmilioNeural"},
        {"nombre": "Lucía", "descripcion": "una gaviota", "voz": "es-DO-RamonaNeural"}]}), encoding="utf-8")
try:
    assert serie._abrir("gallina")[1]["titulo"] == "La gallina detective"  # la única con esa palabra
    assert serie._abrir("EL GATO PIRATA")[1]["titulo"] == "El gato pirata"  # igual, sin mayúsculas
    error = falla(serie._abrir, "gato")  # dos posibles: no se adivina, se dice cuáles hay
    assert "Hay: «El gato chef»; «El gato pirata»; «La gallina detective»." in error, error
    assert "Hay:" in falla(serie._abrir, "rata")  # «rata» no es «pirata»: palabras enteras
    datos = serie._abrir("La gallina detective")[1]
    escenas = serie._escenas(datos, {"planos": [
        {"texto": "Hola.", "descripcion": "a ship", "personajes": ["RAFA EL PIRATA", "lucia"], "habla": "Rafa"},
        {"texto": "¿Qué?", "descripcion": "a deck", "personajes": ["Lucía"], "habla": "lucía"},
        {"texto": "Nada.", "descripcion": "the sea", "personajes": ["Pedro"], "habla": "Pedro"}]})
    rafa, lucia = datos["personajes"]
    assert escenas[0]["voz"] == rafa["voz"] and "Rafa el Pirata: un gato naranja" in escenas[0]["imagen"]
    assert "Lucía: una gaviota" in escenas[0]["imagen"] and escenas[1]["voz"] == lucia["voz"]
    assert escenas[2]["voz"] == datos["narrador"] and "Characters" not in escenas[2]["imagen"]  # nadie inventado
finally:
    serie.CARPETA = carpeta_real
# ---------- Con tu IA que ve: cada plano se mira antes de animarlo ----------
# El plano sin personaje se rehace gratis; el que lleva la lámina se edita con ella, y esa edición cobra: se dice, sin
# gastar otra. El capítulo que escribió un agente MCP no se mira, tampoco al rehacerlo desde la app
miradas, editados, aposta = [], [], []


def pensar_y_mirar(instrucciones, pedido, esquema, **k):
    if esquema is not revision.ESQUEMA:
        return pensar(instrucciones, pedido, esquema)
    texto = pedido[0]["text"] if isinstance(pedido, list) else pedido
    miradas.append(texto)
    aposta.append(("Kaito draws his sword" in texto, "láminas de referencia" in instrucciones))
    primera = sum(texto == m for m in miradas) == 1
    if primera and ("storm over a field" in texto or "Kaito draws his sword" in texto):
        return {"bien": False, "problema": "letras raras", "arreglo": "no text"}
    return {"bien": True, "problema": "", "arreglo": ""}


reales_revision = (ia.texto_json, ia.ortografia, ia.puede_referencia, ia.imagen_con_producto, ia.imagen)
ia.texto_json, ia.ortografia, ia.puede_referencia = pensar_y_mirar, lambda textos, *a, **k: list(textos), lambda: True
ia.imagen = dibujar
ia.imagen_con_producto = lambda p, ref, w, h, d, **k: editados.append(p) or dibujar(p, w, h, d)
claves.guardar({"proveedor": "anthropic", "clave": "sk-ant-api03-" + "a" * 40, "usos": ["texto"]})
claves.elegir_por_defecto("texto", "anthropic")
try:
    assert revision.activa()
    imagenes.clear()
    e3 = serie.crear_episodio("La IA eligió", planos=3)
    fotos = [m for m in miradas if m.startswith("Se pidió esta imagen")]
    assert len(fotos) == 4 and any(m.startswith("Video de") for m in miradas), miradas  # 3 planos, 1 rehecho
    assert sum(p.startswith("no text. storm over a field") for p in imagenes) == 1, imagenes  # gratis: rehecho
    assert len(editados) == 2 and not any(p.startswith("no text") for p in editados), editados  # con lámina: no
    assert any("la imagen de la escena 1 (letras raras) y se rehízo gratis" in a for a in e3["avisos"]), e3["avisos"]
    assert any("la imagen de la escena 2 (letras raras). No se rehízo porque tu IA de imágenes cobra" in a
               for a in e3["avisos"]), e3["avisos"]
    assert not list(Path(e3["carpeta"]).glob(".revision*"))
    assert (True, True) in aposta and (False, True) in aposta  # con lámina: lo que lleva escrito no es un fallo
    # La edición con la lámina falla en el plano de Kaito: sale sin ella, con la IA de imágenes gratis, así que se
    # rehace y no se dice que lleva la lámina; la nota de los planos sin lámina lo dice una vez (al rehacerlo se
    # dibujaba otra vez y salía repetido)
    miradas.clear()
    aposta.clear()
    ia.imagen_con_producto = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("402 sin saldo"))
    e4 = serie.crear_episodio("La IA eligió", planos=3)
    assert any("la imagen de la escena 2 (letras raras) y se rehízo gratis" in a for a in e4["avisos"]), e4["avisos"]
    assert any("falló (402 sin saldo): 2, 3. Los personajes" in a for a in e4["avisos"]), e4["avisos"]
    assert not any(con for _, con in aposta), aposta
    # «Rehacer» un plano también lo mira tu IA (antes llegaba al video sin mirarlo), y lo dice
    miradas.clear()
    r = serie.rehacer_plano(e3["carpeta"], 0)
    assert any("la imagen de la escena 1 (letras raras) y se rehízo gratis" in a for a in r["avisos"]), r["avisos"]
    assert not list(Path(e3["carpeta"]).glob("plano_nuevo*")) and not list(Path(e3["carpeta"]).glob(".revision*"))
    # Con la edición gratis (tu IA de imágenes sin saldo: edita Cloudflare), el plano con lámina se rehace; si esa
    # edición falla, se queda el primero con su lámina: no se redibuja sin ella ni deja sin lámina a los siguientes
    miradas.clear()
    imagenes.clear()
    gratis_real = revision.imagenes_gratis
    revision.imagenes_gratis = lambda con_referencia=False: True
    ia.imagen_con_producto = lambda p, ref, w, h, d, **k: (
        (_ for _ in ()).throw(RuntimeError("Cloudflare falló")) if p.startswith("no text") else dibujar(p, w, h, d))
    try:
        e5 = serie.crear_episodio("La IA eligió", planos=3)
    finally:
        revision.imagenes_gratis = gratis_real
    assert any("la imagen de la escena 2 (letras raras) y no se pudo rehacer (Cloudflare falló)" in a
               for a in e5["avisos"]), e5["avisos"]
    assert not any("sin la lámina" in a for a in e5["avisos"]), e5["avisos"]
    assert not any(p.startswith("no text. Kaito") for p in imagenes), imagenes
    # El capítulo del agente (guion.json con su marca), rehecho desde la app sin guion: ni una mirada
    miradas.clear()
    (Path(e["carpeta"]) / "video_final_imagen_00.png").unlink()
    serie.crear_episodio("Escrita por Claude", numero=1)
    assert not miradas, miradas
finally:
    ia.texto_json, ia.ortografia, ia.puede_referencia, ia.imagen_con_producto, ia.imagen = reales_revision
    claves.borrar("anthropic")
assert not revision.activa()
# Los géneros y estilos que escribe la IA, al de la lista si es uno solo y palabras enteras
from motor import musica  # noqa: E402
assert herramientas._de_la_lista("bachata", musica.GENEROS) == "Bachata"
assert herramientas._de_la_lista("MERENGUE TIPICO", musica.GENEROS) == "Merengue típico"
assert herramientas._de_la_lista("dembow", musica.GENEROS) == "dembow"  # clásico o moderno: no se adivina
assert herramientas._de_la_lista("reggae", musica.GENEROS) == "reggae"  # no es Reggaetón
assert herramientas._de_la_lista("", musica.GENEROS) == "" and herramientas._de_la_lista("hip hop", musica.GENEROS)     == "Hip hop / rap"
print("Pruebas de la serie animada pasadas.")
