# Babel — instrucciones para agentes

## Objetivo

Babel es una aplicación de escritorio local para Windows que ayuda a seguir conversaciones de Microsoft Teams mediante transcripción y traducción de voz en tiempo real. El procesamiento de audio, reconocimiento y traducción se ejecutará localmente; no añadir servicios de IA remotos ni enviar audio o transcripciones fuera del equipo sin una decisión explícita del usuario.

La primera dirección de traducción propuesta es inglés → español, porque ese es el par del modelo incluido en la lista inicial. Aún debe confirmarse en la especificación. Siguen pendientes el objetivo medible de latencia y precisión, el hardware mínimo y la distribución final. El historial persistente, la lista de conversaciones y las tarjetas de sesiones anteriores quedan expresamente aplazados a otro sprint; no incluir base de datos ni persistencia en el MVP.

El producto se plantea como aplicación Windows independiente, sin bot que se una a la llamada. El usuario ha confirmado que Babel debe procesar el audio renderizado por Teams y también su micrófono local seleccionado, excluyendo el sonido de otras aplicaciones. La vía recomendada es capturar el audio renderizado por el proceso de Teams y sus procesos hijos mediante Windows process-loopback, y capturar el micrófono como una segunda fuente de entrada; hay que validar ambas vías con los dispositivos y versiones objetivo antes de darlo por implementado. No uses captura del endpoint completo como fallback silencioso, porque incumple el requisito de aislamiento.

La captura de proceso obtiene el audio de salida que Teams reproduce en el equipo, no el flujo multimedia interno de Teams ni pistas individuales de participantes. La fuente de micrófono local es independiente y no equivale necesariamente a la señal procesada (cancelación de ruido, ganancia u otros efectos) que Teams envía a los demás. Mantener ambas fuentes identificadas por separado en el pipeline para conservar su procedencia.

La interfaz del MVP permite ir a Inicio y pulsar Play para esperar/capturar audio de Teams. Al empezar a llegar audio, muestra una conversación en formato de chat con transcripción y traducción en tiempo real, mensajes atribuidos a hablantes, el nombre real de cada participante de Teams obtenido automáticamente y color consistente por hablante. No incluir lista lateral de conversaciones/sesiones de Babel ni tarjetas de sesiones anteriores en este sprint; requieren persistencia local y base de datos y quedan aplazadas. El nombre automático de Teams es un requisito de aceptación confirmado, no una mejora opcional. Su viabilidad con la captura local y sin bot está sin demostrar; no sustituirlo por diarización anónima o asignación manual ni dar la función por terminada sin resolver esa brecha.

## Estado de decisiones

Este archivo establece una base técnica recomendada para iniciar SDD/BDD/TDD. Las decisiones explícitas posteriores del usuario prevalecen. Los elementos marcados como pendientes no se deben resolver mediante suposiciones del agente.

| Tema | Base recomendada | Estado |
| --- | --- | --- |
| Forma del producto | Aplicación de escritorio Windows independiente | Base de trabajo |
| Despliegue | Monolito modular en un solo proceso | Recomendado |
| Diseño interno | Puertos y adaptadores ligeros; núcleo de aplicación separado de Qt, WASAPI y modelos | Recomendado |
| Lenguaje | Python 3.12.x como objetivo inicial; fijar el parche y las dependencias tras comprobar las ruedas de Windows | Recomendado; validar |
| Audio de Teams | Captura local del audio renderizado por Teams mediante Windows process-loopback y sus procesos hijos | Requisito confirmado; implementación y compatibilidad pendientes de validar |
| Voz del usuario | Capturar también el micrófono local seleccionado como fuente separada | Requisito confirmado; dispositivo y compatibilidad pendientes de validar |
| Interfaz del MVP | Inicio/Play y vista de conversación activa con transcripción y traducción en tiempo real | Requisito confirmado; layout detallado pendiente |
| Lista lateral y tarjetas de sesiones anteriores | Conversaciones/sesiones de Babel, no chats de Teams | Aplazadas a otro sprint porque requieren persistencia y una base de datos; no forman parte del MVP |
| Identidad de hablantes | Mostrar automáticamente el nombre real de Teams en los mensajes; sin bot que se una a la llamada | Requisito confirmado y criterio de aceptación; mecanismo técnico compatible aún no demostrado, bloquear implementación de esta función hasta validar una vía soportada |
| Idiomas | Inglés → español como primer candidato | Pendiente de confirmar |
| Rendimiento | No hay todavía umbral aceptado de latencia, WER ni calidad de traducción | Pendiente |
| Equipo de referencia | Intel Core i5-13400F, 32 GB DDR4 y NVIDIA GeForce GTX 1080 Ti | Confirmado como equipo de referencia, no como requisito mínimo |
| Portabilidad en equipos de trabajo | La aplicación debería poder ejecutarse en el ordenador de trabajo; mantener una huella razonable sin limitar la calidad máxima de los componentes | Objetivo confirmado; hardware mínimo y presupuestos de RAM/instalador pendientes |
| Persistencia e historial | No guardar audio, transcripciones ni sesiones en el MVP; solo mostrar el flujo en vivo | Confirmado; base de datos e historial local aplazados a otro sprint. Definir alcance, retención y borrado cuando se planifique ese sprint |
| Distribución | Revisar licencias y estrategia de entrega de modelos antes de distribuir | Pendiente |

El equipo de referencia confirmado por el usuario es Intel Core i5-13400F, 32 GB DDR4 y NVIDIA GeForce GTX 1080 Ti. Úsalo para pruebas de rendimiento locales cuando estén disponibles, pero no lo conviertas en el requisito mínimo ni reduzcas por él la calidad o las capacidades del producto. El hardware del ordenador de trabajo aún no está especificado.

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
    asr/              # faster-whisper u otro motor seleccionado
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

El usuario exige que cada mensaje remoto muestre automáticamente el nombre real del participante de Teams y que Babel no use un bot que se una a la llamada. Este requisito es una condición de aceptación. No degradarlo a `Hablante 1`, asignación manual o una estimación del nombre. Si la identificación fiable falla, no atribuir el texto a una persona incorrecta y no considerar satisfecho el requisito.

No confundir **diarización** con **identificación**. La diarización separa turnos y puede asignar etiquetas acústicas anónimas; no conoce nombres de Teams. Process-loopback recibe audio remoto mezclado. El micrófono local sí tiene una identidad de origen (la persona usuaria), pero eso no identifica a los participantes remotos ni resuelve la asociación nombre↔turno.

La documentación oficial consultada aporta estas piezas, pero todavía no un flujo público completo que cumpla el requisito:

- `Get participant` devuelve los datos de una persona cuando ya se dispone de `meetingId` y `participantId`; no produce por sí solo la relación entre cada turno del audio mezclado y ese ID.
- TeamsJS `registerSpeakingStateChangeHandler` solo informa si una o más personas están hablando (`isSpeakingDetected`), no quién.
- El catálogo RSC de Teams enumera `OnlineMeetingActiveSpeaker.Read.Chat` (participantes que envían audio) y `OnlineMeetingAudioVideo.Stream.Chat` (streaming de audio/vídeo) como permisos delegados para apps instaladas en Teams. La documentación pública consultada no describe un método soportado para consumir estos permisos y asociar de forma temporal los participantes al audio local; algunas capacidades RSC pueden no estar disponibles de forma general.
- La API de medios en tiempo real para bots sí documenta qué participantes hablan en los frames de audio, pero Babel no usará un bot.

Por ello, crear una **prueba de viabilidad bloqueante** antes de implementar la atribución o aprobar el flujo completo: determinar si una app de reunión de Teams (sin bot) puede obtener por una interfaz pública y soportada IDs de participantes activos o pistas de audio por participante, con consentimiento RSC, y correlacionarlos de forma fiable con las marcas de tiempo de la transcripción local. Validar disponibilidad general, tipos de reunión, cuentas/tenants, permisos de administrador, nombres anonimizados, compatibilidad con el cliente Teams y licencias. No usar APIs privadas, lectura del DOM interno de Teams ni automatización visual como sustitutos sin decisión explícita.

Si la prueba no demuestra una vía soportada sin bot, la función y el lanzamiento que prometan nombres automáticos quedan bloqueados. Explicar el conflicto de producto y pedir al usuario que cambie explícitamente uno de los requisitos (por ejemplo, permitir otra vía de integración o aceptar otro comportamiento); no elegir por él.

`diart` puede evaluarse solo como complemento para diarizar las voces remotas; nunca cuenta como solución de identidad. El proyecto publica latencia configurable de aproximadamente 0,5 a 5 segundos; medirla junto con errores de agrupación y voces solapadas. Pyannote indica que su pipeline estándar no ofrece streaming directamente. Revisar condiciones de acceso y licencias de modelos antes de descargar o distribuir pesos.

## Stack de trabajo recomendado

Las bibliotecas no garantizan por sí solas latencia o precisión. Medir extremo a extremo con audio representativo de Teams y el equipo confirmado antes de fijar modelos, tamaños de bloque o umbrales.

| Componente | Base recomendada | Motivo y límites |
| --- | --- | --- |
| Lenguaje | Python 3.12.x como objetivo inicial; fijar parche y dependencias al comprobar las ruedas | Es una intersección conservadora para las bibliotecas propuestas; PyAudioWPatch declara ruedas Windows para 3.12. No permitir que “3.11+” seleccione automáticamente una versión futura sin validar. |
| Captura Windows | Dos fuentes: adaptador nativo de Windows process-loopback para Teams y captura WASAPI del micrófono seleccionado | Process-loopback excluye audio renderizado por otras aplicaciones y Microsoft lo documenta desde Windows 10 build 20348. La entrada de micrófono se obtiene desde el endpoint de captura elegido por el usuario. Requiere validar la captura de proceso con Teams y la coexistencia con dispositivos habituales. `PyAudioWPatch` sirve para probar loopback del endpoint, pero ese modo mezcla todo el sonido de salida y no cumple por sí solo el requisito final. |
| Audio y remuestreo | `numpy` y, si la captura lo necesita, `soxr.ResampleStream` | NumPy maneja buffers y conversión de muestras; SoXR tiene una interfaz con estado para procesar bloques de audio en directo. `scipy.signal.resample_poly` sigue siendo válida para bloques finitos y pruebas; comparar latencia, calidad y empaquetado antes de fijar una. |
| VAD | Modelo Silero VAD 6.x mediante ONNX Runtime CPU, detrás de un puerto | Buena opción candidata para voz con ruido de fondo; la página del proyecto reporta modelos pequeños y latencia baja, pero sus cifras son del propio proveedor y deben medirse aquí. Evitar añadir PyTorch solo por el VAD: comprobar las dependencias de la versión fijada y usar la ruta ONNX directamente si el paquete incorpora Torch. WebRTC VAD es una alternativa de menor complejidad/consumo para comparar. |
| ASR | `faster-whisper` con CTranslate2, comparando CPU y CUDA | No fijar todavía `small`, `medium` u otro tamaño. No es ASR de streaming nativo: el reconocimiento incremental requiere una política de ventanas/solapamiento y estabilización en Babel. |
| Streaming ASR | Coordinador incremental propio detrás del puerto ASR; comparar con `sherpa-onnx` streaming | Whisper-Streaming ya se presenta como sustituido por SimulStreaming; SimulStreaming es una alternativa de investigación más amplia, con modelos de traducción grandes. `sherpa-onnx` ofrece decodificación en línea real, pero la idoneidad del modelo y los idiomas depende de los pesos elegidos. Hacer una prueba comparativa antes de reemplazar la base `faster-whisper`. |
| Traducción | CTranslate2 + `Helsinki-NLP/opus-mt-en-es` (MarianMT/OPUS-MT), convertido y cuantizado para CPU | CTranslate2 admite MarianMT y la ficha consultada del modelo declara Apache-2.0. Es específico para EN→ES y debe compararse con habla real, nombres y vocabulario de reuniones. La dirección y el modelo siguen pendientes de confirmación y medición. |
| Alternativa MT | Argos Translate solo como candidata de comparación | La biblioteca corre offline, pero la licencia de la biblioteca no determina la licencia de cada paquete de modelo. Verificar por separado pesos, procedencia y términos de redistribución. |
| Diarización | `diart` como candidato complementario para diarización local online; tecnología sin seleccionar | Puede producir etiquetas acústicas anónimas con latencia ajustable; no identifica nombres de Teams y no satisface el requisito automático por sí solo. Medir latencia, confusiones, voces solapadas, consumo y licencias de modelos antes de escoger. |
| Identidad de Teams | Prueba de viabilidad de app de reunión Teams + permisos RSC, sin bot | RSC enumera permisos de active speaker y streaming de audio/vídeo, pero no se ha localizado un método público documentado que los conecte con turnos y nombres. Es un bloqueo de aceptación hasta validar un flujo soportado; no seleccionar una API especulativa. |
| Persistencia e historial | Fuera del alcance del MVP | No hay base de datos ni guardado de audio, transcripciones, traducciones o sesiones. Planificar el repositorio de sesiones, la base de datos, retención, borrado y exportación en un sprint posterior con especificación aprobada. |
| Aceleración local | Detección del hardware y de los tipos de cómputo admitidos por CTranslate2; CPU y GPU son rutas alternativas | El equipo de referencia tiene una GTX 1080 Ti (Compute Capability 6.1). La tabla de CTranslate2 incluye `int8_float32` en CC 6.1; no asumir soporte `float16` para esta GPU. La ejecución CUDA actual documenta CUDA 12 y cuDNN 8 para modelos de reconocimiento de voz. Medir en el equipo real y mantener ruta CPU para compatibilidad. |
| GUI | PySide6 / Qt 6 Widgets | Binding oficial de Qt para Python y apto para una ventana de escritorio/subtítulos. La edición comunitaria usa LGPLv3/GPLv3; evaluar cumplimiento o licencia comercial antes de distribuir una aplicación cerrada. |
| Empaquetado | `pyside6-deploy` como primera prueba de empaquetado | La documentación de Qt lo recomienda frente a alternativas para PySide6; está basado en Nuitka. Validar DLL nativas, tamaño, carga de modelos y máquina limpia antes de decidir el formato final. No empaquetar pesos dentro del ejecutable por defecto. |
| Coordinación | `threading`, `queue.Queue` y señales/slots de Qt | Suficiente para la primera aplicación de un solo proceso. `asyncio` queda opcional, no es un requisito de arquitectura. |

Para la captura, `SoundCard` también expone WASAPI y loopback con una API Python más sencilla, pero sus bloques y latencia dependen de la configuración del sistema; comparar con PyAudioWPatch en los dispositivos objetivo. `python-sounddevice` aún documenta `PaWasapi_IsLoopback` sin exponerlo en su interfaz de alto nivel, así que no es la primera opción para este requisito. Para la interfaz, Tkinter reduce dependencias y vale para una utilidad pequeña; se recomienda PySide6 para la vista de conversación en vivo y controles de escritorio. La elección no cambia el rendimiento de ASR/MT: el trabajo pesado queda fuera del hilo de GUI.

No codificar un único hardware como requisito ni forzar un modelo pequeño para todos. En el equipo de referencia, probar la ruta CUDA de CTranslate2 con un tipo compatible con la GTX 1080 Ti y compararla con CPU. En equipos de trabajo sin GPU compatible, permitir CPU y seleccionar el modelo según la capacidad disponible, sin ocultar el impacto en latencia. Mantener el instalador de la aplicación razonable y tratar los pesos como recursos instalables/descargables por separado; no reducir de antemano la calidad máxima por el tamaño del paquete. Los límites de memoria, instalador y hardware mínimo siguen pendientes.

### Captura WASAPI: límite de producto

El requisito de producto es captar el audio que Teams reproduce y el micrófono local seleccionado, sin captar el audio de salida de otras aplicaciones. El loopback WASAPI normal captura todo lo que reproduce un endpoint compartido, por lo que puede incluir notificaciones y otras aplicaciones; no lo uses como ruta de producción silenciosa. Windows process-loopback permite filtrar al proceso seleccionado y sus procesos hijos desde Windows 10 build 20348. La prueba técnica debe comprobar que el proceso o árbol elegido contiene efectivamente el audio remoto de las versiones objetivo de Teams y que la captura se detiene al terminar la llamada. El micrófono debe abrirse desde el dispositivo de entrada elegido, como una fuente separada.

Esta captura entrega el audio reproducido por Teams como una mezcla local. No proporciona pistas separadas por participante y no equivale al medio en bruto recibido por una app de Teams. También podría contener tonos o sonidos de notificación generados por el propio Teams; process-loopback filtra por proceso, no por significado del audio. La documentación lista permisos RSC de Teams para leer participantes que envían audio y para streaming de audio/vídeo en reuniones, pero no se ha localizado una API pública documentada que permita usarlos para asociar cada turno de la captura local con su nombre. El TeamsJS `registerSpeakingStateChangeHandler` solo informa si habla una o más personas. La API de medios en tiempo real que documenta la identificación de hablantes por frames pertenece a bots que se unen a la llamada; Babel no usará ese enfoque. La voz local se capturará directamente desde el micrófono elegido por el usuario; no asumir que es idéntica a la voz procesada que Teams transmite.

No confundir process-loopback de Windows con una integración de Teams. El usuario exige nombres automáticos, así que investigar una app de reunión Teams soportada como prueba de viabilidad, manteniendo la restricción de no añadir un bot que se una a la llamada. No leer datos privados del cliente ni usar APIs no documentadas.

## Desarrollo guiado por especificación, comportamiento y pruebas

Aplicar SDD → BDD → TDD → implementación. La especificación aprobada es la fuente de verdad del alcance, reglas y criterios de aceptación.

1. **SDD:** mantener `docs/SPEC_SDD.md` con alcance, actores, requisitos funcionales (`RF-*`), no funcionales (`RNF-*`), restricciones y decisiones (`DEC-*`). Etiquetar cada decisión como confirmada, propuesta o pendiente, con responsable y fecha si corresponde.
2. **BDD:** mantener `docs/SPEC_BDD.md`; convertir cada requisito confirmado en escenarios observables con contexto, acción y resultado. Cada escenario cita los IDs de requisitos; cubrir caminos normales, pausas, errores de dispositivo/modelo y apagado cuando estén dentro del alcance. Incluir el recorrido Inicio→Play→sesión activa, las dos fuentes de audio diferenciadas, mensajes en vivo ordenados y color estable por hablante, además de la exclusión de sonido de otras aplicaciones. La aceptación debe comprobar que los nombres de participantes remotos son reales y se resuelven automáticamente desde una fuente Teams soportada; etiquetas anónimas o asignación manual no pasan el criterio. Si la integración de identidad aún no se ha demostrado, el escenario queda bloqueado y la función no se da por terminada. Comprobar que detener/cerrar descarta los datos en memoria y no deja audio, transcripciones, traducciones ni metadatos guardados en disco. Si la captura de proceso no está disponible, Babel debe informar del problema en vez de pasar inadvertidamente a captura global. La lista lateral, tarjetas históricas y reapertura de sesiones quedan fuera del alcance de estos escenarios hasta el sprint futuro.
3. **TDD:** mantener `docs/SPEC_TDD.md`; mapear requisito/escenario a pruebas de unidad, integración o recorrido completo. Para una implementación, seguir rojo → verde → refactor y no probar detalles internos que no sean contratos observables. Antes de implementar identidad, realizar la prueba de viabilidad con app Teams de reunión y permisos RSC en un Teams real: obtener IDs/nombres, detectar hablante por tramo, correlacionarlo con marcas de tiempo y comprobar permisos/compatibilidad; documentar resultado reproducible y estado de disponibilidad. No usar diarización anónima como sustituto de esta prueba. Planificar una prueba de integración de Windows process-loopback con Teams real y otra fuente de sonido simultánea para validar el aislamiento y el fin de captura, además de pruebas con el endpoint de micrófono seleccionado. Probar estabilidad de diarización con voces solapadas y sesiones largas si sigue dentro de la solución. Verificar el descarte en memoria y la ausencia de escritura de audio/transcripciones/traducciones al detener o cerrar. No añadir pruebas ni código de persistencia a este sprint; la reapertura de sesiones se prueba cuando ese alcance se apruebe. Comparar CPU y CUDA en el equipo de referencia; la máquina del trabajo y sus límites quedan pendientes.
4. **Trazabilidad:** cada cambio debe apuntar a RF/RNF, escenarios BDD y pruebas pertinentes. Si falta criterio de aceptación, registrar la pregunta; no convertir una preferencia técnica en requisito del producto.
5. **Rendimiento:** acordar antes de optimizar las medidas y los límites del ordenador de trabajo. Usar el equipo de referencia confirmado para comparar CPU/CUDA y registrar al menos el tiempo captura→texto provisional, captura→traducción confirmada, carga inicial, uso de memoria y pérdidas de audio. No inventar un límite de latencia, precisión, memoria o tamaño de instalador.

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
- [diart: diarización de hablantes online en tiempo real](https://github.com/juanmc2005/diart)
- [pyannote.audio: herramientas de diarización](https://github.com/pyannote/pyannote-audio)
- [pyannote.audio: estado de soporte de streaming](https://github.com/pyannote/pyannote-audio/blob/main/questions/streaming.question.md)
- [CTranslate2: modelos Transformers/MarianMT](https://opennmt.net/CTranslate2/guides/transformers)
- [CTranslate2: instalación y requisitos CUDA/cuDNN](https://opennmt.net/CTranslate2/installation.html)
- [CTranslate2: tipos de cuantización compatibles con GPU](https://opennmt.net/CTranslate2/quantization.html)
- [NVIDIA: Compute Capability de GTX 1080 Ti](https://developer.nvidia.com/cuda/gpus/legacy)
- [SoXR: remuestreo por bloques en tiempo real](https://github.com/dofuuz/python-soxr)
- [Helsinki-NLP OPUS-MT EN→ES: ficha y licencia declarada](https://huggingface.co/Helsinki-NLP/opus-mt-en-es)
- [Argos Translate: biblioteca y paquetes de modelos](https://github.com/argosopentech/argos-translate)
- [Qt for Python: licencia de PySide6](https://doc.qt.io/qtforpython-6/commercial/index.html)
- [Python: interfaz Tkinter estándar](https://docs.python.org/3/library/tkinter.html)
- [Qt for Python: icono de bandeja](https://doc.qt.io/qtforpython-6/PySide6/QtWidgets/QSystemTrayIcon.html)
- [Qt for Python: empaquetado con pyside6-deploy](https://doc.qt.io/qtforpython-6/deployment/deployment-pyside6-deploy.html)
