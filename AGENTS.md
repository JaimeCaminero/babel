# Babel — instrucciones para agentes

## Objetivo

Babel es una aplicación de escritorio local para Windows que ayuda a seguir conversaciones de Microsoft Teams mediante transcripción y traducción de voz en tiempo real. El procesamiento de audio, reconocimiento y traducción se ejecutará localmente; no añadir servicios de IA remotos ni enviar audio o transcripciones fuera del equipo sin una decisión explícita del usuario.

El usuario confirmó el 19-10-2026 que Babel debe ofrecer traducción en ambas direcciones, inglés → español y español → inglés, seleccionables en un desplegable por sesión y sin dirección predeterminada. El uso y la calidad de los modelos aún deben validarse. Siguen pendientes el objetivo medible de latencia y precisión, el hardware mínimo y la distribución final. El historial persistente, la lista de conversaciones y las tarjetas de sesiones anteriores quedan expresamente aplazados a otro sprint; no incluir base de datos ni persistencia en el MVP.

El producto se plantea como aplicación Windows independiente, sin bot que se una a la llamada. Babel procesa el audio de la llamada y también el micrófono local seleccionado como fuentes separadas.

**Decisión del usuario del 2026-10-20:** capturar **toda la salida de audio del dispositivo que elija la persona usuaria** (WASAPI loopback del endpoint), no solo Teams. El motivo es que en el portátil Core Ultra 7 255U el process-loopback de Teams Desktop devolvió silencio (RMS 0,00002) mientras el medidor de sesión de Windows mostraba al proceso de medios de Teams (`SlimCore`) reproduciendo con picos de 0,36–0,61. Eso reproduce el issue 414 de Windows-classic-samples. El aislamiento frente a otras aplicaciones queda aplazado («lo de separar lo dejamos para después»). La interfaz debe decir siempre que se capta todo lo que suena en esa salida; nunca se cambia de modo en silencio. El adaptador process-loopback se conserva para un futuro modo aislado (por ejemplo, Teams Web en un Edge dedicado, cuya captura sí funcionó en una prueba).

La captura de proceso obtiene el audio de salida que Teams reproduce en el equipo, no el flujo multimedia interno de Teams ni pistas individuales de participantes. La fuente de micrófono local es independiente y no equivale necesariamente a la señal procesada (cancelación de ruido, ganancia u otros efectos) que Teams envía a los demás. Mantener ambas fuentes identificadas por separado en el pipeline para conservar su procedencia.

La interfaz del MVP permite ir a Inicio y pulsar Play para esperar/capturar audio de Teams. Al empezar a llegar audio, muestra una conversación en formato de chat con transcripción y traducción, mensajes por origen, el nombre real de Teams si existe una vía soportada y, mientras RF-05 siga bloqueado, el fallback acústico pseudónimo autorizado por el usuario el 19-10-2026 («Participante 1», «Participante 2» o «Voz sin clasificar»). El micrófono muestra el nombre de la cuenta de Windows de la persona usuaria, prerrellenado y editable (decisión del 2026-10-20). En una llamada 1 a 1, los mensajes remotos muestran el nombre leído del título de la ventana de llamada de Teams (DEC-28). El color de tarjeta es estable por etiqueta durante la sesión. Las etiquetas acústicas no son nombres reales ni satisfacen RF-05. No incluir lista lateral de conversaciones/sesiones de Babel ni tarjetas de sesiones anteriores en este sprint; requieren persistencia local y base de datos y quedan aplazadas. El nombre automático de Teams sigue siendo requisito de aceptación, no mejora opcional.

## Estado de decisiones

Este archivo establece una base técnica recomendada para iniciar SDD/BDD/TDD. Las decisiones explícitas posteriores del usuario prevalecen. Los elementos marcados como pendientes no se deben resolver mediante suposiciones del agente.

| Tema | Base recomendada | Estado |
| --- | --- | --- |
| Forma del producto | Aplicación de escritorio Windows independiente | Base de trabajo |
| Despliegue | Monolito modular en un solo proceso | Recomendado |
| Diseño interno | Puertos y adaptadores ligeros; núcleo de aplicación separado de Qt, WASAPI y modelos | Recomendado |
| Lenguaje | Python 3.12.x como objetivo inicial; fijar el parche y las dependencias tras comprobar las ruedas de Windows | Recomendado; validar |
| Audio de la llamada | WASAPI loopback de la salida elegida por la persona usuaria (todas las aplicaciones), con aviso visible | Decisión del usuario del 2026-10-20 tras ver que process-loopback de Teams Desktop da silencio; aislamiento aplazado; llamada real pendiente de validar |
| Voz del usuario | Capturar también el micrófono local seleccionado como fuente separada | Requisito confirmado; dispositivo y compatibilidad pendientes de validar |
| Interfaz del MVP | Inicio/Play y vista de conversación activa con transcripción y traducción en tiempo real | Requisito confirmado; layout detallado pendiente |
| Lista lateral y tarjetas de sesiones anteriores | Conversaciones/sesiones de Babel, no chats de Teams | Aplazadas a otro sprint porque requieren persistencia y una base de datos; no forman parte del MVP |
| Nombres en llamadas 1 a 1 (DEC-28, decisión del usuario del 2026-10-20) | Nombre de la otra persona leído del título de la ventana de llamada de Teams («Nombre \| Organización \| email \| Microsoft Teams») con la API pública de títulos de ventana de Win32. Nombre del micrófono tomado de la cuenta de Windows (`GetUserNameEx`), con Office y el email como respaldo; el campo sigue siendo editable | El usuario validó que la ventana de llamada trae el nombre correcto. Solo sirve en 1 a 1: en grupo vuelve a las etiquetas acústicas. El formato del título no es un contrato de Microsoft; si no encaja, se usa el fallback. Cumplimiento parcial de RF-05 (1 a 1), no por turno en grupo |
| Identidad de hablantes | Mostrar automáticamente el nombre real de Teams; sin bot. Fallback acústico local autorizado: nombre configurado para el micrófono y etiquetas pseudónimas para voces remotas | RF-05 sigue bloqueado. RF-08 autoriza el fallback experimental sin presentarlo como nombre real ni como cumplimiento de RF-05. |
| Idiomas | Inglés ↔ español, con selector por sesión y sin valor predeterminado | Confirmado por el usuario el 19-10-2026; validar ambos modelos y su calidad |
| Rendimiento | No hay todavía umbral aceptado de latencia, WER ni calidad de traducción | Pendiente |
| Equipo de referencia | Intel Core i5-13400F, 32 GB DDR4 y NVIDIA GeForce GTX 1080 Ti | Confirmado como equipo de referencia, no como requisito mínimo |
| Portabilidad en equipos de trabajo | La aplicación debería poder ejecutarse en el ordenador de trabajo; mantener una huella razonable sin limitar la calidad máxima de los componentes | Objetivo confirmado; hardware mínimo y presupuestos de RAM/instalador pendientes |
| Persistencia e historial | No guardar audio, transcripciones ni sesiones en el MVP; solo mostrar el flujo en vivo | Confirmado; base de datos e historial local aplazados a otro sprint. Definir alcance, retención y borrado cuando se planifique ese sprint |
| Distribución | Revisar licencias y estrategia de entrega de modelos antes de distribuir | Pendiente |

El equipo de referencia confirmado por el usuario es el PC de sobremesa Intel Core i5-13400F, 32 GB DDR4 y NVIDIA GeForce GTX 1080 Ti. Úsalo para pruebas de rendimiento locales cuando estén disponibles, pero no lo conviertas en el requisito mínimo ni reduzcas por él la calidad o las capacidades del producto.

Para la ronda de optimización iniciada el 2026-10-20, el usuario indicó que probará Babel en otro portátil con Intel Core Ultra 7, sin GPU dedicada, y confirmó que quiere priorizar Intel NPU con OpenVINO. No usar GPU en esta ronda. El 2026-10-20 se identificó el portátil como Intel Core Ultra 7 255U (2 núcleos P con HT + 10 E, 14 hilos, 32 GB). Falta su driver y confirmar que el runtime detecte la NPU; no afirmar aceleración hasta medirla. La CPU de ese portátil se conserva como referencia de comparación; la prueba NPU no puede etiquetar una ejecución CPU como NPU ni cambiar de dispositivo en silencio.

## Arquitectura

Usar un **monolito modular** para la aplicación local. Mantener la lógica en módulos con límites explícitos, sin crear microservicios ni un sistema de plugins cargables por anticipado. El requisito de nombres automáticos de Teams podría requerir una app/extensión de reunión además de la app de escritorio, aunque Babel no debe añadir un bot que se una a la llamada. La documentación consultada enumera permisos RSC de Teams para leer participantes activos y para streaming de audio/vídeo, pero todavía no se ha encontrado una API pública documentada que permita consumirlos y correlacionarlos con los turnos de audio capturados localmente. Mantener esa integración como una prueba de viabilidad bloqueante, no como arquitectura aprobada. La captura local de Windows sigue siendo candidata para el audio y el micrófono, pero por sí sola no identifica participantes remotos.

Aplicar una arquitectura hexagonal ligera. El dominio y los casos de uso no importan PySide6, PyAudioWPatch, CTranslate2 ni bibliotecas concretas de modelos. Definir puertos solo donde separen una frontera real —captura, VAD, ASR, atribución de hablante, MT y presentación—; no añadir persistencia, capas, contenedores DI ni interfaces para cada función sencilla en el MVP.

```mermaid
flowchart LR
    TEAMS[Audio renderizado por Teams] --> CAP[Adaptador Windows process-loopback]
    MIC[Micrófono local seleccionado] --> MICAD[Adaptador de entrada WASAPI]
    CAP --> PIPE[Cola de segmentos con origen y marcas de tiempo]
    MICAD --> PIPE
    PIPE --> VAD[VAD]
    VAD --> ASR[ASR incremental]
    CAP --> DIAR[Diarización acústica del audio remoto]
    ASR --> ATTR[Atribución y nombre del hablante]
    DIAR --> ATTR
    TAPP[App de reunión Teams y permisos RSC: viabilidad pendiente] -.-> ATTR
    ATTR --> MT[Traducción MT]
    ATTR --> VIEW[Vista de conversación PySide6]
    MT --> VIEW
    APP[Casos de uso] -. coordina .-> CAP
    APP -. coordina .-> VAD
    APP -. coordina .-> ASR
    APP -. coordina .-> ATTR
    APP -. coordina .-> MT
```

Estructura orientativa; adaptarla al tamaño real del código:

```text
src/babel/
  domain/             # tipos y reglas independientes de infraestructura
  application/        # casos de uso y coordinación del pipeline
  ports/              # contratos de audio, VAD, ASR, hablantes, MT y UI
  adapters/
    audio/windows/    # WASAPI y conversión de formato
    vad/              # Silero u otra implementación seleccionada
    asr/              # ASR incremental modular; motor y modelo EN/ES pendientes de validar
    speakers/         # diarización y asociación de etiquetas a nombres
    teams/            # integración candidata para identidad; no aprobada hasta prueba
    translation/      # CTranslate2/MarianMT u otro motor seleccionado
    ui/               # PySide6
  bootstrap.py        # composición explícita de adaptadores
docs/
  SPEC_SDD.md
  SPEC_BDD.md
  SPEC_TDD.md
```

### Flujo y concurrencia

El flujo lógico del MVP es captura de ambas fuentes → normalización/resampleo si hace falta → VAD → ASR incremental, con diarización acústica en paralelo sobre el audio remoto → asociación de hablante → traducción → actualización en vivo de la vista. Mantener hipótesis provisionales separadas de texto confirmado para que el usuario pueda ver cambios sin duplicar segmentos. La regla exacta de cuándo confirmar texto, asignar hablante y traducirlo debe definirse y medirse en BDD; no presentar una hipótesis inestable como traducción definitiva. Audio, transcripciones, traducciones y metadatos de sesión son efímeros en el MVP: no persistirlos en disco ni añadir una base de datos.

La GUI vive en el hilo principal. El callback de audio solo copia/encola bloques pequeños y devuelve; no ejecuta VAD, ASR, traducción, escritura de archivos ni operaciones de GUI. Usar `threading`, colas acotadas y señales/slots de Qt como mecanismo inicial. No introducir `asyncio` salvo que una necesidad concreta lo justifique. Especificar y probar el comportamiento de cola llena, parada, reconexión del dispositivo y errores de modelo; no perder audio en silencio.

No guardar audio, texto ni telemetría en logs. La retención o exportación solo se implementa si queda acordada en SDD.

### Interfaz del MVP

- Inicio presenta el botón Play. Al pulsarlo, Babel empieza a esperar/capturar las fuentes aprobadas; la vista principal pasa a la conversación activa y muestra el estado de espera hasta recibir audio.
- Mostrar la transcripción y traducción en tiempo real en una conversación de estilo mensajería, con orden temporal, nombres reales de Teams resueltos automáticamente y color de fondo estable por hablante. El color acompaña al nombre; no es el único modo de distinguir mensajes.
- Conservar diferenciadas la fuente del micrófono local y las voces remotas. La disposición entre texto original/traducido y las marcas de tiempo debe especificarse en BDD.
- No incluir en este sprint la lista lateral de conversaciones/sesiones de Babel, tarjetas de sesiones anteriores, reapertura de conversaciones, base de datos ni ningún otro historial persistente. Son alcance futuro y requieren un nuevo sprint/spec aprobado.
- No persistir en disco audio, transcripciones, traducciones ni metadatos de la sesión. Mantenerlos en memoria solo mientras la sesión activa los necesite; al detener o cerrar, descartarlos.

### Identidad automática de participantes: requisito y prueba de viabilidad

El usuario exige que cada mensaje remoto muestre automáticamente el nombre real del participante de Teams y que Babel no use un bot que se una a la llamada. Este requisito continúa como condición de aceptación. El usuario autorizó además el 19-10-2026 un fallback local experimental: el nombre del micrófono (hoy, de la cuenta de Windows) y etiquetas acústicas remotas «Participante N» o «Voz sin clasificar». El fallback se puede implementar/probar, pero no se presenta como nombre real, no se atribuye a Teams y no satisface RF-05. Si la agrupación acústica es incierta, usar «Voz sin clasificar».

No confundir **diarización** con **identificación**. La diarización separa turnos y puede asignar etiquetas acústicas anónimas; no conoce nombres de Teams. Process-loopback recibe audio remoto mezclado. El micrófono local sí tiene una identidad de origen (la persona usuaria), pero eso no identifica a los participantes remotos ni resuelve la asociación nombre↔turno.

La documentación oficial consultada aporta estas piezas, pero todavía no un flujo público completo que cumpla el requisito:

- `Get participant` devuelve los datos de una persona cuando ya se dispone de `meetingId` y `participantId`; no produce por sí solo la relación entre cada turno del audio mezclado y ese ID.
- TeamsJS `registerSpeakingStateChangeHandler` solo informa si una o más personas están hablando (`isSpeakingDetected`), no quién.
- El catálogo RSC de Teams enumera `OnlineMeetingActiveSpeaker.Read.Chat` (participantes que envían audio) y `OnlineMeetingAudioVideo.Stream.Chat` (streaming de audio/vídeo) como permisos delegados para apps instaladas en Teams. La documentación pública consultada no describe un método soportado para consumir estos permisos y asociar de forma temporal los participantes al audio local; algunas capacidades RSC pueden no estar disponibles de forma general.
- La API de medios en tiempo real para bots sí documenta qué participantes hablan en los frames de audio, pero Babel no usará un bot.

Mantener una **prueba de viabilidad bloqueante para RF-05**: determinar si una app de reunión de Teams (sin bot) puede obtener por una interfaz pública y soportada IDs de participantes activos o pistas de audio por participante, con consentimiento RSC, y correlacionarlos de forma fiable con las marcas de tiempo de la transcripción local. Validar disponibilidad general, tipos de reunión, cuentas/tenants, permisos de administrador, nombres anonimizados, compatibilidad con el cliente Teams y licencias. No usar APIs privadas, lectura del DOM interno de Teams ni automatización visual como sustitutos sin decisión explícita. La existencia del fallback RF-08 permite avanzar con etiquetas acústicas mientras ese gate siga bloqueado, pero no lo da por aprobado.

Si la prueba no demuestra una vía soportada sin bot, no prometer nombres automáticos reales. La alternativa acústica ya está autorizada para pruebas locales por sesión; no volver a pedir aprobación para mostrar etiquetas pseudónimas dentro de ese alcance. El lanzamiento que prometa nombres reales sigue bloqueado hasta resolver RF-05.

La entrega experimental usa `sherpa-onnx==1.13.8` para calcular embeddings de una ventana remota de cuatro segundos y un clustering coseno propio, en CPU. Esto no separa turnos dentro de la ventana y no está validado en Teams. `diart` no se fija: aunque ofrece diarización online, trae un conflicto con NumPy<2 y dependencias Torch/pyannote cuya compatibilidad Windows/Python 3.12 no se ha demostrado. Las etiquetas son anónimas y nunca resuelven identidad real. Revisar condiciones y licencias del runtime y los pesos antes de distribuirlos.

## Stack de trabajo recomendado

Las bibliotecas no garantizan por sí solas latencia o precisión. Medir extremo a extremo con audio representativo de Teams y el equipo confirmado antes de fijar modelos, tamaños de bloque o umbrales.

| Componente | Base recomendada | Motivo y límites |
| --- | --- | --- |
| Lenguaje | Python 3.12.x como objetivo inicial; fijar parche y dependencias al comprobar las ruedas | Es una intersección conservadora para las bibliotecas propuestas; PyAudioWPatch declara ruedas Windows para 3.12. No permitir que “3.11+” seleccione automáticamente una versión futura sin validar. |
| Captura Windows | Dos fuentes: WASAPI loopback de la salida elegida (vigente desde el 2026-10-20, capta todas las aplicaciones) y captura WASAPI del micrófono seleccionado. El adaptador process-loopback de Teams se conserva para un modo aislado futuro | Process-loopback excluye audio renderizado por otras aplicaciones y Microsoft lo documenta desde Windows 10 build 20348. La entrada de micrófono se obtiene desde el endpoint de captura elegido por el usuario. Requiere validar la captura de proceso con Teams y la coexistencia con dispositivos habituales. `PyAudioWPatch` sirve para probar loopback del endpoint, pero ese modo mezcla todo el sonido de salida y no cumple por sí solo el requisito final. |
| Audio y remuestreo | `numpy` y, si la captura lo necesita, `soxr.ResampleStream` | NumPy maneja buffers y conversión de muestras; SoXR tiene una interfaz con estado para procesar bloques de audio en directo. `scipy.signal.resample_poly` sigue siendo válida para bloques finitos y pruebas; comparar latencia, calidad y empaquetado antes de fijar una. |
| VAD | Modelo Silero VAD 6.x mediante ONNX Runtime CPU, detrás de un puerto | Buena opción candidata para voz con ruido de fondo; la página del proyecto reporta modelos pequeños y latencia baja, pero sus cifras son del propio proveedor y deben medirse aquí. Evitar añadir PyTorch solo por el VAD: comprobar las dependencias de la versión fijada y usar la ruta ONNX directamente si el paquete incorpora Torch. WebRTC VAD es una alternativa de menor complejidad/consumo para comparar. |
| ASR | El prototipo integrado usa NeMo-Speech.cpp v0.2.0 mediante C ABI en proceso/CPU con el modelo Q8_0 `nvidia/nemotron-3.5-asr-streaming-0.6b`; no usa Whisper, Ollama, GPU ni servidor. | Candidato experimental, no aceptado: el smoke sintético local funciona en ambos idiomas, pero una sesión integrada de Teams con señal no produjo texto. Calidad/latencia real y compatibilidad futura con NPU siguen pendientes. |
| Streaming ASR | Prototipo NeMo-Speech.cpp con estado por stream y colas separadas para Teams y micrófono. Las colas se acotan por duración (unos 10 s por fuente) y al llenarse descartan el audio más antiguo sin reiniciar el stream. Un único hilo ASR atiende ambas fuentes por turnos. Otro hilo hace la traducción definitiva (beam 1) y las etiquetas de voz y, en los huecos, traduce el texto provisional más reciente, que se muestra marcado como provisional. Paso RNNT de 160 ms (contexto derecho 1), endpointing de 300 ms, bloques de 160 ms con gate RMS y 320 ms de pre-roll, refresco de UI cada 20 ms. Los modelos se precargan y calientan al abrir la app. `OMP_NUM_THREADS` se ajusta a los núcleos más rápidos y el proceso sale de EcoQoS. | Confirmado por el usuario el 2026-10-20, que prioriza la latencia: «Haz lo que sea para poder bajar los tiempos» (DEC-12, DEC-18..26). Costes aceptados: con batería, dos voces solapadas largo rato pueden ir por detrás del tiempo real; las pausas cortas parten frases en varios mensajes; los trozos cortos quedan más a menudo como «Voz sin clasificar». Mantenerlo como ruta de prueba mientras se mide ASR de llamada real, saturación, cola larga y el PC de referencia. No generalizar la latencia de los smokes. |
| Traducción | CTranslate2 + `Helsinki-NLP/opus-mt-en-es` y `Helsinki-NLP/opus-mt-es-en` (MarianMT/OPUS-MT), convertidos para CPU | La dirección doble y selector por sesión están confirmados. Las conversiones locales fijadas identifican los modelos fuente Helsinki y sus fichas declaran CC-BY-4.0; la procedencia completa, los derechos sobre los datos y la redistribución siguen pendientes. Revisar los artefactos exactos antes de redistribuir. |
| Alternativa MT | Argos Translate solo como candidata de comparación | La biblioteca corre offline, pero la licencia de la biblioteca no determina la licencia de cada paquete de modelo. Verificar por separado pesos, procedencia y términos de redistribución. |
| Agrupación acústica de voz | `sherpa-onnx==1.13.8` para embeddings, más clustering coseno propio en ventanas de cuatro segundos | Prototipo local instalado y ejecutado con una muestra pública; no separa turnos dentro de una ventana y no ha sido validado con audio de Teams. Solo produce etiquetas pseudónimas, nunca nombres de Teams. Medir estabilidad, confusiones, voces solapadas y consumo antes de declarar la función aceptada. |
| Identidad de Teams | Prueba de viabilidad de app de reunión Teams + permisos RSC, sin bot | RSC enumera permisos de active speaker y streaming de audio/vídeo, pero no se ha localizado un método público documentado que los conecte con turnos y nombres. Es un bloqueo de aceptación hasta validar un flujo soportado; no seleccionar una API especulativa. |
| Persistencia e historial | Fuera del alcance del MVP | No hay base de datos ni guardado de audio, transcripciones, traducciones o sesiones. Planificar el repositorio de sesiones, la base de datos, retención, borrado y exportación en un sprint posterior con especificación aprobada. |
| Aceleración local de esta ronda | Intel NPU con OpenVINO, sin GPU dedicada. Evaluar CPU como referencia con el mismo modelo y clips. | El portátil de pruebas es un Intel Core Ultra 7 255U; falta su driver NPU. La compatibilidad de OpenVINO NPU depende de hardware, driver, formas y operadores del grafo. Confirmar el dispositivo efectivo y medir latencia fría/caliente, calidad y recursos antes de declarar mejora. No usar fallback CPU silencioso como resultado NPU. |
| GUI | PySide6 / Qt 6 Widgets | Binding oficial de Qt para Python y apto para una ventana de escritorio/subtítulos. La edición comunitaria usa LGPLv3/GPLv3; evaluar cumplimiento o licencia comercial antes de distribuir una aplicación cerrada. |
| Empaquetado | `pyside6-deploy` como primera prueba de empaquetado | La documentación de Qt lo recomienda frente a alternativas para PySide6; está basado en Nuitka. Validar DLL nativas, tamaño, carga de modelos y máquina limpia antes de decidir el formato final. No empaquetar pesos dentro del ejecutable por defecto. |
| Coordinación | `threading`, `queue.Queue` y señales/slots de Qt | Suficiente para la primera aplicación de un solo proceso. `asyncio` queda opcional, no es un requisito de arquitectura. |

Para la captura, `SoundCard` también expone WASAPI y loopback con una API Python más sencilla, pero sus bloques y latencia dependen de la configuración del sistema; comparar con PyAudioWPatch en los dispositivos objetivo. `python-sounddevice` aún documenta `PaWasapi_IsLoopback` sin exponerlo en su interfaz de alto nivel, así que no es la primera opción para este requisito. Para la interfaz, Tkinter reduce dependencias y vale para una utilidad pequeña; se recomienda PySide6 para la vista de conversación en vivo y controles de escritorio. La elección no cambia el rendimiento de ASR/MT: el trabajo pesado queda fuera del hilo de GUI.

No codificar un único hardware como requisito ni forzar un modelo pequeño para todos. Para esta ronda, excluir GPU dedicada y probar Intel NPU+OpenVINO contra CPU en el portátil Core Ultra 7 una vez que se identifique el modelo exacto. El encoder en NPU y las piezas pequeñas de decodificación en CPU son una hipótesis de partición, no una decisión: comprobar soporte, ejecución real y coste de transferencias. Si la NPU o el modelo no encajan, registrar el resultado; no presentar CPU como NPU ni declarar una mejora sin benchmark. Mantener el instalador razonable y tratar los pesos como recursos separados; los límites de memoria, tamaño e hardware mínimo siguen pendientes.

### Captura WASAPI: límite de producto

**Vigente desde el 2026-10-20:** Babel capta toda la salida del dispositivo elegido, con aviso visible y como fuente separada del micrófono, por decisión del usuario (ver Objetivo). El texto siguiente describe el objetivo de aislamiento, que queda aplazado, y la evidencia previa.

El requisito original de producto era captar el audio que Teams reproduce y el micrófono local seleccionado, sin captar el audio de salida de otras aplicaciones. El loopback WASAPI normal captura todo lo que reproduce un endpoint compartido, por lo que puede incluir notificaciones y otras aplicaciones; no lo uses como ruta de producción silenciosa. Windows process-loopback permite filtrar al proceso seleccionado y sus procesos hijos desde Windows 10 build 20348. La prueba técnica debe comprobar que el proceso o árbol elegido contiene efectivamente el audio remoto de las versiones objetivo de Teams y que la captura se detiene al terminar la llamada. El micrófono debe abrirse desde el dispositivo de entrada elegido, como una fuente separada.

Esta captura entrega el audio reproducido por Teams como una mezcla local. No proporciona pistas separadas por participante y no equivale al medio en bruto recibido por una app de Teams. También podría contener tonos o sonidos de notificación generados por el propio Teams; process-loopback filtra por proceso, no por significado del audio. La documentación lista permisos RSC de Teams para leer participantes que envían audio y para streaming de audio/vídeo en reuniones, pero no se ha localizado una API pública documentada que permita usarlos para asociar cada turno de la captura local con su nombre. El TeamsJS `registerSpeakingStateChangeHandler` solo informa si habla una o más personas. La API de medios en tiempo real que documenta la identificación de hablantes por frames pertenece a bots que se unen a la llamada; Babel no usará ese enfoque. La voz local se capturará directamente desde el micrófono elegido por el usuario; no asumir que es idéntica a la voz procesada que Teams transmite.

No confundir process-loopback de Windows con una integración de Teams. El usuario exige nombres automáticos, así que investigar una app de reunión Teams soportada como prueba de viabilidad, manteniendo la restricción de no añadir un bot que se una a la llamada. No leer datos privados del cliente ni usar APIs no documentadas.

## Desarrollo guiado por especificación, comportamiento y pruebas

Aplicar SDD → BDD → TDD → implementación. La especificación aprobada es la fuente de verdad del alcance, reglas y criterios de aceptación.

1. **SDD:** mantener `docs/SPEC_SDD.md` con alcance, actores, requisitos funcionales (`RF-*`), no funcionales (`RNF-*`), restricciones y decisiones (`DEC-*`). Etiquetar cada decisión como confirmada, propuesta o pendiente, con responsable y fecha si corresponde.
2. **BDD:** mantener `docs/SPEC_BDD.md`; convertir cada requisito confirmado en escenarios observables con contexto, acción y resultado. Cada escenario cita los IDs de requisitos; cubrir caminos normales, pausas, errores de dispositivo/modelo y apagado cuando estén dentro del alcance. Incluir el recorrido Inicio→Play→sesión activa, las dos fuentes de audio diferenciadas, mensajes en vivo ordenados y color estable por hablante, además del aviso visible de que la salida capturada incluye cualquier aplicación (DEC-27; el aislamiento queda aplazado). La aceptación debe comprobar que los nombres de participantes remotos son reales y se resuelven automáticamente desde una fuente Teams soportada; etiquetas anónimas o asignación manual no pasan el criterio. Si la integración de identidad aún no se ha demostrado, el escenario queda bloqueado y la función no se da por terminada. Comprobar que detener/cerrar descarta los datos en memoria y no deja audio, transcripciones, traducciones ni metadatos guardados en disco. Babel nunca cambia de modo de captura en silencio; si la captura de la salida falla, informa del problema. La lista lateral, tarjetas históricas y reapertura de sesiones quedan fuera del alcance de estos escenarios hasta el sprint futuro.
3. **TDD:** mantener `docs/SPEC_TDD.md`; mapear requisito/escenario a pruebas de unidad, integración o recorrido completo. Para una implementación, seguir rojo → verde → refactor y no probar detalles internos que no sean contratos observables. RF-05 conserva su prueba de viabilidad con app Teams y permisos RSC: obtener IDs/nombres, detectar hablante por tramo y correlacionarlo con marcas de tiempo. El fallback acústico RF-08 está autorizado aparte y requiere validar el prototipo de embeddings en Teams, estabilidad, solapamiento, cola y descarte. Las etiquetas anónimas nunca sustituyen la prueba de identidad real. Planificar integración de la captura de la salida elegida (y, cuando se retome el aislamiento, de process-loopback o Teams Web) y su parada, además de captura del micrófono seleccionado. Verificar descarte en memoria y ausencia de escritura de audio/transcripciones/traducciones al detener o cerrar. No añadir persistencia a este sprint; el historial se aprueba en una especificación futura. Para la ronda actual, comparar CPU con Intel NPU+OpenVINO solo si el hardware y modelo pasan sus gates; no incluir GPU dedicada.
4. **Trazabilidad:** cada cambio debe apuntar a RF/RNF, escenarios BDD y pruebas pertinentes. Si falta criterio de aceptación, registrar la pregunta; no convertir una preferencia técnica en requisito del producto.
5. **Rendimiento:** acordar antes de optimizar las medidas y los límites del ordenador de trabajo. Para la ronda actual, usar el portátil Intel Core Ultra cuando esté disponible y comparar CPU/NPU+OpenVINO con el mismo modelo y audio solo tras demostrar ejecución efectiva en NPU; separar compilación/carga de latencia caliente y registrar latencia captura→texto provisional, captura→traducción confirmada, recursos y pérdidas de audio. No usar GPU dedicada ni inventar límites de latencia, precisión, memoria o tamaño de instalador. El hardware de referencia registrado en AGENTS.md no es un sustituto del portátil ni define requisito mínimo.

## Coordinación de subagentes

En cambios sustanciales de especificación o funciones que crucen audio, ASR, MT y GUI, coordinar tres subagentes con autoría secuencial: SDD → BDD → TDD. No lanzar los tres a editar documentos en paralelo. Se permite revisión paralela de solo lectura.

Cuando la plataforma lo permita, usar GPT-6 Luna con el esfuerzo de razonamiento máximo disponible; si no está disponible, usar el modelo/esfuerzo más alto que ofrezca el entorno. No solicitar ni documentar un nivel de razonamiento que la plataforma no soporte.

### Responsabilidades

1. **Subagente SDD — requisitos y diseño:** mantiene `docs/SPEC_SDD.md`; consolida decisiones explícitas, requisitos y vacíos. No añade funciones, idiomas, persistencia, servicios ni compatibilidad no acordados.
2. **Subagente BDD — comportamientos:** mantiene `docs/SPEC_BDD.md`; deriva escenarios de requisitos confirmados, incluye alternativas y errores relevantes, y devuelve requisitos sin escenarios o escenarios sin requisito. Informa ambigüedades al coordinador.
3. **Subagente TDD — estrategia de pruebas:** mantiene `docs/SPEC_TDD.md`; define niveles, casos y trazabilidad desde requisitos y escenarios. Señala brechas y contratos sin resolver. No implementa producto ni modifica otros documentos.

### Handoffs y revisión

- Antes de empezar, pasar al subagente los documentos fuente vigentes, el alcance exacto y las restricciones aplicables.
- Cada entrega indica documento y secciones tocadas, IDs cubiertos, decisiones asumidas, contradicciones y preguntas pendientes.
- Un agente edita solo el documento asignado en ese turno. El coordinador integra y revisa consistencia entre SDD, BDD y TDD.
- El coordinador resuelve con el usuario las dudas que cambien el producto. Ninguna propuesta de subagente prevalece sobre una decisión explícita del usuario.
- Los subagentes de especificación no implementan funcionalidades. El agente coordinador solo empieza implementación cuando el alcance y los criterios de aceptación necesarios están aprobados.

## Reglas para agentes

- Lee este archivo y las especificaciones relevantes antes de cambiar código.
- No implementes una función que no esté en una especificación aprobada o en una instrucción explícita del usuario.
- Mantén la lógica de dominio libre de dependencias de Windows, Qt y los motores de inferencia.
- Mantén WASAPI, VAD, ASR, MT y GUI reemplazables por sus puertos; no crees un sistema de plugins cargables sin un requisito nuevo.
- Trata audio y transcripciones como datos sensibles. En el MVP, mantenlos solo en memoria durante la sesión activa y descártalos al detener o cerrar; no añadas base de datos ni persistencia local. No incluyas audio ni texto en logs, capturas de error, telemetría ni temporales en disco. El historial persistente se planifica en un sprint futuro con nueva especificación aprobada.
- Comprueba las licencias de cada paquete, modelo, dato y herramienta de empaquetado que se vaya a redistribuir; una biblioteca permisiva no concede automáticamente derechos sobre sus pesos.
- Mantén dependencias y versiones fijadas en los archivos del proyecto. No cambies el stack por gusto; presenta evidencia y una comparación medida si un cambio parece necesario.
- Actualiza este archivo cuando el usuario confirme un cambio de objetivo, stack, arquitectura o proceso.

## Fuentes técnicas consultadas

Fuentes primarias consultadas el 19-10-2026. Revisar versiones y licencias de los artefactos concretos antes de distribuir Babel.

- [Microsoft: WASAPI loopback](https://learn.microsoft.com/en-us/windows/win32/coreaudio/loopback-recording)
- [Microsoft: captura WASAPI desde un endpoint de entrada](https://learn.microsoft.com/en-us/windows/win32/coreaudio/capturing-a-stream)
- [Microsoft: Application loopback y captura de proceso](https://learn.microsoft.com/en-us/samples/microsoft/windows-classic-samples/applicationloopbackaudio-sample/)
- [Microsoft Teams: APIs de aplicaciones para reuniones](https://learn.microsoft.com/en-us/microsoftteams/platform/apps-in-teams-meetings/meeting-apps-apis)
- [Microsoft Teams: obtener información de un participante](https://learn.microsoft.com/en-us/microsoftteams/platform/apps-in-teams-meetings/meeting-apps-apis#get-participant-api)
- [Microsoft Teams: permisos RSC, incluidos active speaker y streaming de audio/vídeo](https://learn.microsoft.com/en-us/microsoftteams/platform/graph-api/rsc/resource-specific-consent)
- [Microsoft TeamsJS: módulo meeting y eventos de estado de voz](https://learn.microsoft.com/en-us/javascript/api/@microsoft/teams-js/microsoftteams.meeting?view=msteams-client-js-latest)
- [Microsoft TeamsJS: contenido de `ISpeakingState`](https://learn.microsoft.com/en-us/javascript/api/@microsoft/teams-js/meeting.ispeakingstate?view=msteams-client-js-latest)
- [Microsoft Teams: capacidades de medios de Live Share y detección de voz](https://learn.microsoft.com/en-us/microsoftteams/platform/apps-in-teams-meetings/teams-live-share-media-capabilities)
- [Microsoft Teams: medios en tiempo real para bots](https://learn.microsoft.com/en-us/microsoftteams/platform/bots/calls-and-meetings/real-time-media-concepts)
- [PyAudioWPatch: WASAPI loopback y ejemplos](https://github.com/s0d3s/PyAudioWPatch)
- [SoundCard: captura WASAPI y bloques](https://github.com/bastibe/SoundCard)
- [python-sounddevice: documentación de API y notas WASAPI](https://python-sounddevice.readthedocs.io/en/latest/)
- [Silero VAD: proyecto, dependencias, formatos y métricas propias](https://github.com/snakers4/silero-vad)
- [faster-whisper: CTranslate2, CPU int8 y opciones de inferencia](https://github.com/SYSTRAN/faster-whisper)
- [Whisper-Streaming: proyecto y transición a SimulStreaming](https://github.com/ufal/whisper_streaming)
- [SimulStreaming: ASR y traducción simultáneos](https://github.com/ufal/SimulStreaming)
- [sherpa-onnx: reconocimiento en línea](https://github.com/k2-fsa/sherpa-onnx)
- [OpenVINO: dispositivo NPU, formas dinámicas y límites](https://docs.openvino.ai/2026/openvino-workflow/running-inference/inference-devices-and-modes/npu-device.html)
- [OpenVINO: plataformas Intel NPU validadas](https://github.com/openvinotoolkit/openvino/blob/master/src/plugins/intel_npu/README.md)
- [OpenVINO: configuración de formas de entrada](https://docs.openvino.ai/2025/openvino-workflow/model-preparation/setting-input-shapes.html)
- [Sherpa-ONNX: proveedor OpenVINO para Intel NPU y límites por forma/operación](https://github.com/k2-fsa/sherpa-onnx/blob/master/OPENVINO.md)
- [Sherpa-ONNX: catálogo de modelos ASR online](https://k2-fsa.github.io/sherpa/onnx/pretrained_models/online-transducer/index.html)
- [diart: diarización de hablantes online en tiempo real](https://github.com/juanmc2005/diart)
- [pyannote.audio: herramientas de diarización](https://github.com/pyannote/pyannote-audio)
- [pyannote.audio: estado de soporte de streaming](https://github.com/pyannote/pyannote-audio/blob/main/questions/streaming.question.md)
- [CTranslate2: modelos Transformers/MarianMT](https://opennmt.net/CTranslate2/guides/transformers)
- [CTranslate2: instalación y requisitos CUDA/cuDNN](https://opennmt.net/CTranslate2/installation.html)
- [CTranslate2: tipos de cuantización compatibles con GPU](https://opennmt.net/CTranslate2/quantization.html)
- [NVIDIA: Compute Capability de GTX 1080 Ti](https://developer.nvidia.com/cuda/gpus/legacy)
- [SoXR: remuestreo por bloques en tiempo real](https://github.com/dofuuz/python-soxr)
- [Helsinki-NLP OPUS-MT EN→ES: ficha y licencia declarada](https://huggingface.co/Helsinki-NLP/opus-mt-en-es)
- [Helsinki-NLP OPUS-MT ES→EN: ficha y licencia declarada](https://huggingface.co/Helsinki-NLP/opus-mt-es-en)
- [Argos Translate: biblioteca y paquetes de modelos](https://github.com/argosopentech/argos-translate)
- [Qt for Python: licencia de PySide6](https://doc.qt.io/qtforpython-6/commercial/index.html)
- [Python: interfaz Tkinter estándar](https://docs.python.org/3/library/tkinter.html)
- [Qt for Python: icono de bandeja](https://doc.qt.io/qtforpython-6/PySide6/QtWidgets/QSystemTrayIcon.html)
- [Qt for Python: empaquetado con pyside6-deploy](https://doc.qt.io/qtforpython-6/deployment/deployment-pyside6-deploy.html)
