<div align="center">

<img src="assets/icono.png" width="96" alt="Logo de Ráfaga Studio">

# Ráfaga Studio

Ráfaga Studio existe para ayudar a los creadores de contenido a hacer sus videos fácilmente, sin tanta edición y sin pagar muchas herramientas a la vez.

Escribe una frase y recibe un video corto terminado: guion, imágenes, voz, subtítulos y montaje final.<br>
Un estudio creativo con IA para Windows 10 y 11, gratis y de código abierto (GPL-3.0). Hacer un video desde una frase
funciona sin ninguna clave.<br>
O conecta Claude Code, Claude Desktop u otra app de IA compatible con MCP, y dirige todo el estudio desde tu chat.

[![Última versión](https://img.shields.io/github/v/release/santo29/rafaga-studio?color=7c5cff&label=versión)](https://github.com/santo29/rafaga-studio/releases/latest)
[![Licencia: GPL-3.0](https://img.shields.io/github/license/santo29/rafaga-studio?color=22c55e&label=licencia)](LICENSE)
[![Windows 10 y 11](https://img.shields.io/badge/plataforma-Windows%2010%20%7C%2011-0078d4)](#instalación)
[![MCP: 17 herramientas](https://img.shields.io/badge/MCP-17%20herramientas-7c5cff)](#conecta-tu-ia-favorita-mcp)
[![Idiomas: ES, EN, PT, FR](https://img.shields.io/badge/idiomas-ES%20%7C%20EN%20%7C%20PT%20%7C%20FR-f59e0b)](idiomas)

[Descargar para Windows](https://github.com/santo29/rafaga-studio/releases/latest) ·
[Configuración gratis](#configuración-gratis-3-videos-al-día) ·
[Ver la demostración](ejemplos/presentacion-app.mp4) ·
[Preguntas y ayuda](https://github.com/santo29/rafaga-studio/discussions) ·
[Read in English](README.md)

<sub>Instalador de 53 MB y luego unos 1,5 GB de librerías de IA (de 10 a 30 min). Windows 10 u 11 de 64 bits. Aún sin firma digital: si Windows muestra un aviso, elige Más información y luego Ejecutar de todas formas.</sub>

<a href="ejemplos/presentacion-app.mp4"><img src="ejemplos/presentacion-app.gif" width="680" alt="Demostración de Ráfaga Studio"></a>

<sub>Este video se hizo con el propio Ráfaga Studio: la app real en pantalla y su propio editor.</sub>

</div>

## Resumen

Ráfaga Studio convierte una frase en contenido terminado: guion, escenas, voz, subtítulos y montaje final. Funciona en
tu PC, sin programar, sin consola, sin cuenta de Ráfaga y sin suscripciones.

- **Tu IA favorita dirige el estudio.** Conéctala por MCP, pide desde tu chat y deja que escriba los guiones.
- **Un solo cuadro para todas las claves.** Pegas una clave y la app reconoce de qué servicio es.
- **Movimiento real.** Texto a video y foto a video, en tu propia nube Modal o en el servicio de video con IA que elijas.
- **Un Director con IA.** Pides por texto o por voz, adjuntas tus fotos, y planifica el trabajo y usa las herramientas
  adecuadas.
- **Sin membresía y sin costos sorpresa.** Hay opciones gratis para el guion, las imágenes, el movimiento, la voz y los
  subtítulos. Las canciones hechas con IA y las escenas que hablan con labios sincronizados de Crear con IA necesitan
  un servicio de pago. Las imágenes, videos, voces y canciones de pago enseñan su costo máximo y preguntan antes. Tres
  costos van sin preguntar: la IA de texto que conectaste (centavos por guion, se ven en **Actividad de la IA**); tu
  propio crédito de Modal; y OpenAI, si lo elegiste para transcribir (US$0,006 por minuto, en subtítulos automáticos,
  Shorts mágicos, videos musicales y escenas que hablan). Mira [cuánto cuesta un video](#cuánto-cuesta-un-video).
- **Tus datos son tuyos.** Sin servidores nuestros y sin analítica. Las claves se guardan cifradas en tu PC.

## Ejemplos

Todo lo siguiente se hizo con Ráfaga Studio. Las marcas y las personas son ficticias. Claude, como Director, escribió
los guiones y armó los diseños. La manzana que habla usa clips de Gemini de pago (cerca de US$1 por escena), la
portada de álbum, el flyer y el logo usan imágenes de Gemini de pago en 2K (cerca de US$0,05 cada una) y el baile de
merengue se animó en nuestra propia nube Modal, con su crédito gratis del mes. Sin claves, los resultados son más
simples.

| Personaje que habla | Tráiler de anime | Movimiento con IA |
|---|---|---|
| <a href="ejemplos/manzana-habla.mp4"><img src="ejemplos/manzana-habla.gif" width="170" alt="Una manzana que habla"></a> | <a href="ejemplos/leyenda-rafaga.mp4"><img src="ejemplos/leyenda-rafaga.gif" width="300" alt="Tráiler de anime"></a> | <a href="ejemplos/baile-merengue.mp4"><img src="ejemplos/baile-merengue.gif" width="170" alt="Dos bailarines ficticios bailando merengue"></a> |

| Portada de álbum | Flyer de evento | Logo |
|---|---|---|
| <img src="ejemplos/portada-alto-voltaje.jpg" width="240" alt="Portada de álbum de un artista ficticio"> | <img src="ejemplos/flyer-noche-neon.jpg" width="170" alt="Flyer de una fiesta ficticia"> | <img src="ejemplos/logo-barberia-el-rey.jpg" width="240" alt="Logo de una barbería ficticia"> |

| Anuncio de marca | Miniatura de YouTube | Mascota |
|---|---|---|
| <a href="ejemplos/anuncio-rafaga.mp4"><img src="ejemplos/anuncio-rafaga.gif" width="300" alt="Anuncio de Ráfaga Studio"></a> | <img src="ejemplos/miniatura-leyenda.jpg" width="300" alt="Miniatura de YouTube"> | <img src="assets/mascota.jpg" width="200" alt="Rafa, la mascota de Ráfaga Studio"> |

Los pedidos y los diseños por capas de estos ejemplos están en [`ejemplos/`](ejemplos), y se pueden reproducir con
`python ejemplos/crear.py` y `python ejemplos/crear_disenos.py`.

## Funciones

| Herramienta | Qué hace |
|---|---|
| Director IA | Planifica y ejecuta trabajos completos desde un pedido por texto o voz, en un chat a página completa que muestra tus adjuntos y resultados. Sabe qué servicios conectaste y cómo los tienes |
| Crear con IA | De la idea al video terminado, vertical u horizontal, con movimiento de IA, voz, subtítulos, tu propia música de fondo si quieres y acabado de estudio |
| Foto a video | Da vida a una foto con el movimiento de cámara que elijas |
| Editor de video | Línea de tiempo, transiciones, efectos al ritmo, textos, stickers, subtítulos automáticos, voz que se coloca sola escena por escena, exportación 4K, grabación con cámara y avatar con IA (beta) |
| Diseño | Publicaciones, miniaturas, flyers, logos y estampados por capas, con composición de la IA y exportación 4K |
| Shorts mágicos | Encuentra los mejores momentos de un video largo y los recorta en vertical con subtítulos |
| Anuncios | Convierte la foto de un producto en varias versiones de anuncio para pruebas A/B |
| Música | Letras, producción y videos musicales con karaoke en cualquier género |
| Cabina de grabación | Graba sobre una pista, con afinación, cadenas de voz, mezcla y máster |
| Dibujos animados | Series animadas con personajes coherentes, guion gráfico y voces |
| Nichos virales | Investiga datos reales de YouTube y propone nichos con ideas listas |
| Publicar | Programa videos en YouTube con tu propia app de Google |

## Conecta tu IA favorita (MCP)

Convierte la IA que ya usas en un estudio creativo completo. Conéctala una vez y pide lo que quieras desde tu chat:

> Haz un video vertical de 30 segundos sobre tres lugares de la República Dominicana.

Tu IA dirige. Ráfaga Studio produce las imágenes, el movimiento, la voz, los subtítulos y el montaje final, y entrega el
archivo terminado.

- **Ahorra en texto.** Tu IA puede escribir los guiones y los diseños, así el estudio no hace llamadas propias a una IA de
  texto para ese trabajo. La mayor parte del costo de un video son las imágenes y el movimiento, que usan los servicios
  elegidos en **Claves de IA**, donde siempre hay opciones gratis.
- **Crea mucho más que video.** Sus 17 herramientas cubren shorts, anuncios, canciones, videos musicales, diseño, edición,
  series animadas, investigación de nichos y programación en YouTube.
- **Mantén el control.** Las imágenes, videos, voces y canciones de pago, publicar y guardar en la memoria esperan tu
  aprobación en una ventana de Ráfaga Studio.

Para conectarla, abre **Conexión MCP** en la app y elige conectar. Ráfaga Studio se registra en Claude Code y Claude
Desktop. Para otros clientes [MCP](https://modelcontextprotocol.io) que inician servidores locales, esa misma página
muestra el comando exacto para copiar.

<details>
<summary>Las 17 herramientas MCP</summary>

| Herramienta | Qué hace |
|---|---|
| `crear_video` | Hace un video completo desde un pedido: narración, imágenes, voz, subtítulos y montaje final |
| `sacar_shorts` | Saca los mejores shorts del enlace de un video largo (YouTube, Facebook, TikTok…), con títulos y hashtags |
| `investigar_nichos` | Investiga nichos virales con datos reales de YouTube y propone ideas de video |
| `crear_anuncios` | Hace varios anuncios en video para pruebas A/B desde la foto de un producto |
| `crear_cancion` | Escribe y produce una canción o pista |
| `crear_video_musical` | Hace el video musical de una canción, con la letra estilo karaoke |
| `producir_cancion` | Cabina: de una pista y una voz grabada a una canción mezclada y masterizada |
| `separar_voz_y_pista` | Separa una canción en voz e instrumental en tu PC |
| `crear_diseno` | Diseña una pieza gráfica por capas: publicación, miniatura, flyer, logo y más |
| `editar_video` | Une fotos y videos en un proyecto del editor, con música y subtítulos automáticos, y exporta MP4 hasta 4K |
| `crear_serie` | Crea una serie animada con personajes originales, cada uno con su apariencia y su voz fijas |
| `crear_episodio` | Escribe y hace el capítulo siguiente de una serie |
| `programar_publicacion` | Programa un video en tu canal de YouTube: se sube como privado con su hora de salida |
| `recordar_preferencia` | Guarda una preferencia duradera para los próximos trabajos |
| `listar_series` | Lista las series animadas (solo lee) |
| `listar_proyectos` | Lista tus proyectos (solo lee) |
| `listar_opciones` | Lista formatos, voces y servicios de IA conectados, sin mostrar las claves, y la memoria del estudio: tus preferencias guardadas, tu marca (sin el logo) y tus últimos trabajos (solo lee) |

</details>

## Instalación

Requisitos: Windows 10 u 11 de 64 bits, unos 3 GB libres y conexión a internet. No hace falta tarjeta gráfica.

1. Baja el último instalador `RafagaStudio-Setup` (unos 53 MB) desde
   [Versiones](https://github.com/santo29/rafaga-studio/releases/latest), en la sección Assets.
2. Ábrelo. El instalador aún no tiene firma digital, así que Windows puede mostrar «Windows protegió su PC». Elige
   **Más información** y luego **Ejecutar de todas formas**. No pide permisos de administrador. Si el Control
   inteligente de aplicaciones está activado en Windows 11, puede bloquear el instalador, porque aún no tiene firma.
3. Acepta los términos y elige **Instalar**. El instalador descarga Python y las librerías de IA (unos 1,5 GB, de 10 a
   30 minutos) y comprueba la huella de cada archivo. Si se corta la conexión, ejecútalo otra vez y sigue donde quedó.

## Primeros pasos

1. Abre **Crear con IA** y escribe tu idea, por ejemplo: *5 datos impactantes del fondo del océano, tono misterioso*.
2. Elige **Generar video**. Una barra de progreso muestra cada escena mientras se hace.
3. Al terminar, míralo en el reproductor, abre su carpeta o envíalo al editor de video.

Funciona sin ninguna clave, con servicios gratis. Sin claves, cada paso de IA tarda más, porque el servicio de texto
gratis hace esperar entre una respuesta y otra. Las imágenes y el movimiento comparten una pequeña cuota anónima de
Hugging Face: cuando se acaba, las escenas dejan de moverse (van con un zoom suave) y las imágenes salen en baja
resolución y pueden llevar marca de agua. Conectar Groq y Cloudflare toma unos dos minutos, no cuesta nada y da un
primer video mucho mejor. Mira la [configuración gratis](#configuración-gratis-3-videos-al-día).

## Configuración gratis: 3 videos al día

No necesitas un plan de pago para empezar. Crea estas claves gratis, pega cada una en **Claves de IA** y podrás hacer unos
tres videos cortos al día sin costo.

| Servicio | Qué hace | Lo que da gratis | Dónde conseguirla |
|---|---|---|---|
| Groq | Escribe los guiones | Plan gratis | [Crear clave](https://console.groq.com/keys) |
| Cloudflare Workers AI | Dibuja las imágenes | Unas 100 imágenes al día | [Crear token](https://dash.cloudflare.com/profile/api-tokens) |
| Modal (opcional) | Añade movimiento real con Wan 2.2 | US$30 de cómputo al mes | [Crear token](https://modal.com/settings/tokens) |

Las voces (Microsoft Edge) y los subtítulos (Whisper, en tu PC) ya vienen incluidos y no necesitan clave.

Lo que cabe en estas cuotas:

- **Tres videos de 45 segundos al día** usan hasta 30 imágenes, muy por debajo de la cuota diaria de Cloudflare.
- **El crédito de Modal** alcanza como mínimo para 85 escenas con movimiento al mes, el límite de fábrica de la app, que
  puedes cambiar en **Claves de IA**: cerca de 3 al día, o unos 8 videos de 45 segundos animados por completo. Las demás
  escenas llevan un zoom suave.
- **Sin Modal**, un Space público y gratis de Hugging Face anima unas pocas escenas al día, con fila de espera. No necesita
  clave.

El crédito de US$30 de Modal pide una tarjeta registrada, así que [pon un límite de uso de US$30](https://modal.com/settings/usage)
y no pagas nada. Cada servicio fija sus límites, y pueden cambiar. Las voces gratis de Edge no están garantizadas para uso
comercial. Los modelos gratis también pueden cometer errores: mira
[modelos gratis y económicos](#modelos-gratis-y-económicos).

## Modelos gratis y económicos

Los modelos gratis son una buena forma de empezar, pero pueden cometer errores o alejarse de lo que pediste: una escena
puede perder un detalle, mostrar algo que no pediste o no coincidir con la narración. Esto puede pasar aunque Claude u otra
IA dirija el estudio por MCP. Tu IA escribe el guion y los pedidos, pero las imágenes y el video los hacen los servicios
que conectaste.

Para los videos que vayas a publicar, recomendamos un modelo económico para las imágenes, como Nano Banana en Gemini.

Este es el mismo pedido enviado a dos modelos durante una prueba real de Ráfaga Studio:

| Pedido | Gratis: FLUX.1 schnell en Cloudflare | Económico: Nano Banana en Gemini, unos US$0,03 por imagen |
|---|---|---|
| Semillas espinosas de bardana sobre lana y pelo de perro | <img src="ejemplos/calidad-gratis-1.jpg" width="240" alt="Modelo gratis: semillas en forma de estrella"> | <img src="ejemplos/calidad-economico-1.jpg" width="240" alt="Modelo económico: semillas redondas y espinosas"> |
| Un zapato deportivo blanco con correa de tela y sin cordones | <img src="ejemplos/calidad-gratis-2.jpg" width="240" alt="Modelo gratis: dos zapatos, uno con cordones"> | <img src="ejemplos/calidad-economico-2.jpg" width="240" alt="Modelo económico: un zapato con correa y sin cordones"> |

Los resultados cambian según el modelo y el pedido, y ningún modelo acierta siempre. Para obtener mejores resultados:

- Describe cada escena con detalle, también lo que no debe aparecer.
- Elige tus servicios de imágenes y video en **Claves de IA**.
- Revisa cada escena antes de publicar.

## Cuánto cuesta un video

No hay membresía. Pagas directamente a cada servicio lo que usas, casi todos los pasos tienen una opción gratis (las
canciones hechas con IA y las escenas que hablan con labios sincronizados de Crear con IA no), y la app enseña el costo
máximo de las imágenes, videos, voces y canciones de pago antes de empezar.

Esto costó un video vertical de 30 segundos con seis escenas en movimiento, en una prueba real de noviembre de 2026:

| Paso | Servicio | Costo |
|---|---|---|
| Guion | Claude Opus 5.5 (Groq es gratis) | US$0,06 |
| 6 imágenes | Nano Banana en Gemini (Cloudflare es gratis) | US$0,20 |
| 6 clips con movimiento | Wan 2.2 en tu nube Modal | Unos US$0,91, del crédito mensual de Modal |
| Voz, subtítulos y edición | Voces de Microsoft Edge y tu PC | Gratis |
| **Total** | | **Unos US$1,17** |

Con esos precios y con el crédito de US$30 al mes de Modal, un mes costaría unos US$3 con 10 videos, US$8 con 30 y US$75
con 90. Sin ese crédito, serían unos US$12, US$35 y US$105.

Estas cifras salen de una sola prueba y cambian según la duración de cada video, los modelos que elijas y los precios de
cada servicio. Ese video tardó unos 11 minutos en hacerse. Los modelos de video premium pueden dar mejores resultados a un
precio más alto, y puedes conectar Kling o Seedance en **Claves de IA**. Si haces muchos videos con un modelo premium, puede
convenirte el plan propio de ese servicio.

## Conecta tus servicios de IA

Abre **Claves de IA**, elige **Conseguir clave** junto a un servicio, créala en su sitio web y pégala en el cuadro de
arriba. Las claves se cifran con tu cuenta de Windows, y cada una solo viaja a su propio servicio.

| Servicio | Qué añade | Precio |
|---|---|---|
| Groq | Guiones y transcripción rápidos | Gratis |
| Cloudflare Workers AI | Unas 100 imágenes al día. Pega juntos el ID de cuenta y el token | Gratis |
| Pollinations | Imágenes y guiones | Gratis |
| Gemini | Guiones y, si los eliges, imágenes Nano Banana, video con voz y música Lyria | Gratis, con opciones de pago |
| Modal | Tu propia nube de video con IA (Wan 2.2). Pega las dos partes del token y elige **Instalar motor en Modal** | US$1 gratis al mes, o US$30 con una tarjeta registrada (pon en Modal un límite de US$30 y no pagas nada) |
| ElevenLabs | Voces realistas y música | Plan gratis pequeño |
| Kling, Seedance | Escenas animadas y con voz | De pago, solo si los eliges |

El movimiento real se controla con **Animar escenas con IA de video**, en **Claves de IA**: déjalo en Automático o elige
tu nube Modal. **Comprobar conexiones** muestra el estado real de cada servicio y qué hacer si algo falla.

<details>
<summary>Todos los proveedores</summary>

| Tarea | Gratis | Con créditos o de pago |
|---|---|---|
| Texto y guiones | Groq, Gemini, Pollinations (sin clave) | Claude, OpenAI, OpenRouter, xAI, DeepSeek |
| Imágenes | Cloudflare Workers AI, Pollinations, FLUX en Hugging Face (sin clave) | OpenAI, Replicate, Gemini Nano Banana |
| Imagen a video | Hugging Face ZeroGPU (Wan 2.2) | Tu nube Modal, Pollinations, Gemini Omni, Kling, Seedance |
| Video con voz y labios sincronizados | | Gemini Omni, Kling, Seedance |
| Voz | Voces de Microsoft Edge | ElevenLabs |
| Transcripción | Tu PC (Whisper), Groq | OpenAI |
| Separar voz y pista | Tu PC (Demucs) | |
| Música | | ElevenLabs Music, Gemini Lyria |

En modo Automático la app usa primero tu nube Modal si está conectada, y después las opciones gratis. Kling y Seedance
nunca se usan en Automático, y los clips de pago tienen un tope de 15 por trabajo.

</details>

## Privacidad y seguridad

Ráfaga Studio no tiene servidores nuestros, cuentas ni analítica. Las funciones de IA envían tus pedidos directamente al
servicio que hace el trabajo, también a los servicios gratis sin clave. Cada envío de datos está en el
[aviso de privacidad](PRIVACIDAD.md).

Ráfaga Guardia, integrado en la app, registra lo que la app bloquea, comprueba que su código es el que instalaste y puede
bloquear lo sensible hasta que lo desbloquees. Lee [SECURITY.md](SECURITY.md) para ver los detalles y límites, y para
informar de una vulnerabilidad.

## Preguntas frecuentes

<details>
<summary>¿Es gratis?</summary>

Sí. La app no tiene cuentas, suscripciones ni pagos internos. Solo pagas los servicios de IA que elijas usar, directamente
a ellos, y la app enseña antes el costo máximo de las imágenes, videos, voces y canciones de pago. Se permite el uso comercial de lo que crees; consulta los
[términos](TERMINOS.md). Las voces gratis de Microsoft Edge no están garantizadas para uso comercial: para eso, usa una
voz con licencia comercial.

</details>

<details>
<summary>¿Necesito un PC potente?</summary>

No. Las imágenes y la animación las hacen servicios en internet o tu nube Modal. Tu PC monta el video y hace la
transcripción y la separación de voz y pista con el procesador.

</details>

<details>
<summary>¿Qué pasa si un servicio falla o se queda sin saldo?</summary>

La app avisa y pasa a la siguiente opción disponible, sin pagar dos veces. Si un paso solo se puede hacer pagando, se
detiene antes de cobrar y te dice cómo arreglarlo. **Actividad de la IA**, en **Claves de IA**, enseña cada llamada y un
estimado de lo gastado.

</details>

<details>
<summary>¿Dónde están mis videos?</summary>

En **Mis proyectos**. Elige un proyecto y luego **Abrir carpeta**. Desinstalar la app no borra tus proyectos ni tus
claves.

</details>

<details>
<summary>¿Funciona en macOS o Linux?</summary>

Todavía no. Está en el plan de trabajo.

</details>

## Desarrollo

Requiere Python 3.14 y las librerías gratuitas de
[Microsoft Visual C++](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist) (x64; casi todos los PC ya las
tienen, y el instalador las trae). Se recomienda [Node.js](https://nodejs.org) para las descargas de YouTube.

```bat
git clone https://github.com/santo29/rafaga-studio.git
cd rafaga-studio
"Ráfaga Studio.bat"
```

Usa el motor como librería de Python:

```python
from motor import desde_prompt, shorts

desde_prompt.generar("Una manzana que habla explica por qué la fruta da energía", formato="9:16", segundos=16)
shorts.generar("https://youtu.be/…", formato="9:16", cantidad=3)
```

- Un solo registro de herramientas alimenta al Director y al servidor MCP, para que nunca se separen.
- Lo que llega de fuera se comprueba en cada frontera: el contenido de los archivos, los enlaces, las claves y los guiones
  que escriben los agentes.
- Las dependencias van fijadas con su huella en `requirements.lock`.
- `python -m pruebas` ejecuta todo el estudio sin internet, con servicios de IA falsos y sin claves.
- `ISCC instalador\rafaga.iss` crea el instalador con [Inno Setup](https://jrsoftware.org/isinfo.php) 7.

## Plan de trabajo

- [x] De la idea al video, shorts, anuncios, música, diseño, editor de video y dibujos animados
- [x] Director IA con voz en tu PC y servidor MCP
- [x] Personajes que hablan con labios sincronizados
- [x] Instalador para Windows
- [ ] Avatares con IA estables en tu propia nube con GPU
- [ ] Versiones para macOS y Linux
- [ ] Sistema de complementos para nuevos proveedores y efectos

## Contribuir

Las ideas, los informes de errores y los pull requests son bienvenidos. Lee [CONTRIBUTING.md](CONTRIBUTING.md) para
empezar. Buenas primeras contribuciones: nuevos proveedores gratis en `motor/nubes.py`, estilos de voz en
`motor/cabina.py`, géneros en `motor/musica.py` y traducciones en `idiomas/`.

Si Ráfaga Studio te resulta útil, dale una estrella al repositorio, así lo encuentran más creadores, o haz una [donación por PayPal](https://www.paypal.com/donate/?business=rodriguezsanto17%40gmail.com&no_recurring=0&currency_code=USD&item_name=Apoyo%20a%20R%C3%A1faga%20Studio).

## Uso responsable

Usa contenido propio o con permiso, no imites a personas reales sin su consentimiento, y marca el contenido realista
hecho con IA, como exigen YouTube, TikTok y Meta. Consulta los [términos](TERMINOS.md).

## Agradecimientos

Hecho con FFmpeg, faster-whisper, yt-dlp, Pedalboard, Demucs, Matchering, librosa, Praat, Wan 2.2, FLUX, edge-tts, Lucide
y Google Fonts. Lista completa en los [avisos de terceros](AVISOS_DE_TERCEROS.md).

Creado en la República Dominicana por Santo Montilla, con fe en Dios y con Claude como compañero de desarrollo.

## Licencia

Ráfaga Studio es software libre con la [Licencia Pública General de GNU v3.0](LICENSE). Puedes usarlo, estudiarlo,
cambiarlo y repartirlo, también con fines comerciales, siempre que quien reciba tu versión reciba también su código con
la misma licencia. Se ofrece sin garantía.

Los iconos (Lucide, ISC) y las fuentes (Google Fonts, OFL) conservan sus propias licencias. El nombre, el logo, la
portada y la mascota de Ráfaga Studio™ son marcas de Santo Montilla y no entran en la GPL: si repartes una versión
modificada, ponle otro nombre y otro logo.

© 2026 Santo Montilla
