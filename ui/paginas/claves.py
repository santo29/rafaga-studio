"""Página «Claves de IA»: conectar claves, comprobar que funcionan, ver en qué se va el dinero (la actividad de la IA),
elegir proveedor por defecto y la nube Modal."""
import threading
import time
import traceback

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QSpinBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from motor import actividad, claves, desde_prompt, ia, nube
from motor.idioma import dinero, t, texto_de_error
from ui.comun import boton, ComboCorto, etiqueta, mensaje, mensaje_error, Tarea, tarjeta
from ui.paginas.guardia import _estilo_chip  # la misma pastilla de vidrio que la gravedad de Ráfaga Guardia

# Lo que dice cada estado comprobado junto a su servicio, y su color: verde funciona, ámbar espera o revisa, rojo no
# funciona hasta que hagas algo (recargar o cambiar la clave); gris, la clave vale pero su saldo no se ve sin usarla
# (claves.SALDO_INVISIBLE: no se dice «Funciona» de lo que no se ha comprobado)
ESTADOS = {"ok": (t("Funciona"), "#3DDC97"), "clave_ok": (t("La clave vale"), "#A9A9B6"),
           "sin_saldo": (t("Sin saldo"), "#FF4D8D"),
           "clave": (t("Clave no válida"), "#FF4D8D"), "permiso": (t("Falta un permiso"), "#FFB454"),
           "sin_cuota": (t("Sin cuota ahora"), "#FFB454"),
           "sin_conexion": (t("Sin conexión"), "#FFB454"), "error": (t("Falló al comprobar"), "#FFB454"),
           "comprobando": (t("Comprobando…"), "#A9A9B6"), "conectada": (t("Conectada"), "#A9A9B6")}
# El título de la ventana cuando una clave no se conecta, según el motivo (claves.NoConecta): antes era «Clave no
# válida» para todo, también sin internet o con una clave buena a la que le faltaba un permiso
TITULO_FALLO = {"formato": t("Formato no reconocido"),
                **{e: ESTADOS[e][0] for e in ("clave", "permiso", "sin_saldo", "sin_cuota", "sin_conexion")}}
MAX_ACTIVIDAD = 50  # las últimas llamadas a la IA que se ven (actividad.json guarda más)
# La tabla de la actividad, como las listas de la app: fondo oscuro, sin rejilla y la cabecera discreta
ESTILO_TABLA = """
QTableWidget { background: #0F0F13; border: 1px solid #24242C; border-radius: 10px; padding: 4px;
               gridline-color: transparent; selection-background-color: rgba(124, 92, 255, 0.30); font-size: 14px; }
QTableWidget::item { padding: 4px 8px; }
QHeaderView { background: transparent; border: none; }
QHeaderView::section { background: transparent; color: #8D8D9A; border: none; border-bottom: 1px solid #24242C;
                       padding: 6px 8px; font-size: 13px; font-weight: 600; }
"""


USOS_UI = {"texto": t("Guiones y selección de clips"), "diseno": t("IA que diseña"), "imagen": t("Imágenes"),
           "video": t("Animar escenas con IA de video"), "video_voz": t("Escenas que hablan"),
           "transcripcion": t("Transcripción"), "musica": t("Música")}


NOMBRES_PROVEEDOR = {"auto": t("Automático (la mejor conectada)"), "pollinations": t("Pollinations (gratis)"),
                     "pc": t("Este PC (gratis, más lento)"), "ninguno": t("No usar (zoom suave sobre la imagen)"),
                     "huggingface": t("Hugging Face (gratis; Space público de la comunidad)"), "openai": "OpenAI",
                     "anthropic": "Claude (Anthropic)", "modal": t("Mi nube Modal (US$30 gratis al mes)"),
                     "elevenlabs": "ElevenLabs", "gemini": "Gemini (Google)",
                     "cloudflare": t("Cloudflare (gratis cada día)"), "groq": t("Groq (gratis)"),
                     "kling": t("Kling (de pago)"), "seedance": t("Seedance (de pago)")}


# Cada servicio que se puede conectar: para qué sirve, cuánto cuesta y dónde se saca la clave (de lo gratis a lo de pago)
SERVICIOS = [
    ("groq", "Groq", t("Guiones con IA y transcripción rápida"), t("Gratis"), "https://console.groq.com/keys"),
    ("gemini", "Gemini (Google)", t("Guiones con IA; imágenes Nano Banana (si las eliges), videos animados con voz y música con Lyria"),
     t("Gratis (imágenes, video y música de pago)"),
     "https://aistudio.google.com/app/apikey"),
    ("cloudflare", "Cloudflare Workers AI", t("Imágenes, unas 100 al día. Pega juntos el ID de cuenta y el token"),
     t("Gratis"), "https://dash.cloudflare.com/profile/api-tokens"),
    ("pollinations", "Pollinations", t("Imágenes y guiones sin marca de agua"), t("Gratis"),
     "https://enter.pollinations.ai"),
    # El token solo sirve para las imágenes: a los Spaces de animar nunca se manda (nubes.llamar_space, token=False)
    ("huggingface", "Hugging Face", t("Imágenes con tu cuenta gratis de Hugging Face (no da más cuota para animar)"),
     t("Gratis"),
     "https://huggingface.co/settings/tokens"),
    ("modal", "Modal", t("Tu nube de video con IA. Pega las dos partes del token (ak-… as-…)"),
     t("Gratis: US$1 al mes; US$30 con tarjeta"), "https://modal.com/settings/tokens"),
    ("elevenlabs", "ElevenLabs", t("Voces realistas y música"), t("Plan gratis pequeño"),
     "https://elevenlabs.io/app/settings/api-keys"),
    ("anthropic", "Claude (Anthropic)", t("Los mejores guiones e investigación en internet"), t("De pago"),
     "https://console.anthropic.com/settings/keys"),
    ("openai", "OpenAI", t("Guiones, imágenes y transcripción"), t("De pago"), "https://platform.openai.com/api-keys"),
    ("openrouter", "OpenRouter", t("Muchos modelos con una sola clave"), t("De pago (algunos gratis)"),
     "https://openrouter.ai/keys"),
    ("deepseek", "DeepSeek", t("Guiones con IA"), t("De pago, barato"), "https://platform.deepseek.com/api_keys"),
    ("xai", "xAI (Grok)", t("Guiones con IA"), t("De pago"), "https://console.x.ai"),
    ("replicate", "Replicate", t("Imágenes"), t("De pago"), "https://replicate.com/account/api-tokens"),
    # Sin formato de clave reconocible: se conectan con su botón. El enlace (CONSOLA) lo da su módulo
    ("kling", "Kling", t("Animar escenas y escenas que hablan con su propio audio"),
     t("De pago (unos US$0.04 a 0.13 por segundo)"), None),
    ("seedance", "Seedance (BytePlus)", t("Animar escenas y escenas que hablan con su propio audio"),
     t("De pago (unos US$0.02 a 0.24 por segundo)"), None),
]


class PaginaClaves(QWidget):
    revisada = Signal(str, bool)  # la comprobación terminó: su error en claro ("" si no) y si era la de al abrir

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 28, 32, 28)
        lay.setSpacing(14)
        lay.addWidget(etiqueta(t("Claves de IA"), "titulo"))
        lay.addWidget(etiqueta(t("Un solo cuadro para todas: pega UNA clave cada vez y pulsa «Conectar». Ráfaga "
                                 "Studio detecta sola de qué servicio es, la comprueba y la suma a la lista de abajo. "
                                 "Puedes conectar varias (por ejemplo Groq, Cloudflare y Modal): cada una se usa para "
                                 "lo suyo. Las claves se guardan cifradas y solo en este PC."), "sub"))
        caja, caja_lay = tarjeta()
        fila = QHBoxLayout()
        self.entrada = QLineEdit()
        self.entrada.setPlaceholderText(
            t("Pega aquí una clave (sk-ant-…, gsk_…, AIza…, hf_…, sk_…, o el token de Modal)"))
        self.entrada.setEchoMode(QLineEdit.Password)
        self.entrada.returnPressed.connect(self._conectar)
        mostrar = QCheckBox(t("Ver lo que pegué"))  # para comprobar que se pegó entera, sin espacios ni texto de más
        mostrar.toggled.connect(lambda si: self.entrada.setEchoMode(QLineEdit.Normal if si else QLineEdit.Password))
        self.conectar = boton(t("Conectar"), "principal")
        self.conectar.clicked.connect(self._conectar)
        fila.addWidget(self.entrada, 1)
        fila.addWidget(mostrar)
        fila.addWidget(self.conectar)
        caja_lay.addLayout(fila)
        lay.addWidget(caja)
        # Todos los servicios a la vista, con su estado y dónde se saca cada clave
        servicios, servicios_lay = tarjeta()
        # Comprobar: si cada servicio conectado funciona de verdad, si le queda saldo o cuota y si su clave vale
        cabeza = QHBoxLayout()
        cabeza.addWidget(etiqueta(t("Servicios que puedes conectar"), "sub"), 1)
        self.comprobado = etiqueta("", "sub")
        self.comprobado.setWordWrap(False)
        cabeza.addWidget(self.comprobado)
        self.comprobar = boton(t("Comprobar conexiones"))
        self.comprobar.setToolTip(t("Pregunta a cada servicio conectado si funciona, si le queda saldo o cuota y si su "
                                    "clave vale. Es gratis, salvo en Gemini: menos de una milésima de centavo."))
        self.comprobar.clicked.connect(lambda: self.comprobar_ahora())
        cabeza.addWidget(self.comprobar)
        servicios_lay.addLayout(cabeza)
        servicios_lay.addWidget(etiqueta(t("Kling y Seedance son de pago: se conectan con su botón «Conectar», y antes "
                                           "de cada trabajo que los usa la app te dice lo que puede costar."), "sub"))
        # Qué hacer con cada servicio que no atiende (recargar, otra clave…), arriba: se ve sin bajar por la lista
        self.pasos = etiqueta("")
        self.pasos.setStyleSheet("color: #FFB454;")
        servicios_lay.addWidget(self.pasos)
        rejilla = QGridLayout()
        rejilla.setHorizontalSpacing(16)
        self.estados, self.botones_pago = {}, {}
        for n, (clave, nombre, para, precio, web) in enumerate(SERVICIOS):
            titulo = etiqueta(nombre)
            titulo.setStyleSheet("font-weight: 700;")
            estado = QLabel()  # una pastilla de su color, del ancho de su texto (no de la columna)
            estado.setAlignment(Qt.AlignCenter)
            conseguir = boton(t("Conseguir clave ↗"))
            conseguir.clicked.connect(lambda _, w=web, c=clave: self._abrir_consola(w, c))
            for columna, w in enumerate((titulo, etiqueta(para, "sub"), etiqueta(precio, "sub"))):
                rejilla.addWidget(w, n, columna)
            rejilla.addWidget(estado, n, 3, Qt.AlignLeft | Qt.AlignVCenter)
            botones = QVBoxLayout()  # uno encima del otro: una columna más dejaba la descripción en 120 px a 1280 px
            botones.addWidget(conseguir)
            if clave in claves.VIDEO_DE_PAGO:  # su clave no se reconoce sola: se dice de quién es
                self.botones_pago[clave] = boton(t("Conectar"))
                self.botones_pago[clave].clicked.connect(lambda _, c=clave, s=nombre: self._conectar(c, s))
                botones.addWidget(self.botones_pago[clave])
            rejilla.addLayout(botones, n, 4)
            self.estados[clave] = estado
        rejilla.setColumnStretch(1, 1)
        servicios_lay.addLayout(rejilla)
        lay.addWidget(servicios)
        self.lista = QListWidget()
        self.lista.setWordWrap(True)  # los avisos largos se leen enteros, sin barra de desplazamiento horizontal
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        quitar = boton(t("Quitar clave seleccionada"))
        quitar.clicked.connect(self._quitar)
        lay.addWidget(self.lista, 1)
        lay.addWidget(quitar, 0, Qt.AlignLeft)
        # Actividad de la IA: adónde se va el dinero de cada servicio (pasó: el dueño no sabía en qué se le fueron los
        # US$5 de Gemini). La apunta motor/actividad.py en cada llamada, desde la app y desde el MCP
        uso_ia, uso_lay = tarjeta()
        uso_lay.addWidget(etiqueta(t("Actividad de la IA"), "sub"))
        uso_lay.addWidget(etiqueta(t("Cada vez que el estudio usa una IA queda aquí: para qué, con qué servicio, lo que "
                                     "cuesta como mucho y cómo salió. Es una estimación por lo alto con los precios del "
                                     "estudio: lo exacto está en la web de cada servicio."), "sub"))
        self.gasto = etiqueta("")
        uso_lay.addWidget(self.gasto)
        self.tabla = QTableWidget(0, 6)
        self.tabla.setHorizontalHeaderLabels([t("Cuándo"), t("Tarea"), t("Qué"), t("Servicio"), t("Costo"),
                                              t("Resultado")])
        self.tabla.setStyleSheet(ESTILO_TABLA)
        self.tabla.verticalHeader().hide()
        self.tabla.setShowGrid(False)
        self.tabla.setWordWrap(False)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setFocusPolicy(Qt.NoFocus)
        self.tabla.setMinimumHeight(320)
        cabecera = self.tabla.horizontalHeader()
        cabecera.setSectionResizeMode(QHeaderView.ResizeToContents)
        cabecera.setSectionResizeMode(5, QHeaderView.Stretch)  # el resultado ocupa lo que quede (entero, al pasar)
        cabecera.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        uso_lay.addWidget(self.tabla)
        self.sin_actividad = etiqueta(t("Todavía no hay llamadas a la IA."), "sub")
        uso_lay.addWidget(self.sin_actividad)
        lay.addWidget(uso_ia)
        # Qué proveedor usa el software por defecto en cada tarea.
        defecto, defecto_lay = tarjeta()
        defecto_lay.addWidget(etiqueta(t("IA que usa Ráfaga Studio por defecto"), "sub"))
        self.selectores = {}
        for uso, nombre in USOS_UI.items():
            fila = QHBoxLayout()
            combo = QComboBox()
            combo.currentIndexChanged.connect(lambda _, u=uso, c=combo: c.currentData() and
                                              claves.elegir_por_defecto(u, c.currentData()))
            texto = etiqueta(nombre)
            texto.setFixedWidth(230)
            fila.addWidget(texto)
            fila.addWidget(combo, 1)
            defecto_lay.addLayout(fila)
            self.selectores[uso] = combo
            if uso == "diseno":
                self.nota_diseno = etiqueta(t("Claude o ChatGPT diseñan mejor: conecta su clave."), "sub")
                defecto_lay.addWidget(self.nota_diseno)
        # El modelo de Claude para todo lo que hace Claude (guiones, Director, nichos, investigación en internet), con
        # lo que cuesta cada uno (ia.PRECIO_TEXTO, el mismo precio que apunta la actividad de la IA)
        fila = QHBoxLayout()
        texto = etiqueta(t("Modelo de Claude"))
        texto.setFixedWidth(230)
        self.modelo_claude = QComboBox()
        for modelo, nombre in zip(claves.MODELOS_CLAUDE, (t("Opus 5.5 (la mejor calidad)"),
                                                          t("Sonnet 5.5 (más rápido y más barato)"))):
            entrada, salida = ia.PRECIO_TEXTO[modelo]
            self.modelo_claude.addItem(t("{modelo} · {entrada} por millón de tokens de entrada y {salida} de salida",
                                         modelo=nombre, entrada=dinero(entrada), salida=dinero(salida)), modelo)
        self.modelo_claude.setCurrentIndex(max(self.modelo_claude.findData(claves.modelo_claude()), 0))
        self.modelo_claude.currentIndexChanged.connect(lambda _: (claves.elegir_por_defecto(
            "modelo_claude", self.modelo_claude.currentData()), self._refrescar()))  # la lista enseña el modelo
        fila.addWidget(texto)
        fila.addWidget(self.modelo_claude, 1)
        defecto_lay.addLayout(fila)
        # La voz que narra lo que se crea: sin elegirla, cada trabajo pregunta entre la gratis y ElevenLabs si está conectada
        fila = QHBoxLayout()
        texto = etiqueta(t("Voz para narrar"))
        texto.setFixedWidth(230)
        self.voz_fija = ComboCorto()
        self.voz_fija.setToolTip(t("Voz para narrar"))
        self.voz_fija.wheelEvent = lambda e: e.ignore()  # la rueda baja la página: no deja una voz fija sin querer
        self.voz_fija.currentIndexChanged.connect(lambda _: self.voz_fija.currentData() is not None and (
            claves.elegir_por_defecto("voz_preferida", self.voz_fija.currentData())))
        fila.addWidget(texto)
        fila.addWidget(self.voz_fija, 1)
        defecto_lay.addLayout(fila)
        # Encendida de fábrica (motor/revision.py), pero es tuya: manda tus imágenes a tu IA de texto y cuesta céntimos
        self.revisar = QCheckBox(t("Revisar con tu IA lo que hago antes de entregarlo."))
        self.revisar.setChecked(claves.ajustes().get("revisar_con_ia") is not False)
        self.revisar.toggled.connect(lambda v: claves.elegir_por_defecto("revisar_con_ia", v))
        defecto_lay.addWidget(self.revisar)
        defecto_lay.addWidget(etiqueta(t("Solo con Claude, ChatGPT o Gemini como IA de texto: mira cada imagen antes de "
                                         "animarla y el video o el diseño terminados (unos céntimos por trabajo). Una "
                                         "imagen que salga mal se rehace una vez si es gratis; si cuesta, te lo dice. "
                                         "Lo que vea en el video o el diseño terminados te lo dice, sin rehacerlo."),
                                       "sub"))
        # Apagado de fábrica: con él, la app ya no puede impedir que un enlace llegue a tu red local (seguro.es_fake_ip).
        # El aviso va debajo: una casilla no parte su texto en líneas y, entero, la página no cabía en 1280 px
        fake_ip = QCheckBox(t("Uso un proxy «fake-ip» (Clash…): permitir descargas a través de él."))
        fake_ip.setChecked(claves.ajustes().get("proxy_fake_ip") is True)
        fake_ip.toggled.connect(lambda v: claves.elegir_por_defecto("proxy_fake_ip", v))
        defecto_lay.addWidget(fake_ip)
        defecto_lay.addWidget(etiqueta(t("Con esto la app ya no puede impedir que un enlace llegue a tu red local."),
                                       "sub"))
        lay.addWidget(defecto)
        # Nube de video en Modal: instalar el motor una vez y fijar el tope del mes para no pasar del crédito gratis.
        nube_caja, nube_lay = tarjeta()
        nube_lay.addWidget(etiqueta(f"☁️  {t('Mi nube de video (Modal)')}", "sub"))
        nube_lay.addWidget(etiqueta(t("Crea una cuenta en modal.com, crea un token en Settings → API tokens (ak-… y "
                                      "as-…), pega las dos partes juntas arriba y pulsa «Instalar motor». Plan "
                                      "Starter: US$1 de crédito gratis al mes sin tarjeta, o US$30 gratis al mes si "
                                      "añades un método de pago (pon un límite de uso de US$30 en Usage & billing "
                                      "para no pagar nada). Cada clip de 5 s cuesta unos US$0.20 a 0.35.")))
        fila = QHBoxLayout()
        self.limite = QSpinBox()
        self.limite.setRange(0, 300)  # sin tarjeta Modal da US$1 al mes (unos 2 clips): se baja aquí
        self.limite.setValue(nube.limite())
        self.limite.setPrefix(t("Máximo "))
        self.limite.setSuffix(t(" clips al mes"))
        self.limite.valueChanged.connect(lambda v: claves.elegir_por_defecto("limite_nube_mensual", v))
        self.uso_nube = etiqueta("", "sub")
        self.instalar = boton(t("Instalar motor en Modal"))
        self.instalar.clicked.connect(self._instalar_nube)
        fila.addWidget(self.limite)
        fila.addWidget(self.uso_nube, 1)
        fila.addWidget(self.instalar)
        nube_lay.addLayout(fila)
        lay.addWidget(nube_caja)
        self.tarea = None  # conectar o instalar (la comprobación de conexiones va a la vez, aparte)
        self.comprobando = False
        self.revisada.connect(self._comprobado)
        self._refrescar()

    def showEvent(self, evento):  # lo apuntado mientras se trabajaba en otra página (también la voz que dejó fija)
        self._refrescar()
        super().showEvent(evento)

    def comprobar_ahora(self, al_abrir: bool = False):
        """Comprueba en otro hilo cada servicio conectado (claves.comprobar). al_abrir: la de cuando se abre la app;
        si falla, no salta ninguna ventana (se ve en su pastilla y se puede repetir con el botón).
        Un hilo daemon y no un QThread (Tarea): Modal tarda hasta 60 s, y cerrar la app con un QThread vivo la tumbaba
        («QThread destroyed while running»). El resultado vuelve por la señal `revisada`, en el hilo de la ventana."""
        if self.comprobando or not claves.cargar():
            return
        self.comprobando = True
        self.comprobar.setEnabled(False)
        self.comprobar.setText(t("Comprobando…"))
        self._pintar_estados(comprobando=True)

        def revisar():
            try:
                claves.comprobar()
                error = ""
            except Exception as e:  # se cuenta en claro; el detalle, en la consola
                traceback.print_exc()
                error = texto_de_error(e)
            try:
                self.revisada.emit(error, al_abrir)
            except RuntimeError:  # la ventana ya se cerró: no hay a quién contárselo
                pass
        threading.Thread(target=revisar, daemon=True).start()

    def _comprobado(self, error: str, al_abrir: bool):
        self.comprobando = False
        self.comprobar.setEnabled(True)
        self.comprobar.setText(t("Comprobar conexiones"))
        self._pintar_estados()
        self._pintar_actividad()  # la comprobación de Gemini es un pedido de verdad: también sale ahí
        if error and not al_abrir:
            mensaje_error(self, t("No se pudo comprobar"), error)

    def _pintar_estados(self, comprobando: bool = False):
        """La pastilla de cada servicio (Funciona, Sin saldo, Clave no válida…), con el detalle y qué hacer al pasar
        el ratón; debajo, qué hacer con los que no atienden; arriba, cuándo se comprobó."""
        conectadas, estados = claves.cargar(), claves.estados()
        pasos, fechas = [], []
        for proveedor, pastilla in self.estados.items():
            e = estados.get(proveedor) or {}
            if proveedor not in conectadas:
                pastilla.setText(t("No conectada"))
                pastilla.setStyleSheet("color: #8D8D9A;")
                pastilla.setToolTip("")
                continue
            texto, color = ESTADOS["comprobando" if comprobando else e.get("estado", "conectada")]
            pastilla.setText(texto)
            pastilla.setStyleSheet(_estilo_chip(color))
            saldo = t("Su saldo solo se ve al usarla: si se acaba, la actividad de la IA lo dice.") \
                if e.get("estado") == "clave_ok" else ""
            pastilla.setToolTip("\n".join(d for d in (e.get("detalle"), e.get("paso"), saldo, claves._cuando(e)) if d)
                                if e else t("Pulsa «Comprobar conexiones» para saber si funciona."))
            if e:
                fechas.append(e["fecha"])
            if e.get("estado", "ok") != "ok" and e.get("paso"):
                pasos.append(f"⚠️ {claves.frase(proveedor, e['estado'])}. {e['paso']}")
        self.pasos.setText("\n".join(pasos))
        self.pasos.setVisible(bool(pasos))
        ultima = claves._cuando({"fecha": max(fechas)}) if fechas else ""
        self.comprobado.setText(ultima[:1].upper() + ultima[1:])

    def _pintar_actividad(self):
        """Lo gastado hoy y este mes por servicio, y las últimas llamadas a la IA (de la más nueva a la más vieja)."""
        gasto = actividad.gasto()

        def importes(por_servicio: dict) -> str:
            if not por_servicio:
                return t("nada de pago")
            partes = [f"{actividad.nombre_servicio(p)} {actividad.texto_costo(usd)}"
                      for p, usd in sorted(por_servicio.items(), key=lambda x: -x[1])]
            total = t("total {costo}", costo=actividad.texto_costo(sum(por_servicio.values())))
            return " · ".join(partes) + (f" ({total})" if len(partes) > 1 else "")
        self.gasto.setText(t("Gasto estimado de hoy: {importes}", importes=importes(gasto["hoy"])) + "\n"
                           + t("Este mes: {importes}", importes=importes(gasto["mes"])))
        llamadas = actividad.ultimas(MAX_ACTIVIDAD)
        hoy = time.strftime("%Y-%m-%d")
        self.tabla.setRowCount(len(llamadas))
        for fila, l in enumerate(llamadas):
            fecha, fallo = l["fecha"], l["resultado"] != "ok"
            tarea = actividad.nombre_tarea(l["tarea"])
            celdas = (fecha[11:16] if fecha[:10] == hoy else f"{fecha[8:10]}/{fecha[5:7]} {fecha[11:16]}",
                      f"{t('Agente MCP')} · {tarea}" if l["origen"] == "mcp" else tarea,
                      actividad.nombre_que(l["que"]),
                      # con Claude, el modelo que respondió (Opus 5.5 o Sonnet 5.5): cambian lo que cuesta
                      " ".join(filter(None, (actividad.nombre_servicio(l["proveedor"]),
                                             claves.MODELOS_CLAUDE.get(l["modelo"])))),
                      t("no se cobró") if fallo and not l["costo"] else actividad.texto_costo(l["costo"]),
                      actividad.texto_resultado(l))
            for columna, texto in enumerate(celdas):
                celda = QTableWidgetItem(texto)
                celda.setToolTip(f"{texto}\n{l['modelo']}" if columna == 3 and l["modelo"] else texto)
                if columna == 5:
                    celda.setForeground(QColor("#FFB454" if fallo else "#3DDC97"))
                self.tabla.setItem(fila, columna, celda)
        self.tabla.setVisible(bool(llamadas))
        self.sin_actividad.setVisible(not llamadas)

    def _instalar_nube(self):
        self.instalar.setEnabled(False)
        self.instalar.setText(t("Instalando (varios minutos)…"))
        self.tarea = Tarea(lambda aviso: {"salida": nube.instalar()})
        self.tarea.listo.connect(lambda r: mensaje(
            self, t("Motor instalado"), t("El motor de video ya está en tu nube de Modal. Elige «Mi nube Modal» en "
                                          "«Animar escenas con IA de video».")))
        self.tarea.fallo.connect(lambda e: mensaje_error(self, t("No se pudo instalar"), e))
        self.tarea.finished.connect(lambda: (self.instalar.setEnabled(True),
                                             self.instalar.setText(t("Instalar motor en Modal"))))
        self.tarea.start()

    def _refrescar(self):
        self.lista.clear()
        for archivo in claves.apartadas():
            self.lista.addItem("⚠️ " + t("No se pudo leer un archivo de claves: se guardó aparte, cifrado, en la "
                                         "carpeta de datos de la app ({archivo}). No lo borres: si sus claves se "
                                         "pueden leer, la app las recupera sola. Mientras, vuelve a conectar las que "
                                         "necesites.", archivo=archivo.name))
        for c in claves.publico():
            modelos = " · ".join(f"{USOS_UI.get(u, u)}: {c.get('modelo_' + u)}" for u in c["usos"]
                                 if c.get("modelo_" + u))
            item = QListWidgetItem(f"✅ {claves.nombre(c['proveedor'])} · {c['clave']}" + (f"\n{modelos}" if modelos else ""))
            item.setData(Qt.UserRole, c["proveedor"])
            self.lista.addItem(item)
        if not self.lista.count():
            self.lista.addItem(t("Sin claves todavía: casi todo funciona en modo gratis sin clave, pero más lento y "
                                 "simple (guiones con IA básica, una imagen por hora y unos minutos de animación al día). La música "
                                 "con IA sí necesita clave (ElevenLabs o Gemini).\n"
                                 "Para más calidad y velocidad, conecta claves gratis: Groq (console.groq.com) y "
                                 "Cloudflare (imágenes)."))
        conectadas = claves.cargar()
        self._pintar_estados()
        self._pintar_actividad()
        self.uso_nube.setText(t("Este mes: {n} de {m} clips", n=nube.usados_mes(), m=nube.limite())
                              if "modal" in conectadas else t("Sin conectar"))
        self.nota_diseno.setVisible(not {"anthropic", "openai"} & conectadas.keys())
        actual = claves.ajustes()
        for uso, combo in self.selectores.items():
            combo.blockSignals(True)
            combo.clear()
            for p in claves.opciones(uso):
                nombre = NOMBRES_PROVEEDOR.get(p, p.capitalize())
                if uso == "video" and p == "auto":  # que se sepa adónde va la foto antes de elegir
                    nombre = t("Automático (tu nube Modal si está conectada; si no, Space público de Hugging Face)")
                elif uso == "diseno" and p == "auto":
                    nombre = t("La misma que escribe los guiones")
                elif uso == "video_voz" and p == "auto":  # Kling y Seedance cobran: solo eligiéndolos
                    nombre = t("Automático (Gemini, si está conectada)")
                combo.addItem(nombre, p)
            combo.setCurrentIndex(max(combo.findData(actual.get(uso, "auto")), 0))
            combo.blockSignals(False)
        self.voz_fija.blockSignals(True)
        self.voz_fija.clear()
        self.voz_fija.addItem(t("Preguntarme en cada trabajo (si tengo ElevenLabs)"), "")
        for nombre, voz in desde_prompt.voces().items():
            self.voz_fija.addItem(nombre, voz)
        self.voz_fija.setCurrentIndex(max(self.voz_fija.findData(desde_prompt.voz_preferida()), 0))
        self.voz_fija.blockSignals(False)
        self.voz_fija._poner_ayuda()

    def _abrir_consola(self, web, proveedor):
        """La página donde se saca la clave; la de Kling y Seedance la da su módulo (CONSOLA)."""
        try:
            web = web or claves.modulo_video(proveedor).CONSOLA
        except ImportError:
            return mensaje_error(self, t("Todavía no disponible"), t("Esta versión de Ráfaga Studio todavía no trae "
                                                                     "{proveedor}: actualízala.",
                                                                     proveedor=proveedor.capitalize()))
        QDesktopServices.openUrl(QUrl(web))

    def _conectar(self, proveedor=None, servicio=""):
        """Comprueba la clave en otro hilo (la ventana no se congela). Con proveedor (Kling o Seedance), la clave se
        pide en una ventana aparte, oculta, y se prueba solo con ese servicio."""
        if self.tarea and self.tarea.isRunning():  # soltar un hilo que corre tumba la app
            return
        if proveedor:
            clave, ok = QInputDialog.getText(self, t("Conectar {servicio}", servicio=servicio),
                                             t("Pega tu clave de API de {servicio}:", servicio=servicio),
                                             QLineEdit.Password)
            clave = clave.strip() if ok else ""
        else:
            clave = self.entrada.text().strip()
        if not clave:
            return
        botones = [self.conectar] + ([self.botones_pago[proveedor]] if proveedor else [])  # el de su fila, a la vista
        for b in botones:
            b.setEnabled(False)
            b.setText(t("Comprobando…"))
        tarea = self.tarea = Tarea(lambda clave, aviso: claves.detectar(clave, proveedor or None), clave=clave)
        tarea.listo.connect(lambda info: self._conectada(info, limpiar=not proveedor))
        tarea.fallo.connect(lambda e: mensaje_error(
            self, TITULO_FALLO.get(getattr(tarea.error, "estado", ""), t("No se pudo conectar")), e))
        tarea.finished.connect(lambda: [(b.setEnabled(True), b.setText(t("Conectar"))) for b in botones])
        tarea.start()

    def _conectada(self, info, limpiar=True):
        aviso = info.pop("aviso", "")  # p. ej. conectada sin poder ver sus voces: se dice, no se guarda
        claves.guardar(info)
        if limpiar:  # la de Kling o Seedance se pegó en su ventana: lo que haya en el cuadro de arriba se queda
            self.entrada.clear()
        self._refrescar()
        if aviso:
            mensaje(self, ESTADOS["permiso"][0], aviso)

    def _quitar(self):
        item = self.lista.currentItem()
        if item and item.data(Qt.UserRole):
            claves.borrar(item.data(Qt.UserRole))
            self._refrescar()
