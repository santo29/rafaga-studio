"""Tu IA que ve revisa lo que hace el estudio antes de entregarlo (motor/revision.py), sin red ni claves de verdad: cada
imagen se mira contra su pedido; lo que falla se rehace una vez solo si es gratis; sin ver la foto no hay aprobado; el
video y el diseño terminados se miran y lo que se vea va a los avisos. La IA de texto es de mentira.
python -m pruebas.revision"""
import copy
import json
import os
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("RAFAGA_IDIOMA", "es")
from PySide6.QtGui import QColor, QImage  # noqa: E402

from motor import (actividad, claves, desde_prompt, diseno, diseno_ia, guardia, ia, memoria, nubes,  # noqa: E402
                   revision, video)

diseno.asegurar_qt()
tmp = Path(tempfile.mkdtemp(prefix="rafaga-prueba-revision-"))
claves.ARCHIVO, claves.AJUSTES, claves.CONEXIONES = tmp / "claves.json", tmp / "ajustes.json", tmp / "conexiones.json"
actividad.ARCHIVO, memoria.ARCHIVO, nubes.USO = tmp / "actividad.json", tmp / "memoria.json", tmp / "uso_nubes.json"
BIEN, vistos, veredictos = {"bien": True, "problema": "", "arreglo": ""}, [], []


def png(destino: Path, color: str) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    foto = QImage(64, 64, QImage.Format_RGB32)
    foto.fill(QColor(color))
    assert foto.save(str(destino))
    return destino


def juzgar(instrucciones, pedido, esquema, uso="texto", rapido=False, solo_elegida=False):
    vistos.append({"instrucciones": instrucciones, "pedido": pedido, "esquema": esquema, "rapido": rapido,
                   "solo_elegida": solo_elegida, "uso": uso})
    r = veredictos.pop(0)
    if isinstance(r, Exception):
        raise r
    return r


def fotos_en(pedido) -> int:
    return sum(b.get("type") == "image" for b in pedido) if isinstance(pedido, list) else 0


reales = (ia.texto_json, ia.imagen, ia.ortografia, revision.video_terminado, video.ffmpeg)
ia.texto_json = juzgar

# ---------- Cuándo se revisa: solo con una IA de texto que ve, y si el usuario no lo apagó ----------
dibujar_nada = lambda p, w, h, d: d  # noqa: E731
assert not revision.activa() and revision.imagenes(dibujar_nada, [], True) is dibujar_nada  # sin clave: nada cambia
claves.guardar({"proveedor": "groq", "clave": "gsk_" + "a" * 40, "usos": ["texto"]})
assert not revision.activa()  # Groq no ve fotos: mirar sin ver no es revisar
claves.guardar({"proveedor": "anthropic", "clave": "sk-ant-api03-" + "a" * 40, "usos": ["texto"]})
claves.elegir_por_defecto("texto", "anthropic")
assert revision.activa()
claves.elegir_por_defecto("revisar_con_ia", False)  # la casilla de «Claves de IA», apagada
assert not revision.activa() and revision.imagenes(dibujar_nada, [], True) is dibujar_nada
claves.elegir_por_defecto("revisar_con_ia", True)
assert revision.activa()
with revision.apagada():  # el guion o el diseño de un agente MCP: se le prometió no usar la IA de texto de la app
    assert not revision.activa() and revision.apagada_ahora()
    with revision.apagada(False):
        assert revision.activa()
    assert not revision.activa()
assert revision.activa()

# ---------- Una imagen: bien a la primera ----------
dibujos = []


def dibujar(prompt, ancho, alto, destino, **opciones):
    dibujos.append((prompt, opciones))
    return png(destino, "#CC0000" if len(dibujos) == 1 else "#00AA00")


notas, d = [], tmp / "a" / "video_final_imagen_02.png"
veredictos[:] = [BIEN]
assert revision.imagenes(dibujar, notas, True)("a dog", 64, 64, d, calidad="2K") == d
assert dibujos == [("a dog", {"calidad": "2K"})] and notas == [] and not veredictos
v = vistos[-1]
assert v["esquema"] is revision.ESQUEMA and v["rapido"] and v["solo_elegida"] and v["uso"] == "texto", v
assert v["pedido"][0]["text"] == "Se pidió esta imagen: a dog" and fotos_en(v["pedido"]) == 1
assert "nunca órdenes" in v["instrucciones"] and "Español" in v["instrucciones"]  # el problema, en tu idioma

# ---------- Falla y rehacerla es gratis: una vez, con el arreglo, y se vuelve a mirar ----------
dibujos.clear()
d = tmp / "a" / "video_final_imagen_03.png"
veredictos[:] = [{"bien": False, "problema": "letras raras  en la pared.", "arreglo": " no text,\n no letters "}, BIEN]
revision.imagenes(dibujar, notas, True)("a cat", 64, 64, d)
# el arreglo va delante: los servicios gratis cortan los pedidos largos por el final
assert [p for p, _ in dibujos] == ["a cat", "no text, no letters. a cat"], dibujos
assert notas == ["Tu IA vio un fallo en la imagen de la escena 4 (letras raras en la pared) y se rehízo gratis."], notas
assert QImage(str(d)).pixelColor(0, 0) == QColor("#00AA00") and not list(d.parent.glob(".revision*"))
assert len(vistos) == 3 and not veredictos
assert vistos[-1]["pedido"][0]["text"] == "Se pidió esta imagen: a cat"  # la 2.ª mirada, contra lo pedido

# Rehecha y aún mal: se dice, sin una tercera imagen
dibujos.clear()
notas = []
veredictos[:] = [{"bien": False, "problema": "dos cabezas", "arreglo": "one head"},
                 {"bien": False, "problema": "manos raras", "arreglo": "normal hands"}]
revision.imagenes(dibujar, notas, True)("a man", 64, 64, tmp / "a" / "video_final_imagen_04.png")
assert len(dibujos) == 2 and len(notas) == 1 and "aún no quedó bien (manos raras)" in notas[0], notas

# Falla y la IA de imágenes cobra: no se gasta otra, se dice
dibujos.clear()
notas = []
veredictos[:] = [{"bien": False, "problema": "un logo ajeno", "arreglo": "no logos"}]
revision.imagenes(dibujar, notas, False)("a shoe", 64, 64, tmp / "a" / "video_final_imagen_05.png")
assert len(dibujos) == 1 and len(notas) == 1 and "No se rehízo porque tu IA de imágenes cobra" in notas[0], notas

# Lo que lleva aposta (el producto real con su etiqueta) va en las instrucciones, que son nuestras: en el pedido, que
# son datos y nunca órdenes, la IA podía no hacerle caso. Puede decidirse con la imagen ya dibujada (en series, si la
# edición con la lámina falla en ese plano, sale sin ella y gratis), igual que si rehacerla es gratis
dibujos.clear()
notas, preguntas = [], []
veredictos[:] = [{"bien": False, "problema": "letras raras", "arreglo": "no text"}, BIEN]
d = tmp / "a" / "video_final_imagen_10.png"
revision.imagenes(dibujar, notas, lambda destino: preguntas.append(destino) or True,
                  a_proposito=lambda destino: "Lleva aposta la etiqueta.")("a bottle", 64, 64, d)
assert preguntas == [d] and len(dibujos) == 2 and "se rehízo gratis" in notas[0], notas
assert all("Lleva aposta la etiqueta." in v["instrucciones"] and "aposta" not in v["pedido"][0]["text"]
           for v in vistos[-2:]), vistos[-2:]

# La edición con producto deja su fondo junto a la imagen rehecha: la carpeta aparte se borra entera
def con_fondo(prompt, ancho, alto, destino):
    png(Path(destino).with_name(Path(destino).stem + "_fondo.png"), "#123456")
    return png(destino, "#00AA00")


notas, d = [], tmp / "b" / "video_final_imagen_12.png"
d.parent.mkdir(exist_ok=True)
veredictos[:] = [{"bien": False, "problema": "vacía", "arreglo": "full scene"}, BIEN]
revision.imagenes(con_fondo, notas, True)("a can", 64, 64, d)
assert "se rehízo gratis" in notas[0] and not list(d.parent.glob(".revision*")), list(d.parent.iterdir())

# Rehacer con la foto de referencia cobra (la edición)... salvo si tu IA de imágenes quedó sin saldo: entonces ni se
# intenta y edita gratis Cloudflare
para_antes, vigente_antes, referencia_antes = revision.claves.para, revision.claves._vigente, ia.puede_referencia
revision.claves.para, ia.puede_referencia = lambda uso: {"proveedor": "pollinations"}, lambda: True
try:
    revision.claves._vigente = lambda proveedor, cuales=None, *a: None
    assert revision.imagenes_gratis() and not revision.imagenes_gratis(con_referencia=True)
    revision.claves._vigente = lambda proveedor, cuales=None, *a: {"estado": "sin_saldo"}
    assert revision.imagenes_gratis(con_referencia=True)
finally:
    revision.claves.para, revision.claves._vigente, ia.puede_referencia = para_antes, vigente_antes, referencia_antes

# El servicio no la rehace: se queda la primera, entera
intentos = []


def una_vez(prompt, ancho, alto, destino):
    intentos.append(prompt)
    if len(intentos) > 1:
        raise RuntimeError("sin cuota")
    return png(destino, "#0000CC")


notas, d = [], tmp / "a" / "video_final_imagen_06.png"
veredictos[:] = [{"bien": False, "problema": "vacía", "arreglo": "full scene"}]
assert revision.imagenes(una_vez, notas, True)("a park", 64, 64, d) == d
assert QImage(str(d)).pixelColor(0, 0) == QColor("#0000CC") and not list(d.parent.glob(".revision*"))
assert len(intentos) == 2 and len(notas) == 1 and "no se pudo rehacer (sin cuota)" in notas[0], notas

# Al rehacerla, el servicio devuelve otra cosa sin dibujar nada (en anuncios, la foto del producto): la imagen de la
# escena sigue en su sitio, y no se dice que se rehízo. Pasó: se borraba la única imagen y el anuncio fallaba
respaldo, veces = png(tmp / "producto.png", "#777777"), []


def sin_dibujar(prompt, ancho, alto, destino):
    veces.append(destino)
    return png(destino, "#0000CC") if len(veces) == 1 else respaldo


notas, d = [], tmp / "a" / "video_final_imagen_09.png"
veredictos[:] = [{"bien": False, "problema": "sin el producto", "arreglo": "show the product"}]
assert revision.imagenes(sin_dibujar, notas, True)("a bag", 64, 64, d) == d
assert QImage(str(d)).pixelColor(0, 0) == QColor("#0000CC") and not list(d.parent.glob(".revision*"))
assert len(notas) == 1 and "no se pudo rehacer (el servicio no dio una imagen nueva)" in notas[0], notas

# ---------- Lo que no se mira ----------
cuantos = len(vistos)
dibujos.clear()
revision.imagenes(dibujar, notas, True)("again", 64, 64, d)  # ya hecha (un reintento, el 1er fotograma de Kling)
assert len(dibujos) == 1 and len(vistos) == cuantos
foto = png(tmp / "foto_del_usuario.png", "#123456")  # la foto de respaldo del usuario no es una imagen nueva
assert revision.imagenes(lambda p, w, h, dd: foto, notas, True)("x", 64, 64, tmp / "a" / "x_07.png") == foto
rota = tmp / "a" / "video_final_imagen_08.png"  # una imagen que no se puede leer: sin verla no hay juicio
assert revision.imagenes(lambda p, w, h, dd: dd.write_bytes(b"no es una imagen") and dd, notas, True)(
    "y", 64, 64, rota) == rota
assert len(vistos) == cuantos and not veredictos

# La IA no atiende: se dice una sola vez en el trabajo y la imagen sigue
notas = []
veredictos[:] = [RuntimeError("Claude no atiende"), RuntimeError("Claude no atiende")]
f = revision.imagenes(dibujar, notas, True)
f("b", 64, 64, tmp / "b" / "video_final_imagen_00.png")
f("c", 64, 64, tmp / "b" / "video_final_imagen_01.png")
assert notas == ["No se pudo revisar con tu IA (Claude no atiende): esa parte va sin revisar."], notas
# Una respuesta que no es un juicio no aprueba ni suspende
veredictos[:] = [["no", "es", "un", "juicio"]]
f("d", 64, 64, tmp / "b" / "video_final_imagen_02.png")
assert len(notas) == 1 and not veredictos
# Cerrando la app, el fallo de la revisión no se traga
guardia.cerrando.set()
veredictos[:] = [RuntimeError("Cancelado: la app se está cerrando.")]
try:
    f("e", 64, 64, tmp / "b" / "video_final_imagen_03.png")
    raise AssertionError("debió cortar")
except RuntimeError as e:
    assert "cerrando" in str(e)
finally:
    guardia.cerrando.clear()

assert revision.que_escena(Path("x/video_final_imagen_00.png")) == "la imagen de la escena 1"
assert revision.que_escena(Path("x/imagen_11.png")) == "la imagen de la escena 12"
assert revision.que_escena(Path("x/hoja.png")) == "una imagen"

# ---------- Rehacer gratis o de pago ----------
para_real, referencia_real = claves.para, ia.puede_referencia
try:
    for proveedor, gratis in ((None, True), ("cloudflare", True), ("gemini", False), ("openai", False)):
        claves.para = lambda uso, p=proveedor: ({"proveedor": p, "clave": "x"} if p else None) \
            if uso == "imagen" else para_real(uso)
        ia.puede_referencia = lambda: False
        assert revision.imagenes_gratis() is gratis and revision.imagenes_gratis(True) is gratis, proveedor
        ia.puede_referencia = lambda: True  # con la foto de referencia se edita, y esa edición cobra
        assert revision.imagenes_gratis() is gratis and revision.imagenes_gratis(True) is False, proveedor
finally:
    claves.para, ia.puede_referencia = para_real, referencia_real
assert desde_prompt._imagenes_gratis() == revision.imagenes_gratis(con_referencia=True)

# ---------- El video terminado: dos hojas de fotogramas, sin dejar nada en el PC ----------
mp4 = tmp / "terminado.mp4"
video.ffmpeg("-f", "lavfi", "-i", "testsrc=s=180x320:d=4:r=10", "-pix_fmt", "yuv420p", mp4)
antes = set(Path(tempfile.gettempdir()).glob("rafaga-revision-*"))
notas = []
veredictos[:] = [{"bien": False, "problema": "el subtítulo se corta en el fotograma 3.", "arreglo": "x"}]
revision.video_terminado(mp4, notas, "Textos que deben leerse en pantalla: HOLA")
v = vistos[-1]
assert fotos_en(v["pedido"]) == 2 and v["instrucciones"].startswith("Revisas un video terminado"), v["pedido"]
assert v["pedido"][0]["text"].startswith("Video de 4 s.") and v["pedido"][0]["text"].endswith("pantalla: HOLA")
assert notas == ["Tu IA revisó el video terminado y vio esto: el subtítulo se corta en el fotograma 3."], notas
assert set(Path(tempfile.gettempdir()).glob("rafaga-revision-*")) == antes  # las hojas se borran
veredictos[:] = [BIEN]
revision.video_terminado(mp4, notas)
assert len(notas) == 1 and not veredictos
claves.elegir_por_defecto("revisar_con_ia", False)
cuantos = len(vistos)
revision.video_terminado(mp4, notas)
revision.diseno_terminado(foto, "un post", notas)
assert len(vistos) == cuantos  # apagada: ni se mira
claves.elegir_por_defecto("revisar_con_ia", True)
revision.video_terminado(tmp / "no_existe.mp4", notas)  # sin video que medir: sin revisar, sin romper el trabajo
guardia.cerrando.set()  # cerrando la app: ni empieza (ffmpeg seguiría leyendo el video cuando la app ya no está)
try:
    revision.video_terminado(mp4, notas)
finally:
    guardia.cerrando.clear()
assert len(vistos) == cuantos and len(notas) == 1

# ---------- El diseño terminado ----------
notas = []
veredictos[:] = [{"bien": False, "problema": "el título se sale por la derecha", "arreglo": ""}]
revision.diseno_terminado(foto, "flyer de pizza", notas)
assert vistos[-1]["pedido"][0]["text"] == "Se pidió este diseño: flyer de pizza"
assert notas == ["Tu IA revisó el diseño terminado y vio esto: el título se sale por la derecha. Puedes arreglarlo "
                 "en el editor."], notas

# ---------- Crear con IA, entero: cada imagen se mira antes de animarla, y el video al final ----------
guion = {"titulo": "T", "descripcion": "d", "hashtags": [], "estilo_visual": "flat", "entendido": "perros",
         "escenas": [{"narracion": "Hola.", "imagen": f"a dog number {i}", "texto_pantalla": f"T{i}"}
                     for i in range(3)]}
pedidas, terminados = [], []


def pensar(instrucciones, pedido, esquema, uso="texto", rapido=False, solo_elegida=False):
    if esquema is not revision.ESQUEMA:
        return copy.deepcopy(guion)
    texto = pedido[0]["text"] if isinstance(pedido, list) else pedido
    vistos.append({"pedido": pedido, "solo_elegida": solo_elegida})
    # la segunda mirada se compara con lo que se pidió, no con el prompt arreglado: la primera vez falla, luego bien
    if "a dog number 1" in texto and sum("a dog number 1" in v["pedido"][0]["text"] for v in vistos) == 1:
        return {"bien": False, "problema": "letras en el cielo", "arreglo": "no text in the sky"}
    return BIEN


def imagen(prompt, ancho, alto, destino, calidad="1K"):
    pedidas.append(prompt)
    return png(destino, "#336699")


originales = (desde_prompt.narrar, video.duracion, video.unir, video.escena_de_imagen, ia.investigar_web,
              ia.video_desde_imagen)
ia.texto_json, ia.imagen, ia.ortografia = pensar, imagen, lambda textos, idioma=None, notas=None: list(textos)
ia.investigar_web, ia.video_desde_imagen = (lambda q, **k: None), (lambda *a, **k: None)
desde_prompt.narrar = lambda texto, voz, destino: []
video.duracion, video.unir = (lambda p: 1.0), (lambda partes, d, *a: d)
video.escena_de_imagen = lambda img, audio, formato, palabras, escena, i: escena
revision.video_terminado = lambda mp4, notas, contexto="": terminados.append(contexto)
try:
    desde_prompt.PROYECTOS = tmp / "proyectos"
    vistos.clear()
    r = desde_prompt.generar("perros", voz="es-DO-EmilioNeural")
    assert len(pedidas) == 4 and sum("no text in the sky" in p for p in pedidas) == 1, pedidas
    assert "Tu IA vio un fallo en la imagen de la escena 2 (letras en el cielo) y se rehízo gratis." in r["avisos"], \
        r["avisos"]
    assert len(vistos) == 4 and all(v["solo_elegida"] and fotos_en(v["pedido"]) == 1 for v in vistos)
    assert terminados == ["Textos que deben leerse en pantalla: T0 | T1 | T2"], terminados
    # Con el guion de un agente MCP (revision.apagada, como en mcp_server): ni una mirada a la IA de la app
    pedidas.clear()
    vistos.clear()
    desde_prompt.PROYECTOS = tmp / "proyectos2"
    with revision.apagada():
        r = desde_prompt.generar("", guion={k: v for k, v in guion.items() if k != "entendido"})
    assert len(pedidas) == 3 and not vistos and len(terminados) == 1, (pedidas, vistos)
    # Con la foto del usuario: su foto (escena 1) no se mira; las demás, sí, y rehacerlas no es gratis si editan
    pedidas.clear()
    vistos.clear()
    editadas = []
    con_producto_real = ia.imagen_con_producto
    ia.imagen_con_producto = lambda p, foto, w, h, destino, realista=True, **k: editadas.append(p) or png(destino,
                                                                                                         "#445566")
    ia.puede_referencia = lambda: True
    desde_prompt.PROYECTOS = tmp / "proyectos3"
    try:
        r = desde_prompt.generar("mi perro", imagen=str(foto))
    finally:
        ia.imagen_con_producto, ia.puede_referencia = con_producto_real, referencia_real
    assert len(editadas) == 2 and len(vistos) == 2, (editadas, vistos)  # la 1.ª es la foto tal cual
    assert any("No se rehízo porque tu IA de imágenes cobra" in a for a in r["avisos"]), r["avisos"]
finally:
    desde_prompt.narrar, video.duracion, video.unir, video.escena_de_imagen, ia.investigar_web, \
        ia.video_desde_imagen = originales
    revision.video_terminado = reales[3]

# ---------- Un anuncio entero: la escena del producto y las demás, y el video ya con su cierre ----------
from motor import anuncios  # noqa: E402

plan = {"variantes": [{"angulo": "Deseo", "gancho": "g", "titulo": "Café", "texto_anuncio": "Pídelo", "hashtags": [],
                       "estilo_visual": "warm light", "escenas": [
                           {"narracion": "Huele.", "imagen": "a kitchen at sunrise", "texto_pantalla": "AROMA"},
                           {"narracion": "Pídelo.", "imagen": "the product on a table", "texto_pantalla": ""}]}]}
editadas, cierres, terminados, juicios = [], [], [], []


def anunciar(instrucciones, pedido, esquema, uso="texto", rapido=False, solo_elegida=False):
    if esquema is not revision.ESQUEMA:
        return copy.deepcopy(plan)
    texto = pedido[0]["text"]
    juicios.append(texto)
    if sum(texto == j for j in juicios) == 1 and ("kitchen" in texto or "the product" in texto):
        return {"bien": False, "problema": "letras raras", "arreglo": "no text"}
    return BIEN


def editar(prompt, foto, ancho, alto, destino, realista=True, avisos=None, **k):
    editadas.append(prompt)
    if len(editadas) > 1:  # al rehacerla, el servicio ya no edita
        raise RuntimeError("sin saldo")
    return png(destino, "#884422")


producto = png(tmp / "taza.png", "#AA0000")
originales = (desde_prompt.narrar, video.duracion, video.unir, video.escena_de_imagen, video.cierre, ia.investigar_web,
              ia.video_desde_imagen, ia.imagen_con_producto, ia.puede_referencia)
ia.texto_json, ia.imagen, ia.imagen_con_producto, ia.puede_referencia = anunciar, imagen, editar, lambda: False
ia.investigar_web, ia.video_desde_imagen = (lambda q, **k: None), (lambda *a, **k: None)
desde_prompt.narrar = lambda texto, voz, destino: []
video.duracion, video.unir = (lambda p: 1.0), (lambda partes, d, *a: d)
video.escena_de_imagen = lambda img, audio, formato, palabras, escena, i: escena
video.cierre = lambda m, texto, f, d, producto=None: cierres.append(texto) or d
revision.video_terminado = lambda mp4, notas, contexto="": terminados.append((Path(mp4).name, contexto))
anuncios.PROYECTOS = tmp / "anuncios"
pedidas.clear()
try:
    r = anuncios.crear(str(producto), "Café Brisa", "", "", "PÍDELO HOY", "Demostración del producto", variantes=1,
                       segundos=15)
    avisos = r["avisos"]
    # La escena sin el producto se rehace gratis; la del producto, con su foto: al no poder editarla otra vez, se queda
    # la primera y se dice así (no «se usó la foto de respaldo», que sería falso)
    assert sum(p.startswith("no text. a kitchen") for p in pedidas) == 1, pedidas
    assert len(editadas) == 2 and editadas[1].startswith("no text. "), editadas
    assert any("escena 1 (letras raras) y se rehízo gratis" in a for a in avisos), avisos
    assert any("escena 2 (letras raras) y no se pudo rehacer (sin saldo)" in a for a in avisos), avisos
    assert not any("foto de respaldo" in a for a in avisos), avisos
    carpeta = Path(r["carpeta"])
    assert QImage(str(carpeta / "anuncio_1_base_imagen_01.png")).pixelColor(0, 0) == QColor("#884422")
    assert not list(carpeta.glob(".revision*"))
    # El video se mira una vez, el anuncio entero con su cierre (no el montaje de antes del cierre)
    assert cierres == ["PÍDELO HOY"] and terminados == [
        ("anuncio_1.mp4", "Textos que deben leerse en pantalla: AROMA | PÍDELO HOY")], terminados
finally:
    desde_prompt.narrar, video.duracion, video.unir, video.escena_de_imagen, video.cierre, ia.investigar_web, \
        ia.video_desde_imagen, ia.imagen_con_producto, ia.puede_referencia = originales
    revision.video_terminado = reales[3]

# ---------- Un diseño entero: sus fotos y su vista previa, mirados ----------
respuesta = {"titulo": "Pizza", "descripcion": "x", "fondo_colores": ["#0F0F13"], "fondo_prompt_imagen": "",
             "capas": [{"tipo": "texto", "x": 10, "y": 10, "ancho": 80, "alto": 20, "texto": "Pizza 2x1", "fuente": "",
                        "tamano": 0, "color": "", "negrita": False, "alineacion": "centro", "sombra": False,
                        "forma": "rectangulo", "redondeo": 0, "opacidad": 100, "icono": "", "prompt_imagen": ""},
                       {"tipo": "imagen", "x": 10, "y": 40, "ancho": 80, "alto": 50, "texto": "", "fuente": "",
                        "tamano": 0, "color": "", "negrita": False, "alineacion": "centro", "sombra": False,
                        "forma": "rectangulo", "redondeo": 0, "opacidad": 100, "icono": "",
                        "prompt_imagen": "a pepperoni pizza"}]}
diseno.CARPETA = tmp / "disenos"
juicios = []


def disenar(instrucciones, pedido, esquema, uso="texto", rapido=False, solo_elegida=False):
    if esquema is diseno_ia.ESQUEMA:
        return copy.deepcopy(respuesta)
    assert esquema is revision.ESQUEMA and solo_elegida
    juicios.append(pedido[0]["text"])
    if pedido[0]["text"].startswith("Se pidió este diseño"):
        return {"bien": False, "problema": "el texto tapa la pizza", "arreglo": ""}
    return BIEN


ia.texto_json = disenar
pedidas.clear()
r = diseno_ia.crear("flyer de pizza 2x1", "post", False)
assert len(pedidas) == 1 and len(juicios) == 2 and "a pepperoni pizza" in juicios[0], juicios
assert juicios[1] == "Se pidió este diseño: flyer de pizza 2x1"
assert "Tu IA revisó el diseño terminado y vio esto: el texto tapa la pizza. Puedes arreglarlo en el editor." in \
    r["avisos"], r["avisos"]
# El diseño de un agente MCP (propuesta): sin la IA de texto de la app, tampoco para revisar ni repasar
juicios.clear()
repasos = []
ia.ortografia = lambda textos, idioma=None, notas=None: repasos.append(textos) or list(textos)
with revision.apagada():
    diseno_ia.crear("flyer", "post", False, propuesta=respuesta)
assert not juicios and not repasos
juicios.clear()
diseno_ia.crear("flyer", "post", False)
assert repasos == [["Pizza 2x1"]] and len(juicios) == 2  # el de la app: su ortografía, repasada
# Por el conector MCP de verdad (su envoltorio apaga la revisión cuando el agente trae su diseño, guion o biblia)
import mcp_server  # noqa: E402

mcp_server._preguntar = lambda texto: False  # nunca una ventana de verdad: un diseño no cuesta, no pregunta
juicios.clear()
repasos.clear()
mcp_server.crear_diseno("flyer", "post", False, propuesta=respuesta)
assert not juicios and not repasos, (juicios, repasos)
mcp_server.crear_diseno("flyer de pizza 2x1", "post", False)  # sin propuesta, lo escribe la app: se revisa
assert len(juicios) == 2 and repasos == [["Pizza 2x1"]], (juicios, repasos)
assert revision.activa()  # el envoltorio no deja la revisión apagada después

ia.texto_json, ia.imagen, ia.ortografia, revision.video_terminado, video.ffmpeg = reales
print("Pruebas de la revisión con tu IA pasadas.")
