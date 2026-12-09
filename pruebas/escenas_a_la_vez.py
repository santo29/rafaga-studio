"""Tu nube Modal anima varias escenas a la vez (desde_prompt.montar): nunca más de CLIPS_A_LA_VEZ, las escenas salen en
su orden, un fallo para los pedidos nuevos, y con video de pago (o sin Modal delante) sigue siendo una a una y en el
mismo hilo, como antes. Los hilos animan con el modelo de video elegido para el trabajo (claves.por_trabajo). La IA
de video es de mentira y tarda un poco; nada sale a la red.
python -m pruebas.escenas_a_la_vez"""
import os
import socket
import tempfile
import threading
import time
from pathlib import Path

os.environ.setdefault("RAFAGA_IDIOMA", "es")


def sin_red(*a, **k):
    raise AssertionError(f"salió a la red: {a[:2]}")


socket.socket.connect = socket.create_connection = sin_red
from motor import actividad, claves, desde_prompt, ia, memoria, nube, nubes, video  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="rafaga-escenas-"))
claves.ARCHIVO, claves.AJUSTES, claves.CONEXIONES = tmp / "claves.json", tmp / "ajustes.json", tmp / "conexiones.json"
actividad.ARCHIVO, memoria.ARCHIVO = tmp / "actividad.json", tmp / "memoria.json"
nubes.USO, nube.USO = tmp / "uso_nubes.json", tmp / "uso_nube.json"

cerrojo, medida = threading.Lock(), {}
FALLA = set()  # escenas cuyo clip falla


def animar(img, prompt, formato, segundos, destino, pago):
    escena = int(destino.stem[-2:])
    with cerrojo:
        medida["ahora"] += 1
        medida["maximo"] = max(medida["maximo"], medida["ahora"])
        medida["pedidos"].append(escena)
        medida["en_principal"].append(threading.current_thread() is threading.main_thread())
        medida["tareas"].append(actividad._tarea())
    time.sleep(0.25)
    with cerrojo:
        medida["ahora"] -= 1
    if escena in FALLA:
        raise RuntimeError("Modal caído")
    destino.write_bytes(b"mp4")
    return destino


def montar(nombre, orden_video, pago=None, escenas=7):
    medida.update(ahora=0, maximo=0, pedidos=[], en_principal=[], tareas=[], avisos=[], fracciones=[])
    notas = []
    guion = {"estilo_visual": "s", "escenas": [{"narracion": f"Escena {i}.", "imagen": f"plano {i}"}
                                               for i in range(escenas)]}
    (tmp / nombre).mkdir()
    nubes.orden = (lambda uso: orden_video) if orden_video else reales[-1]  # None: el de verdad
    inicio = time.monotonic()
    desde_prompt.montar(guion, tmp / nombre, "9:16", "es-DO-EmilioNeural", lambda texto, f: medida["avisos"].append(texto) or medida["fracciones"].append(f),
                        crear_imagen=lambda p, w, h, d: d.write_bytes(b"\x89PNG") and d,
                        notas=notas if not pago else None, pago=pago)
    return partes_unidas[-1], notas, time.monotonic() - inicio


reales = (ia.video_desde_imagen, desde_prompt.narrar, video.duracion, video.escena_de_imagen, video.escena_de_clip,
          video.unir, nubes.orden)
partes_unidas, nube_real = [], nube.animar
ia.video_desde_imagen = animar
desde_prompt.narrar = lambda texto, voz, destino, *a: destino.write_bytes(b"mp3") and []
video.duracion = lambda archivo: 3.0
video.escena_de_imagen = lambda img, audio, f, palabras, escena, i: escena
video.escena_de_clip = lambda clip, audio, f, palabras, escena, **k: escena
video.unir = lambda partes, destino, *a: partes_unidas.append(list(partes)) or destino
try:
    # Con tu nube Modal delante y sin pago: CLIPS_A_LA_VEZ a la vez, en hilos, y las escenas en su orden
    partes, notas, a_la_vez = montar("modal", ["modal", "huggingface"])
    assert medida["maximo"] == desde_prompt.CLIPS_A_LA_VEZ == 3, medida
    assert sorted(medida["pedidos"]) == list(range(7)) and not any(medida["en_principal"]), medida
    assert [p.name for p in partes] == [f"video_final_escena_{i:02d}.mp4" for i in range(7)], partes
    assert set(medida["tareas"]) == {"Crear con IA"}, medida["tareas"]  # la actividad sabe de qué tarea es cada clip
    assert not notas, notas
    assert not any("Esperando los clips" in a for a in medida["avisos"]), medida["avisos"]

    # Un clip que falla: lo que ya estaba pedido sigue (y se usa), pero no se pide ninguno más
    FALLA.add(1)
    partes, notas, _ = montar("modal_falla", ["modal", "huggingface"])
    FALLA.clear()
    assert sorted(medida["pedidos"]) == [0, 1, 2, 3], medida["pedidos"]
    assert [p.name for p in partes] == [f"video_final_escena_{i:02d}.mp4" for i in range(7)], partes
    assert sum("no respondió en la escena 2" in n for n in notas) == 1, notas
    # Las escenas 3 y 4 ya iban en camino y salen animadas: la nota no dice que todo lo demás va con zoom
    assert any("Las escenas que aún no se le habían pedido van con zoom suave" in n for n in notas), notas
    assert not any("El resto va con zoom suave" in n for n in notas), notas
    assert any("Sin movimiento real en 4 de 7 escenas" in n for n in notas), notas

    # Si el video se para a mitad, se espera a los clips que ya iban a Modal, con un aviso en la barra: quedan en su
    # archivo (pasó en la revisión: seguían sueltos en sus hilos). Que un nuevo intento en la misma carpeta los use
    # (_ya_animada, al rehacer un capítulo) no se prueba aquí
    def rota(clip, audio, f, palabras, escena, **k):
        if escena.name.endswith("_01.mp4"):
            raise RuntimeError("ffmpeg roto")
        return escena
    falsa, video.escena_de_clip = video.escena_de_clip, rota
    try:
        montar("roto", ["modal", "huggingface"])
        raise AssertionError("tenía que fallar")
    except RuntimeError as error:
        assert "ffmpeg roto" in str(error), error
    finally:
        video.escena_de_clip = falsa
    assert medida["ahora"] == 0 and sorted(medida["pedidos"]) == [0, 1, 2, 3], medida
    assert all((tmp / "roto" / f"video_final_clip_ia_{i:02d}.mp4").is_file() for i in (2, 3))
    k = medida["avisos"].index("Esperando los clips que ya se habían pedido a Modal…")
    assert k and medida["fracciones"][k] == medida["fracciones"][k - 1] > 0.1, medida  # la barra no va atrás

    # Fallan todos los que iban a la vez: una sola nota, y ninguno más se pide
    FALLA.update({0, 1, 2})
    partes, notas, _ = montar("modal_falla_todo", ["modal", "huggingface"])
    FALLA.clear()
    assert sorted(medida["pedidos"]) == [0, 1, 2], medida["pedidos"]
    assert sum("no respondió" in n for n in notas) == 1, notas
    assert any("Sin movimiento real en 7 de 7 escenas" in n for n in notas), notas

    # Con video de pago: uno a uno y en el mismo hilo, como siempre (el tope de gasto se cuenta clip a clip)
    partes, _, uno_a_uno = montar("pago", ["modal", "kling"], pago="kling")
    assert medida["maximo"] == 1 and all(medida["en_principal"]) and medida["pedidos"] == list(range(7)), medida
    assert [p.name for p in partes] == [f"video_final_escena_{i:02d}.mp4" for i in range(7)], partes
    assert uno_a_uno > 2 * a_la_vez, (uno_a_uno, a_la_vez)  # 7 × 0,25 s contra unas tres tandas

    # Sin Modal delante (el Space gratis o Pollinations): uno a uno, como antes, y si uno falla, el resto con zoom
    FALLA.add(1)
    _, notas, _ = montar("sin_modal", ["huggingface", "modal"])
    FALLA.clear()
    assert medida["maximo"] == 1 and all(medida["en_principal"]) and medida["pedidos"] == [0, 1], medida
    assert any("no respondió en la escena 2" in n and "El resto va con zoom suave" in n for n in notas), notas

    # El modelo de video del trabajo vale también en los hilos de los clips (pasó en la revisión: con «Sin animar»
    # se pedía igual cada escena a tu nube Modal, sin preguntar). La IA de video y su orden, los de verdad; solo la
    # llamada a Modal es de mentira
    claves.guardar({"proveedor": "modal", "clave": "ak-1 as-2", "usos": ["video"]})
    a_modal = []
    nube.animar = lambda img, movimiento, formato, segundos, destino: (
        a_modal.append(threading.current_thread() is threading.main_thread()) or destino.write_bytes(b"mp4")
        and destino)
    ia.video_desde_imagen, nubes.orden = reales[0], reales[-1]
    with claves.por_trabajo("ninguno"):  # Automático guardado: Modal delante, pero este trabajo, sin animar
        assert nubes.orden("video")[:1] == ["modal"]
        _, notas, _ = montar("sin_animar", None)
    assert a_modal == [] and any("Sin movimiento real en 7 de 7" in n for n in notas), (a_modal, notas)
    claves.elegir_por_defecto("video", "ninguno")  # «No usar» guardado, y este trabajo con Mi nube Modal
    with claves.por_trabajo("modal"):
        _, notas, _ = montar("mi_nube", None)
    assert len(a_modal) == 7 and not any(a_modal) and not notas, (a_modal, notas)  # todas, en sus hilos
finally:
    (ia.video_desde_imagen, desde_prompt.narrar, video.duracion, video.escena_de_imagen, video.escena_de_clip,
     video.unir, nubes.orden) = reales
    nube.animar = nube_real
print("Pruebas de escenas animadas a la vez pasadas.")
