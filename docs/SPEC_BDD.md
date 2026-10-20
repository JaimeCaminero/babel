# Babel — especificación BDD del primer MVP

**Fecha:** 2026-10-20 · **Versión:** 0.15 · **Fuente:** `docs/SPEC_SDD.md` y `AGENTS.md`.

## 1. Regla de aceptación

Los escenarios describen resultados observables, no una implementación. RF-05 (identidad real de Teams) no se considera satisfecho si Babel no muestra junto a cada mensaje remoto el nombre real, resuelto automáticamente y correlacionado de forma fiable por una vía pública y soportada sin bot. Audio de Teams ausente o falta de nombre/correlación hace fallar RF-05; etiquetas anónimas, estimaciones y asignación manual tampoco lo satisfacen. El fallback autorizado por RF-08 permite probar el flujo con etiquetas acústicas pseudónimas para voces remotas y el nombre configurado para el micrófono si ambas capturas se han validado por separado; nunca se presenta como identidad real ni como cumplimiento de RF-05. No se inventan idiomas, modelos ni umbrales de rendimiento.

La viabilidad de la identidad está bloqueada hasta una prueba con Teams real (DEC-03). El usuario autorizó el fallback de RF-08: nombre configurado para el micrófono y etiquetas acústicas visibles como «Participante 1» para voces remotas. Este fallback permite probar el flujo si las capturas se validan, pero no equivale a nombres reales ni satisface RF-05. La captura de Teams y del micrófono también sigue pendiente de validación con clientes y dispositivos objetivo (DEC-02, DEC-07). Un prototipo o una prueba de interfaz puede acreditar solo los escenarios independientes que realmente ejecute; no demuestra por sí mismo que una llamada real esté resuelta.

## 2. Escenarios de aceptación

### BDD-01 — Inicio pasa a espera al iniciar una sesión

**Requisitos:** RF-01.

```gherkin
Dado que Babel está en Inicio
Cuando el usuario pulsa Iniciar (Play)
Entonces Babel muestra la vista de sesión activa
Y muestra un estado visible de preparación y después de espera/captura
Y cuando detecta muestras de Teams conserva su diagnóstico específico aunque llegue después la notificación de inicio del micrófono
Y permite detener la sesión
```

**Resultado:** pasa solo si los controles y estados son observables; entrar en espera no afirma que se haya conectado a Teams.

### BDD-02 — Teams y micrófono se conservan como orígenes distintos

**Requisitos:** RF-02, RNF-02.

```gherkin
Dado que están disponibles el proceso de Teams y el micrófono seleccionado
Cuando ambos producen audio durante una sesión
Entonces Babel mantiene cada bloque asociado a su origen, Teams o micrófono
Y el flujo mostrado conserva la procedencia de cada segmento
Y cada mensaje indica visualmente «Teams» o «Micrófono» además de su etiqueta o nombre
Y la captura del micrófono no se presenta como audio remoto de Teams
```

**Estado observado:** la implementación usa el PID raíz de Teams con `INCLUDE_TREE` y captura PCM16 estéreo a 44.1 kHz, como el sample oficial de Windows. En el árbol observado había descendientes WebView2, pero no se identificó el PID de la sesión de audio ni se midió un peak meter por sesión. T-23 encontró señal PCM de nivel muy bajo (detallada en BDD-17), sin voz confirmada. El issue abierto [#414 de Windows-classic-samples](https://github.com/microsoft/Windows-classic-samples/issues/414) describe un reporte individual no confirmado de Teams Desktop silenciado por process-loopback; no es un diagnóstico de Babel ni demuestra que esta captura haya fallado. El smoke sintético T-55 (`tools/nemo_streaming_smoke.py --paced`) alimentó en paralelo los consumidores Babel de Teams y micrófono, cada uno con su stream independiente del mismo reconocedor, y produjo mensajes finales traducidos en ambos orígenes; Teams usó etiqueta pseudónima y el micrófono el nombre configurado. T-55 comprueba parcialmente la separación de consumidores, no que audio real de Teams o WASAPI entrara en ellos. La sesión integrada real T-47, de 20 s y anterior al ajuste estéreo, informó audio ante muestras no nulas, pero obtuvo 0 hipótesis y 0 finales. T-55 no permite inferir la causa del resultado T-47. No se validó una llamada de Teams con voz confirmada después de los cambios. BDD-02 no pasa todavía el recorrido completo de captura, procedencia y segmentos reales diferenciados.

**Resultado:** para pasar, ambos orígenes reales deben producir segmentos distinguibles en el flujo; la señal del micrófono no se presume idéntica al audio que Teams transmite. T-55 demuestra solo los consumidores con TTS sintético en memoria. T-23 tampoco acepta audio de voz de Teams ni la captura: no se confirmó habla y no se comparó el resultado con un peak meter de sesión. La comprobación siguiente requiere voz remota confirmada y una comparación de picos por sesión frente a process-loopback, con audio descartado y sin guardarlo; TDD conserva el plan detallado.

### BDD-03 — El audio de otras aplicaciones queda excluido

**Requisitos:** RF-02, RF-03, DEC-02, DEC-07.

```gherkin
Dado que Teams reproduce audio y otra aplicación reproduce sonido a la vez
Cuando Babel captura la sesión
Entonces la fuente remota de Babel contiene únicamente audio renderizado por Teams
Y no contiene el sonido de la otra aplicación
```

**Resultado:** una prueba con salida global del endpoint no pasa este escenario, aunque produzca audio reconocible. No se ha verificado reproducción simultánea de otra aplicación para demostrar exclusión; T-23 tampoco comparó otra aplicación y no completa ni acepta BDD-03/RF-03. El issue abierto [#414 de Windows-classic-samples](https://github.com/microsoft/Windows-classic-samples/issues/414) relata que a una persona Teams Desktop le quedó silenciado al usar process-loopback mientras el medidor de sesión indicaba actividad; es un reporte individual no confirmado, no una conclusión sobre Babel ni sobre la API en general.

### BDD-04 — Si process-loopback no puede capturar Teams, Babel informa el error

**Requisitos:** RF-01, RF-02, RF-03.

```gherkin
Dado que la captura aislada por proceso no está disponible, no encuentra el proceso de Teams o falla
Cuando Babel intenta iniciar la fuente de Teams
Entonces muestra un estado de error comprensible para el usuario
Y no inicia ni cambia silenciosamente a la captura global del endpoint de salida
Y no presenta la sesión como si estuviera recibiendo audio de Teams
```

**Resultado:** cualquier fallback global silencioso o mensaje de captura activa sin audio aislado hace fallar el escenario. T-08 tiene cobertura parcial con dobles: prueba el mapeo de HRESULT a etapa segura y que la UI presenta la operación y el código sin detalles arbitrarios; no inyecta un fallo real de Windows. T-23 tampoco fue una prueba de fallo/no disponibilidad ni acepta BDD-04; la señal muy baja observada no permite concluir que process-loopback haya fallado. Tampoco resuelve el caso descrito por el reporte individual #414.

### BDD-05 — Los segmentos reconocidos muestran original, traducción y procedencia

**Requisitos:** RF-04, RNF-01.

```gherkin
Dado que hay una sesión activa y entra audio por una fuente aprobada
Y el usuario ha seleccionado español→inglés o inglés→español en el desplegable de la sesión
Cuando Babel confirma un segmento reconocido y su traducción local
Entonces muestra el texto original y la traducción juntos en la sesión activa
Y usa el idioma de entrada y el modelo de traducción que corresponden a la dirección seleccionada
Y mantiene el orden temporal y la procedencia del segmento
Y no presenta una hipótesis provisional como traducción definitiva
```

**Resultado:** la UI ofrece las dos direcciones y el pipeline Babel/MT pasó un smoke efímero con TTS sintético EN→ES y ES→EN. Esto verifica el recorrido sintético reportado, no la calidad con voz de reunión ni que una llamada real haya completado ASR→MT. No se han aprobado umbrales de latencia/precisión.

### BDD-06 — Cada mensaje remoto tiene identidad real automática de Teams

**Requisitos:** RF-05, DEC-03.

```gherkin
Dado que un segmento remoto de una llamada real ha sido transcrito
Cuando Babel lo presenta como mensaje
Entonces muestra el nombre real del participante de Teams
Y ese nombre procede de una vía pública y soportada sin bot
Y la asociación del participante con el tramo de audio es fiable
```

```gherkin
Dado que un segmento remoto fue transcrito pero no hay correlación fiable con una identidad
Cuando Babel va a presentarlo
Entonces no muestra ni infiere un nombre real de Teams
Y, solo si se usa el fallback RF-08, puede mostrar «Participante N» o «Voz sin clasificar» como atribución acústica explícitamente pseudónima
Y comunica que la identidad real de Teams no está disponible o verificada
Y no cuenta el segmento como identidad resuelta para RF-05
```

**Resultado:** **BLOCKED**. La revisión documental disponible es parcial y no demuestra una vía de identidad en tiempo real:

- `registerSpeakingStateChangeHandler` de [TeamsJS Meeting](https://learn.microsoft.com/en-us/javascript/api/@microsoft/teams-js/microsoftteams.meeting?view=msteams-client-js-latest) informa un booleano de detección de voz; no indica qué persona habla.
- [Get participant](https://learn.microsoft.com/en-us/microsoftteams/platform/apps-in-teams-meetings/meeting-apps-apis#get-participant-api) necesita que la aplicación ya conozca `meetingId` y `participantId`; no crea la relación entre un tramo del audio local mezclado y ese participante.
- La documentación [RSC de Teams](https://learn.microsoft.com/en-us/microsoftteams/platform/graph-api/rsc/resource-specific-consent) marca `OnlineMeetingActiveSpeaker.Read.Chat` y `OnlineMeetingAudioVideo.Stream.Chat` como permisos delegados `Supported`. La revisión oficial específica no encontró un método o endpoint público consumible que use esos permisos para obtener IDs/turnos o pistas individuales sincronizables con process-loopback. Que el permiso figure como `Supported` no demuestra que esa operación exista ni satisface la aceptación.
- Se evaluó `meeting.getMeetingDetailsVerbose()` en las [calling tabs de Teams](https://learn.microsoft.com/en-us/microsoftteams/platform/apps-in-teams-meetings/build-tabs-for-calling). Es un candidato oficial para una tab de llamadas de alcance personal en llamadas PSTN y llamadas 1:1 Teams-a-Teams en cliente de escritorio/web; no admite Teams meetings. Requiere TeamsJS, los permisos RSC `OnlineMeetingParticipant.Read.Chat` y `OnlineMeeting.ReadBasic.Chat`, y que un administrador fije la tab. Devuelve datos de llamada como `callID`, `conversation.id`, organizador e IDs del caller basados en email/teléfono, pero no `participantId` ni nombre del participante, eventos de active speaker, audio o marcas de tiempo por turno. Por tanto, no proporciona los datos para correlacionar una voz con una persona y no alcanza RF-05. Además, para crear Teams apps se requiere una cuenta Microsoft 365 de trabajo o escuela; no es utilizable con la cuenta MSA personal actual de Jaime. Esta limitación de la app no demuestra incompatibilidad general de RSC con cuentas personales: no se ha probado una app RSC en Teams personal. El candidato no justifica instalar/fijar la tab ni conceder consentimiento para T-25.
- El sondeo local autorizado del ZIP concreto en una llamada 1:1 (detalle en [docs/FEASIBILITY.md](FEASIBILITY.md)): `identity.py` resuelve solo al propietario local; `call_log_watcher.py` sigue el ciclo de vida, pero no se conecta al daemon; y la rutina de IndexedDB no pudo enlazar el `callId` activo con un participante o turno. Esto muestra que ese ZIP no aporta el enlace necesario. La lectura de archivos locales no es una API soportada ni una prueba de RSC. No se expusieron datos privados; las copias temporales se eliminaron; `TeamsSender`/Meeting Hub quedaron sin uso y no se enviaron datos a Meeting Hub. El resultado no demuestra imposibilidad general.
- [Microsoft Graph onlineMeeting](https://learn.microsoft.com/en-us/graph/api/resources/onlinemeeting?view=graph-rest-1.0), Graph roster y `Get participant` no documentan pistas individuales de hablante que correlacionen el audio local mezclado; `Get participant` requiere además un `participantId` ya conocido.
- [Graph get callTranscript](https://learn.microsoft.com/en-us/graph/api/calltranscript-get?view=graph-rest-1.0) puede devolver VTT con marcas de tiempo y etiquetas de hablante si Teams generó una transcripción y está permitida la atribución. Depende de la transcripción de Teams y del acceso a Graph, no documenta un flujo local en vivo correlacionado con process-loopback y no está soportado para cuentas Microsoft personales. Acceder a esa transcripción por Graph tampoco cumple el procesamiento exclusivamente local aprobado; no es una solución aceptada sin una decisión explícita que cambie ese límite.

Esta evidencia no demuestra que toda vía sin bot sea imposible, pero tampoco desbloquea el requisito. La prueba T-25 está bloqueada antes de instalación y consentimiento porque aún falta identificar la operación pública que se debe probar. No se solicita instalar una app ni conceder permisos a ciegas, y esos pasos o un manifiesto con permisos no cuentan como aceptación. Tampoco se ha probado una app RSC en una cuenta personal de Teams; esa compatibilidad sigue pendiente y no se afirma que sea incompatible.

Hasta una prueba reproducible en Teams real que obtenga nombre/ID y correlacione de forma fiable cada tramo, RF-05 sigue **BLOCKED**. Babel no inventa ni muestra un nombre real de Teams, y el fallback acústico autorizado en BDD-10 no se presenta como identidad real ni como cumplimiento de RF-05. La aceptación de nombres reales **falla** mientras falte la identidad fiable; la aceptación de una llamada real también requiere audio aislado de Teams.

### BDD-07 — Detener descarta los datos de la sesión

**Requisitos:** RF-01, RF-06, RF-07, DEC-04, DEC-15.

```gherkin
Dado que la sesión activa contiene audio, mensajes, el nombre configurado del micrófono, etiquetas acústicas y estado incremental/hipótesis parciales del ASR en memoria
Cuando el usuario detiene la sesión
Entonces Babel detiene las fuentes de captura y descarta audio, transcripciones, traducciones, el estado incremental/hipótesis parciales del ASR, el nombre configurado y las etiquetas acústicas
Y esos datos no quedan disponibles como historial ni se escriben en disco, logs, temporales o telemetría
```

**Resultado:** pasa si la sesión termina y sus datos no pueden recuperarse en la interfaz o en archivos de Babel.

### BDD-08 — Cerrar Babel descarta los datos temporales

**Requisitos:** RF-06, RF-07, DEC-04, DEC-15.

```gherkin
Dado que existe una sesión activa con audio, mensajes, estado incremental/hipótesis parciales del ASR, nombre local y etiquetas acústicas temporales en memoria
Cuando el usuario cierra Babel
Entonces Babel detiene la captura y descarta el audio, las transcripciones, las traducciones, el estado incremental/hipótesis parciales del ASR, el nombre local y las etiquetas de esa sesión
Y no deja contenido ni metadatos del fallback guardados en disco, logs, temporales o telemetría
```

**Resultado:** pasa si el cierre no deja contenido de sesión recuperable.

### BDD-09 — No existe historial persistente en el MVP

**Requisitos:** RF-06, RF-07, DEC-04.

```gherkin
Dado que el usuario ha detenido o cerrado una sesión
Cuando vuelve a abrir Babel
Entonces no encuentra una lista de sesiones anteriores ni puede reabrir la conversación
Y Babel no ha creado una base de datos ni guardado un historial de la sesión
```

**Resultado:** la ausencia de historial es el comportamiento aceptado en este sprint; su incorporación requiere otra especificación aprobada.

### BDD-10 — Fallback local de hablantes, separado de la identidad de Teams

**Requisitos:** RF-02, RF-05, RF-06, RF-08, DEC-02, DEC-03, DEC-10.

```gherkin
Dado que el usuario inició una sesión desde Inicio
Y RF-05 sigue bloqueado
Y el usuario configuró el nombre para la fuente de micrófono en esta sesión
Y la captura de Teams process-loopback y la del micrófono se validaron por separado
Y ambas fuentes están capturando por separado
Cuando llegan turnos de voz remota y voz del micrófono durante la sesión
Entonces cada mensaje remoto derivado de una ventana ASR aceptada intenta mostrar una etiqueta acústica local como «Participante 1» o «Participante 2»
Y los mensajes de la fuente local muestran el nombre configurado por el usuario
Y el color de cada tarjeta se mantiene estable para la misma etiqueta durante esa sesión
Y cada mensaje conserva si procede de Teams o del micrófono
Y la interfaz no presenta las etiquetas acústicas ni el nombre local como nombres reales obtenidos de Teams
Y este fallback no marca RF-05 como satisfecho
```

```gherkin
Dado que Babel procesa ventanas remotas de voz de cuatro segundos
Cuando una ventana contiene una voz con embedding suficientemente distinto de los grupos existentes
Entonces el primer grupo aceptado se etiqueta «Participante 1» y los siguientes grupos nuevos reciben el siguiente número
Y si la comparación queda en la zona ambigua o la ventana es demasiado corta o silenciosa, muestra «Voz sin clasificar»
Y las etiquetas se reinician al comenzar otra sesión
```

```gherkin
Dado que una voz remota puede seguirse como la misma agrupación acústica en varios turnos de esta sesión
Cuando Babel vuelve a reconocer esa agrupación
Entonces reutiliza la misma etiqueta «Participante N» mientras la agrupación se mantenga estable
Y no afirma que esa etiqueta identifique a la persona real de Teams
```

```gherkin
Dado que hay voces remotas solapadas o una atribución acústica ambigua
Cuando Babel no puede separar o seguir con fiabilidad el turno
Entonces muestra «Voz sin clasificar» para la atribución de ese turno
Y conserva su procedencia remota de Teams
Y no fuerza una etiqueta «Participante N» ni un nombre real
```

**Resultado:** el nombre configurado, las etiquetas pseudónimas y «Voz sin clasificar» son metadatos locales y efímeros de la sesión. El prototipo usa embeddings de voz y agrupación por similitud coseno sobre ventanas de cuatro segundos; puede mezclar dos turnos si cambia el hablante dentro de una ventana, separar una voz en más de un grupo o confundir voces parecidas. Los umbrales son provisionales y no se afirma precisión, estabilidad absoluta ni latencia medidas. El escenario no identifica a participantes reales ni desbloquea BDD-06/RF-05.

**Comportamiento del prototipo:** la primera agrupación aceptada recibe «Participante 1» y cada agrupación nueva el siguiente número; una vez asignado, el grupo usa un centroide de embeddings de la sesión para intentar reutilizar la etiqueta. No se renumeran etiquetas ya emitidas. Si la similitud cae en una zona intermedia, la salida es «Voz sin clasificar». El nombre local se escribe en un campo antes de iniciar y se borra al detener o cerrar. Las tarjetas usan un color estable por etiqueta durante la sesión y el mapa de colores se borra con los mensajes. El prototipo no tiene una acción para corregir una etiqueta y un cambio acústico puede crear otra agrupación.

### BDD-11 — La interfaz distingue muestras de Teams bajo el gate de bloques enviados a ASR

**Requisitos:** RF-01, RF-02, RF-09, RNF-02, RNF-06.

```gherkin
Dado que una sesión activa recibe bloques de Teams por process-loopback
Y cada bloque conserva el origen Teams y se evalúa como chunk mono de 160 ms
Y todavía no hay una emisión ASR activa
Cuando el bloque contiene muestras PCM no nulas pero su RMS queda por debajo de `MIN_VOICE_RMS=0.008`
Entonces la interfaz indica «Muestras de Teams bajo el gate; no se envían a ASR»
Y conserva Teams como origen del estado
Y no afirma que se haya detectado voz, que no haya voz inteligible ni que exista una transcripción
Y si llega después el evento de inicio del micrófono, ese evento no sustituye el diagnóstico de Teams

Dado que ya hay una emisión ASR activa para Teams
Cuando llega un chunk posterior con RMS menor que `MIN_VOICE_RMS=0.008`, incluido RMS cero
Entonces el chunk se envía al ASR como contexto para el endpointing
Y el estado de Teams refleja el envío real de ese chunk, aunque su RMS esté bajo el gate
Y no se muestra como «omitido» ni se describe como voz detectada

Dado que una sesión activa recibe un chunk de Teams cuyo RMS alcanza o supera `MIN_VOICE_RMS=0.008`
Cuando ese bloque se envía al ASR
Entonces la interfaz indica «Bloques de Teams enviados a ASR» y conserva Teams como origen
Y si llega después el evento de inicio del micrófono, ese evento no sustituye el estado de envío de Teams
Y no describe el cruce del gate como «voz detectada» ni como prueba de habla inteligible
Y no presenta audio pendiente como transcripción ni como traducción confirmada

Dado que una fuente aprobada está recibiendo audio durante una sesión
Y el reconocimiento o una etapa posterior todavía no ha producido un resultado
Cuando el pipeline acumula retraso
Entonces la interfaz distingue el audio recibido o pendiente del texto reconocido
Y muestra el estado degradado y la fuente o etapa afectada cuando se conoce
Y solo muestra texto y traducción cuando esas etapas hayan producido resultados
```

**Verificación parcial y límite:** `test_teams_signal_below_gate_is_reported_and_skipped_until_gate_crosses` comprueba con audio sintético que RMS bajo sin emisión activa se omite, RMS 0.008 o superior se envía y el estado de Teams sobrevive a un evento tardío del micrófono. T-56 añade cobertura sintética de RMS bajo/cero enviado durante una emisión activa y de los indicadores por origen. Las pruebas unitarias/UI verifican parcialmente este escenario, pero no prueban captura real, voz, habla inteligible ni ASR de una llamada; cruzar el gate no confirma voz.

La sonda de Teams de 10 s encontró al menos una muestra PCM no nula en cada uno de 997/997 paquetes, pero ninguna alcanzó magnitud absoluta 262; no confirmó habla y no se guardó audio. Ese resultado motivó la distinción del gate, pero no prueba que hubiera o no voz inteligible. En la sesión integrada anterior, la UI anunciaba audio de Teams ante cualquier muestra no nula antes del gate. No hubo una llamada real posterior a los cambios de estado. RF-03 (aislamiento frente a otras aplicaciones) y RF-05 (nombre real correlacionado) siguen pendientes; BDD-11 no acepta la captura ni el ASR de una llamada real.

### BDD-12 — La saturación conserva audio reciente y marca la discontinuidad

**Requisitos:** RF-09, RNF-02, RNF-06, DEC-12, DEC-15.

**Estado:** comportamiento objetivo provisional para esta build según DEC-12. No es un requisito de producto confirmado por el usuario y puede cambiar tras revisar el comportamiento y las mediciones.

```gherkin
Dado que el pipeline incremental NeMo-Speech.cpp está procesando audio de una fuente
Y la cola acotada de esa fuente está llena
Y siguen llegando bloques de audio
Cuando Babel aplica la política provisional de esta build
Entonces descarta bloques antiguos que aún estaban pendientes y conserva los más recientes
Y marca visiblemente la discontinuidad e identifica la fuente o etapa afectada
Y muestra un aviso claro de que se perdió audio y podrían faltar frases
Y mantiene la sesión activa con estado degradado
Y no afirma que la captura o transcripción haya sido continua o sin pérdidas
Y diferencia el audio recibido del texto que el reconocimiento haya podido producir
Y no incluye el contenido del audio ni de los mensajes en el aviso, logs o telemetría
```

**Resultado:** para esta build, DEC-12 establece provisionalmente conservar audio reciente, descartar bloques antiguos pendientes, marcar la discontinuidad con un aviso visible y mantener activa la sesión. La propuesta es reversible y el usuario aún no la ha confirmado como requisito de producto. Puede perderse parte de una frase; no se garantiza conservación completa ni se fija un umbral de latencia. La sesión integrada observada no se saturó, así que esta conducta todavía requiere una prueba específica de cola llena.

### BDD-13 — Un error del pipeline no se presenta como reconocimiento correcto

**Requisitos:** RF-09, RNF-02, RNF-06, DEC-15.

```gherkin
Dado que el prototipo NeMo-Speech.cpp recibe audio de una fuente
Cuando falla VAD, ASR (incluida la carga/inicialización del C ABI o modelo NeMo), atribución de hablante o traducción
Entonces Babel muestra un error comprensible e identifica la etapa afectada cuando se conoce
Y distingue el audio recibido del texto realmente reconocido y de la traducción realmente producida
Y no inventa ni presenta como correcto el texto, la traducción o la atribución que falló
Y muestra el estado resultante de la fuente y de la sesión, sin ocultar una pausa o detención
Y no registra contenido de audio o texto en el error, logs, temporales o telemetría
```

**Resultado:** T-34 pasa parcialmente con un fallo sintético en `stream.push`: la UI distingue la fuente Teams y la etapa de reconocimiento, marca la sesión detenida y omite el texto de la excepción nativa. No ejercita fallos reales de DLL/modelo/captura, traducción ni una llamada de Teams; BDD-13 sigue incompleto para esas rutas y no valida ASR real.

### BDD-14 — Solo se declara la ruta NPU cuando el modelo ejecuta realmente en NPU

**Requisitos:** RNF-01, RNF-04, DEC-13, DEC-14.

```gherkin
Dado que se conoce el modelo exacto de CPU/NPU, el controlador y la versión de OpenVINO
Y existe un candidato ASR modular documentado que puede probarse con esa combinación
Cuando se ejecuta el encoder asignado a Intel NPU y los componentes pequeños asignados a CPU, sin usar GPU dedicada
Entonces el registro de ejecución identifica el dispositivo real utilizado por cada componente
Y solo etiqueta la ejecución como NPU+CPU si existe evidencia de que el encoder se ejecutó en la Intel NPU
Y no usa Ollama ni Whisper como motor de la ruta evaluada
Y conserva el procesamiento local
```

```gherkin
Dado que OpenVINO no admite la NPU, falla su inicialización o no se puede confirmar el dispositivo de ejecución
Cuando Babel intenta ejecutar la ruta evaluada
Entonces informa que la prueba NPU falló o no está disponible
Y no presenta una ejecución solo en CPU como resultado NPU+CPU
Y no cambia silenciosamente a CPU como fallback de esa prueba
Y puede ejecutar la referencia CPU por separado, identificándola explícitamente como tal
```

**Resultado:** `nemo-speech doctor` en el i5-13400F disponible solo enumera CPU. El portátil Core Ultra no está aquí y no se ha comprobado qué dispositivos detecta su runtime. La configuración del proveedor o del dispositivo, por sí sola, no demuestra ejecución NPU; SKU/generación, driver, modelo y evidencia de ejecución siguen pendientes. No se afirma aceleración sin esa evidencia.

### BDD-15 — La comparación CPU y NPU registra latencia fría y caliente y calidad

**Requisitos:** RNF-01, RNF-04, RNF-06, DEC-13, DEC-14.

```gherkin
Dado que se dispone de una ruta ASR modular candidata y una combinación CPU/NPU identificada
Y se ejecuta el mismo audio de evaluación en memoria con versiones y configuración registradas
Cuando se comparan la referencia CPU y la partición NPU+CPU sin usar GPU dedicada y solo si BDD-14 confirma ejecución NPU
Entonces se registran por separado las medidas de latencia de arranque/fría y de ejecución caliente para cada ruta
Y se registra el consumo de recursos observado en cada ruta
Y se evalúa y registra la calidad/precisión respecto a una referencia identificada y con el método empleado
Y se documentan las versiones y condiciones del ensayo para que pueda repetirse
Y no se declara ganadora una ruta por superar un umbral no aprobado
Y los resultados no guardan el audio ni el contenido de transcripciones en logs o archivos
```

**Resultado:** se comparan resultados observados, no una meta cuantitativa inexistente. No se inventan límites de latencia, precisión, memoria o aceleración. No se encontró una exportación oficial de Nemotron para OpenVINO/NPU; la exportación comunitaria revisada es solo una hipótesis de formas estáticas y no se ha probado. El soporte de formas dinámicas de NPU en OpenVINO está en vista previa y la validación documentada consultada corresponde a visión, no ASR. No se acepta ni recomienda migrar a esa ruta con la evidencia disponible. Si falta una muestra/referencia comparable, una medida acordada o soporte de hardware, esa parte del resultado se marca pendiente en vez de estimarse.

### BDD-16 — La selección de ASR online requiere soporte documentado para ambos idiomas

**Requisitos:** RF-04, RNF-01, RNF-04, RNF-06, DEC-05, DEC-14, DEC-15.

```gherkin
Dado que Babel debe admitir ASR online en inglés y español
Cuando se revisa un candidato modular de encoder, decoder y joiner
Entonces la evidencia del candidato documenta su modo online y soporte para ambos idiomas
Y se registra por separado si la partición encoder-en-NPU y componentes-en-CPU está soportada en el hardware de prueba
Y solo se propone el candidato para evaluación si se documentan esas condiciones
Y si falta evidencia para uno de los idiomas, se mantiene la selección pendiente
Y no se inventa un nombre de modelo ni se afirma cobertura bilingüe por el nombre del runtime
```

**Resultado:** la ficha del candidato `nvidia/nemotron-3.5-asr-streaming-0.6b` declara `en-US`, `en-GB`, `es-ES` y `es-US`; DEC-15 lo selecciona para integrar el prototipo NeMo-Speech.cpp CPU. Esto permite probar la selección de idioma, pero no acepta el modelo para producción ni valida voz de reunión. `nemo-speech doctor` solo mostró CPU en el i5-13400F disponible; el Core Ultra no está aquí. La ruta NPU+OpenVINO es separada y sigue pendiente del SKU, driver, exportación compatible y ejecución efectiva. Ollama y Whisper no se adoptan como motor de esta ruta evaluada.

### BDD-17 — El prototipo NeMo incremental corre localmente en CPU con las dos fuentes diferenciadas

**Requisitos:** RF-01, RF-02, RF-04, RNF-01, RNF-02, RNF-06, DEC-02, DEC-05, DEC-13, DEC-14, DEC-15.

**Estado:** NeMo-Speech.cpp v0.2.0 por C ABI en CPU está integrado en el prototipo; la suite completa reportada tras los cambios de estado del gate y el ajuste estéreo es 40/40. El escenario sigue siendo criterio de aceptación y no se considera completo por las sondas parciales descritas abajo.

```gherkin
Dado que el usuario ha iniciado una sesión y ha elegido inglés→español o español→inglés
Y la ruta de prototipo usa NeMo-Speech.cpp v0.2.0 mediante su C ABI dentro del proceso
Y Teams process-loopback y el micrófono seleccionado entregan audio como fuentes separadas
Cuando se envían bloques incrementales al modelo candidato Q8_0 `nvidia/nemotron-3.5-asr-streaming-0.6b`
Entonces el ASR se ejecuta localmente en CPU, sin GPU dedicada ni servidor
Y conserva la procedencia Teams o Micrófono desde cada bloque hasta su mensaje
Y no mezcla audio ni estado incremental de una fuente con el de la otra
Y usa como idioma de reconocimiento el origen que corresponde a la dirección elegida
Y no cambia silenciosamente el dispositivo de ejecución ni presenta etiquetas acústicas como identidad real de Teams
Y la traducción recibe solo texto confirmado según BDD-18
```

**Estado observado y límite de aceptación:** la suite completa reportada tras el ajuste estéreo y los cambios del gate es 40/40 aprobadas. Incluye las verificaciones unitarias/UI con dobles descritas en BDD-11, que no validan entrada real de voz. El smoke local con DLL y modelo reales valida carga C ABI/CPU. El smoke sintético concurrente T-55 (`tools/nemo_streaming_smoke.py --paced`) alimentó TTS efímero en RAM cada 160 ms a los dos consumidores Babel de Teams y micrófono, con streams independientes del mismo reconocedor. En CPU sobre i5-13400F, en ambas direcciones EN→ES y ES→EN, cada fuente produjo dos mensajes finales traducidos; Teams usó etiqueta pseudónima y el micrófono el nombre local configurado. Esto verifica parcialmente el recorrido sintético de los dos consumidores, no captura WASAPI/Teams ni una llamada real. La UI inició offscreen con dos entradas WASAPI y dos direcciones, pero ese inicio no demuestra que esas capturas alimentaran el smoke.

La implementación observada de captura usa el PID raíz de Teams con `INCLUDE_TREE` y PCM16 estéreo a 44.1 kHz, de acuerdo con el sample oficial de Windows. Se observaron descendientes WebView2, pero no se verificó qué proceso tiene la sesión de audio ni se midió su peak meter. La repetición T-23 usó el PID 46308: dos probes de 8 s recibieron 797 paquetes cada uno. Con umbral de magnitud PCM 262 no hubo paquetes ni muestras sobre el umbral; con umbral 1, los 797/797 paquetes tuvieron muestras no nulas, con 161,329 muestras no nulas en total. En una medición adicional de 6 s en RAM, el RMS por paquete fue p50/p95/máximo 0.000015 y el pico PCM máximo fue 1, muy por debajo del gate RMS 0.008. No se confirmó habla durante esos intervalos; esta señal de nivel muy bajo no demuestra que process-loopback haya fallado ni acepta voz de Teams. El issue abierto [#414 de Windows-classic-samples](https://github.com/microsoft/Windows-classic-samples/issues/414) es un reporte individual no confirmado de Teams Desktop silenciado con process-loopback; no es un resultado de Babel ni una conclusión general sobre la API. No se guardó audio ni texto. T-23 no acepta BDD-03, BDD-04 ni RF-03. El siguiente criterio es probar con voz remota confirmada y comparar el peak meter de sesión con process-loopback, descartando los bloques de audio; TDD conserva el plan detallado.

La sesión integrada real T-47, de 20 s, se ejecutó antes de los cambios de estado: se iniciaron el capturador de Teams y FDUCE; la UI indicó audio al recibir muestras no nulas y no hubo errores ni saturación, pero recibió 0 hipótesis y 0 mensajes finales. T-55 es evidencia sintética posterior y no permite inferir la causa del resultado T-47. No se validó una nueva llamada de Teams con voz después de los cambios. BDD-17 no pasa ASR→MT con voz de llamada; los tests de BDD-11 solo verifican parcialmente los estados bajo/sobre el gate con audio sintético y dobles.

**Downmix estéreo observado (detalle provisional de implementación, no requisito nuevo):** los bloques multicanal se promedian a mono; si el RMS de esa mezcla es inferior al 25 % del RMS del canal más fuerte, el código conserva el canal más fuerte para evitar que una posible cancelación entre canales borre la señal. La suite incluye un caso sintético con canales opuestos y otro donde se conserva el promedio. Esto verifica esa transformación con datos sintéticos; no explica ni permite concluir la causa de la señal observada en Teams.

El gate RMS actual es 0.008: filtra chunks de baja energia antes de enviarlos al ASR y deja pasar los chunks que alcanzan el nivel; no detecta voz. Conserva el silencio posterior para endpointing. Es un detalle observado de implementacion, no un umbral de aceptacion ni evidencia de que se reconocio voz real. Las mediciones/smokes previos en i5-13400F con JFK y TTS sinteticos no son WER ni evaluacion de voz de reunion. No se han validado Core Ultra/NPU/OpenVINO, latencia extremo a extremo, exclusion de otras aplicaciones ni RF-05; identidad real de Teams sigue bloqueada en BDD-06. La licencia y redistribucion del modelo tambien siguen pendientes.

### BDD-18 — Las hipótesis ASR se actualizan sin duplicados y solo se traduce texto confirmado

**Requisitos:** RF-04, RF-06, RF-07, RNF-01, RNF-06, DEC-05, DEC-15.

**Estado:** el prototipo actual ya integra NeMo; el criterio de parciales sin duplicados y de traducir solo texto confirmado sigue sujeto a verificación observable en una sesión con voz. No se afirma que las pruebas sintéticas representen una llamada real.

```gherkin
Dado que NeMo emite hipótesis parciales sucesivas para el mismo segmento y origen
Y el usuario ha elegido explícitamente una dirección inglés→español o español→inglés
Cuando una hipótesis parcial cambia y más tarde el ASR confirma el segmento
Entonces Babel actualiza la tarjeta provisional existente en lugar de añadir una tarjeta duplicada
Y conserva separados el texto provisional y el texto confirmado
Y no envía ni muestra una traducción definitiva de las hipótesis parciales
Y traduce el texto confirmado una vez a la lengua de destino elegida
Y conserva en el mensaje la procedencia del audio que originó el segmento
```

**Resultado:** “confirmado” significa resultado final/estable emitido por el ASR incremental, no una hipótesis que aún pueda cambiar. El smoke local Babel/MT con TTS efímero ahora alimenta los dos consumidores en paralelo y recorre ambas direcciones; cada fuente produjo dos finales traducidos en CPU. Es evidencia parcial sintética del recorrido final por origen, no de captura real, actualizaciones parciales de UI ni ausencia de duplicados durante una llamada. La sesión integrada real anterior de 20 s produjo 0 hipótesis y 0 finales; el smoke nuevo no explica ni sustituye ese resultado. No se hizo una nueva llamada real tras los cambios. BDD-18 sigue sin aceptación en voz de llamada; las hipótesis y traducciones siguen siendo efímeras conforme a RF-06/RF-07 y no se presume latencia ni precisión.

### BDD-19 — Sortformer produce diarización acústica pseudónima en un smoke sintético local

**Requisitos:** RF-06, RF-07, RF-08, RNF-01, RNF-04, RNF-06, DEC-11, DEC-16.

**Estado:** evaluación exploratoria de Sortformer por la API nativa streaming de NeMo-Speech.cpp v0.2.0 en CPU. No está integrado en el pipeline de Babel y no reemplaza el prototipo Sherpa de DEC-11.

```gherkin
Dado que el candidato Sortformer se ejecuta localmente en CPU, sin GPU
Y recibe en memoria cuatro turnos TTS efímeros de dos voces sintéticas alternadas
Cuando el audio se procesa con la API streaming
Entonces la evaluación informa los segmentos y los IDs acústicos que produjo
Y Babel solo puede representar esos IDs como etiquetas pseudónimas, nunca como nombres reales de Teams
Y informa duración de audio, tiempo total y tiempos por push junto con el intervalo de entrada
Y no guarda audio, texto, segmentos ni metadatos de sesión en disco
Y mantiene sin cambios el candidato Sherpa de DEC-11 hasta una decisión explícita
```

**Resultado:** la evaluación sintética queda aprobada únicamente como smoke diagnóstico de la API streaming en CPU: produjo segmentos e IDs pseudónimos para ese clip. Esto no acepta Sortformer como diarizador de Babel ni lo integra en la ruta del producto.

**Evidencia y límite:** en la repetición de la sonda, 14.31 s de TTS sintético en CPU acumularon 3.51 s dentro de `push` y 14.65 s de tiempo transcurrido (RTF de `push` 0.25×). Con bloques de 160 ms, la latencia de `push` fue p50 1.1 ms y p95 314.6 ms. La primera aparición de cinco segmentos, medida desde el bloque que contenía su fin, fue p50 369.9 ms y p95 553.2 ms. En cuatro turnos sintéticos A/B/A/B, los cuatro se asignaron consistentemente a dos IDs distintos (4/4). Son resultados de diagnóstico sintético: la primera aparición no mide el fin acústico real ni la latencia final del segmento, no es una medida sincronizada de extremo a extremo y no demuestra calidad o uso en tiempo real. No se ha probado voz humana real.

### BDD-20 — La diarización experimental se contrasta con voz real de Teams

**Requisitos:** RF-02, RF-03, RF-05, RF-06, RF-07, RF-08, RNF-01, RNF-06, DEC-02, DEC-03, DEC-16.

```gherkin
Dado que hay una llamada de prueba real de Teams con voces humanas alternadas
Y process-loopback entrega audio de esa llamada como origen Teams separado del micrófono
Y la referencia de evaluación conserva en memoria los turnos conocidos sin usarla para nombrar los mensajes de Babel
Cuando el audio se procesa con Sortformer en CPU
Entonces el informe distingue los segmentos observados y los IDs acústicos pseudónimos de la referencia de turnos
Y Babel no muestra esos IDs como nombres reales ni como identidades de Teams
Y si no se demuestra que la entrada procede de voz real de Teams, la prueba se marca no ejecutada para este criterio
Y no se guardan audio, texto ni datos de sesión en disco
```

**Estado:** pendiente. No se ha validado Sortformer con voz real ni en una llamada de Teams. Este escenario no acepta el aislamiento RF-03 ni la identidad RF-05: cualquier salida sigue siendo diarización acústica pseudónima y RF-05 permanece bloqueado.

### BDD-21 — La evaluación informa estabilidad de IDs y latencia sincronizada sin inventar umbrales

**Requisitos:** RF-06, RF-07, RF-08, RNF-04, RNF-06, DEC-11, DEC-16.

```gherkin
Dado que Sortformer procesa una secuencia streaming de turnos alternados con marcas de tiempo de entrada
Cuando emite segmentos e IDs acústicos durante la sesión
Entonces el informe indica si la misma voz de referencia reutiliza el mismo ID o si hay cambios, divisiones, fusiones o tramos sin clasificar
Y mide con un reloj monotónico el tiempo desde la entrada del audio hasta la emisión del segmento/ID
Y separa duración total de audio, tiempo total de procesamiento y distribución de tiempos por push
Y declara cualquier comparación con el intervalo de entrada de 160 ms sin presentar un umbral no aprobado como criterio de aceptación
Y no llama «estable», «sincronizado» o «tiempo real» al resultado si la medición no lo demuestra
Y mantiene los resultados como diagnósticos de la sesión, sin persistir audio ni texto
```

**Estado:** evidencia sintética exploratoria parcial; pendiente la validación con voz humana real. En la secuencia TTS A/B/A/B, la repetición asignó los cuatro turnos a dos IDs distintos consistentemente (4/4), pero esto no establece estabilidad con voz real ni sesiones más largas. Se midió la primera aparición de segmentos desde el bloque que contenía su fin (p50 369.9 ms, p95 553.2 ms); no se detectó el fin acústico real ni se midió la latencia final sincronizada. No hay umbral aceptado de latencia o estabilidad. Estos resultados servirán para comparar la propuesta experimental, no para declarar Sortformer aceptado ni para sustituir DEC-11.

### BDD-22 — Indicador provisional muestra el RMS del último chunk por origen

**Requisitos/decisión relacionados:** RF-01, RF-02, RF-06, RF-07, RNF-02, RNF-06, DEC-17.

**Estado:** observabilidad provisional implementada; las pruebas unitarias y de UI offscreen pasan. No es aceptación de producto ni un requisito nuevo. El indicador reutiliza el RMS y la disposición calculados por chunk, sin cambiar el gate de 0.008. La integración/captura Windows real sigue pendiente.

```gherkin
Dada una sesión activa con indicadores separados para Teams y micrófono
Y todavía no se ha recibido ningún chunk de una fuente
Cuando se muestra el indicador de esa fuente
Entonces se distingue el estado «sin chunk» de cualquier chunk cuyo RMS sea cero
Y no se muestra un valor anterior ni un historial de valores

Dado que se recibe un chunk de una fuente con RMS cero
Y no hay una emisión ASR activa para esa fuente
Cuando se actualiza su indicador
Entonces muestra el RMS cero y que el chunk se omitió por el gate
Y no llama al ASR para ese chunk
Y no lo describe como voz

Dado que se recibe un chunk de una fuente con RMS positivo menor que 0.008
Y no hay una emisión ASR activa para esa fuente
Cuando se actualiza su indicador
Entonces muestra el RMS del último chunk, señala que está bajo el gate y que se omitió
Y ese chunk no se envía al ASR
Y no lo describe como voz

Dado que ya hay una emisión ASR activa para una fuente
Cuando se recibe un chunk posterior con RMS cero o positivo menor que 0.008
Entonces el indicador muestra el RMS y que ese chunk se envió al ASR como contexto para endpointing
Y no infiere la disposición solo a partir del valor RMS
Y no lo describe como voz

Dado que se recibe un chunk de una fuente con RMS igual o mayor que 0.008
Cuando se actualiza su indicador
Entonces muestra el RMS y que ese chunk se envía al ASR
Y refleja la disposición real del chunk
Y no afirma que el chunk contenga voz inteligible ni reconocida

Dado que Teams y el micrófono reciben chunks con RMS distintos
Cuando se actualiza el indicador de una fuente
Entonces solo cambia el indicador correspondiente a esa fuente
Y los estados y valores de Teams y micrófono no se cruzan

Dado que el usuario detiene la sesión o cierra Babel
Cuando se descartan los datos temporales de la sesión
Entonces ambos indicadores vuelven al estado sin chunk/inactivo
Y no queda guardado el valor RMS actual ni un historial en memoria persistente, logs o archivos
```

**Límites y trazabilidad TDD:** el valor representa el RMS del último chunk recibido por cada origen; la disposición mostrada es la que tomó el consumidor, no se infiere del RMS. Las tres pruebas T-56 pasan con audio sintético y dobles: omite RMS 0/0.004 antes de una emisión, envía exactamente 0.008 y envía RMS 0/0.004 durante una emisión activa para endpointing; la UI comprueba valores y decisiones separados, endpointing para RMS bajo enviado y reset al detener/cerrar. No se fija tiempo de actualización ni se altera el umbral. No valida captura real ni que haya voz; inspección de disco/logs y prueba process-loopback siguen pendientes.

## 3. Resumen de cobertura y brechas

| Requisito | Cobertura BDD | Estado |
|---|---|---|
| RF-01 | BDD-01, BDD-04, BDD-07, BDD-11, BDD-22 | Parcial: T-56 verifica con datos sintéticos/UI offscreen la omisión/envío efectivo y muestra RMS por origen, incluido endpointing. Falta verificar captura y voz real en Windows; el indicador no es criterio de aceptación de voz. |
| RF-02 | BDD-02, BDD-03, BDD-04, BDD-11, BDD-17, BDD-22 | Parcial: T-55 alimentó consumidores separados con TTS; T-56 comprueba que los indicadores Teams/micrófono no se cruzan con eventos sintéticos. Ninguna prueba demuestra captura de voz real por WASAPI/process-loopback ni procedencia de segmentos de llamada. |
| RF-03 | BDD-03, BDD-04 | Exclusión de otras aplicaciones sigue pendiente de una prueba simultánea. T-23 no comparó otra aplicación y no acepta RF-03. |
| RF-04 | BDD-05, BDD-16, BDD-17, BDD-18 | Parcial: el smoke NeMo/Babel/MT con TTS en RAM produjo dos finales traducidos por cada uno de los dos consumidores independientes en ambas direcciones; falta verificar la propagación de la dirección UI→ASR/MT. En la sesión integrada real de 20 s hubo 0 hipótesis/finales. Calidad, latencia y recorrido con voz de llamada siguen sin validar. |
| RF-05 | BDD-06 | BLOCKED: la revisión documental es parcial; no pasa aceptación de llamada real hasta una prueba reproducible de identidad y correlación. |
| RF-06 | BDD-07, BDD-08, BDD-09, BDD-10, BDD-17, BDD-18, BDD-19, BDD-20, BDD-21, BDD-22 | Cubierto parcialmente: BDD-22 limpia ambos indicadores al parar/cerrar y T-56 lo comprueba en UI offscreen. Descarte de buffers reales y verificación de ausencia de escrituras indirectas siguen pendientes. |
| RF-07 | BDD-07, BDD-08, BDD-09, BDD-10, BDD-17, BDD-18, BDD-19, BDD-20, BDD-21, BDD-22 | El código mantiene RMS/disposición como eventos y valores de UI efímeros, sin historial ni escritura añadida; T-56 verifica reset con dobles. Inspección de disco, temporales y logs para excluir escrituras indirectas sigue pendiente. |
| RF-08 | BDD-10, BDD-19, BDD-20, BDD-21 | Sherpa con embeddings por ventana, campo de nombre local y color estable por etiqueta permanece como prototipo DEC-11. Sortformer es solo un candidato de evaluación CPU; el 4/4 de IDs consistentes solo se observó con una secuencia sintética. Voz humana/Teams, estabilidad real, solapamiento, aislamiento y relación con DEC-11 siguen pendientes. Ninguna etiqueta satisface RF-05. |
| RF-09 | BDD-11, BDD-12, BDD-13, BDD-22 | Parcial: T-56 verifica con dobles la disposición por gate y durante endpointing; captura real, retraso, saturación/pérdida, recuperación y errores en llamadas siguen pendientes. BDD-12 refleja una política provisional de esta build. |
| RNF-01 | BDD-05, BDD-14, BDD-15, BDD-16, BDD-17, BDD-18, BDD-19, BDD-20 | Cubierto para mantener ASR/MT local: `--paced` usa dos consumidores Babel simultáneos con streams independientes del reconocedor en CPU, TTS en RAM, sin GPU ni servidor. `nemo-speech doctor` solo enumeró CPU en el i5-13400F disponible; el portátil Core Ultra no está aquí y no se ha probado NPU. No añadir inferencia ni servicios remotos. |
| RNF-02 | BDD-02, BDD-11, BDD-12, BDD-13, BDD-17, BDD-22 | Parcial: las pruebas unitarias/UI verifican gate, fuente, disposición mostrada y limpieza; no prueban Windows. La sesión integrada previa de 20 s no produjo texto. Captura real, reconexión, recuperación y carga siguen pendientes. |
| RNF-03 | — | Sin escenario BDD: es una restricción de diseño que se comprueba en revisión técnica/TDD. |
| RNF-04 | BDD-14, BDD-15, BDD-16, BDD-19, BDD-21 | Cubierto como evaluación reproducible sin umbrales inventados. Hardware, modelo y aceptación cuantitativa siguen pendientes. No hay exportación oficial Nemotron para NPU identificada ni ejecución ASR en NPU probada; la exportación comunitaria estática es hipótesis sin probar y las formas dinámicas NPU citadas solo tienen validación de vista previa en visión. Los tiempos sintéticos de primera aparición se miden desde el bloque que contiene el fin, no desde el fin acústico, por lo que la latencia final sincronizada sigue sin medir. |
| RNF-05 | — | Sin escenario BDD para distribución; licencias y empaquetado quedan pendientes antes de redistribuir. |
| RNF-06 | BDD-11, BDD-12, BDD-13, BDD-14, BDD-15, BDD-16, BDD-17, BDD-18, BDD-19, BDD-20, BDD-21, BDD-22 | T-56 no fija ni mide latencia de actualización. T-08, T-34, T-55 y T-56 usan dobles o TTS sintética; no validan captura de voz real, ASR→MT de llamada, calidad/latencia, aislamiento, Core Ultra/NPU/OpenVINO ni RF-05. |

No hay escenarios sin requisito o decisión identificados. BDD-04 concreta el error de captura permitido por RF-01..03; BDD-11/13/17 cubren estados de señal, errores del pipeline y condiciones de aceptación pendientes; BDD-07/08/12 el descarte al detener/cerrar/saturarse. BDD-12 es provisional. BDD-14..16 cubren la prueba CPU/NPU; BDD-17/18 el prototipo ASR CPU/C ABI; BDD-19..21 la evaluación experimental de Sortformer. BDD-22 implementa observabilidad provisional, no aceptación; T-56 cubre con pruebas sintéticas disposición y limpieza. Falta validación manual Windows. RF-05 sigue bloqueado; también faltan aislamiento y ejecución Core Ultra.

## 4. Decisiones que afectan a aceptación o ejecución

| Decisión | Estado o pendiente | Efecto en BDD |
|---|---|---|
| DEC-03 | Revisión documental oficial parcial: TeamsJS solo expone detección booleana; Graph roster/Get participant no ofrece speaker-tracks y Get participant requiere `participantId` ya conocido; RSC enumera permisos delegados `Supported` pero no documenta un endpoint consumible de active speaker/audio correlacionable. Se evaluó `getMeetingDetailsVerbose()` y no aporta participantId/nombre, señal temporal ni audio por hablante; solo cubre ciertas llamadas PSTN/1:1, no Teams meetings, exige pin de administrador y no es utilizable con la MSA personal actual porque crear Teams apps requiere M365 trabajo/escuela. El sondeo autorizado del ZIP 1:1 confirma solo que ese ZIP no enlaza callId activo con participante/turno ([docs/FEASIBILITY.md](FEASIBILITY.md)); no prueba API soportada ni RSC. No se expusieron datos privados, se eliminaron copias temporales y TeamsSender/Meeting Hub quedaron sin uso. T-25 sigue bloqueado antes de instalación, pin o consentimiento hasta identificar otra operación que sí permita probar la correlación. | BDD-06 permanece BLOCKED; BDD-10/RF-08 es fallback autorizado y no sustituye RF-05. |
| DEC-10 | Confirmada: habilitar etiquetas acústicas locales «Participante N» para remotos y un nombre configurado para el micrófono, ambos solo por sesión; RF-05 permanece bloqueado. | BDD-10 cubre flujo, nombre antes de iniciar y manejo conservador de ambigüedad. El prototipo numera los grupos por orden de primera aceptación; los cambios de voz pueden dividir o fusionar grupos y requieren prueba manual. |
| DEC-11 | Prototipo Sherpa local de embeddings por ventanas de cuatro segundos y clustering coseno; no garantiza diarización por turnos. | BDD-10 sigue cubriendo el fallback implementado. DEC-16/BDD-19..21 evalúan Sortformer de forma exploratoria; Sherpa permanece sin cambios hasta una decisión explícita. |
| DEC-12 | Propuesta operativa provisional del coordinador para esta build, no confirmada por el usuario como requisito de producto y reversible: al saturarse la cola, conservar audio reciente, descartar bloques antiguos pendientes, marcar la discontinuidad, avisar visiblemente de la posible pérdida de frases y mantener activa la sesión. No fija umbral de latencia ni garantiza conservación sin pérdidas. | BDD-12 expresa el comportamiento objetivo provisional de esta build. Puede revisarse tras observar el comportamiento y las mediciones; no atribuir al usuario su aprobación como requisito de producto. |
| DEC-13 | Preferencia confirmada para esta ronda: excluir GPU dedicada y priorizar la evaluación de Intel NPU con OpenVINO. El usuario indicó Intel Core Ultra; el SKU/generación exactos, compatibilidad y aceleración real siguen pendientes. | `nemo-speech doctor` solo enumera CPU en el i5-13400F disponible; el portátil Core Ultra no está aquí. BDD-14 comprueba el dispositivo real cuando haya hardware y evita llamar NPU a una ejecución CPU. BDD-15 compara rutas solo con hardware identificado y sin umbrales de aceptación inventados. |
| DEC-14 | Hipótesis técnica propuesta: evaluar ASR online modular por componentes, con encoder en Intel NPU vía OpenVINO y decoder/joiner pequeños en CPU si la combinación está soportada. No hay modelo ni partición seleccionados; Ollama y Whisper no son motores de la ruta evaluada. | No se encontró exportación oficial Nemotron para OpenVINO/NPU. La exportación comunitaria revisada solo sugiere formas estáticas y no se ha probado; el soporte de formas dinámicas NPU está en vista previa y la validación consultada es de visión, no ASR. No aceptar ni recomendar la migración. BDD-14..15 siguen pendientes de hardware/modelo y ejecución demostrable; BDD-16 registra el candidato bilingüe de DEC-15 para CPU, no para producción ni para desbloquear NPU. |
| DEC-15 | NeMo-Speech.cpp v0.2.0 por C ABI/CPU dentro del proceso está integrado en el prototipo; usa el modelo Q8_0 `nvidia/nemotron-3.5-asr-streaming-0.6b`, sin GPU ni servidor. | BDD-16 verifica la evidencia bilingüe declarada; BDD-17/18 describen el recorrido integrado y sus criterios aún no satisfechos con voz de llamada. Reporte actual: 40/40 pruebas, incluidas dos de T-34 que verifican parcialmente un fallo sintético de ASR con origen/etapa visibles y tres pruebas T-08 de diagnóstico process-loopback seguro con dobles. El smoke `--paced` con TTS en RAM alimentó en paralelo dos consumidores Babel (Teams/micrófono), con streams independientes del reconocedor, y produjo dos mensajes finales traducidos por fuente en cada dirección EN→ES/ES→EN en CPU/i5-13400F. En el flujo remoto sintético, el primer mensaje corto quedó «Voz sin clasificar» y el segundo «Participante 1»; no demuestra estabilidad. Esto no prueba captura WASAPI/Teams ni explica la sesión real previa de 20 s con 0 hipótesis/finales; no hubo nueva llamada real. No se acepta ASR→MT en llamada, aislamiento RF-03, calidad/latencia real, Core Ultra/NPU ni RF-05. |
| DEC-16 | Evaluación propuesta de la API nativa streaming Sortformer en CPU para diarización acústica local y etiquetas pseudónimas; no integra ni selecciona motor de diarización ni sustituye Sherpa/DEC-11. | BDD-19 registra la repetición del smoke sintético (14.31 s TTS, 3.51 s acumulados en `push`, 14.65 s transcurridos, RTF de `push` 0.25×; IDs `[1, 2]`, cinco segmentos; p50/p95 de `push` 1.1/314.6 ms; primera aparición de segmentos p50/p95 369.9/553.2 ms desde el bloque que contenía su fin). Los cuatro turnos sintéticos A/B/A/B se asignaron consistentemente (4/4) a dos IDs. BDD-20 sigue pendiente con voz real de Teams. BDD-21 tiene solo evidencia sintética exploratoria: no se midió fin acústico/latencia final ni se estableció estabilidad con voz real. Sin umbrales aprobados, no se afirma aceptación, tiempo real ni RF-05. Revisar la licencia OpenMDW 1.1 y redistribución del peso antes de distribuir. |
| DEC-17 | Propuesta provisional implementada: indicador efímero por origen con RMS del último chunk y disposición real (omitido/enviado); no altera 0.008 ni infiere voz, no crea criterio de aceptación ni guarda historial. | BDD-22 y las tres pruebas T-56 verifican consumidor/UI con datos sintéticos, incluyendo bajo gate durante endpointing y limpieza al parar/cerrar. La validación manual con process-loopback y micrófono reales sigue pendiente; no se fija latencia de actualización. |
| DEC-05 | Confirmada: dirección ES↔EN seleccionable por sesión, sin valor predeterminado. | El selector está implementado; falta comprobar con voz la propagación a ASR y MT. La calidad de modelos sigue pendiente. |
| DEC-06 | Python 3.12.10 y dependencias directas están fijados; imports comprobados en el entorno local. | Falta verificar una instalación limpia desde el lock en otro equipo Windows. No se prescribe un modelo ASR predeterminado. |
| DEC-07 | Validar process-loopback con Teams y el micrófono en dispositivos/clientes objetivo. | BDD-02..04 requieren integración real antes de declarar captura completa. La implementación usa PID raíz + `INCLUDE_TREE`, PCM16 estéreo a 44.1 kHz; se vieron descendientes WebView2, pero no se verificó PID de sesión de audio ni peak meter. T-23 observó muestras de magnitud 1 en el PID 46308, con RMS por paquete p50/p95/máximo 0.000015 y pico PCM 1, menor que el gate 0.008; sin voz confirmada, no demuestra fallo ni aceptación de la captura/aislamiento. El issue #414 es un reporte individual no confirmado, no una conclusión sobre Babel. Siguiente prueba: voz confirmada y comparación de peak meter por sesión con process-loopback; descartar audio y retener solo medidas efímeras. No se guardaron audio ni texto; TDD conserva el plan detallado. |
| DEC-08 | Acordar latencia/calidad, hardware mínimo y presupuestos de recursos. | No se establecen umbrales en BDD-05. |
| DEC-09 | Acordar empaquetado y estrategia de entrega de pesos tras revisar licencias. | No se declara distribución final. |

**Decisiones confirmadas aplicadas:** DEC-01 (escritorio Windows local, sin bot), DEC-02 (Teams process-loopback y micrófono separado, sin salida global), DEC-03 (nombres automáticos como requisito), DEC-04 (sin persistencia ni historial), DEC-05 (selector ES↔EN sin valor predeterminado) y DEC-10 (fallback acústico/local autorizado, sin sustituir identidad real). La vía técnica de DEC-03 y la validación de captura de DEC-02/07 permanecen pendientes aunque el requisito de producto esté confirmado.
