# Babel — especificación BDD del primer MVP

**Fecha:** 2026-10-20 · **Versión:** 0.21 · **Fuente:** `docs/SPEC_SDD.md` (v1.0) y `AGENTS.md`.

## 1. Regla de aceptación

Los escenarios describen resultados observables, no una implementación. RF-05 (identidad real de Teams) no se considera satisfecho si Babel no muestra junto a cada mensaje remoto el nombre real, resuelto automáticamente y correlacionado de forma fiable por una vía pública y soportada sin bot. Audio de Teams ausente o falta de nombre/correlación hace fallar RF-05; etiquetas anónimas, estimaciones y asignación manual tampoco lo satisfacen. El fallback autorizado por RF-08 permite probar el flujo con etiquetas acústicas pseudónimas para voces remotas y el nombre configurado para el micrófono si ambas capturas se han validado por separado; nunca se presenta como identidad real ni como cumplimiento de RF-05. No se inventan idiomas, modelos ni umbrales de rendimiento.

La viabilidad de la identidad está bloqueada hasta una prueba con Teams real (DEC-03). El usuario autorizó el fallback de RF-08: nombre configurado para el micrófono y etiquetas acústicas visibles como «Participante 1» para voces remotas. Este fallback permite probar el flujo si las capturas se validan, pero no equivale a nombres reales ni satisface RF-05. La captura de la voz de la llamada a través de la salida elegida (DEC-27) y la del micrófono también siguen pendientes de validación con clientes y dispositivos objetivo (DEC-02, DEC-27). Un prototipo o una prueba de interfaz puede acreditar solo los escenarios independientes que realmente ejecute; no demuestra por sí mismo que una llamada real esté resuelta.

**Rondas de tiempo real y de latencia (2026-10-20).** En la primera ronda el usuario confirmó DEC-12, DEC-18 y DEC-19, que BDD-12, BDD-23 y BDD-24 convierten en comportamiento observable. En la segunda, centrada en la latencia, respondió «Haz lo que sea para poder bajar los tiempos»; el SDD v0.6 registra esa respuesta como confirmación genérica, no punto por punto, de DEC-20, DEC-22 y DEC-23, de la revisión de DEC-21 (contexto derecho RNNT 1, paso de 160 ms) y de las nuevas DEC-24 (endpointing de 300 ms), DEC-25 (traducción provisional) y DEC-26 (MT voraz y recogida de eventos de la vista cada 20 ms). BDD-25 describe un resultado de RF-02/RF-04 que debe mantenerse aunque DEC-20 se revierta; BDD-26 describe el pre-roll de DEC-23; BDD-27, la traducción provisional de DEC-25; BDD-28, la partición de frases con el endpointing de DEC-24, y BDD-29, el aviso de retraso previo al descarte que exige RF-09, implementado por el coordinador con valores operativos de 1.5 s y 0.5 s que no son umbrales de aceptación. DEC-21, DEC-22 y DEC-26 no tienen comportamiento observable propio (sección 5). Si la validación con voz real aconseja revertir alguna decisión, el coordinador lo propondrá al usuario y se revisarán los escenarios afectados. Ningún escenario fija umbrales de latencia, precisión, memoria ni tiempo de preparación (RNF-04, DEC-08); las cifras de la sección 3 son observaciones. La evidencia de ambas rondas usa voz sintética y no valida Teams, voz humana ni la captura WASAPI real del micrófono; la configuración de la segunda ronda solo se ha medido con el portátil enchufado. RF-05 sigue bloqueado.

**Cambio de captura (DEC-27, 2026-10-20).** Tras comprobar en una llamada real que process-loopback no captaba Teams Desktop en el portátil de pruebas, el usuario decidió: «Él pillaba todo el audio de salida. Así que a lo mejor en vez de enfocarnos en el de teams explícitamente deberíamos capturar todo el audio del ordenador si eso lo arregla. Lo de separar lo dejamos para después». El SDD v0.7 reescribe RF-02 y RF-03: la fuente remota capta toda la salida de audio que elige el usuario —la llamada y cualquier otra aplicación que suene en ella—, es un modo explícito y visible, Babel no cambia de modo de captura en silencio y la exclusión de otras aplicaciones queda aplazada. La concreción como la salida de un dispositivo elegido, con aviso visible, es del coordinador. BDD-30 a BDD-34 describen la selección de la salida, «Actualizar dispositivos», el aviso de que se capta todo lo que suena, el relleno de silencio, el error de la captura de la salida y el arranque simultáneo de ambas capturas sin cierre inesperado. BDD-03 se conserva como escenario de aislamiento aplazado y BDD-04 como histórico de process-loopback. La vista sigue rotulando «Teams» la fuente remota (SDD, DEC-27, pendiente 5); en este documento, «Teams» como origen designa esa fuente remota, que puede contener sonido de otras aplicaciones. En la primera llamada real 1 a 1 con la nueva ruta, la salida elegida recogió la voz del compañero del usuario, condición que el propio usuario puso («si eso lo arregla»), pero el usuario describe la transcripción como imprecisa en muchas palabras (sección 3.4). Pendientes: precisión, latencia y micrófono físico en una llamada real; si Teams reproduce la llamada por otra salida, como la Hands-Free de un auricular Bluetooth, la salida elegida no la capta y no está especificado qué debe percibir el usuario, y con altavoces el micrófono puede captar la voz remota y mostrarla también como mensaje local. Ningún escenario fija umbrales nuevos (RNF-04) y RF-05 sigue bloqueado.

**Nombres en llamadas 1 a 1 (DEC-28, 2026-10-20).** Tras la advertencia del coordinador sobre sus límites —solo sirve en 1 a 1, el formato del título no es un contrato de Microsoft, con la salida completa cualquier sonido remoto se atribuiría a esa persona y solo cumple RF-05 en parte—, el usuario decidió: «Sin problema, de momento hacemos eso, he validado que ese subproceso es correcto y trae el nombre de la otra persona correctamente. Lo ideal sería no tener que indicar yo en la interfaz mi nombre y que lo pillemos de algún lado como vamos a hacer con la otra persona de la llamada». El SDD v0.8 lo registra como DEC-28, solución provisional, y reescribe RF-05 a RF-08: en una llamada 1 a 1, los mensajes remotos y la tarjeta provisional remota llevan el nombre de la otra persona leído del título de la ventana de llamada de Teams, no se ejecuta el etiquetado acústico y el estado de Teams anuncia de dónde sale el nombre; el campo del nombre del micrófono se rellena con el de la cuenta de Windows y sigue siendo editable. Las reglas para reconocer el título y los respaldos del nombre local son concreción del coordinador. BDD-35 describe el nombre remoto, los casos sin nombre y sus límites, y BDD-36 el nombre del micrófono; se ajustan BDD-06, BDD-07, BDD-08, BDD-10, BDD-24, BDD-28 y BDD-30. Es una cobertura parcial y provisional de RF-05, sin correlación por turno: BDD-06 sigue **BLOCKED** para reuniones de grupo y para la atribución por turno. Ningún escenario fija umbrales; los 2 s de relectura de los títulos son un valor operativo. Esta versión registra además la primera llamada real 1 a 1 con la salida completa (sección 3.4) y corrige BDD-30, BDD-31 y BDD-34: la vista deshabilita los selectores de dispositivo y «Actualizar dispositivos» durante la sesión.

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

**Resultado:** pasa solo si los controles y estados son observables; entrar en espera no afirma que se haya conectado a Teams. Desde DEC-27, Iniciar exige además una salida de audio elegida y la espera muestra «Iniciando micrófono y captura de la salida de audio…» (BDD-30). Con DEC-18 la carga y el calentamiento de los modelos empiezan al abrir Babel; si se pulsa Play antes de que terminen, la preparación visible sigue BDD-23.

### BDD-02 — Teams y micrófono se conservan como orígenes distintos

**Requisitos:** RF-02, RNF-02, DEC-27.

```gherkin
Dado que están disponibles la salida de audio elegida, por la que suena la llamada de Teams (DEC-27), y el micrófono seleccionado
Cuando ambos producen audio durante una sesión
Entonces Babel mantiene cada bloque asociado a su origen: la fuente remota, que es la salida capturada, o el micrófono
Y el flujo mostrado conserva la procedencia de cada segmento
Y cada mensaje indica visualmente su origen, remoto (hoy rotulado «Teams») o «Micrófono», además de su etiqueta o nombre
Y la captura del micrófono no se presenta como audio remoto
```

**Estado observado:** desde DEC-27 (2026-10-20) la fuente remota es la salida elegida, no el árbol de procesos de Teams; lo que sigue sobre process-loopback es histórico. La implementación usaba el PID raíz de Teams con `INCLUDE_TREE` y capturaba PCM16 estéreo a 44.1 kHz, como el sample oficial de Windows. En el árbol observado había descendientes WebView2, pero entonces no se identificó el PID de la sesión de audio ni se midió un peak meter por sesión; el diagnóstico posterior lo hizo (sección 3.3). T-23 encontró señal PCM de nivel muy bajo (detallada en BDD-17), sin voz confirmada. El issue abierto [#414 de Windows-classic-samples](https://github.com/microsoft/Windows-classic-samples/issues/414) describe un reporte individual no confirmado de Teams Desktop silenciado por process-loopback; no es un diagnóstico de Babel ni demuestra que esta captura haya fallado. El smoke sintético T-55 (`tools/nemo_streaming_smoke.py --paced`) alimentó en paralelo los consumidores Babel de Teams y micrófono, cada uno con su stream independiente del mismo reconocedor, y produjo mensajes finales traducidos en ambos orígenes; Teams usó etiqueta pseudónima y el micrófono el nombre configurado. T-55 comprueba parcialmente la separación de consumidores, no que audio real de Teams o WASAPI entrara en ellos. La sesión integrada real T-47, de 20 s y anterior al ajuste estéreo, informó audio ante muestras no nulas, pero obtuvo 0 hipótesis y 0 finales. T-55 no permite inferir la causa del resultado T-47. No se validó una llamada de Teams con voz confirmada después de los cambios. En los E2E sin Teams del 2026-10-20, de ambas rondas (sección 3), la fuente remota recibió por process-loopback real el audio de un proceso TTS no Teams y la fuente micrófono recibió voz sintética inyectada, sin captura WASAPI real; es evidencia del recorrido con dos fuentes, no de Teams ni del micrófono físico. Tras DEC-27, el E2E con un harness de altavoz (sección 3.3) recorrió la fuente remota con la captura de la salida completa; no es Teams y su registro no detalla la fuente micrófono. BDD-02 no pasa todavía el recorrido completo de captura, procedencia y segmentos reales diferenciados.

**Resultado:** para pasar, ambos orígenes reales deben producir segmentos distinguibles en el flujo; la señal del micrófono no se presume idéntica al audio que Teams transmite. T-55 demuestra solo los consumidores con TTS sintético en memoria. T-23 tampoco acepta audio de voz de Teams ni la captura: no se confirmó habla y no se comparó el resultado con un peak meter de sesión. Esa comparación de picos por sesión frente a process-loopback se hizo después en una llamada real y mostró silencio en process-loopback mientras Teams reproducía (sección 3.3), lo que llevó a DEC-27. La comprobación siguiente es una llamada real con voz remota confirmada captada por la salida elegida y el micrófono físico como fuente separada, sin guardar audio; TDD conserva el plan detallado. Con altavoces, el micrófono puede captar también la voz remota y Babel la mostraría además como mensaje del micrófono, con el nombre local (SDD, DEC-27, pendiente 3); no hay comportamiento especificado para ese caso.

### BDD-03 — Aislamiento: el audio de otras aplicaciones queda excluido (aplazado por DEC-27)

**Requisitos:** RF-03 (exclusión aplazada), DEC-02, DEC-07, DEC-27.

**Estado:** **aplazado.** Por DEC-27, confirmada por el usuario el 2026-10-20 («Lo de separar lo dejamos para después»), la fuente remota capta toda la salida elegida y la exclusión de otras aplicaciones queda aplazada a un modo aislado futuro. Este escenario no es criterio de aceptación de este sprint ni se evalúa contra la captura de la salida completa, que por diseño no lo cumple (BDD-30). Se conserva como criterio de ese modo aislado.

```gherkin
Dado que Babel usa un modo de captura aislada de Teams, aplazado por DEC-27
Y Teams reproduce audio y otra aplicación reproduce sonido a la vez
Cuando Babel captura la sesión
Entonces la fuente remota de Babel contiene únicamente audio renderizado por Teams
Y no contiene el sonido de la otra aplicación
```

**Resultado (histórico):** una prueba con salida global del endpoint no pasa este escenario, aunque produzca audio reconocible. El 2026-10-20 (sección 3), el adaptador real de process-loopback, apuntado al PID de un proceso PowerShell que reproducía TTS, capturó solo ese audio mientras otro proceso reproducía a la vez otra frase: la frase del distractor nunca apareció, tampoco en el E2E final de la segunda ronda. Es evidencia de aislamiento por proceso frente a otra aplicación con un proceso no Teams; no valida el árbol de procesos de Teams, una llamada ni voz humana, así que BDD-03 no llegó a aceptarse para Teams. T-23 tampoco comparó otra aplicación. El issue abierto [#414 de Windows-classic-samples](https://github.com/microsoft/Windows-classic-samples/issues/414) relata que a una persona Teams Desktop le quedó silenciado al usar process-loopback mientras el medidor de sesión indicaba actividad; es un reporte individual no confirmado. El diagnóstico del 2026-10-20 reprodujo después ese síntoma en el portátil de pruebas, sin identificar la causa: en una llamada real, process-loopback recibió silencio mientras el proceso de medios de Teams reproducía (sección 3.3), y el usuario aplazó el aislamiento (DEC-27). Para el modo aislado futuro, el SDD apunta a evaluar Teams Web en un Edge con perfil propio, cuya captura por process-loopback funcionó con WebAudio; no se ha probado una llamada de Teams Web.

### BDD-04 — Si process-loopback no puede capturar Teams, Babel informa el error (histórico desde DEC-27)

**Requisitos:** RF-01, RF-03, DEC-07, DEC-27.

**Estado:** **histórico.** Desde DEC-27 la interfaz exige elegir una salida y la sesión capta esa salida; solo usaría process-loopback si no recibiera una salida, camino que la interfaz no ofrece. El escenario se conserva para el modo aislado futuro. Para la ruta vigente, el error de captura se describe en BDD-33; la regla de no cambiar de modo de captura en silencio sigue vigente en ambos sentidos (RF-03, BDD-30).

```gherkin
Dado que la captura aislada por proceso no está disponible, no encuentra el proceso de Teams o falla
Cuando Babel intenta iniciar la fuente de Teams
Entonces muestra un estado de error comprensible para el usuario
Y no inicia ni cambia silenciosamente a la captura global del endpoint de salida
Y no presenta la sesión como si estuviera recibiendo audio de Teams
```

**Resultado:** cualquier fallback global silencioso o mensaje de captura activa sin audio aislado hace fallar el escenario. T-08 tiene cobertura parcial con dobles: prueba el mapeo de HRESULT a etapa segura y que la UI presenta la operación y el código sin detalles arbitrarios; no inyecta un fallo real de Windows. T-23 tampoco fue una prueba de fallo/no disponibilidad ni acepta BDD-04; la señal muy baja observada no permite concluir que process-loopback haya fallado. Tampoco resuelve el caso descrito por el reporte individual #414. Desde DEC-27, este escenario no es alcanzable desde la interfaz.

### BDD-05 — Los segmentos reconocidos muestran original, traducción y procedencia

**Requisitos:** RF-04, RNF-01, DEC-25, DEC-26.

```gherkin
Dado que hay una sesión activa y entra audio por una fuente aprobada
Y el usuario ha seleccionado español→inglés o inglés→español en el desplegable de la sesión
Cuando Babel confirma un segmento reconocido y su traducción local
Entonces muestra el texto original y la traducción juntos en la sesión activa
Y usa el idioma de entrada y el modelo de traducción que corresponden a la dirección seleccionada
Y mantiene el orden temporal y la procedencia del segmento
Y no presenta una hipótesis provisional como traducción definitiva
```

**Resultado:** la UI ofrece las dos direcciones y el pipeline Babel/MT pasó un smoke efímero con TTS sintético EN→ES y ES→EN. En los E2E sin Teams del 2026-10-20 (sección 3), con captura process-loopback real de un proceso TTS no Teams en el Intel Core Ultra 7 255U (CPU), las frases se reconocieron y tradujeron completas en ambas direcciones, también con la configuración de la segunda ronda. Tras DEC-27, el E2E con la captura de la salida completa y un harness de altavoz también completó ambas direcciones cuando no sonaba otro programa; con otro programa hablando a la vez, su voz se mezcló en la transcripción (sección 3.3). Mientras se habla, la tarjeta provisional puede mostrar una traducción provisional marcada como tal (BDD-27); la traducción definitiva es solo la del mensaje confirmado. Desde DEC-26 la MT usa decodificación voraz (beam 1): en 12 frases EN/ES dio salidas equivalentes a las de beam 2, pero es una comprobación acotada, no una evaluación de calidad. Esto verifica recorridos con voz sintética, no la calidad con voz de reunión ni que una llamada real haya completado ASR→MT. No se han aprobado umbrales de latencia/precisión; los tiempos observados no son criterio de aceptación.

### BDD-06 — Cada mensaje remoto tiene identidad real automática de Teams

**Requisitos:** RF-05, DEC-03, DEC-28.

```gherkin
Dado que un segmento remoto de una llamada real ha sido transcrito
Cuando Babel lo presenta como mensaje
Entonces muestra el nombre real del participante de Teams
Y ese nombre procede de una vía pública y soportada sin bot
Y la asociación del participante con el tramo de audio es fiable
```

```gherkin
Dado que un segmento remoto fue transcrito pero no hay correlación fiable con una identidad
Y no hay nombre de llamada 1 a 1 leído del título de la ventana de Teams (DEC-28, BDD-35)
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

Hasta una prueba reproducible en Teams real que obtenga nombre/ID y correlacione de forma fiable cada tramo, RF-05 sigue **BLOCKED**. Fuera de la cobertura parcial de DEC-28 en llamadas 1 a 1 (BDD-35), Babel no inventa ni muestra un nombre real de Teams, y el fallback acústico autorizado en BDD-10 no se presenta como identidad real ni como cumplimiento de RF-05. La aceptación de nombres reales **falla** mientras falte la identidad fiable. La versión anterior exigía además, para aceptar una llamada real, audio aislado de Teams; mientras rija DEC-27 la captura activa no aísla Teams, así que esa condición (a) del criterio del SDD (sección 6) no se puede cumplir, y si apareciera una vía para la identidad real, el coordinador decidirá con el usuario si su prueba exige el modo aislado.

**DEC-28 (2026-10-20):** por decisión provisional del usuario, en una llamada 1 a 1 los mensajes remotos llevan el nombre de la otra persona leído del título de la ventana de llamada de Teams (BDD-35). Es una cobertura parcial de RF-05: el título se lee con una API pública de Win32, pero su formato no es un contrato de Microsoft, no hay correlación por turno y, con DEC-27, cualquier sonido remoto se atribuye a esa persona. No cumple la condición (c) del criterio del SDD (sección 6) ni sirve en reuniones de grupo, de modo que BDD-06 sigue **BLOCKED** para reuniones de grupo y para la atribución por turno. El segundo escenario se aplica a los mensajes remotos sin nombre de llamada 1 a 1. El formato observado del título, con organización y email, sugiere una cuenta de trabajo o escuela, mientras la revisión anterior se apoyó en una cuenta personal; el SDD pide confirmar la cuenta y el tenant de las pruebas (DEC-28, pendiente 5).

### BDD-07 — Detener descarta los datos de la sesión

**Requisitos:** RF-01, RF-06, RF-07, DEC-04, DEC-15, DEC-18, DEC-19, DEC-23, DEC-25, DEC-28.

```gherkin
Dado que la sesión activa contiene audio, mensajes, el nombre configurado del micrófono, el nombre de la otra persona leído del título de la ventana de llamada (DEC-28), etiquetas acústicas y estado incremental/hipótesis parciales del ASR en memoria
Y puede haber audio pendiente en las colas o en el pre-roll, y frases confirmadas pendientes de traducción o etiquetado con su ventana de audio
Y puede haber texto provisional pendiente de traducir y traducciones provisionales visibles
Cuando el usuario detiene la sesión
Entonces Babel detiene las fuentes de captura y descarta audio, transcripciones, traducciones, el estado incremental/hipótesis parciales del ASR, el nombre configurado, el nombre de la otra persona y las etiquetas acústicas
Y el campo del nombre del micrófono vuelve a rellenarse leyendo de nuevo la cuenta de Windows, no con el nombre usado en la sesión (BDD-36)
Y descarta también el audio pendiente, el pre-roll, las frases pendientes de traducción o etiquetado, el texto provisional pendiente de traducir y las traducciones provisionales, sin mostrar después ningún mensaje ni traducción de esa sesión
Y esos datos no quedan disponibles como historial ni se escriben en disco, logs, temporales o telemetría
Y los modelos locales precargados siguen cargados para la siguiente sesión porque no contienen datos de sesión
```

**Resultado:** pasa si la sesión termina y sus datos no pueden recuperarse en la interfaz o en archivos de Babel. Mantener los modelos cargados (DEC-18) no conserva datos de la sesión; BDD-23, BDD-24 y BDD-27 detallan la parada con modelos precargados, con traducción en curso y con texto o traducciones provisionales.

### BDD-08 — Cerrar Babel descarta los datos temporales

**Requisitos:** RF-06, RF-07, DEC-04, DEC-15, DEC-18, DEC-19, DEC-25, DEC-28.

```gherkin
Dado que existe una sesión activa con audio, mensajes, estado incremental/hipótesis parciales del ASR, nombre local, nombre de la otra persona leído del título de la ventana (DEC-28) y etiquetas acústicas temporales en memoria
Cuando el usuario cierra Babel
Entonces Babel detiene la captura y descarta el audio, las transcripciones, las traducciones, el estado incremental/hipótesis parciales del ASR, el nombre local, el nombre de la otra persona y las etiquetas de esa sesión
Y descarta las frases pendientes de traducción o etiquetado, el texto provisional pendiente de traducir y las traducciones provisionales
Y libera los modelos locales precargados
Y no deja contenido ni metadatos del fallback guardados en disco, logs, temporales o telemetría
```

**Resultado:** pasa si el cierre no deja contenido de sesión recuperable. BDD-23 cubre también el cierre sin sesión activa.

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

**Requisitos:** RF-02, RF-05, RF-06, RF-08, DEC-02, DEC-03, DEC-10, DEC-19, DEC-24, DEC-27, DEC-28.

```gherkin
Dado que el usuario inició una sesión desde Inicio
Y RF-05 sigue bloqueado
Y no hay nombre de llamada 1 a 1 leído del título de la ventana de Teams (DEC-28, BDD-35)
Y el campo del nombre del micrófono tiene, para esta sesión, el nombre de la cuenta de Windows o el que escribió el usuario (BDD-36)
Y la captura de la voz de la llamada por la salida elegida (DEC-27) y la del micrófono se validaron por separado
Y ambas fuentes están capturando por separado
Cuando llegan turnos de voz remota y voz del micrófono durante la sesión
Entonces cada mensaje remoto derivado de una ventana ASR aceptada intenta mostrar una etiqueta acústica local como «Participante 1» o «Participante 2»
Y los mensajes de la fuente local muestran el nombre del campo con el que se inició la sesión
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

**Resultado:** el nombre configurado, las etiquetas pseudónimas y «Voz sin clasificar» son metadatos locales y efímeros de la sesión. El prototipo usa embeddings de voz y agrupación por similitud coseno sobre ventanas de cuatro segundos; puede mezclar dos turnos si cambia el hablante dentro de una ventana, separar una voz en más de un grupo o confundir voces parecidas. Los umbrales son provisionales y no se afirma precisión, estabilidad absoluta ni latencia medidas. El escenario no identifica a participantes reales ni desbloquea BDD-06/RF-05. Con DEC-27, el sonido de otras aplicaciones que suene en la salida elegida también puede recibir «Participante N» o «Voz sin clasificar» (BDD-30): el prototipo no distingue si una voz procede de la llamada. Con DEC-28, los escenarios de BDD-10 se aplican solo a los mensajes remotos sin nombre de llamada 1 a 1: con nombre, los mensajes remotos lo llevan y no se ejecuta el etiquetado acústico, y si el nombre desaparece durante la sesión, los mensajes siguientes vuelven a estas etiquetas (BDD-35).

**Comportamiento del prototipo:** la primera agrupación aceptada recibe «Participante 1» y cada agrupación nueva el siguiente número; una vez asignado, el grupo usa un centroide de embeddings de la sesión para intentar reutilizar la etiqueta. No se renumeran etiquetas ya emitidas. Si la similitud cae en una zona intermedia, la salida es «Voz sin clasificar». El campo del nombre local se rellena con el nombre de la cuenta de Windows al abrir Babel y tras detener (DEC-28, BDD-36), es editable antes de iniciar y el nombre usado en la sesión se descarta al detener o cerrar. Mientras hay nombre de llamada 1 a 1, el etiquetador no recibe ventanas, así que la primera agrupación tras perder el nombre puede ser «Participante 1» aunque la sesión lleve tiempo activa. Las tarjetas usan un color estable por etiqueta durante la sesión y el mapa de colores se borra con los mensajes. El prototipo no tiene una acción para corregir una etiqueta y un cambio acústico puede crear otra agrupación. Con DEC-18, el extractor de embeddings se precarga al abrir Babel y se comparte entre sesiones, pero los grupos, centroides y etiquetas se crean por sesión y se descartan al detener. Con DEC-19, el etiquetado se ejecuta en el hilo de postproceso; si falla o no hay modelo de embeddings, el mensaje muestra «Voz sin clasificar» (BDD-24). Tras un descarte por saturación (BDD-12), la ventana de etiquetado de cuatro segundos puede incluir audio de ambos lados del hueco. Con el endpointing de 300 ms (DEC-24) las emisiones son más cortas y, como el prototipo devuelve «Voz sin clasificar» cuando una emisión tiene menos de 1.2 s de audio (valor actual de implementación, no umbral), esa etiqueta será más frecuente (BDD-28).

### BDD-11 — La interfaz distingue muestras de Teams bajo el gate de bloques enviados a ASR

**Requisitos:** RF-01, RF-02, RF-03, RF-09, RNF-02, RNF-06, DEC-27.

```gherkin
Dado que una sesión activa recibe bloques de la fuente remota por la captura de la salida elegida (DEC-27)
Y cada bloque conserva el origen Teams y se evalúa como chunk mono de 160 ms
Y todavía no hay una emisión ASR activa
Cuando el bloque contiene muestras PCM no nulas pero su RMS queda por debajo de `MIN_VOICE_RMS=0.008`
Entonces la interfaz indica «Muestras de Teams bajo el gate; no se envían a ASR»
Y el detalle añade «Puede incluir sonido de otras aplicaciones.»
Y esa indicación describe la decisión tomada en ese momento: si el gate se abre después, hasta 320 ms de ese audio pueden llegar al ASR como pre-roll (BDD-26) sin que el estado se reescriba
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
Y el detalle añade «Puede incluir sonido de otras aplicaciones.»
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

**Verificación parcial y límite:** `test_teams_signal_below_gate_is_reported_and_skipped_until_gate_crosses` comprueba con audio sintético que RMS bajo sin emisión activa se omite, RMS 0.008 o superior se envía y el estado de Teams sobrevive a un evento tardío del micrófono. T-56 añade cobertura sintética de RMS bajo/cero enviado durante una emisión activa y de los indicadores por origen. Las pruebas unitarias/UI verifican parcialmente este escenario, pero no prueban captura real, voz, habla inteligible ni ASR de una llamada; cruzar el gate no confirma voz. Con DEC-23 (confirmada en la segunda ronda), hasta 320 ms de chunks omitidos justo antes de abrir el gate se envían como pre-roll; la indicación de Teams no se reescribe (BDD-22, BDD-26). El cuarto escenario (retraso sin pérdida) se concreta en BDD-29: la copia de trabajo avisa por fuente cuando el audio pendiente alcanza 1.5 s, valor operativo del coordinador y no umbral de aceptación; solo tiene pruebas con dobles.

La sonda de Teams de 10 s encontró al menos una muestra PCM no nula en cada uno de 997/997 paquetes, pero ninguna alcanzó magnitud absoluta 262; no confirmó habla y no se guardó audio. Ese resultado motivó la distinción del gate, pero no prueba que hubiera o no voz inteligible. En la sesión integrada anterior, la UI anunciaba audio de Teams ante cualquier muestra no nula antes del gate. La primera llamada real posterior a los cambios de estado, ya con la salida completa (sección 3.4), no registró estos estados. Con DEC-27, las muestras de la fuente remota pueden proceder de cualquier aplicación que suene en la salida elegida, y el relleno de silencio, con RMS 0, no activa el diagnóstico de muestras bajo el gate (BDD-32). El aislamiento frente a otras aplicaciones queda aplazado (DEC-27) y RF-05 sigue bloqueado; BDD-11 no acepta la captura ni el ASR de una llamada real.

### BDD-12 — La saturación descarta el audio más antiguo sin reiniciar el reconocimiento y lo avisa

**Requisitos:** RF-02, RF-06, RF-07, RF-09, RNF-02, RNF-06, DEC-12, DEC-15.

**Estado:** DEC-12 está confirmada por el usuario el 2026-10-20 («Ampliar la cola a unos 5–10 s y que, al desbordarse, descarte audio antiguo sin reiniciar el reconocedor»); el valor de unos 10 s por fuente lo fija el coordinador dentro de ese rango. Sustituye la política provisional anterior: colas de 96 bloques (~1 s) que, al llenarse, se vaciaban, conservaban solo el bloque más reciente marcado como discontinuidad y con ello reiniciaban el ASR. La implementación está en la copia de trabajo, sin confirmar en git; TDD v0.15 la traza en T-03, T-32 y T-33.

```gherkin
Dado que hay una sesión activa con las fuentes Teams y micrófono
Y cada fuente tiene su propia cola de audio pendiente, acotada por duración de audio (unos 10 s) y no por número de bloques
Cuando las fuentes entregan bloques de tamaños distintos
Entonces el límite de audio pendiente de cada fuente corresponde a la misma duración aproximada
Y la saturación de una fuente no descarta audio ni estado de la otra
```

```gherkin
Dado que la cola de una fuente ya contiene el máximo de audio pendiente
Y esa fuente tiene una emisión en curso con tarjeta provisional visible
Cuando llega un bloque nuevo de esa fuente
Entonces Babel descarta los bloques pendientes más antiguos de esa fuente hasta admitir el nuevo
Y conserva en orden el audio más reciente
Y no reinicia el stream ASR de esa fuente ni marca una discontinuidad por el desbordamiento
Y no retira por el desbordamiento la tarjeta provisional en curso
Y la sesión sigue activa
```

```gherkin
Dado que se produce el primer desbordamiento de una fuente en la sesión
Cuando Babel descarta audio de esa fuente
Entonces muestra «Audio de Teams retrasado; pueden faltar algunas frases» o «Audio del micrófono retrasado; pueden faltar algunas frases», según la fuente
Y mantiene visible durante el resto de la sesión que esa fuente está degradada, sin volver a presentarla como captura continua o sin pérdidas
Y los desbordamientos posteriores de esa fuente no repiten el aviso ni lo retiran
Y si la otra fuente también se desborda, la vista identifica ambas fuentes como degradadas
Y diferencia el audio recibido del texto que el reconocimiento haya podido producir
Y el aviso no incluye contenido de audio ni de mensajes y no se escribe en logs, temporales o telemetría
Y el aviso y el estado degradado se descartan al detener o cerrar la sesión
```

```gherkin
Dado que la captura de una fuente notifica una discontinuidad en un bloque, por ejemplo tras una reconexión
Cuando Babel procesa ese bloque
Entonces reinicia el stream ASR solo de esa fuente
Y retira la tarjeta provisional en curso de esa fuente sin convertirla en mensaje confirmado ni traducirla
Y no mezcla en una misma emisión audio de antes y de después del hueco
Y la otra fuente sigue sin cambios
```

```gherkin
Dado que el bloque que llevaba la marca de discontinuidad de la captura se descarta por desbordamiento
Cuando Babel conserva el bloque siguiente de esa fuente
Entonces la marca de discontinuidad pasa a ese bloque
Y el stream ASR de esa fuente se reinicia al procesarlo
```

```gherkin
Dado que el reconocimiento de una fuente no sigue el ritmo del audio
Y su cola acumula retraso sin alcanzar todavía el límite
Cuando el retraso se mantiene
Entonces la vista muestra degradación por retraso de esa fuente antes de que se descarte audio, según BDD-29
Y no presenta el texto mostrado como al día
```

**Resultado:** el descarte por saturación conserva el audio reciente y el mismo stream de reconocimiento, así que la sesión continúa; puede faltar parte de una frase y el empalme tras el hueco puede deformar una palabra. No se garantiza conservación sin pérdidas ni se fija latencia. El último escenario se concreta en BDD-29: la copia de trabajo avisa cuando una fuente acumula 1.5 s de audio pendiente, valor operativo fijado por el coordinador para cerrar el hueco de RF-09 que señala el SDD v0.6, no un umbral de aceptación (RNF-04). Ningún adaptador de captura de la copia de trabajo marca todavía discontinuidades, tampoco la captura de la salida (DEC-27), así que los dos escenarios de discontinuidad solo pueden verificarse con dobles. Por lectura del código, la línea de estado muestra solo el último desbordamiento y la tarjeta de estado solo refleja el de la fuente remota, de modo que, si el micrófono se desborda antes que la fuente remota, su degradación deja de verse, en contra del tercer escenario.

**Evidencia:** antes de los cambios, con colas de 96 bloques, la sesión en vivo del Core Ultra 7 255U tuvo desbordamientos que reiniciaban el ASR y perdían frases. En los E2E sin Teams posteriores a los cambios (sección 3) no hubo desbordamientos ni, en el E2E final de la segunda ronda, avisos de retraso, así que no ejercitaron la cola llena ni el retraso. Según TDD v0.15, T-03 pasa con dobles, T-32 pasa en el evento pero el aviso visible de la UI no tiene prueba y T-33 pasa solo a nivel de cola.

### BDD-13 — Un error del pipeline no se presenta como reconocimiento correcto

**Requisitos:** RF-08, RF-09, RNF-02, RNF-06, DEC-15, DEC-19, DEC-25.

```gherkin
Dado que el prototipo NeMo-Speech.cpp recibe audio de una fuente
Cuando falla VAD, ASR (incluida la carga/inicialización del C ABI o modelo NeMo) o la traducción de una frase confirmada
Entonces Babel muestra un error comprensible e identifica la etapa afectada cuando se conoce
Y distingue el audio recibido del texto realmente reconocido y de la traducción realmente producida
Y no inventa ni presenta como correcto el texto o la traducción que falló
Y muestra el estado resultante de la fuente y de la sesión, sin ocultar una pausa o detención
Y no registra contenido de audio o texto en el error, logs, temporales o telemetría
```

```gherkin
Dado que falla la atribución acústica de una frase remota o la traducción de un texto provisional
Cuando Babel lo detecta
Entonces no inventa ni presenta como correcta la atribución o la traducción que falló
Y la frase remota se muestra con «Voz sin clasificar» (BDD-24) o la tarjeta provisional queda sin esa traducción (BDD-27)
Y la sesión sigue activa
Y no registra contenido de audio o texto en logs, temporales o telemetría
```

**Resultado:** T-34 pasa parcialmente con un fallo sintético en `stream.push`: la UI distingue la fuente Teams y la etapa de reconocimiento, marca la sesión detenida y omite el texto de la excepción nativa. No ejercita fallos reales de DLL/modelo/captura, traducción ni una llamada de Teams; BDD-13 sigue incompleto para esas rutas y no valida ASR real. Con DEC-18, los fallos de carga o calentamiento de modelos se observan al abrir Babel y al pulsar Play (BDD-23); con DEC-19, un fallo al traducir una frase confirmada se produce en el hilo de postproceso y se sigue mostrando como error de traducción sin contenido, con la sesión detenida (BDD-24). El segundo escenario recoge las excepciones decididas: un fallo del etiquetado da «Voz sin clasificar» (DEC-19) y un fallo al traducir texto provisional no se muestra ni detiene la sesión (DEC-25), porque la frase se traduce de nuevo al confirmarse; este último caso tiene una prueba de sesión con dobles. En la v0.16 el primer escenario también incluía la atribución, lo que contradecía BDD-24.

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

**Resultado:** `nemo-speech doctor` en el i5-13400F solo enumera CPU. El portátil de pruebas se identificó el 2026-10-20 como Intel Core Ultra 7 255U (12 núcleos/14 hilos, 32 GB) y la ronda de tiempo real se ejecutó en él solo en CPU; el ajuste de hilos OpenMP y la exclusión de EcoQoS (DEC-22, confirmada el 2026-10-20) siguen siendo CPU y no activan GPU ni NPU. No se ha comprobado el driver de la NPU ni que el runtime la enumere, y no se ha ejecutado ninguna ruta NPU/OpenVINO. La configuración del proveedor o del dispositivo, por sí sola, no demuestra ejecución NPU; driver, modelo exportado y evidencia de ejecución siguen pendientes. No se afirma aceleración sin esa evidencia.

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

**Resultado:** se comparan resultados observados, no una meta cuantitativa inexistente. No se inventan límites de latencia, precisión, memoria o aceleración. No se encontró una exportación oficial de Nemotron para OpenVINO/NPU; la exportación comunitaria revisada es solo una hipótesis de formas estáticas y no se ha probado. El soporte de formas dinámicas de NPU en OpenVINO está en vista previa y la validación documentada consultada corresponde a visión, no ASR. No se acepta ni recomienda migrar a esa ruta con la evidencia disponible. Si falta una muestra/referencia comparable, una medida acordada o soporte de hardware, esa parte del resultado se marca pendiente en vez de estimarse. Las mediciones CPU de las rondas de tiempo real y de latencia en el Core Ultra 7 255U (DEC-20 a DEC-22, DEC-24 y DEC-26) contrastan configuraciones con audio sintético, con batería o enchufado y carga variable; no son la comparación CPU/NPU de este escenario, que sigue pendiente.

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

**Resultado:** la ficha del candidato `nvidia/nemotron-3.5-asr-streaming-0.6b` declara `en-US`, `en-GB`, `es-ES` y `es-US`; DEC-15 lo selecciona para integrar el prototipo NeMo-Speech.cpp CPU. Esto permite probar la selección de idioma, pero no acepta el modelo para producción ni valida voz de reunión. `nemo-speech doctor` solo mostró CPU en el i5-13400F; en el Intel Core Ultra 7 255U (SKU identificado el 2026-10-20) el prototipo se ha ejecutado solo en CPU. La ruta NPU+OpenVINO es separada y sigue pendiente del driver de la NPU, su detección por el runtime, una exportación compatible y ejecución efectiva. Ollama y Whisper no se adoptan como motor de esta ruta evaluada.

### BDD-17 — El prototipo NeMo incremental corre localmente en CPU con las dos fuentes diferenciadas

**Requisitos:** RF-01, RF-02, RF-04, RNF-01, RNF-02, RNF-06, DEC-02, DEC-05, DEC-13, DEC-14, DEC-15, DEC-20, DEC-21, DEC-22, DEC-24, DEC-25, DEC-26, DEC-27.

**Estado:** NeMo-Speech.cpp v0.2.0 por C ABI en CPU está integrado en el prototipo; la suite completa reportada antes de la ronda de tiempo real, tras los cambios de estado del gate y el ajuste estéreo, es 40/40; tras la segunda ronda de latencia pasaba 70/70 en la copia de trabajo (sección 3.2), y tras DEC-27 pasa 77/77 (sección 3.3). El escenario sigue siendo criterio de aceptación y no se considera completo por las sondas parciales descritas abajo.

```gherkin
Dado que el usuario ha iniciado una sesión y ha elegido inglés→español o español→inglés
Y la ruta de prototipo usa NeMo-Speech.cpp v0.2.0 mediante su C ABI dentro del proceso
Y la salida elegida (DEC-27) y el micrófono seleccionado entregan audio como fuentes separadas
Cuando se envían bloques incrementales al modelo candidato Q8_0 `nvidia/nemotron-3.5-asr-streaming-0.6b`
Entonces el ASR se ejecuta localmente en CPU, sin GPU dedicada ni servidor
Y conserva la procedencia Teams o Micrófono desde cada bloque hasta su mensaje
Y no mezcla audio ni estado incremental de una fuente con el de la otra
Y usa como idioma de reconocimiento el origen que corresponde a la dirección elegida
Y no cambia silenciosamente el dispositivo de ejecución ni presenta etiquetas acústicas como identidad real de Teams
Y solo el texto confirmado recibe traducción definitiva según BDD-18, y la traducción provisional se marca como tal según BDD-27
```

**Estado observado y límite de aceptación:** la suite completa reportada tras el ajuste estéreo y los cambios del gate es 40/40 aprobadas. Incluye las verificaciones unitarias/UI con dobles descritas en BDD-11, que no validan entrada real de voz. El smoke local con DLL y modelo reales valida carga C ABI/CPU. El smoke sintético concurrente T-55 (`tools/nemo_streaming_smoke.py --paced`) alimentó TTS efímero en RAM cada 160 ms a los dos consumidores Babel de Teams y micrófono, con streams independientes del mismo reconocedor. En CPU sobre i5-13400F, en ambas direcciones EN→ES y ES→EN, cada fuente produjo dos mensajes finales traducidos; Teams usó etiqueta pseudónima y el micrófono el nombre local configurado. Esto verifica parcialmente el recorrido sintético de los dos consumidores, no captura WASAPI/Teams ni una llamada real. La UI inició offscreen con dos entradas WASAPI y dos direcciones, pero ese inicio no demuestra que esas capturas alimentaran el smoke.

**Histórico (process-loopback, hasta DEC-27):** la implementación observada de captura usa el PID raíz de Teams con `INCLUDE_TREE` y PCM16 estéreo a 44.1 kHz, de acuerdo con el sample oficial de Windows. Se observaron descendientes WebView2, pero no se verificó qué proceso tiene la sesión de audio ni se midió su peak meter. La repetición T-23 usó el PID 46308: dos probes de 8 s recibieron 797 paquetes cada uno. Con umbral de magnitud PCM 262 no hubo paquetes ni muestras sobre el umbral; con umbral 1, los 797/797 paquetes tuvieron muestras no nulas, con 161,329 muestras no nulas en total. En una medición adicional de 6 s en RAM, el RMS por paquete fue p50/p95/máximo 0.000015 y el pico PCM máximo fue 1, muy por debajo del gate RMS 0.008. No se confirmó habla durante esos intervalos; esta señal de nivel muy bajo no demuestra que process-loopback haya fallado ni acepta voz de Teams. El issue abierto [#414 de Windows-classic-samples](https://github.com/microsoft/Windows-classic-samples/issues/414) es un reporte individual no confirmado de Teams Desktop silenciado con process-loopback; no es un resultado de Babel ni una conclusión general sobre la API. No se guardó audio ni texto. T-23 no aceptó BDD-03, BDD-04 ni RF-03. Esa comparación del peak meter de sesión con process-loopback se hizo después en una llamada real y motivó DEC-27 (sección 3.3).

La sesión integrada real T-47, de 20 s, se ejecutó antes de los cambios de estado: se iniciaron el capturador de Teams y FDUCE; la UI indicó audio al recibir muestras no nulas y no hubo errores ni saturación, pero recibió 0 hipótesis y 0 mensajes finales. T-55 es evidencia sintética posterior y no permite inferir la causa del resultado T-47. No se ha validado una llamada de Teams con voz después de los cambios: la primera llamada real 1 a 1 con la salida completa (sección 3.4) produjo texto, impreciso en muchas palabras según el usuario, sin registro de equipo, dirección ni tiempos. BDD-17 no pasa ASR→MT con voz de llamada; los tests de BDD-11 solo verifican parcialmente los estados bajo/sobre el gate con audio sintético y dobles.

**Rondas de tiempo real y de latencia (2026-10-20):** en la copia de trabajo, un único hilo ASR atiende por turnos los streams de Teams y micrófono, que conservan stream, estado y cola propios (DEC-20); el contexto derecho RNNT es 1, con paso efectivo de 160 ms (DEC-21 revisada; sustituye el contexto 3, con paso de 320 ms, que la primera ronda había propuesto); el proceso ajusta los hilos OpenMP y se excluye de EcoQoS (DEC-22); el silencio de fin de frase es de 300 ms (DEC-24; antes, 800 ms), y la MT usa decodificación voraz con `intra_threads=2` (DEC-26). El usuario confirmó estas decisiones el 2026-10-20 de forma genérica («Haz lo que sea para poder bajar los tiempos»). Siguen en CPU, sin GPU, NPU ni servidor, y no cambian el gate 0.008 ni el downmix. Las mediciones de la primera ronda (contexto 3, con batería y carga variable) y las de la segunda (contexto 1, con el portátil enchufado) usan audio sintético, se tomaron en condiciones distintas y no son comparables directamente (SDD, sección 5); no son WER ni latencia extremo a extremo con voz real. Los E2E sin Teams de las secciones 3.1 y 3.2 recorrieron ASR→MT en ese portátil con captura process-loopback real de un proceso no Teams; no validan Teams, voz humana, el uso con batería ni la captura WASAPI del micrófono. El de la sección 3.3 recorrió la fuente remota con la captura de la salida completa y un harness de altavoz; tampoco es una llamada de Teams. BDD-25 cubre la procedencia con las dos fuentes hablando a la vez.

**Downmix estéreo observado (detalle provisional de implementación, no requisito nuevo):** los bloques multicanal se promedian a mono; si el RMS de esa mezcla es inferior al 25 % del RMS del canal más fuerte, el código conserva el canal más fuerte para evitar que una posible cancelación entre canales borre la señal. La suite incluye un caso sintético con canales opuestos y otro donde se conserva el promedio. Esto verifica esa transformación con datos sintéticos; no explica ni permite concluir la causa de la señal observada en Teams.

El gate RMS actual es 0.008: filtra chunks de baja energía antes de enviarlos al ASR y deja pasar los chunks que alcanzan el nivel; no detecta voz. Conserva el silencio posterior para endpointing y, con DEC-23, envía como pre-roll hasta 320 ms omitidos justo antes de abrirse (BDD-26). Es un detalle observado de implementación, no un umbral de aceptación ni evidencia de que se reconoció voz real. Las mediciones/smokes previos en i5-13400F con JFK y TTS sintéticos no son WER ni evaluación de voz de reunión. No se han validado NPU/OpenVINO (el Core Ultra 7 255U solo se ha medido en CPU), latencia extremo a extremo con voz real ni RF-05; la exclusión de otras aplicaciones queda aplazada (DEC-27) y la identidad real de Teams sigue bloqueada en BDD-06. La licencia y redistribución del modelo también siguen pendientes.

### BDD-18 — Las hipótesis ASR se actualizan sin duplicados y solo el texto confirmado recibe traducción definitiva

**Requisitos:** RF-04, RF-06, RF-07, RNF-01, RNF-06, DEC-05, DEC-15, DEC-19, DEC-25.

**Estado:** el prototipo actual ya integra NeMo; el criterio de parciales sin duplicados y de reservar la traducción definitiva al texto confirmado sigue sujeto a verificación observable en una sesión con voz. Desde DEC-25 el texto provisional también recibe una traducción provisional, marcada como tal (BDD-27); el título anterior, «solo se traduce texto confirmado», queda sustituido. No se afirma que las pruebas sintéticas representen una llamada real.

```gherkin
Dado que NeMo emite hipótesis parciales sucesivas para el mismo segmento y origen
Y el usuario ha elegido explícitamente una dirección inglés→español o español→inglés
Cuando una hipótesis parcial cambia y más tarde el ASR confirma el segmento
Entonces Babel actualiza la tarjeta provisional existente en lugar de añadir una tarjeta duplicada
Y conserva separados el texto provisional y el texto confirmado
Y no muestra como definitiva ninguna traducción de las hipótesis parciales; si llega una traducción provisional, sigue BDD-27
Y traduce el texto confirmado una vez a la lengua de destino elegida
Y el mensaje confirmado sustituye solo a la tarjeta provisional de su propia emisión (BDD-24)
Y conserva en el mensaje la procedencia del audio que originó el segmento
```

**Resultado:** “confirmado” significa resultado final/estable emitido por el ASR incremental, no una hipótesis que aún pueda cambiar. El smoke local Babel/MT con TTS efímero ahora alimenta los dos consumidores en paralelo y recorre ambas direcciones; cada fuente produjo dos finales traducidos en CPU. Es evidencia parcial sintética del recorrido final por origen, no de captura real, actualizaciones parciales de UI ni ausencia de duplicados durante una llamada. La sesión integrada real anterior de 20 s produjo 0 hipótesis y 0 finales; el smoke nuevo no explica ni sustituye ese resultado. La primera llamada real posterior, con la salida completa (sección 3.4), produjo texto impreciso según el usuario, pero no registró parciales, duplicados ni tiempos. BDD-18 sigue sin aceptación en voz de llamada; las hipótesis y traducciones siguen siendo efímeras conforme a RF-06/RF-07 y no se presume latencia ni precisión. Con DEC-19 la traducción se ejecuta fuera del hilo de reconocimiento y cada hipótesis comparte identificador de emisión con su mensaje final (BDD-24). En el E2E sin Teams de la primera ronda, con el endpointing de 800 ms ya sustituido, la traducción final apareció 1.4–1.5 s después del fin de la frase (histórico); en el E2E final de la segunda ronda, con 300 ms (DEC-24), la traducción definitiva apareció 0.69–0.94 s después del fin de la voz (sección 3.2). Son observaciones con voz sintética y en condiciones distintas, no umbrales.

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

**Requisitos:** RF-02, RF-03, RF-05, RF-06, RF-07, RF-08, RNF-01, RNF-06, DEC-02, DEC-03, DEC-16, DEC-27.

```gherkin
Dado que hay una llamada de prueba real de Teams con voces humanas alternadas
Y la captura de la salida elegida (DEC-27) entrega audio de esa llamada como origen remoto separado del micrófono, sin otra aplicación sonando en esa salida
Y la referencia de evaluación conserva en memoria los turnos conocidos sin usarla para nombrar los mensajes de Babel
Cuando el audio se procesa con Sortformer en CPU
Entonces el informe distingue los segmentos observados y los IDs acústicos pseudónimos de la referencia de turnos
Y Babel no muestra esos IDs como nombres reales ni como identidades de Teams
Y si no se demuestra que la entrada procede de voz real de Teams, la prueba se marca no ejecutada para este criterio
Y no se guardan audio, texto ni datos de sesión en disco
```

**Estado:** pendiente. No se ha validado Sortformer con voz real ni en una llamada de Teams. Este escenario no acepta el aislamiento, aplazado por DEC-27, ni la identidad RF-05: cualquier salida sigue siendo diarización acústica pseudónima y RF-05 permanece bloqueado.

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

**Requisitos/decisión relacionados:** RF-01, RF-02, RF-06, RF-07, RNF-02, RNF-06, DEC-17, DEC-23, DEC-27.

**Estado:** observabilidad provisional implementada; las pruebas unitarias y de UI offscreen pasan. No es aceptación de producto ni un requisito nuevo. El indicador reutiliza el RMS y la disposición calculados por chunk, sin cambiar el gate de 0.008. Con DEC-23 (confirmada en la segunda ronda), la disposición mostrada es la decidida al evaluar cada chunk, aunque después llegue al ASR como pre-roll. La integración/captura Windows real sigue pendiente.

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
Y no llama al ASR para ese chunk en ese momento
Y no lo describe como voz

Dado que se recibe un chunk de una fuente con RMS positivo menor que 0.008
Y no hay una emisión ASR activa para esa fuente
Cuando se actualiza su indicador
Entonces muestra el RMS del último chunk, señala que está bajo el gate y que se omitió
Y ese chunk no se envía al ASR en ese momento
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

Dado que una fuente sin emisión activa tiene chunks recientes mostrados como omitidos por el gate
Cuando llega un chunk que alcanza o supera 0.008 y Babel envía antes hasta 320 ms de esos chunks como pre-roll
Entonces los indicadores ya mostrados para esos chunks no se reescriben ni pasan a «enviado al ASR»
Y el indicador del chunk que abre el gate muestra su RMS y que se envía al ASR
Y no se muestra un historial de chunks ni se describe el pre-roll como voz

Dado que el ASR emite un resultado final sin texto y cierra la emisión activa de una fuente
Cuando llegan después chunks de esa fuente con RMS menor que 0.008
Entonces su indicador vuelve a mostrar que se omiten por el gate
Y no los presenta como envío para endpointing

Dado que Teams y el micrófono reciben chunks con RMS distintos
Cuando se actualiza el indicador de una fuente
Entonces solo cambia el indicador correspondiente a esa fuente
Y los estados y valores de Teams y micrófono no se cruzan

Dado que el usuario detiene la sesión o cierra Babel
Cuando se descartan los datos temporales de la sesión
Entonces ambos indicadores vuelven al estado sin chunk/inactivo
Y no queda guardado el valor RMS actual ni un historial en memoria persistente, logs o archivos
```

**Límites y trazabilidad TDD:** el valor representa el RMS del último chunk recibido por cada origen; la disposición mostrada es la que tomó el consumidor, no se infiere del RMS. Las tres pruebas T-56 pasan con audio sintético y dobles: omite RMS 0/0.004 antes de una emisión, envía exactamente 0.008 y envía RMS 0/0.004 durante una emisión activa para endpointing; la UI comprueba valores y decisiones separados, endpointing para RMS bajo enviado y reset al detener/cerrar. No se fija tiempo de actualización ni se altera el umbral. No valida captura real ni que haya voz; la inspección de disco/logs y la prueba con la captura real de la salida siguen pendientes. Con DEC-27, cuando la salida elegida no entrega datos durante 0.2 s o más, su relleno de silencio (BDD-32) llega como chunks de RMS 0: el indicador remoto deja de mostrar «sin chunk» poco después de iniciar aunque no suene nada, muestra esos chunks como omitidos por el gate o, durante una emisión, como enviados para endpointing, y no los distingue de un chunk capturado con RMS 0; queda como pregunta si debe distinguirlos. T-56 es anterior a DEC-23: TDD v0.15 traza la coherencia del indicador con el pre-roll y con el final sin texto en T-61, con cobertura parcial.

### BDD-23 — Los modelos locales se preparan y calientan al abrir Babel, antes de Play

**Requisitos:** RF-01, RF-06, RF-07, RNF-01, RNF-02, DEC-05, DEC-15, DEC-18, DEC-27.

**Estado:** DEC-18 está confirmada por el usuario el 2026-10-20 («Calentar el modelo al cargar la sesión, antes de pulsar Play»); hacerlo al abrir la aplicación es la concreción del coordinador. La implementación está en la copia de trabajo, sin confirmar en git; TDD v0.15 la traza en T-57.

```gherkin
Dado que el runtime NeMo, el modelo ASR y los modelos de traducción están disponibles localmente
Cuando el usuario abre Babel
Entonces Babel muestra «Preparando y calentando ASR y traducción locales…»
Y prepara en segundo plano el ASR en inglés y en español, la traducción en ambas direcciones y, si está disponible, el modelo de embeddings de voz
Y la ventana sigue respondiendo y permite elegir micrófono, salida de audio, dirección y nombre mientras tanto
Y el desplegable de dirección sigue sin valor predeterminado
Y no abre la captura de la salida elegida ni la del micrófono antes de que el usuario pulse Play
Y no envía audio, texto ni otros datos fuera del equipo
```

```gherkin
Dado que Babel está preparando los modelos locales y no hay una sesión activa
Cuando terminan la carga y el calentamiento
Entonces muestra «Modelos locales listos; pulsa Iniciar»
Y al pulsar Play la sesión no vuelve a cargar los modelos y pasa a iniciar la captura según BDD-01
```

```gherkin
Dado que Babel todavía está preparando los modelos locales
Cuando el usuario pulsa Play
Entonces la sesión activa muestra un estado de preparación de los modelos
Y no se presenta como captura activa, espera de voz ni reconocimiento
Y cuando los modelos quedan listos continúa sola hacia la espera/captura, sin volver a pulsar Play
Y si el usuario detiene la sesión antes, la sesión termina y descarta sus datos sin cancelar la preparación de los modelos para una sesión posterior
```

```gherkin
Dado que falta el runtime NeMo, el modelo ASR o algún modelo de traducción
Cuando Babel intenta preparar los modelos al abrirse
Entonces muestra «Falta runtime NeMo, modelo ASR o modelos de traducción; consulta el README»
Y si el usuario pulsa Play, la sesión no inicia la captura, muestra ese mismo motivo y queda detenida
Y no recurre a otro motor ni a un servicio remoto
```

```gherkin
Dado que la carga o el calentamiento de los modelos locales falla por otra causa
Cuando Babel termina el intento de preparación
Entonces muestra «No se pudieron cargar los modelos locales»
Y el mensaje no incluye rutas locales, audio, texto ni el detalle interno de la excepción
Y si el usuario pulsa Play, la sesión no inicia la captura, muestra un error de carga o de ASR local y queda detenida
Y no atribuye el fallo de carga a la fuente Teams ni al micrófono
```

```gherkin
Dado que los modelos locales están listos y una sesión activa contiene audio, mensajes, estado de los streams, colas, ventanas de audio, embeddings y etiquetas
Cuando el usuario detiene la sesión
Entonces Babel descarta los datos de esa sesión según BDD-07
Y mantiene cargados los modelos locales, que no contienen datos de sesión
Y una sesión posterior no vuelve a mostrar la carga de modelos
Y empieza sin mensajes, tarjetas provisionales, estado incremental, colas, ventanas de audio, embeddings ni etiquetas de la anterior, de modo que la primera agrupación remota vuelve a ser «Participante 1»
```

```gherkin
Dado que los modelos locales están cargados, con o sin sesión activa
Cuando el usuario cierra Babel
Entonces Babel detiene y descarta cualquier sesión activa según BDD-08
Y libera los modelos locales
Y la precarga y el calentamiento no han escrito audio, texto ni datos de sesión en disco, logs, temporales o telemetría
```

**Resultado:** el calentamiento usa ruido sintético y frases fijas internas, no datos de la persona usuaria, y precargar ambas direcciones no elige dirección (DEC-05). Los modelos ocupan memoria desde que se abre Babel aunque no haya sesión; la evidencia del 2026-10-20 muestra que la falta de RAM libre degrada mucho el RTF y el presupuesto de memoria sigue pendiente (DEC-08), así que el escenario no fija tiempo de preparación ni consumo; en una E2E de la segunda ronda, con el portátil enchufado, precarga y calentamiento tardaron 3.3 s (observación). En la copia de trabajo, tras Play un fallo de carga distinto de «faltan modelos» se muestra como «Error al cargar los modelos locales; sesión detenida», sin atribuirlo a una fuente, con una prueba de UI con dobles; queda resuelta la contradicción con el último paso del quinto escenario que registraba la v0.16.

### BDD-24 — La traducción y el etiquetado no frenan el reconocimiento ni borran la frase siguiente

**Requisitos:** RF-04, RF-06, RF-07, RF-08, RF-09, RNF-02, DEC-19, DEC-28.

**Estado:** DEC-19 está confirmada por el usuario el 2026-10-20 («Sacar la traducción y el etiquetado de voces del hilo de reconocimiento»). La capacidad de 32 frases pendientes y la espera del reconocimiento cuando esa cola se llena son concreción del coordinador, que el SDD v0.6 registra en DEC-19 como detalle de implementación; 32 no es un umbral. Con DEC-25, además de esa FIFO se conserva como máximo la última hipótesis provisional de cada fuente, y las frases confirmadas tienen prioridad (BDD-27). La implementación está en la copia de trabajo, sin confirmar en git; TDD v0.15 la traza en T-58 y T-59.

```gherkin
Dado que el ASR ha confirmado una frase de una fuente y su traducción o etiquetado sigue en curso
Cuando esa fuente continúa hablando
Entonces el reconocimiento de esa fuente sigue avanzando sin esperar a la traducción
Y la vista muestra y actualiza la tarjeta provisional de la frase siguiente
Y no presenta esa hipótesis como traducción definitiva
```

```gherkin
Dado que la tarjeta provisional visible de una fuente ya pertenece a la frase siguiente
Cuando llega el mensaje confirmado y traducido de la frase anterior
Entonces Babel añade ese mensaje con su original, su traducción y su procedencia
Y no retira la tarjeta provisional de la frase siguiente
Y el mensaje anterior queda antes que esa tarjeta provisional en el orden temporal de la conversación
Y no duplica mensajes ni tarjetas
Y cuando llega el mensaje de la frase siguiente, este sustituye solo a su propia tarjeta provisional
```

```gherkin
Dado que hay varias frases confirmadas de una misma fuente pendientes de traducción y etiquetado
Cuando el postproceso las completa
Entonces sus mensajes aparecen en el orden en que el ASR las confirmó
Y cada mensaje conserva su texto confirmado, su traducción y su procedencia
```

```gherkin
Dado que la cola de frases confirmadas pendientes de postproceso está llena, con 32 frases
Cuando el ASR confirma otra frase
Entonces Babel no descarta ninguna frase confirmada para hacer sitio
Y el reconocimiento espera a que haya hueco, de modo que el retraso pasa a las colas de audio
Y si una cola de audio se desborda, se aplica BDD-12 con su aviso visible de pérdida para esa fuente
Y el retraso previo a ese descarte se avisa según BDD-29
```

```gherkin
Dado que hay una traducción o un etiquetado en curso y otras frases confirmadas pendientes, aunque la cola de postproceso esté llena
Cuando el usuario detiene la sesión o cierra Babel
Entonces la sesión termina sin quedarse bloqueada
Y no aparece ningún mensaje de esa sesión después de detenerla
Y se descartan las frases pendientes y el audio de sus ventanas de etiquetado
Y nada de ello se escribe en disco, logs, temporales o telemetría
Y una sesión nueva empieza sin mensajes ni tarjetas de la anterior
```

```gherkin
Dado que una frase remota no tiene nombre de llamada 1 a 1 (DEC-28, BDD-35)
Y su etiquetado acústico falla o el modelo de embeddings no está disponible
Cuando termina su postproceso
Entonces el mensaje se muestra con «Voz sin clasificar» y procedencia Teams
Y el fallo no detiene la sesión ni frena el reconocimiento
Y la etiqueta no se presenta como nombre real de Teams
```

```gherkin
Dado que la traducción de una frase confirmada falla en el postproceso
Cuando Babel lo detecta
Entonces muestra un error comprensible que identifica la etapa de traducción y, cuando se conoce, el origen
Y no muestra una traducción inventada ni el texto de la excepción
Y la sesión se detiene y descarta sus datos, como antes de DEC-19
```

**Resultado:** sacar la traducción y el etiquetado del hilo ASR no cambia qué recibe traducción definitiva: solo el texto confirmado (BDD-18). Con DEC-25, el mismo hilo traduce además, en los huecos que dejan las frases confirmadas, la última hipótesis provisional de cada fuente (BDD-27). Las latencias observadas están en la sección 3 y no son umbrales (RNF-04). Con un único hilo ASR (DEC-20), la espera por la cola de postproceso llena frena el reconocimiento de ambas fuentes, y cada una avisaría su propia pérdida. Según la lectura del código de la copia de trabajo, el aviso de retraso se evalúa cada vez que el hilo ASR procesa un bloque, así que no se publica mientras el reconocimiento espera por la cola de postproceso llena; si la espera se prolonga hasta llenar una cola de audio, el primer aviso visible de esa fuente puede ser el de pérdida (BDD-12). En la copia de trabajo, el mensaje de la frase anterior ya se inserta por encima de la tarjeta provisional de la siguiente, como exige el segundo escenario, con una prueba de UI con dobles; queda resuelta la contradicción que registraba la v0.16. Siguen abiertos dos puntos: el error de traducción no muestra el origen, y cada fuente reutiliza una sola tarjeta provisional, de modo que, mientras se traduce la frase anterior, su texto provisional queda sustituido por el de la siguiente hasta que llega su mensaje. No está especificado si el texto confirmado pendiente de traducción debe seguir visible; queda como pregunta.

### BDD-25 — Dos fuentes que hablan a la vez producen mensajes de ambas con su procedencia

**Requisitos:** RF-02, RF-04, RF-09, RNF-02, DEC-05, DEC-15, DEC-20.

**Estado:** el resultado deriva de RF-02 y RF-04 y debe mantenerse aunque DEC-20 (un único hilo ASR por turnos, propuesta del coordinador que el usuario confirmó de forma genérica en la segunda ronda) se revierta o se sustituya. La implementación está en la copia de trabajo, sin confirmar en git; TDD v0.15 la traza en T-60.

```gherkin
Dado que hay una sesión activa en la dirección elegida
Y Teams y el micrófono entregan voz al mismo tiempo
Cuando Babel reconoce ambas fuentes
Entonces muestra mensajes de las dos fuentes, cada uno con su procedencia «Teams» o «Micrófono»
Y el texto, las hipótesis y el estado incremental de una fuente no aparecen en los mensajes ni en la tarjeta provisional de la otra
Y cada fuente mantiene su propia tarjeta provisional mientras habla
Y ambas usan el idioma de reconocimiento de la dirección elegida
```

```gherkin
Dado que una fuente acumula audio pendiente porque el reconocimiento no sigue su ritmo
Y la otra fuente también entrega voz
Cuando Babel atiende ambas fuentes
Entonces la otra fuente sigue produciendo hipótesis y mensajes
Y cualquier retraso o pérdida resultante se muestra por fuente según BDD-29 y BDD-12
```

**Resultado:** con DEC-20 ambas fuentes comparten el tiempo de cálculo, de modo que el retraso de una puede afectar a la otra. La medición de DEC-20 de la primera ronda en el Core Ultra 7 255U (contexto 3, con batería y audio sintético: RTF 0.80–0.83 en serie frente a 1.05–1.10 en paralelo) dejaba poco margen. En la segunda ronda, con contexto 1 y el portátil enchufado, dos voces sintéticas simultáneas funcionaron en vivo sin errores ni desbordamientos, según el registro del SDD v0.6, que no desglosa resultados por fuente; con batería, una medición anterior del contexto 1 con dos streams en serie dio RTF 1.22–1.38, de modo que dos voces solapadas durante mucho tiempo podrían acumular retraso (BDD-29) o pérdida (BDD-12). El smoke T-55 previo usaba un consumidor por fuente, y los E2E sin Teams de la sección 3 incluyeron ambas fuentes, pero su registro no detalla voz solapada ni resultados por fuente. Ninguna de estas observaciones usa voz humana ni Teams, así que este escenario no tiene todavía evidencia de extremo a extremo.

### BDD-26 — El pre-roll entrega al ASR el inicio de la frase sin duplicar audio

**Requisitos:** RF-01, RF-04, RF-06, RF-07, RNF-06, DEC-17, DEC-23.

**Estado:** DEC-23 nació como propuesta del coordinador y el usuario la confirmó el 2026-10-20 en la segunda ronda, de forma genérica («Haz lo que sea para poder bajar los tiempos»); no se ha medido con voz real y este escenario se revisará si la decisión cambia. El gate 0.008 no cambia. Con el endpointing de 300 ms (DEC-24) las emisiones se cierran antes, de modo que cada fragmento de una frase partida vuelve a abrir el gate con su propio pre-roll (BDD-28). La implementación está en la copia de trabajo, sin confirmar en git; TDD v0.15 la traza en T-61.

```gherkin
Dado que una fuente no tiene una emisión ASR activa
Y sus últimos chunks quedaron por debajo del gate 0.008 y se omitieron
Cuando llega un chunk que alcanza o supera el gate
Entonces Babel envía al ASR, justo antes de ese chunk, hasta 320 ms del audio omitido inmediatamente anterior de esa misma fuente
Y no envía dos veces audio que ya se hubiera enviado al ASR
Y no incluye audio anterior a una discontinuidad notificada por la captura
Y el indicador de DEC-17 conserva la disposición «omitido por gate» que ya mostró para esos chunks (BDD-22)
```

```gherkin
Dado que hay una emisión ASR activa en una fuente
Cuando el ASR emite un resultado final sin texto
Entonces Babel cierra esa emisión sin crear mensaje ni traducción
Y retira la tarjeta provisional de esa emisión si existía
Y los chunks siguientes por debajo del gate vuelven a omitirse hasta que el gate se abra de nuevo
```

```gherkin
Dado que hay audio de pre-roll retenido en memoria para una fuente
Cuando el usuario detiene la sesión o cierra Babel
Entonces ese audio se descarta con el resto de la sesión
Y no se escribe en disco, logs, temporales o telemetría
```

**Resultado:** el pre-roll busca no perder el inicio de las palabras; no se ha medido con voz real si lo consigue ni su efecto en la latencia. El primer texto provisional observado en los E2E sin Teams (0.8–1.6 s tras el inicio de la voz en la primera ronda; 0.75 s en el E2E final de la segunda, sección 3.2) no aísla el efecto del pre-roll. Que un chunk mostrado como omitido llegue después al ASR como pre-roll es coherente con DEC-17: el indicador describe la decisión tomada al evaluar el chunk.

### BDD-27 — La traducción provisional acompaña al texto provisional de su emisión y nunca se presenta como definitiva

**Requisitos:** RF-04, RF-06, RF-07, RNF-01, RNF-02, DEC-05, DEC-19, DEC-25.

**Estado:** DEC-25 está confirmada por el usuario el 2026-10-20: entre las opciones presentadas figuraba traducir el texto provisional mientras se habla, marcándolo como provisional, y respondió «Haz lo que sea para poder bajar los tiempos». La implementación está en la copia de trabajo, sin confirmar en git, con pruebas de sesión y de UI con dobles; TDD v0.16 la traza en T-65.

```gherkin
Dado que hay una sesión activa en la dirección elegida
Y una fuente tiene una emisión en curso cuyo texto provisional se muestra en la tarjeta provisional de esa fuente
Cuando todavía no ha llegado ninguna traducción provisional de esa emisión
Entonces la cabecera de la tarjeta indica su origen y «provisional»
Y debajo del texto provisional se muestra «Transcripción provisional; todavía no traducida»
Y la tarjeta no se presenta como mensaje confirmado
```

```gherkin
Dado que la tarjeta provisional de una fuente muestra el texto provisional de una emisión
Cuando llega la traducción provisional de esa misma emisión
Entonces se muestra debajo del texto provisional, en lugar de «Transcripción provisional; todavía no traducida»
Y la cabecera de la tarjeta sigue indicando «provisional» y su procedencia «Teams» o «Micrófono»
Y no se presenta como traducción definitiva ni como mensaje confirmado
```

```gherkin
Dado que la tarjeta provisional de una fuente ya muestra el texto de la emisión siguiente
Cuando llega tarde la traducción provisional de la emisión anterior
Entonces Babel la ignora
Y la tarjeta no muestra una traducción de otra emisión
```

```gherkin
Dado que la tarjeta provisional de una fuente muestra la traducción provisional de una emisión
Cuando empieza una emisión nueva de esa fuente en la misma tarjeta
Entonces la traducción provisional anterior desaparece
Y la tarjeta vuelve a mostrar «Transcripción provisional; todavía no traducida» hasta que llega la traducción provisional de la emisión nueva
```

```gherkin
Dado que la tarjeta provisional de una emisión muestra texto y traducción provisionales
Cuando el ASR confirma esa emisión y termina su postproceso
Entonces el mensaje confirmado sustituye a esa tarjeta con su texto confirmado y su traducción definitiva
Y la traducción provisional no se conserva ni vuelve a mostrarse
Y si la tarjeta visible ya pertenece a la emisión siguiente, el mensaje se añade sin retirarla, según BDD-24
```

```gherkin
Dado que hay frases confirmadas pendientes de traducción y texto provisional pendiente de traducir
Cuando el postproceso queda libre
Entonces traduce primero las frases confirmadas, en el orden en que el ASR las confirmó
Y después traduce, de cada fuente, solo la hipótesis provisional más reciente
Y las hipótesis intermedias sustituidas antes de traducirse no llegan a mostrar traducción provisional
```

```gherkin
Dado que el ASR ya ha confirmado una emisión
Cuando termina después la traducción provisional de esa emisión
Entonces Babel no la publica
Y no aparece ninguna traducción provisional de esa emisión después de su mensaje confirmado
```

```gherkin
Dado que falla la traducción de un texto provisional
Cuando Babel lo detecta
Entonces la sesión y el reconocimiento continúan
Y la tarjeta conserva lo que ya mostraba para esa emisión, sin una traducción inventada, un aviso de error ni el texto de la excepción
Y la frase se traduce de nuevo cuando el ASR la confirma
Y si falla la traducción de la frase confirmada, se aplica el último escenario de BDD-24: error visible y sesión detenida
```

```gherkin
Dado que hay texto provisional pendiente de traducir o traducciones provisionales visibles
Cuando el usuario detiene la sesión o cierra Babel
Entonces se descartan con el resto de la sesión
Y no aparece después ninguna traducción provisional de esa sesión
Y nada de ello se escribe en disco, logs, temporales o telemetría
```

**Resultado:** en el E2E final de la segunda ronda (sección 3.2), la traducción provisional apareció 0.77–0.78 s después del inicio de la voz, unos 20–30 ms después del texto provisional (0.75 s); son observaciones con voz sintética, no umbrales (RNF-04). La traducción provisional puede diferir de la definitiva y, como solo se traduce la hipótesis más reciente cuando el postproceso queda libre, puede corresponder a una hipótesis anterior de la misma emisión mientras el texto provisional ya ha cambiado; la marca «provisional» está en la cabecera y abarca toda la tarjeta. Añade trabajo de MT que compite por la CPU con el ASR, sin medir con batería ni con dos voces largas. Las pruebas con dobles de la copia de trabajo cubren la traducción provisional ligada a su emisión, la prioridad de lo confirmado, la conservación de solo la última hipótesis por fuente y su descarte al confirmarse, la tarjeta que ignora la traducción de otra emisión y vuelve a «todavía no traducida», y el fallo de la traducción provisional sin detener la sesión. El SDD v0.7 (DEC-25) ya registra, como la copia de trabajo y este escenario, que un fallo al traducir texto provisional no detiene la sesión.

### BDD-28 — Una pausa breve cierra la frase y una frase partida llega en varios mensajes sin perder palabras

**Requisitos:** RF-04, RF-08, RNF-04, RNF-06, DEC-11, DEC-23, DEC-24, DEC-28.

**Estado:** DEC-24 está confirmada por el usuario el 2026-10-20: entre las opciones presentadas figuraba bajar el silencio de fin de frase y respondió «Haz lo que sea para poder bajar los tiempos». El silencio que cierra una emisión pasa de 800 ms a 300 ms; no cambian el gate 0.008 ni el pre-roll (DEC-23). La implementación está en la copia de trabajo, sin confirmar en git y sin prueba automatizada propia; TDD v0.16 la traza en T-66.

```gherkin
Dado que hay una sesión activa y una fuente tiene una emisión en curso
Cuando quien habla hace una pausa del orden del silencio de fin de frase configurado, 300 ms
Entonces el ASR cierra la emisión sin esperar una pausa más larga
Y Babel sustituye la tarjeta provisional de esa emisión por el mensaje confirmado con su traducción definitiva
```

```gherkin
Dado que el ASR cierra una emisión antes de que quien habla termine la frase, por ejemplo en un titubeo
Cuando quien habla continúa la frase
Entonces la frase llega en varios mensajes consecutivos de la misma fuente, en orden
Y cada mensaje muestra su texto original y su propia traducción definitiva
Y, leídos en orden, los mensajes conservan todas las palabras dichas, sin perder ni duplicar ninguna
Y cada fragmento pasa por su propia emisión provisional antes de confirmarse (BDD-27)
```

```gherkin
Dado que un fragmento remoto confirmado tiene menos audio del que necesita el etiquetado acústico
Y no hay nombre de llamada 1 a 1 (DEC-28, BDD-35)
Cuando termina su postproceso
Entonces el mensaje se muestra con «Voz sin clasificar» y procedencia Teams (BDD-10)
Y la etiqueta no se presenta como nombre real de Teams
```

**Resultado:** en el barrido en vivo de la segunda ronda (sección 3.2: process-loopback de un proceso TTS, contexto 1 y portátil enchufado), una frase con titubeos de 250 y 450 ms recibió la traducción final 1.22–1.27 s después del fin de la voz con 800 ms y 0.67–0.73 s con 300 ms; ninguna configuración perdió palabras, y con 500 ms o menos la frase se partió en tres mensajes en los titubeos. En una E2E de la misma ronda, una frase inglesa sin pausa marcada también se partió en dos mensajes, así que la partición no depende solo de titubeos perceptibles. Costes: cada fragmento se traduce por separado, con posible pérdida de calidad de traducción, y «Voz sin clasificar» será más frecuente, porque el prototipo de etiquetado devuelve esa etiqueta con menos de 1.2 s de audio por emisión (valor actual de implementación, no umbral). Que no se pierdan palabras solo se ha observado con voz sintética; la partición, la calidad de la traducción de los fragmentos y la frecuencia de «Voz sin clasificar» deben validarse con voz humana y en una llamada real de Teams. No se fija umbral (RNF-04).

### BDD-29 — El retraso de una fuente se avisa antes de descartar audio y se retira al ponerse al día

**Requisitos:** RF-01, RF-02, RF-06, RF-07, RF-09, RNF-02, RNF-04, DEC-12, DEC-19, DEC-20.

**Estado:** concreta el cuarto escenario de BDD-11 y el último de BDD-12. Antes de este cambio, Babel no avisaba del retraso hasta descartar audio, un hueco de RF-09 que el SDD v0.6 señala en DEC-12, DEC-19 y DEC-20. El coordinador lo ha cerrado en la copia de trabajo, sin confirmar en git, con un aviso por fuente que aparece cuando el audio pendiente de esa fuente alcanza 1.5 s y se retira cuando baja a 0.5 s o menos; la diferencia entre ambos valores evita que el aviso parpadee. Son valores operativos del coordinador, no umbrales de aceptación ni de latencia (RNF-04, DEC-08); el SDD v0.7 los registra en DEC-25 y TDD v0.16 traza el escenario en T-68.

```gherkin
Dado que hay una sesión activa y el reconocimiento no sigue el ritmo de una fuente
Cuando el audio pendiente de esa fuente alcanza unos 1.5 s, sin llegar al límite de unos 10 s de su cola
Entonces la vista muestra «Teams va con retraso; procesando audio acumulado sin descartarlo» o «El micrófono va con retraso; procesando audio acumulado sin descartarlo», según la fuente
Y la sesión sigue activa y esa fuente sigue procesando en orden su audio pendiente, sin descartarlo
Y el aviso sigue visible mientras esa fuente siga con retraso, aunque lleguen hipótesis o mensajes nuevos
Y la vista no presenta como al día la transcripción ni la traducción
Y el aviso no incluye contenido de audio ni de mensajes y no se escribe en logs, temporales o telemetría
```

```gherkin
Dado que una fuente tiene visible el aviso de retraso
Cuando su audio pendiente baja a unos 0.5 s o menos
Entonces Babel retira el aviso de retraso de esa fuente
Y si ninguna fuente sigue con retraso ni está degradada por descarte, la vista muestra «Transcripción y traducción locales al día»
Y si la otra fuente sigue con retraso, la vista mantiene el aviso de esa otra fuente
Y si alguna fuente está degradada por descarte, la vista mantiene su aviso de pérdida según BDD-12
Y si la fuente vuelve a acumular unos 1.5 s, el aviso de retraso vuelve a mostrarse
```

```gherkin
Dado que el audio pendiente de una fuente sigue creciendo hasta el límite de su cola
Cuando Babel descarta audio antiguo de esa fuente
Entonces se aplica BDD-12: se muestra el aviso de pérdida y la fuente queda degradada durante el resto de la sesión
Y un aviso de retraso posterior, de esa fuente o de la otra, no oculta esa degradación
```

```gherkin
Dado que hay un aviso de retraso visible o una fuente con retraso
Cuando el usuario detiene la sesión o cierra Babel
Entonces el aviso y el estado de retraso se descartan con la sesión
Y una sesión nueva empieza sin aviso de retraso
```

**Resultado:** tres pruebas con dobles pasan en la copia de trabajo: una sesión con un ASR doble bloqueado acumula 1.92 s de audio de Teams, publica un único aviso de esa fuente y lo retira al ponerse al día; la vista offscreen muestra el aviso del micrófono y después «Transcripción y traducción locales al día», y, con las dos fuentes atrasadas, ni una hipótesis de Teams ni la recuperación del micrófono retiran el aviso de Teams. En el E2E final de la segunda ronda no hubo avisos de retraso, así que no se ha ejercitado con audio real. La copia de trabajo corrige las tres discrepancias que registraba la v0.17: la hipótesis o el mensaje siguientes ya no sustituyen el aviso, la vista recuerda qué fuentes van con retraso y el aviso de pérdida tiene prioridad sobre el de retraso, esto último sin prueba (TDD v0.16, T-68). Siguen abiertos, por lectura del código: con una sola línea de estado, si alguna fuente está degradada no se muestra el aviso de retraso de ninguna, y con las dos fuentes atrasadas solo se nombra la remota; el escenario no precisa estos casos y quedan como pregunta. El primer diagnóstico del gate remoto de la sesión (BDD-11) aún puede sustituir el aviso de retraso o la degradación del micrófono si llega después. Además, el retraso se evalúa al procesar cada bloque, por lo que no se avisa mientras el reconocimiento espera por la cola de postproceso llena (BDD-24), y solo mide el audio pendiente: «al día» no garantiza que no quede ninguna traducción en curso. No se fija ni se acepta latencia (RNF-04).

### BDD-30 — La fuente remota es la salida de audio elegida y la interfaz avisa de que capta todo lo que suena en ella

**Requisitos:** RF-01, RF-02, RF-03, RF-06, RF-07, RF-08, DEC-02, DEC-10, DEC-27, DEC-28.

**Estado:** DEC-27 está confirmada por el usuario el 2026-10-20 y aplaza la exclusión de otras aplicaciones; su concreción como la salida de un dispositivo elegido, con aviso visible, es del coordinador. La implementación está en la copia de trabajo, sin confirmar en git, con pruebas de UI con dobles; en la primera llamada real 1 a 1, la salida elegida recogió la voz del compañero del usuario (sección 3.4).

```gherkin
Dado que Windows tiene una salida de audio predeterminada
Cuando el usuario abre Babel
Entonces el selector de la salida a capturar ofrece las salidas WASAPI disponibles y tiene preseleccionada la predeterminada de Windows
Y junto al selector se lee siempre «Capta todo lo que suena en esa salida, no solo Teams»
Y el usuario puede elegir otra salida antes de iniciar
```

```gherkin
Dado que el usuario ha elegido micrófono, dirección, nombre y una salida de audio
Cuando pulsa Iniciar
Entonces la sesión capta como fuente remota todo lo que suena en la salida elegida y el micrófono como fuente separada
Y la espera muestra «Iniciando micrófono y captura de la salida de audio…»
Y cuando empieza la captura de la salida, el estado de la fuente remota muestra «Teams: captura de la salida activa (todas las aplicaciones)»
Y Babel no cambia por su cuenta a otra salida ni a la captura por proceso de Teams
```

```gherkin
Dado que el usuario ha elegido micrófono, dirección y nombre
Y no hay ninguna salida elegida, por ejemplo porque Windows no tiene una predeterminada, no se pudieron enumerar las salidas o la elegida desapareció al actualizar (BDD-31)
Cuando pulsa Iniciar
Entonces Babel no inicia la sesión ni abre ninguna captura
Y muestra «Elige la salida de audio a capturar»
Y no elige otra salida por su cuenta ni recurre a la captura por proceso de Teams
```

```gherkin
Dado que hay una sesión activa capturando la salida elegida
Y otra aplicación reproduce voz o sonido por esa salida a la vez que la llamada
Cuando Babel procesa la fuente remota
Entonces ese sonido entra en la fuente remota y puede transcribirse, traducirse y mezclarse con la voz de la llamada en los mismos mensajes
Y esos mensajes reciben la misma atribución que cualquier voz remota: «Participante N» o «Voz sin clasificar», sin presentarse como participantes reales de Teams, o, en una llamada 1 a 1 con nombre, el nombre de la otra persona aunque no sea su voz (DEC-28, BDD-35)
Y la interfaz sigue indicando que se capta todo lo que suena en esa salida, no solo Teams
Y ese audio y su texto se tratan como el resto de la sesión: solo en memoria, descartados al detener o cerrar y sin escribirse en disco, logs, temporales ni telemetría
```

**Resultado:** las pruebas de UI con dobles comprueban que la salida predeterminada se preselecciona y se pasa a la sesión, que el detalle de la sesión indica que no se capta solo Teams y que Iniciar sin salida no crea la sesión y lo indica. Además del texto junto al selector, avisan de la captura completa la tarjeta inicial («Babel capta todo lo que suena en la salida elegida, no solo Teams: evita reproducir otros sonidos durante la llamada.»), el detalle al iniciar («Se capta todo lo que suena en la salida elegida, no solo Teams.»), los diagnósticos del gate (BDD-11) y el nombre accesible del selector («Salida de audio a capturar; incluye todas las aplicaciones»). El selector no tiene una etiqueta visible propia: su primera opción es «Selecciona la salida de audio a capturar…». Iniciar comprueba antes micrófono, dirección y nombre, así que «Elige la salida de audio a capturar» solo aparece cuando eso es válido. En el E2E de la sección 3.3, la voz de otro programa se mezcló en la transcripción, coste aceptado por DEC-27. Contradicción abierta: la vista sigue rotulando «Teams» la fuente remota en mensajes, tarjetas provisionales («Audio de Teams»), indicadores, estados y errores, aunque RF-03 pide no afirmar que contenga solo Teams; el aviso permanente lo matiza, pero cambiar el rótulo está por decidir (SDD, DEC-27, pendiente 5). Durante una sesión, la vista deshabilita el selector de salida, el de micrófono y «Actualizar dispositivos», y los vuelve a habilitar al detenerse (`test_default_output_is_preselected_and_passed_to_the_session` lo comprueba para el selector de salida y el botón), así que la interfaz no puede mostrar una salida distinta de la que se capta; la v0.18 los suponía habilitados. El SDD no especifica este bloqueo: queda como pregunta confirmarlo. La primera llamada real 1 a 1 con esta ruta recogió la voz remota, sin validar precisión, latencia ni el micrófono físico (sección 3.4). Desde DEC-28, el texto inicial de la tarjeta empieza explicando de dónde salen los nombres y termina con la frase citada.

### BDD-31 — «Actualizar dispositivos» recarga salidas y micrófonos y conserva la selección si sigue existiendo

**Requisitos:** RF-01, RF-02, RF-03, DEC-27.

**Estado:** parte de la concreción de DEC-27 por el coordinador, porque la salida Hands-Free de un auricular Bluetooth solo existe durante la llamada. La implementación está en la copia de trabajo, sin confirmar en git, con una prueba de UI con dobles.

```gherkin
Dado que el usuario eligió una salida y un micrófono
Y después cambian los dispositivos de Windows, por ejemplo porque un auricular Bluetooth expone su salida Hands-Free al empezar la llamada
Cuando pulsa «Actualizar dispositivos»
Entonces Babel vuelve a cargar las listas de salidas y de micrófonos
Y las salidas nuevas, como la Hands-Free, aparecen en el selector de salida
Y la salida y el micrófono elegidos siguen seleccionados si siguen existiendo
```

```gherkin
Dado que el usuario eligió una salida y un micrófono
Y uno de ellos ya no existe
Cuando pulsa «Actualizar dispositivos»
Entonces ese selector vuelve a su primera opción, «Selecciona la salida de audio a capturar…» o «Selecciona micrófono WASAPI…», sin nada elegido
Y Babel no elige por su cuenta otro dispositivo, tampoco la salida predeterminada
Y Iniciar no arranca hasta que el usuario elija uno (BDD-30)
```

```gherkin
Dado que Babel no puede enumerar las salidas de audio
Cuando el usuario pulsa «Actualizar dispositivos»
Entonces muestra «No se pudieron enumerar las salidas de audio»
Y el selector de salida queda sin salidas que elegir, de modo que Iniciar no arranca (BDD-30)
```

**Resultado:** `test_refresh_lists_devices_that_appear_during_a_call_and_keeps_the_selection` comprueba con dobles que aparece una salida Hands-Free nueva y que se conservan la salida y el micrófono elegidos. Los otros dos escenarios se comprobaron solo en una ejecución offscreen efímera durante esta revisión, sin prueba en la suite. La selección se conserva por el nombre del dispositivo. Al abrir Babel, si no se pueden enumerar las salidas, el mismo aviso aparece, pero el estado de preparación de los modelos (BDD-23) lo sustituye en el primer refresco de la vista; el usuario solo lo vuelve a ver tras «Actualizar dispositivos», y al intentar iniciar recibe «Elige la salida de audio a capturar». Pendientes: qué salida usa Teams con un auricular Bluetooth en Hands-Free y qué debe percibir el usuario si la salida elegida deja de recibir la llamada; si Teams reproduce por otra salida, la elegida no la capta y la interfaz no lo avisa, comportamiento no especificado (SDD, DEC-27, pendiente 2). Durante una sesión, «Actualizar dispositivos» está deshabilitado (BDD-30), así que pasar a la salida Hands-Free con la llamada en curso exige detener la sesión.

### BDD-32 — Cuando la salida elegida deja de sonar, el relleno de silencio permite cerrar la última frase

**Requisitos:** RF-01, RF-02, RF-04, RNF-04, DEC-17, DEC-24, DEC-27.

**Estado:** concreción del coordinador dentro de DEC-27, registrada en el SDD v0.7: WASAPI loopback no entrega datos mientras no suena nada en la salida, y sin relleno el ASR no recibiría el silencio que cierra la frase (DEC-24). 0.2 s es un valor operativo, no un umbral (RNF-04), y el relleno no es audio capturado. La implementación está en la copia de trabajo, sin confirmar en git.

```gherkin
Dado que hay una sesión activa y la fuente remota tiene una emisión en curso
Cuando la salida elegida deja de entregar audio durante 0.2 s o más, porque no suena nada
Entonces Babel rellena el hueco de la fuente remota con silencio de la misma duración
Y el ASR recibe ese silencio como continuación de la emisión, de modo que el silencio de fin de frase (DEC-24) puede cerrarla
Y la última frase se confirma y se traduce sin esperar a que vuelva a sonar algo en esa salida (BDD-28)
```

```gherkin
Dado que la fuente remota no tiene una emisión en curso
Cuando la salida elegida deja de entregar audio durante 0.2 s o más
Entonces el relleno se omite por el gate como cualquier chunk de RMS 0 (BDD-22)
Y no activa el diagnóstico de muestras bajo el gate, que exige muestras no nulas (BDD-11)
Y no se presenta como voz ni produce texto
```

**Resultado:** `test_idle_device_is_filled_with_silence_so_the_last_sentence_can_close` comprueba con un dispositivo doble inactivo que el adaptador entrega solo bloques de silencio que cubren más de 0.2 s. El envío al ASR de chunks bajo el gate durante una emisión activa (T-56) y la omisión de un bloque de silencio antes de la voz (`test_silence_before_speech_is_not_sent_to_asr`) tienen pruebas propias, pero ninguna recorre relleno → cierre de frase → mensaje confirmado, y el E2E de la sección 3.3 no aisló su efecto. El relleno cuenta como audio pendiente de la fuente, igual que el capturado, y hace que el indicador remoto deje de mostrar «sin chunk» poco después de iniciar aunque no suene nada (BDD-22). Si Teams reproduce la llamada por otra salida (BDD-31), la elegida puede entregar solo relleno y la sesión sigue esperando sin aviso.

### BDD-33 — Un fallo de la captura de la salida se informa con su etapa y detiene la sesión

**Requisitos:** RF-01, RF-03, RF-06, RF-07, RNF-02, DEC-27.

**Estado:** sustituye a BDD-04 en la ruta vigente. La implementación está en la copia de trabajo, sin confirmar en git; la vista comparte con process-loopback el evento de error y el mapeo de etapas.

```gherkin
Dado que el usuario pulsó Iniciar con una salida elegida
Cuando Babel no encuentra la captura de esa salida o no puede abrirla
Entonces el estado de la fuente remota muestra «Teams: error al capturar la salida de audio» y el detalle «No se pudo captar el audio de salida. Revisa que el dispositivo elegido siga conectado.»
Y la sesión se detiene, también la captura del micrófono, y descarta sus datos según BDD-07
Y el mensaje final nombra la etapa: «No se pudo encontrar la captura de la salida de audio para Teams; sesión detenida. Revisa la salida de audio elegida.» o «No se pudo abrir la captura de la salida de audio para Teams; sesión detenida. Revisa la salida de audio elegida.»
Y al quedar detenida, el estado de la fuente remota pasa a «Teams: sesión detenida»
Y Babel no cambia a otra salida ni a la captura por proceso de Teams
Y no presenta la sesión como si siguiera capturando
Y el mensaje no incluye audio, texto, rutas locales ni el texto de la excepción
```

```gherkin
Dado que la captura de la salida ya había empezado
Cuando falla la lectura del audio de esa salida
Entonces Babel muestra el error con la etapa de lectura y «Revisa la salida de audio elegida.»
Y detiene la sesión y descarta sus datos según BDD-07, sin cambiar de modo de captura
```

**Resultado:** las etapas de encontrar y abrir se comprobaron solo en una ejecución offscreen efímera de la vista durante esta revisión. En la suite, `test_teams_capture_failure_shows_safe_stage_and_hresult` cubre el mapeo con la etapa de lectura de process-loopback y su HRESULT; no hay prueba de que el adaptador de la salida informe sus etapas ni de que la sesión no cambie de modo, aunque el código no tiene esa alternativa. La captura de la salida no aporta código de error. La etapa de lectura usa el texto compartido con process-loopback, «No se pudo leer audio capturado de Teams; sesión detenida. Revisa la salida de audio elegida.». No se ha comprobado si desconectar un dispositivo real produce este error o deja la salida en silencio (BDD-32), ni qué ocurre al pasar el auricular a Hands-Free (BDD-31).

### BDD-34 — Iniciar abre a la vez el micrófono y la salida sin que Babel se cierre

**Requisitos:** RF-01, RF-02, RNF-02, DEC-27.

**Estado:** corrección del coordinador del 2026-10-20: al pulsar Iniciar, la captura del micrófono y la de la salida inicializaban PortAudio a la vez y el proceso se cerraba (0xC0000005). Ahora la inicialización, la apertura, el cierre y la enumeración de dispositivos se serializan con un candado compartido. La implementación está en la copia de trabajo, sin confirmar en git.

```gherkin
Dado que el usuario ha elegido micrófono, dirección, nombre y salida
Cuando pulsa Iniciar y Babel abre a la vez la captura del micrófono y la de la salida
Entonces Babel no se cierra inesperadamente
Y la sesión llega a la espera o captura con ambas fuentes (BDD-01, BDD-30)
Y si una captura no puede abrirse, se informa como error de esa fuente, sin cerrar la aplicación (BDD-33)
```

```gherkin
Dado que hay una sesión iniciándose o activa
Cuando el usuario pulsa «Actualizar dispositivos»
Entonces Babel recarga las listas sin cerrarse inesperadamente
Y la captura en curso continúa
```

**Resultado:** `test_microphone_and_output_never_initialize_portaudio_at_the_same_time` (`PortAudioSerializationTests`) comprueba con un PyAudio doble y lento que las dos capturas nunca inicializan PortAudio a la vez; el coordinador informa de tres sesiones reales sin cierre inesperado tras la corrección, que no validan una llamada de Teams. Según la lectura del código, «Actualizar dispositivos» usa el mismo candado; como la vista lo deshabilita durante la sesión (BDD-30), el segundo escenario no es alcanzable desde la interfaz y se conserva por si se vuelve a habilitar.

### BDD-35 — En una llamada 1 a 1, los mensajes remotos llevan el nombre leído del título de la ventana de Teams

**Requisitos:** RF-05 (cobertura parcial en 1 a 1), RF-06, RF-07, RF-08, DEC-03, DEC-10, DEC-27, DEC-28.

**Estado:** DEC-28 está confirmada por el usuario el 2026-10-20 como solución provisional («de momento»), tras la advertencia del coordinador sobre sus límites. Las reglas para reconocer el título de la ventana de llamada son concreción del coordinador, registrada en el SDD v0.8. La implementación está en la copia de trabajo, sin confirmar en git, con pruebas con dobles; no consta una llamada 1 a 1 completa con Babel que muestre el nombre en los mensajes remotos. Este escenario no satisface RF-05 ni desbloquea BDD-06.

```gherkin
Dado que hay una sesión activa
Y Teams tiene una sola ventana visible de llamada 1 a 1, titulada «Lucía Martín Ruiz | Ejemplo Consultores SL | usuario.prueba@example.com | Microsoft Teams»
Cuando Babel confirma un mensaje de la fuente remota
Entonces el mensaje muestra «Lucía Martín Ruiz» como autor y «Teams» como origen
Y Babel no ejecuta el etiquetado acústico de ese mensaje ni muestra «Participante N» o «Voz sin clasificar»
Y los mensajes de «Lucía Martín Ruiz» conservan el mismo color durante la sesión
Y, si la fuente remota no está degradada por descarte (BDD-12), el estado de Teams muestra «Teams: llamada 1 a 1 con Lucía Martín Ruiz (título de la ventana de Teams); transcripción activa», de modo que la procedencia del nombre sigue visible tras los mensajes
Y ese nombre no marca RF-05 como satisfecho
```

```gherkin
Dado que hay una sesión activa con la ventana de llamada 1 a 1 del escenario anterior
Cuando Babel lee ese nombre al procesar texto remoto, provisional o confirmado
Entonces el estado de Teams anuncia «Teams: llamada 1 a 1 con Lucía Martín Ruiz (título de la ventana de Teams)», aunque todavía no haya mensajes remotos confirmados
Y las tarjetas provisionales remotas que se abren desde entonces indican en su cabecera «Lucía Martín Ruiz», el origen «Teams» y «provisional»
Y usan el mismo color que los mensajes confirmados de «Lucía Martín Ruiz»
```

```gherkin
Dado que hay una sesión activa
Y ninguna ventana visible de Teams tiene un título de llamada 1 a 1, porque cada título es de una sección de Teams, como «Chat | Lucía Martín Ruiz | Ejemplo Consultores SL | usuario.prueba@example.com | Microsoft Teams» o «Calendario | Ejemplo Consultores SL | usuario.prueba@example.com | Microsoft Teams», lleva en el primer tramo la marca de la propia persona («(Usted)», «(You)» o «(Tú)»), comas o «@», no lleva un email en un tramo intermedio o tiene menos de cuatro tramos, como «Reunión semanal | Microsoft Teams»
Cuando Babel confirma un mensaje remoto
Entonces no toma ningún tramo de esos títulos como nombre
Y el mensaje recibe el etiquetado acústico de BDD-10: «Participante N» o «Voz sin clasificar»
Y la interfaz no anuncia una llamada 1 a 1
```

```gherkin
Dado que hay una sesión activa
Y hay dos ventanas visibles de llamada 1 a 1 cuyos títulos dan nombres distintos, como «Lucía Martín Ruiz» y «Persona B»
Cuando Babel confirma un mensaje remoto
Entonces no usa ninguno de los dos nombres, porque el resultado es ambiguo
Y el mensaje recibe el etiquetado acústico de BDD-10
Y si las dos ventanas dan el mismo nombre, el mensaje lleva ese nombre
```

```gherkin
Dado que hay una sesión activa
Y la ventana de llamada 1 a 1 se titula «Lucía Martín Ruiz (Externo) | Ejemplo Consultores SL | usuario.prueba@example.com | Microsoft Teams»
Cuando Babel confirma un mensaje remoto
Entonces el mensaje muestra «Lucía Martín Ruiz», sin la marca «(Externo)»
Y lo mismo ocurre con las marcas finales «(Invitado)», «(External)» y «(Guest)»
```

```gherkin
Dado que hay una sesión activa cuyos mensajes remotos llevan «Lucía Martín Ruiz»
Cuando la ventana de llamada 1 a 1 se cierra o su título deja de reconocerse
Entonces, desde la siguiente lectura de los títulos, los mensajes remotos vuelven al etiquetado acústico de BDD-10
Y el estado de Teams muestra «Teams: sin llamada 1 a 1 detectada; etiquetas acústicas experimentales»
Y los mensajes ya mostrados conservan el nombre con el que se publicaron
Y si después aparece otra llamada 1 a 1, los mensajes siguientes llevan el nombre nuevo y el estado lo anuncia
Y Babel relee los títulos al procesar texto remoto, como mucho cada 2 s (valor operativo, no umbral), así que un cambio puede tardar ese tiempo en reflejarse
```

```gherkin
Dado que hay una sesión activa
Cuando falla la lectura de los procesos o de las ventanas de Teams
Entonces Babel actúa como si no hubiera nombre de llamada y los mensajes remotos siguen BDD-10
Y la sesión sigue activa
```

```gherkin
Dado que hay una sesión activa con nombre de llamada 1 a 1 «Lucía Martín Ruiz»
Y por la salida capturada suena una voz o un sonido que no es de esa persona, por ejemplo de otra aplicación (DEC-27)
Cuando Babel confirma un mensaje remoto con ese sonido
Entonces el mensaje lleva igualmente «Lucía Martín Ruiz», porque Babel no correlaciona cada turno con quien habla
Y la interfaz sigue indicando que se capta todo lo que suena en la salida elegida, no solo Teams (BDD-30)
```

```gherkin
Dado que hay una sesión activa durante una reunión de grupo de Teams
Cuando Babel confirma un mensaje remoto
Entonces no toma el asunto de la reunión ni otro texto de la ventana como nombre de una persona
Y los mensajes remotos reciben el etiquetado acústico de BDD-10
```

```gherkin
Dado que una sesión activa muestra mensajes con el nombre de llamada 1 a 1
Cuando el usuario detiene la sesión o cierra Babel
Entonces el nombre leído del título se descarta con el resto de la sesión (BDD-07, BDD-08) y el estado de Teams deja de mostrarlo
Y una sesión nueva vuelve a leer los títulos sin reutilizar el nombre anterior
Y ni los títulos de las ventanas ni el nombre se escriben en disco, logs, temporales o telemetría
```

**Resultado:** cobertura parcial y provisional de RF-05, limitada a llamadas 1 a 1; BDD-06 sigue **BLOCKED** para reuniones de grupo y para la atribución por turno. Babel lee solo los títulos de las ventanas visibles de nivel superior de los procesos `ms-teams.exe` y `teams.exe`, con la API pública de Win32, sin leer el interior de Teams, sus archivos ni APIs privadas ni usar automatización visual (DEC-28). El nombre es el texto que Teams muestra en su ventana, no una identidad obtenida por una vía de Teams, y se consulta al publicar texto remoto, no en el instante en que se habló. Pruebas con dobles, en la suite 90/90 según el coordinador: `CallParticipantTitleTests` cubre la ventana de llamada frente a las secciones «Chat» y «Calendario», la lista con comas, el título corto, la marca «(Usted)», el título sin email, dos ventanas con nombres distintos o iguales, la marca «(Externo)», la relectura como máximo cada 2 s y el error de lectura; `RemoteParticipantNameTests`, el mensaje remoto con nombre sin llamar al etiquetado y, sin ventana de llamada, el fallback acústico sin anunciar llamada, y `test_call_participant_names_the_remote_provisional_card_and_status`, la cabecera de la tarjeta provisional, el estado que conserva «título de la ventana de Teams» tras el mensaje y el descarte del nombre al detener. No hay prueba de un nombre que desaparece o cambia durante la sesión, de las marcas «(Invitado)», «(External)», «(Guest)», «(You)» y «(Tú)», de un primer tramo con «@» ni de títulos reales de Teams.

**Discrepancias por lectura del código:** (a) Babel lee el nombre después de traducir la primera hipótesis remota, cuando la tarjeta provisional de esa emisión ya existe, y su cabecera no se actualiza: la primera tarjeta provisional remota de la sesión, y la que está abierta cuando cambia el nombre, muestran «Audio de Teams» o el nombre anterior, con otro color, hasta que llega su mensaje. La prueba de UI publica el nombre antes de la hipótesis y no cubre ese orden. DEC-28 dice que, con nombre, la tarjeta provisional remota lo lleva; queda como pregunta si debe renombrarse en cuanto se lee el nombre. (b) El diagnóstico del gate remoto, que se publica una vez por sesión (BDD-11), sustituye el estado «llamada 1 a 1 con…» si llega después del nombre, hasta el siguiente mensaje remoto. (c) Con la fuente remota degradada por descarte, los mensajes no restauran la procedencia en el estado, pero un cambio de nombre sustituye el título de degradación del estado de Teams, aunque el detalle y la línea de estado mantienen el aviso de pérdida (BDD-12). (d) Sin nombre, el estado indica las etiquetas acústicas al iniciar la sesión o al perder el nombre, pero el siguiente mensaje remoto lo sustituye por «Teams: transcripción y traducción locales activas»; queda como pregunta si debe seguir visible, como la procedencia del nombre.

**Límites y pendientes (SDD, DEC-28):** (1) el reconocimiento es una lista de exclusión, no una marca de llamada: por lectura del código, el asunto de una reunión sin comas, una sección o aplicación no listada o una sección con Teams en otro idioma, en un título de cuatro tramos o más con un email en un tramo intermedio, se tomarían como nombre de persona. No se ha comprobado qué títulos usa Teams en esos casos, así que el escenario de reunión de grupo está **pendiente de validar**, igual que el texto inicial de la vista, que afirma que en reuniones de grupo se usan etiquetas acústicas; (2) el nombre se consulta al publicar cada texto remoto y se reutiliza hasta 2 s, de modo que al colgar o cambiar de llamada la última frase puede quedar con el nombre o la etiqueta del estado siguiente; (3) con la salida completa (DEC-27), cualquier sonido de esa salida, incluidos el de otras aplicaciones y los avisos del propio Teams, se atribuye a esa persona, coste aceptado por el usuario; (4) falta una llamada 1 a 1 completa con Babel que muestre el nombre en los mensajes remotos, y probar dos llamadas a la vez, una reunión de grupo y Teams en otro idioma; (5) el formato observado, con organización y email, es propio de una cuenta de trabajo o escuela: confirmar la cuenta y el tenant de las pruebas. RF-05 sigue bloqueado para reuniones de grupo y para la atribución por turno.

### BDD-36 — El nombre del micrófono se rellena con el de la cuenta de Windows y sigue siendo editable

**Requisitos:** RF-06, RF-07, RF-08, DEC-10, DEC-28.

**Estado:** concreción del coordinador, registrada en DEC-28 del SDD v0.8, de la segunda frase de la decisión del usuario: «Lo ideal sería no tener que indicar yo en la interfaz mi nombre y que lo pillemos de algún lado como vamos a hacer con la otra persona de la llamada». La implementación está en la copia de trabajo, sin confirmar en git, con pruebas de UI con dobles. Según el coordinador, en su equipo se obtuvo el nombre completo de su cuenta de Windows.

```gherkin
Dado que la cuenta de Windows con la que se ha iniciado sesión tiene un nombre visible
Cuando el usuario abre Babel
Entonces el campo del nombre del micrófono aparece relleno con ese nombre
Y el usuario puede corregirlo antes de iniciar
Y al iniciar, los mensajes y la tarjeta provisional del micrófono llevan el nombre que tenga el campo, con origen «Micrófono»
Y la interfaz no presenta ese nombre como un nombre obtenido de Teams
```

```gherkin
Dado que la cuenta de Windows no aporta un nombre visible
Cuando el usuario abre Babel
Entonces Babel rellena el campo con el nombre de usuario de Office, si existe
Y, si tampoco existe, con la parte local del nombre principal (UPN) de la cuenta convertida en palabras: «usuario.prueba@example.com» da «Usuario Prueba»
Y si la lectura de una fuente falla, pasa a la siguiente
Y si ninguna aporta un nombre, el campo queda vacío y editable
```

```gherkin
Dado que el campo del nombre del micrófono está vacío o solo contiene espacios
Y el usuario ha elegido micrófono y dirección de traducción
Cuando pulsa Iniciar
Entonces Babel no inicia la sesión ni abre ninguna captura
Y muestra «Escribe tu nombre para etiquetar el micrófono»
```

```gherkin
Dado que el usuario corrigió a mano el nombre del campo y lo usó en una sesión
Cuando la sesión se detiene, porque el usuario la detiene o por un error
Entonces el nombre usado en la sesión se descarta con el resto de sus datos (BDD-07)
Y el campo vuelve a rellenarse leyendo de nuevo la cuenta de Windows, con los mismos respaldos
Y el nombre corregido a mano no pasa a la sesión siguiente
Y ni el nombre de la cuenta ni el corregido se escriben en disco, logs, temporales o telemetría
```

**Resultado:** el nombre procede de la cuenta de Windows (`GetUserNameEx` con `NameDisplay`), del nombre de usuario de Office o, en último término, del nombre principal (UPN) de la cuenta; Babel solo lo lee, en memoria, y no lo guarda. No es un nombre de Teams ni se toma del título de la ventana de llamada, aunque ese título lleve el email de la propia persona. `test_local_name_is_prefilled_from_windows_and_restored_after_stopping` comprueba con un nombre doble que el campo se rellena al abrir, que la sesión lo recibe y que vuelve a rellenarse tras detener; `test_start_requires_a_session_only_local_name`, que con el campo vacío Iniciar no crea la sesión y muestra el aviso, y `LocalNameTests`, la conversión de un email en palabras. No hay prueba de la cadena de respaldos (cuenta, Office, UPN), del nombre corregido a mano que no pasa a la sesión siguiente ni del relleno tras una parada por error. Por lectura del código, el campo queda bloqueado durante la sesión, y la conversión del email pone en mayúscula la inicial de cada palabra, omite las que solo tienen dígitos y no recupera tildes. Solo consta la comprobación del coordinador en su equipo; no se ha validado en otros equipos ni con cuentas locales o personales.

### BDD-37 — El diagnóstico efímero de señal precede a atribuir imprecisión al ASR

**Requisitos:** RF-01, RF-06, RF-07, RNF-01, RNF-04, DEC-29.

```gherkin
Dado que se va a evaluar o ajustar ASR sobre el baseline local
Cuando se ejecuta explícitamente el diagnóstico opt-in de señal
Entonces el resultado agregado informa RMS, pico y clipping por canal y después del downmix
Y cuenta los chunks omitidos por gate e informa el aporte del pre-roll, las discontinuidades y los overrun
Y conserva en memoria solo las métricas agregadas, sin audio ni texto reconocido o traducido
Y no escribe métricas en logs o telemetría persistente
Y no envía datos fuera del equipo
Y no cambia el gate ni los parámetros ASR del baseline
Y una imprecisión reportada en T-76 no se atribuye al modelo solo con ese reporte, porque no incluye estas métricas
```

**Resultado:** las métricas agregadas y sus pruebas unitarias están implementadas. El benchmark sintético T-84 registró el nivel/gate de su señal TTS, pero no ejecutó captura de Teams o micrófono real; el diagnóstico de la señal real de T-76 sigue pendiente, así que no se atribuye su imprecisión al modelo.

### BDD-38 — La matriz NeMo es opt-in y conserva los valores predeterminados de presentación

**Requisitos:** RF-04, RF-06, RF-07, RNF-01, RNF-04, RNF-06, DEC-21, DEC-24, DEC-29.

```gherkin
Dado que el usuario activa expresamente el benchmark NeMo en main
Y el diagnóstico de señal del baseline se ejecutó antes de comparar configuraciones
Y la matriz usa NeMo-Speech.cpp por el C ABI vigente en CPU
Y se usa el mismo modelo, audio local en memoria y demás condiciones para cada comparación
Cuando se comparan las seis combinaciones de contexto derecho RNNT 1/3/6 y endpointing 300/800 ms
Y se repite por separado en inglés y español, en el flujo local correspondiente a cada dirección de traducción
Entonces el informe identifica cada configuración y mide por idioma la precisión del ASR y el resultado de traducción con el método de referencia disponible
Y usa WER solo cuando haya una transcripción de referencia fiable, y marca como no evaluable la calidad de traducción si no hay referencia o método fiable
Y registra latencia desde captura hasta texto provisional y traducción confirmada, además de carga fría/caliente, recursos y pérdidas de audio observadas
Y conserva solo métricas agregadas, sin escribir audio, transcripciones ni traducciones en logs, resultados o artefactos ni enviarlos fuera del equipo
Y al salir del benchmark o abrir una sesión normal, la ruta y los valores predeterminados de presentación siguen en el modelo vigente, contexto derecho 1 y endpointing 300 ms
Y ningún resultado se declara aceptado por superar un umbral no aprobado
```

**Resultado:** se ejecutaron las seis combinaciones en inglés y español con el mismo modelo y TTS sintética en memoria. En esta entrada las doce corridas dieron WER 0.857 y latencia provisional inicial de 547–813 ms, sin diferencia observada entre configuraciones. La prueba es solo modelo/entrada sintética secuencial: no evalúa captura, colas en vivo, gate, interfaz ni voz humana; la traducción no se evaluó con referencia. Se mantienen contexto derecho 1 y endpointing 300 ms como defaults; no hay decisión de cambio ni umbrales aprobados.

### BDD-39 — La segunda pasada de frase completa conserva los parciales streaming y solo reemplaza un final válido

**Requisitos:** RF-04, RF-06, RF-07, RNF-01, RNF-04, RNF-06, DEC-29.

```gherkin
Dado que la opción experimental de segunda pasada está desactivada por defecto
Y se activa expresamente para esta ejecución con NeMo local
Cuando el streaming produce hipótesis provisionales y llega el endpoint de una frase
Entonces Babel conserva y muestra los parciales rápidos del streaming mientras se ejecuta la pasada de frase completa mediante nemo_speech_asr_recognize_f32
Y si la pasada completa termina correctamente con una transcripción final válida, reemplaza solo la transcripción final streaming de esa emisión
Y la traducción confirmada corresponde a la transcripción final que quedó seleccionada
Y mide la calidad de la frase final —WER solo si hay referencia fiable— y el coste de latencia y cómputo hasta la traducción confirmada, incluido el coste de la segunda pasada
Y mantiene el audio de frase solo en un buffer acotado en RAM y lo descarta al usarlo, y también al detener o cerrar
Y guarda como máximo métricas agregadas sin contenido
Y no envía datos fuera del equipo
```

```gherkin
Dado que la segunda pasada falla, devuelve un resultado vacío o no puede completarse por el límite de memoria
Cuando termina el endpoint de la frase
Entonces Babel conserva el final streaming y su traducción confirmada
Y la sesión no se presenta como si la segunda pasada hubiera corregido la transcripción
Y se descarta el buffer de frase al terminar o detener/cerrar
Y no envía datos fuera del equipo
```

**Resultado:** la segunda pasada opt-in está implementada con buffer acotado en RAM y fallback al final streaming; sus pruebas unitarias pasan. En el benchmark TTS no cambió WER (0.857) y añadió alrededor de 2.297 s en inglés y 343 ms en español antes de la traducción. No se recomienda activarla en el flujo en vivo; queda desactivada por defecto. La medición es sintética y no acepta calidad con voz humana ni latencia de Teams.

### BDD-40 — Word boosting solo se mide tras verificar artefacto, ABI y consentimiento de términos

**Requisitos:** RF-04, RF-06, RF-07, RNF-01, RNF-04, RNF-06, DEC-29.

```gherkin
Dado que el GGUF de presentación 1c8deae carece de SentencePiece embebido
Y el usuario consiente expresamente los términos concretos incluidos en una prueba de boosting
Cuando se prepara una evaluación opt-in de speech_contexts
Entonces Babel verifica que la revisión experimental ea30d66 se identifica como copia/ruta separada y no reemplaza .models ni el modelo de presentación
Y antes de ejecutar, verifica que el C ABI v0.2 expone y activa speech_contexts, y que funcionan la tokenización y el phrase boosting
Y solo ejecuta la prueba de boosting si se superan ambas verificaciones
Y mide por separado el efecto sobre los términos consentidos y el WER/calidad general de la salida base y la salida con boosting, solo si hay una referencia fiable
Y no presenta un resultado sobre los términos consentidos como mejora general de WER
Y compara reconocimiento y latencia con la misma entrada local mantenida en memoria y bajo las mismas condiciones
Y conserva solo métricas agregadas y descarta términos, audio, transcripciones y traducciones al acabar; no los escribe en logs, resultados, artefactos o telemetría persistente
Y mantiene intactos el modelo y los valores predeterminados de presentación
```

```gherkin
Dado que no hay consentimiento para términos concretos
O el ABI no expone/activa speech_contexts
O la tokenización o el phrase boosting no funcionan con el artefacto probado
Cuando se prepara o se intenta iniciar el benchmark
Entonces Babel no ejecuta ni contabiliza el resultado como word boosting
Y registra el gate como no disponible o bloqueado sin guardar términos ni contenido
```

**Resultado:** el GGUF de presentación fijado en `1c8deae` no lleva tokenizer SentencePiece; la revisión experimental `ea30d66` lo añade, pero eso solo habilita probar boosting y no demuestra mejora general de WER. La verificación del ABI y la evaluación con términos consentidos siguen pendientes.

### BDD-41 — Un ASR alternativo solo avanza si es local, bilingüe y su coste observado encaja en la prioridad de latencia

**Requisitos:** RF-04, RF-06, RF-07, RNF-01, RNF-04, RNF-06, DEC-05, DEC-29.

```gherkin
Dado que se identifica un candidato ASR alternativo por artefacto y versión exactos
Cuando se revisa la evidencia de soporte de idioma y modo de ejecución
Entonces solo se admite a comparación si soporta inglés y español y el flujo completo puede ejecutarse localmente
Y se registra explícitamente si el modelo y la variante son streaming u offline
Y una variante Parakeet offline se etiqueta y mide como offline, sin presentarla como streaming por nombre o familia
Cuando el candidato elegible se compara opt-in con el baseline en las mismas entradas locales y condiciones por idioma
Entonces se registran la precisión ASR —WER solo cuando haya referencia fiable—, el resultado de traducción, la latencia desde captura al primer texto que ofrezca esa variante (provisional si streaming, final si offline) y a la traducción confirmada, y recursos/pérdidas observados
Y solo puede aceptarse para uso experimental opt-in si una revisión de la evidencia observada considera que su coste de latencia encaja en la prioridad cualitativa de latencia muy baja
Y si falta soporte bilingüe, ejecución local, comparación o criterio cualitativo revisado, queda pendiente o se descarta; no sustituye el baseline de presentación
Y solo se conservan métricas agregadas sin audio, transcripciones o traducciones en logs/artefactos, y no se envía contenido fuera del equipo
```

**Resultado:** no hay un candidato alternativo evaluado ni un juicio de latencia aprobado. No se da por supuesto que Parakeet sea streaming, bilingüe ni adecuado para el flujo local; cada variante debe pasar los gates anteriores. La aceptación para comparación opt-in no cambia valores predeterminados.

### BDD-42 — OpenVINO/NPU se prueba en worktree separado y nunca cae en CPU sin indicarlo

**Requisitos:** RF-04, RF-06, RF-07, RNF-01, RNF-04, RNF-06, DEC-13, DEC-14, DEC-30.

```gherkin
Dado que la prueba se prepara en un worktree/branch separado de main
Y el equipo es el Intel Core Ultra 7 255U sin GPU dedicada
Cuando se comprueba el driver, la enumeración de Intel NPU por OpenVINO y la ruta compatible del modelo
Entonces el resultado registra por separado los gates de hardware/runtime/modelo
Y solo denomina NPU o NPU+CPU a una inferencia cuyo dispositivo efectivo se verificó durante la ejecución
Y compara con CPU usando el mismo modelo, entrada local y condiciones equivalentes únicamente después de demostrar ejecución NPU
Y separa compilación/carga de latencia caliente y registra precisión ASR, calidad de traducción, latencia desde captura hasta texto provisional y traducción confirmada, recursos y pérdidas observadas
Y conserva solo métricas agregadas y no guarda audio, transcripciones o traducciones en logs, resultados o artefactos ni los envía fuera del equipo
Y main y los valores predeterminados de presentación permanecen intactos
```

```gherkin
Dado que falta el driver, OpenVINO no detecta la NPU, el modelo no es compatible o no se puede verificar el dispositivo efectivo
Cuando se intenta ejecutar la ruta experimental
Entonces el resultado queda como no disponible o fallido con el gate que lo bloqueó
Y no se etiqueta como NPU una ejecución CPU
Y no se hace fallback silencioso a CPU; una referencia CPU solo se ejecuta como corrida separada y etiquetada CPU
Y no se altera main ni la build de presentación
```

**Resultado:** hay probe opt-in y 11 pruebas unitarias en `experiment/openvino-npu-asr`; el probe exige NPU y no hace fallback. La detección con driver real, un export compatible y la verificación de ejecución efectiva siguen pendientes en el Core Ultra 7 255U. Ninguna medición acredita aceleración NPU.

## 3. Evidencia de las rondas de tiempo real, de latencia, de cambio de captura y de nombres (2026-10-20)

Evidencia aportada por el coordinador. No acepta ningún escenario ni fija umbrales (RNF-04, DEC-08). Las rondas y el cambio de captura se midieron en condiciones distintas y sus cifras no son comparables directamente.

### 3.1 Primera ronda de tiempo real (histórica)

- **Equipo y build:** Intel Core Ultra 7 255U (12 núcleos/14 hilos, 32 GB), con batería y solo CPU, ejecutando los cambios de la primera ronda en la copia de trabajo, con contexto derecho RNNT 3 y endpointing de 800 ms, configuración ya sustituida (DEC-21, DEC-24). Resuelve el SKU pendiente de DEC-13; el driver de la NPU y su detección por el runtime siguen pendientes.
- **Montaje E2E sin Teams:** la fuente remota usó el adaptador real de process-loopback apuntado al PID de un proceso PowerShell que reproducía TTS; otro proceso reproducía a la vez una frase distinta como distractor; en la fuente micrófono se inyectó voz sintética, sin captura WASAPI real.
- **Resultados:** frases completas reconocidas y traducidas en EN→ES y ES→EN; 0 desbordamientos de cola; la frase del distractor nunca apareció. El primer texto provisional apareció entre 0.8 y 1.6 s después del inicio de la voz, y la traducción final entre 1.4 y 1.5 s después del fin de la frase, intervalo que incluye la espera de endpointing de 800 ms.
- **Build anterior:** con colas de 96 bloques (~1 s) hubo desbordamientos que reiniciaban el ASR y perdían frases; cuando no los hubo, el primer provisional apareció unos 0.7 s después de empezar la voz (aproximado, sin medición sincronizada). Condiciones y método difieren, así que estas cifras no demuestran mejora ni empeoramiento del primer provisional.
- **Alcance:** aporta evidencia de aislamiento por proceso frente a otra aplicación con un proceso no Teams (RF-03, BDD-03), de ausencia de desbordamientos en ese recorrido (RF-09, BDD-12) y del recorrido ASR→MT en ambas direcciones (RF-04, BDD-05). No valida Teams ni su árbol de procesos, voz humana, la captura WASAPI del micrófono, la conducta de cola llena, la calidad del reconocimiento, una latencia aceptable (RNF-04, RNF-06) ni RF-05.

### 3.2 Segunda ronda de latencia

- **Equipo y configuración:** el mismo Intel Core Ultra 7 255U, solo CPU y con el portátil enchufado; contexto derecho RNNT 1 (DEC-21), endpointing de 300 ms (DEC-24), traducción provisional (DEC-25), MT voraz con `intra_threads=2` y recogida de eventos de la vista cada 20 ms (DEC-26). Voz sintética (TTS).
- **E2E final:** mismo montaje que en 3.1 (process-loopback real apuntado a un proceso TTS no Teams, distractor simultáneo y voz inyectada en la fuente micrófono, sin captura WASAPI real), ya con el aviso de retraso de BDD-29. EN→ES y ES→EN se completaron con 0 errores y 0 avisos de retraso, y el distractor nunca apareció. El texto provisional apareció 0.75 s y la traducción provisional 0.77–0.78 s después del inicio de la voz; la traducción definitiva, 0.69–0.94 s después del fin de la voz.
- **Ejecución anterior de la misma ronda**, registrada en el SDD v0.6 antes del aviso de retraso: 0 errores y 0 desbordamientos; texto provisional 0.73–0.75 s, traducción provisional 0.75–0.78 s y traducción final 0.69–0.91 s; precarga y calentamiento, 3.3 s; una frase inglesa sin pausa marcada se partió en dos mensajes.
- **Mediciones de configuración** (detalle en el SDD v0.6, sección 5): con contexto 1, dos voces simultáneas funcionaron en vivo sin errores ni desbordamientos; con batería, una medición anterior del contexto 1 con dos streams en serie dio RTF 1.22–1.38, y el contexto 0 se descartó por mayor RTF y pérdida de puntuación en español. En el barrido de endpointing, una frase con titubeos de 250 y 450 ms recibió la traducción final 1.22–1.27 s después del fin de la voz con 800 ms, 1.00–1.06 s con 500 ms, 0.89–0.92 s con 400 ms y 0.67–0.73 s con 300 ms, sin perder palabras; con 500 ms o menos se partió en tres mensajes. La MT con beam 1 tuvo una mediana de 47–59 ms por traducción, frente a 56–65 ms con beam 2, con salidas equivalentes en 12 frases EN/ES.
- **Pruebas automatizadas:** la suite `unittest` completa pasaba 70/70 en la copia de trabajo (repetida al redactar la v0.17). Además de las de la primera ronda, incluye pruebas con dobles y UI offscreen de la traducción provisional ligada a su emisión, la prioridad de lo confirmado, la última hipótesis por fuente, el fallo de la traducción provisional sin detener la sesión y el aviso de retraso con su retirada. No hay prueba automatizada del contexto 1, de los 300 ms ni de la configuración de DEC-26.
- **Alcance:** aporta evidencia sintética para BDD-05, BDD-25, BDD-27 y BDD-28, y repite la observación de aislamiento por proceso frente a otra aplicación con un proceso no Teams (BDD-03). No valida Teams ni su árbol de procesos, voz humana, la captura WASAPI del micrófono, el uso con batería, la cola llena, el retraso con audio real, la calidad de la traducción ni una latencia aceptable (RNF-04, RNF-06), ni RF-05.

### 3.3 Cambio de captura a la salida completa (DEC-27)

- **Diagnóstico con Teams Desktop** (SDD, sección 5): en una llamada real con el nuevo Teams Desktop (MSTeams 26260) y auriculares Bluetooth MAJOR IV, process-loopback no captó la voz del compañero del usuario. El medidor de sesión (`IAudioMeterInformation`) mostraba al proceso de medios `ms-teams.exe --module_name=SlimCore` reproduciendo con picos de 0.36–0.61, mientras process-loopback con `INCLUDE_TREE`, sobre la raíz y sobre SlimCore, recibía RMS 0.00002, bajo el gate 0.008. Se descartaron la salida no predeterminada, el stream abierto antes de la captura y el proceso equivocado; la causa no está identificada y el resultado reproduce el síntoma del issue #414. Un Edge con perfil propio que reproducía WebAudio sí se capturó por process-loopback (RMS 0.036); no se probó una llamada de Teams Web.
- **E2E con la salida completa:** harness efímero de altavoz, sin guardar audio; no es Teams ni una llamada real. Con otro programa hablando a la vez, su voz se mezcló en la transcripción, coste aceptado por DEC-27. Sin otro sonido, EN→ES y ES→EN se completaron: el texto provisional apareció 0.59–0.70 s después del primer bloque capturado sobre el gate y la traducción definitiva, 0.55–0.88 s después del último bloque sobre el gate. Esos instantes de referencia difieren de los de la sección 3.2 (inicio y fin de la voz), así que las cifras no son comparables directamente; tampoco aíslan el efecto del relleno de silencio (BDD-32).
- **Cierre inesperado al iniciar y corrección:** al pulsar Iniciar, la captura del micrófono y la de la salida inicializaban PortAudio a la vez y el proceso se cerraba (0xC0000005). La inicialización, la apertura, el cierre y la enumeración de dispositivos se serializan ahora con un candado compartido; según el coordinador, tres sesiones reales posteriores no se cerraron (BDD-34).
- **Pruebas automatizadas:** la suite `unittest` completa pasa 77/77 en la copia de trabajo (repetida al redactar esta versión). Las nuevas, con dobles, cubren la entrega de bloques con el formato del dispositivo, el relleno con silencio de un dispositivo inactivo, la salida predeterminada preseleccionada y pasada a la sesión, la actualización de dispositivos que conserva la selección, el inicio que exige una salida y que micrófono y salida nunca inicializan PortAudio a la vez. No hay prueba de las etapas de error de la captura de la salida, de una salida que desaparece al actualizar, de «Actualizar dispositivos» durante una sesión ni del cierre de una frase por el relleno de extremo a extremo.
- **Alcance:** aporta evidencia para BDD-05, BDD-30 y BDD-34. No acepta escenarios ni fija umbrales. No valida una llamada real con la nueva ruta, condición del propio usuario («si eso lo arregla»), el auricular Bluetooth al pasar a Hands-Free, la duplicación con altavoces, voz humana, la captura física del micrófono ni RF-05.

### 3.4 Llamada real 1 a 1 y nombres por título de ventana (DEC-28)

- **Llamada real 1 a 1 con la salida completa (T-76 en TDD):** según el coordinador, la salida elegida recogió la voz del compañero del usuario, condición que el usuario puso a DEC-27 («si eso lo arregla»). El usuario describe la transcripción como imprecisa en muchas palabras y aparecieron mensajes «Voz sin clasificar». El registro no detalla equipo, salida, dirección de traducción, uso del micrófono ni tiempos. No se guardó audio. No valida precisión, latencia, el micrófono físico ni los estados de BDD-11.
- **Comparativa de precisión en curso (T-77 en TDD):** el usuario compara en local el contexto derecho RNNT 1, 3 y 6 y el endpointing de 300 y 800 ms; no hay resultado al redactar esta versión. Si aconseja revertir DEC-21 o DEC-24, el coordinador lo propondrá al usuario y se revisarán BDD-17 y BDD-28. No hay umbral de precisión (RNF-04).
- **Nombres (DEC-28):** el usuario validó que el título de la ventana de una llamada 1 a 1 real trae el nombre correcto de la otra persona; según el coordinador, en su equipo se obtuvo el nombre completo de su cuenta de Windows. No consta una llamada completa con Babel que muestre ese nombre en los mensajes remotos ni una prueba con una reunión de grupo, dos llamadas a la vez o Teams en otro idioma. El formato observado, con organización y email, sugiere una cuenta de trabajo o escuela (SDD, DEC-28, pendiente 5).
- **Pruebas automatizadas:** la suite `unittest` completa pasa 90/90 en la copia de trabajo según el coordinador, en unos 3 s; no se repitió al redactar esta versión. Las nuevas, con dobles, cubren el reconocimiento del título, la relectura como máximo cada 2 s, el error de lectura, el nombre a partir del email, los mensajes remotos con nombre y sin etiquetado acústico, el fallback sin nombre, el campo del micrófono rellenado desde Windows y restaurado tras detener, y la tarjeta provisional y el estado con el nombre (detalle en BDD-35 y BDD-36). No son evidencia de Teams real, de una reunión de grupo ni de otros idiomas de Teams.
- **Alcance:** aporta evidencia para BDD-30 (la salida elegida recoge la voz remota de una llamada real), BDD-35 y BDD-36. No acepta escenarios, no fija umbrales y no satisface RF-05.

## 4. Resumen de cobertura y brechas

| Requisito | Cobertura BDD | Estado |
|---|---|---|
| RF-01 | BDD-01, BDD-07, BDD-11, BDD-22, BDD-23, BDD-26, BDD-29, BDD-30, BDD-31, BDD-32, BDD-33, BDD-34, BDD-37; BDD-04 (histórico) | Parcial: T-56 verifica con datos sintéticos/UI offscreen la omisión/envío efectivo y muestra RMS por origen, incluido endpointing. BDD-23 añade los estados de preparación de modelos y sus errores (DEC-18), BDD-26 el pre-roll (DEC-23) y BDD-29 el aviso de retraso por fuente; TDD v0.15 traza los dos primeros (T-57, T-61) con cobertura parcial y TDD v0.16 traza BDD-29 en T-68. Con DEC-27, BDD-30 exige una salida elegida para iniciar, BDD-31 la actualización de dispositivos, BDD-32 que el relleno de silencio no se presente como voz, BDD-33 el error de la captura de la salida y BDD-34 el arranque simultáneo sin cierre; tienen pruebas de UI o del adaptador con dobles, salvo las etapas de error de la salida y la salida que desaparece al actualizar; la actualización durante una sesión no es alcanzable, porque la vista deshabilita el botón (BDD-34). Falta verificar captura y voz real en Windows; el indicador no es criterio de aceptación de voz. BDD-37 añade diagnóstico agregado previo al ASR, pero aún no se ha medido y no constituye aceptación de captura o voz. |
| RF-02 | BDD-02, BDD-11, BDD-12, BDD-17, BDD-22, BDD-25, BDD-29, BDD-30, BDD-31, BDD-32, BDD-34 | Parcial: T-55 alimentó consumidores separados con TTS; T-56 comprueba que los indicadores Teams/micrófono no se cruzan con eventos sintéticos. BDD-25 exige mensajes de ambas fuentes a la vez con su procedencia, también con un único hilo ASR (DEC-20); BDD-12, colas separadas por fuente, y BDD-29, un aviso de retraso que identifica la fuente. Los E2E sin Teams de las dos rondas usaron process-loopback real de un proceso no Teams y voz inyectada en el micrófono. Desde DEC-27 la fuente remota es toda la salida elegida (BDD-30), con pruebas de UI y del adaptador con dobles y un E2E con harness de altavoz (sección 3.3); en la primera llamada real 1 a 1, la salida elegida recogió la voz remota (sección 3.4). Ninguna prueba demuestra todavía la captura del micrófono por WASAPI ni la procedencia de segmentos de llamada. |
| RF-03 | BDD-11, BDD-30, BDD-31, BDD-33; BDD-03 (aplazado), BDD-04 (histórico) | Reformulado por DEC-27: la captura de toda la salida es un modo explícito y visible, sin cambio de modo en silencio, y un fallo de la captura se informa. BDD-30 tiene pruebas de UI con dobles (preselección, inicio que exige salida y detalle que indica que no se capta solo Teams); las etapas de error de la salida (BDD-33) no tienen prueba propia. La exclusión de otras aplicaciones queda aplazada: BDD-03 no se evalúa en este sprint y su evidencia de process-loopback es histórica (proceso no Teams aislado; silencio con Teams Desktop, sección 3.3). Contradicción abierta: la vista sigue rotulando «Teams» la fuente remota (BDD-30). En la primera llamada real 1 a 1, la salida elegida recogió la voz remota (sección 3.4). |
| RF-04 | BDD-05, BDD-16, BDD-17, BDD-18, BDD-24, BDD-25, BDD-26, BDD-27, BDD-28, BDD-32, BDD-38, BDD-39, BDD-40, BDD-41, BDD-42 | Parcial: el smoke NeMo/Babel/MT con TTS en RAM produjo dos finales traducidos por cada uno de los dos consumidores independientes en ambas direcciones, y los E2E sin Teams del 2026-10-20 completaron EN→ES y ES→EN con voz sintética. BDD-24 añade orden y emparejamiento hipótesis/mensaje con el postproceso separado (DEC-19); BDD-27, la traducción provisional marcada como tal (DEC-25), y BDD-28, la partición de frases con el endpointing de 300 ms (DEC-24). La segunda ronda los observó con voz sintética (sección 3.2) y BDD-27 tiene pruebas con dobles. BDD-32 exige que, con la salida completa (DEC-27), el relleno de silencio permita cerrar la última frase; solo el adaptador tiene prueba. El E2E con la salida completa completó ambas direcciones sin otro sonido (sección 3.3). Falta verificar la propagación de la dirección UI→ASR/MT con voz de llamada; en la sesión integrada real de 20 s hubo 0 hipótesis/finales. Calidad, latencia y recorrido con voz de llamada siguen sin validar. BDD-38..42 son escenarios experimentales nuevos, aún sin resultados y sin cambio del baseline. |
| RF-05 | BDD-06; BDD-35 (cobertura parcial en 1 a 1) | BLOCKED para reuniones de grupo y para la atribución por turno: la revisión documental es parcial; no pasa aceptación de llamada real hasta una prueba reproducible de identidad y correlación. DEC-28 da una cobertura parcial y provisional en llamadas 1 a 1 (BDD-35): nombre leído del título de la ventana, sin correlación por turno, con pruebas con dobles y sin validar en una llamada completa con Babel ni en reuniones de grupo; no satisface RF-05. |
| RF-06 | BDD-07, BDD-08, BDD-09, BDD-10, BDD-12, BDD-17, BDD-18, BDD-19, BDD-20, BDD-21, BDD-22, BDD-23, BDD-24, BDD-26, BDD-27, BDD-29, BDD-30, BDD-33, BDD-35, BDD-36, BDD-37, BDD-38, BDD-39, BDD-40, BDD-41, BDD-42 | Cubierto parcialmente: BDD-22 limpia ambos indicadores al parar/cerrar y T-56 lo comprueba en UI offscreen. BDD-23, BDD-24 y BDD-26 añaden que los modelos precargados no conservan datos de sesión y que se descartan las frases pendientes de postproceso, sus ventanas de audio y el pre-roll; BDD-27 y BDD-29, el texto provisional pendiente de traducir, las traducciones provisionales y el estado de retraso. Con DEC-27, BDD-30 extiende el descarte al sonido de otras aplicaciones captado por la salida y BDD-33 a la sesión detenida por un fallo de esa captura. Con DEC-28, BDD-35 y BDD-36 añaden el descarte del nombre leído del título de la ventana y el campo del micrófono que, tras detener, vuelve a rellenarse desde la cuenta de Windows sin conservar un nombre corregido a mano; tienen pruebas de UI con dobles, salvo el nombre corregido. Descarte de buffers reales y verificación de ausencia de escrituras indirectas siguen pendientes. BDD-37..42 también exigen limpiar buffers y términos efímeros; no están validados. |
| RF-07 | BDD-07, BDD-08, BDD-09, BDD-10, BDD-12, BDD-17, BDD-18, BDD-19, BDD-20, BDD-21, BDD-22, BDD-23, BDD-24, BDD-26, BDD-27, BDD-29, BDD-30, BDD-33, BDD-35, BDD-36, BDD-37, BDD-38, BDD-39, BDD-40, BDD-41, BDD-42 | El código mantiene RMS/disposición como eventos y valores de UI efímeros, sin historial ni escritura añadida; T-56 verifica reset con dobles. La precarga y el calentamiento usan ruido sintético y frases fijas, y el aviso de retraso no incluye contenido. El sonido de otras aplicaciones recibe el mismo tratamiento (BDD-30) y el error de la captura de la salida no incluye contenido (BDD-33). Los títulos de ventana y el nombre de la cuenta de Windows se leen en memoria y no se guardan (BDD-35, BDD-36). Inspección de disco, temporales y logs para excluir escrituras indirectas sigue pendiente. BDD-37..42 prohíben guardar contenido de benchmark; esa ausencia aún debe verificarse. |
| RF-08 | BDD-10, BDD-13, BDD-19, BDD-20, BDD-21, BDD-24, BDD-28, BDD-30, BDD-35, BDD-36 | Sherpa con embeddings por ventana, campo de nombre local y color estable por etiqueta permanece como prototipo DEC-11; con DEC-19 el etiquetado se hace en el postproceso y un fallo sigue dando «Voz sin clasificar» (BDD-13, BDD-24). Con el endpointing de 300 ms (DEC-24) las emisiones son más cortas y «Voz sin clasificar» será más frecuente (BDD-28). Sortformer es solo un candidato de evaluación CPU; el 4/4 de IDs consistentes solo se observó con una secuencia sintética. Voz humana/Teams, estabilidad real, solapamiento y relación con DEC-11 siguen pendientes. Con DEC-27, el sonido de otras aplicaciones también puede recibir etiquetas pseudónimas (BDD-30). Con DEC-28, el etiquetado acústico solo se aplica a los mensajes remotos sin nombre de llamada 1 a 1 y vuelve si el nombre desaparece (BDD-35), y el nombre del micrófono se rellena desde la cuenta de Windows y sigue siendo editable (BDD-36). Ninguna etiqueta satisface RF-05. |
| RF-09 | BDD-11, BDD-12, BDD-13, BDD-22, BDD-24, BDD-25, BDD-29 | Parcial: BDD-12 describe la política confirmada DEC-12 (cola de unos 10 s por fuente, descarte de lo más antiguo sin reiniciar el ASR y aviso una vez por fuente), trazada en TDD v0.15 (T-03, T-32, T-33). BDD-29 concreta el aviso de retraso previo al descarte, con valores operativos de 1.5 s y 0.5 s fijados por el coordinador, no umbrales; tiene pruebas con dobles (T-68); la copia de trabajo corrige las tres discrepancias que registraba la v0.17 y quedan preguntas sobre la prioridad entre avisos con una sola línea de estado. Por lectura del código, la degradación del micrófono deja de verse si la fuente remota se desborda después (BDD-12). Ningún E2E ejercitó la cola llena ni el retraso. T-56 verifica con dobles la disposición por gate y durante endpointing; captura real, recuperación y errores en llamadas siguen pendientes. |
| RNF-01 | BDD-05, BDD-14, BDD-15, BDD-16, BDD-17, BDD-18, BDD-19, BDD-20, BDD-23, BDD-37, BDD-38, BDD-39, BDD-40, BDD-41, BDD-42 | Cubierto para mantener ASR/MT local: `--paced` usa dos consumidores Babel simultáneos con streams independientes del reconocedor en CPU, TTS en RAM, sin GPU ni servidor; la precarga de BDD-23 también es local. `nemo-speech doctor` solo enumeró CPU en el i5-13400F; el Core Ultra 7 255U solo se ha usado en CPU y no se ha probado NPU. No añadir inferencia ni servicios remotos. T-83..85 tienen implementación/pruebas y resultados solo con entrada sintética; no constituyen resultados de aceptación de voz humana/Teams. T-86/87 siguen pendientes y T-88 solo tiene probe/pruebas, con gates de hardware/modelo abiertos. |
| RNF-02 | BDD-02, BDD-11, BDD-12, BDD-13, BDD-17, BDD-22, BDD-23, BDD-24, BDD-25, BDD-27, BDD-29, BDD-33, BDD-34 | Parcial: las pruebas unitarias/UI verifican gate, fuente, disposición mostrada y limpieza; no prueban Windows. BDD-23 exige ventana responsiva durante la precarga; BDD-24, colas acotadas cuyo retraso termina en pérdida visible; BDD-27, traducción provisional fuera del hilo de reconocimiento, y BDD-29, un aviso de retraso por fuente antes del descarte. BDD-34 exige que abrir a la vez ambas capturas no cierre Babel (serialización de PortAudio probada con dobles) y BDD-33, que un fallo de la captura de la salida se refleje en la interfaz. La sesión integrada previa de 20 s no produjo texto. Captura real, reconexión, recuperación y carga siguen pendientes. |
| RNF-03 | — | Sin escenario BDD: es una restricción de diseño que se comprueba en revisión técnica/TDD. |
| RNF-04 | BDD-14, BDD-15, BDD-16, BDD-19, BDD-21, BDD-28, BDD-29, BDD-32, BDD-37, BDD-38, BDD-39, BDD-40, BDD-41, BDD-42 | Cubierto como evaluación reproducible sin umbrales inventados. Hardware, modelo y aceptación cuantitativa siguen pendientes. No hay exportación oficial Nemotron para NPU identificada ni ejecución ASR en NPU probada; la exportación comunitaria estática es hipótesis sin probar y las formas dinámicas NPU citadas solo tienen validación de vista previa en visión. Los tiempos sintéticos de primera aparición se miden desde el bloque que contiene el fin, no desde el fin acústico, por lo que la latencia final sincronizada sigue sin medir. Las latencias de los E2E sin Teams (sección 3) y los RTF de DEC-20 a DEC-22 son observaciones sin umbral; BDD-23 tampoco fija tiempo de preparación ni memoria, y los 300 ms de DEC-24, los 1.5/0.5 s de BDD-29 y los 0.2 s del relleno de BDD-32 son configuración, no umbrales de aceptación. T-83..85 aportan mediciones sintéticas sin umbrales ni aceptación de voz real; T-86/87 siguen pendientes y la ejecución NPU T-88 no está demostrada. |
| RNF-05 | — | Sin escenario BDD para distribución; licencias y empaquetado quedan pendientes antes de redistribuir. |
| RNF-06 | BDD-11, BDD-12, BDD-13, BDD-14, BDD-15, BDD-16, BDD-17, BDD-18, BDD-19, BDD-20, BDD-21, BDD-22, BDD-24, BDD-26, BDD-28, BDD-38, BDD-39, BDD-40, BDD-41, BDD-42 | T-56 no fija ni mide latencia de actualización. T-08, T-34, T-55 y T-56 usan dobles o TTS sintética; no validan captura de voz real, ASR→MT de llamada, calidad/latencia, aislamiento con Teams, NPU/OpenVINO ni RF-05. Los E2E sin Teams del 2026-10-20 se ejecutaron en CPU del Core Ultra 7 255U con voz sintética; tampoco validan voz real, Teams ni continuidad sin pérdidas en una llamada. El E2E con la salida completa (sección 3.3) usó un harness de altavoz y tampoco es una llamada real. BDD-38..42 no sustituyen la validación de ASR/MT con voz humana en Teams. |

No hay escenarios sin requisito o decisión identificados. BDD-04 queda como histórico del error de process-loopback, que la interfaz vigente no alcanza, y BDD-33 concreta el error de la captura de la salida que exige RF-03; BDD-03 se conserva como criterio aplazado del modo aislado; BDD-30..34 trazan RF-01..03 bajo DEC-27; BDD-11/13/17 cubren estados de señal, errores del pipeline y condiciones de aceptación pendientes; BDD-07/08/12 el descarte al detener/cerrar/saturarse. BDD-14..16 cubren la prueba CPU/NPU; BDD-17/18 el prototipo ASR CPU/C ABI; BDD-19..21 la evaluación experimental de Sortformer. BDD-22 implementa observabilidad provisional, no aceptación; T-56 cubre con pruebas sintéticas disposición y limpieza. BDD-23 y BDD-24 derivan de decisiones confirmadas (DEC-18, DEC-19) y BDD-12 se reescribe para la DEC-12 confirmada; BDD-25 traza RF-02/RF-04 con independencia de DEC-20; BDD-26 traza RF-01/RF-04 bajo DEC-23; BDD-27, RF-04 bajo DEC-25; BDD-28, RF-04/RF-08 bajo DEC-24; BDD-29, RF-09 con el aviso de retraso implementado por el coordinador; BDD-35, la cobertura parcial de RF-05 en llamadas 1 a 1 y su relación con RF-08 bajo DEC-28, y BDD-36, el nombre del micrófono desde la cuenta de Windows (RF-08, RF-06). DEC-21, DEC-22 y DEC-26 no tienen escenario propio porque solo cambian el rendimiento, que no tiene umbral. RNF-03 y RNF-05 siguen sin escenario. Brechas: las pautas de BDD y TDD de `AGENTS.md` aún piden la exclusión de otras aplicaciones y la integración por process-loopback, en contra de DEC-27, que prevalece como decisión posterior del usuario, y su descripción de la interfaz aún dice que el micrófono muestra el nombre que escriba la persona usuaria, sin recoger DEC-28; el SDD v0.8 mide el resultado definitivo del E2E con la salida completa «tras el fin de la voz» sin precisar la referencia del provisional, mientras el coordinador indica el primer y el último bloque sobre el gate (sección 3.3); su DEC-28, pendiente 3, mantiene que el primer mensaje remoto sustituye la procedencia del nombre, ya corregido en la copia de trabajo (BDD-35), y su sección 5 dice que no hay prueba automatizada de la serialización de PortAudio, que sí existe (BDD-34); la vista sigue rotulando «Teams» la fuente remota (BDD-30); las etapas de error de la salida, la salida que desaparece al actualizar y el cierre de frase por el relleno de extremo a extremo no tienen prueba; la primera tarjeta provisional remota de la sesión no lleva el nombre de la llamada 1 a 1 (BDD-35), y no hay prueba de un nombre que desaparece o cambia durante la sesión, de la cadena de respaldos del nombre local ni de títulos reales de Teams (BDD-35, BDD-36); la degradación del micrófono puede quedar oculta si la fuente remota se desborda después (BDD-12), y DEC-21, DEC-24 y DEC-26 no tienen prueba automatizada propia. Quedan como preguntas qué debe percibir el usuario si la salida elegida no recibe la llamada, por ejemplo con la salida Hands-Free (BDD-31); si debe confirmarse que los selectores y «Actualizar dispositivos» queden deshabilitados durante la sesión, como hace el código (BDD-30); si la tarjeta provisional remota abierta debe renombrarse en cuanto se lee el nombre de la llamada, si el estado debe seguir indicando las etiquetas acústicas tras el primer mensaje remoto sin nombre y qué prioridad tiene la procedencia del nombre frente al diagnóstico del gate y la degradación (BDD-35); cómo tratar la duplicación con altavoces (BDD-02); si el indicador debe distinguir el relleno (BDD-22); la prioridad entre avisos con una sola línea de estado (BDD-29); si una discontinuidad notificada por la captura debe avisarse visiblemente, y si el texto confirmado pendiente de traducción debe seguir visible (BDD-24). Falta validación manual Windows: la primera llamada real 1 a 1 con la nueva ruta recogió la voz remota sin validar precisión (sección 3.4), y faltan una llamada 1 a 1 completa que muestre el nombre en los mensajes remotos y una reunión de grupo (BDD-35). RF-05 sigue bloqueado para reuniones de grupo y para la atribución por turno; el aislamiento queda aplazado (DEC-27) y falta la ruta NPU en el Core Ultra 7 255U.


**Cobertura DEC-29/DEC-30:** BDD-37 cubre el diagnóstico agregado (implementado y probado sintéticamente; sin diagnóstico de llamada real); BDD-38 la matriz opt-in NeMo por idioma (ejecutada con TTS sintética, sin mejora observada); BDD-39 la segunda pasada final (implementada y medida en sintético, con coste de latencia y sin mejora de WER); BDD-40 el gate de SentencePiece/ABI y word boosting; BDD-41 la elegibilidad bilingüe/local y distinción streaming/offline de alternativas; BDD-42 la prueba NPU aislada en worktree (probe y pruebas unitarias listos; hardware/modelo pendientes). T-83..85 tienen cobertura de código y pruebas, pero los resultados sintéticos no aceptan precisión en voz real, calidad MT ni rendimiento de Teams. No cambia el baseline ni se acepta rendimiento.

**Preguntas pendientes para DEC-29/30:** ¿qué conjunto de audio local y referencias fiables se usarán por idioma, y qué método de evaluación de traducción se acepta si no hay referencia? ¿Quién revisa si el coste observado de latencia de una alternativa cabe en la prioridad cualitativa de “latencia muy baja”? ¿Qué límite operativo de RAM/tamaño de frase se usará para la segunda pasada? Para boosting, ¿cómo se recogen y retiran los términos consentidos y puede el C ABI v0.2 instalado activar `speech_contexts` realmente? ¿Qué variante exacta de modelo alternativo se evaluará? Para NPU, siguen pendientes el driver, detección OpenVINO, compatibilidad del export y ejecución efectiva en el 255U. No se deducen umbrales cuantitativos de estas preguntas.
## 5. Decisiones que afectan a aceptación o ejecución

| Decisión | Estado o pendiente | Efecto en BDD |
|---|---|---|
| DEC-03 | Revisión documental oficial parcial: TeamsJS solo expone detección booleana; Graph roster/Get participant no ofrece speaker-tracks y Get participant requiere `participantId` ya conocido; RSC enumera permisos delegados `Supported` pero no documenta un endpoint consumible de active speaker/audio correlacionable. Se evaluó `getMeetingDetailsVerbose()` y no aporta participantId/nombre, señal temporal ni audio por hablante; solo cubre ciertas llamadas PSTN/1:1, no Teams meetings, exige pin de administrador y no es utilizable con la MSA personal actual porque crear Teams apps requiere M365 trabajo/escuela. El sondeo autorizado del ZIP 1:1 confirma solo que ese ZIP no enlaza callId activo con participante/turno ([docs/FEASIBILITY.md](FEASIBILITY.md)); no prueba API soportada ni RSC. No se expusieron datos privados, se eliminaron copias temporales y TeamsSender/Meeting Hub quedaron sin uso. T-25 sigue bloqueado antes de instalación, pin o consentimiento hasta identificar otra operación que sí permita probar la correlación. | BDD-06 permanece BLOCKED para reuniones de grupo y para la atribución por turno; BDD-10/RF-08 es fallback autorizado y no sustituye RF-05. DEC-28 aporta una cobertura parcial y provisional en llamadas 1 a 1 (BDD-35) que no desbloquea BDD-06. |
| DEC-10 | Confirmada: habilitar etiquetas acústicas locales «Participante N» para remotos y un nombre configurado para el micrófono, ambos solo por sesión; RF-05 permanece bloqueado. | BDD-10 cubre flujo, nombre antes de iniciar y manejo conservador de ambigüedad. El prototipo numera los grupos por orden de primera aceptación; los cambios de voz pueden dividir o fusionar grupos y requieren prueba manual. Desde DEC-28, las etiquetas solo se usan en los mensajes remotos sin nombre de llamada 1 a 1 (BDD-35) y el nombre del micrófono se rellena desde la cuenta de Windows y sigue siendo editable (BDD-36). |
| DEC-11 | Prototipo Sherpa local de embeddings por ventanas de cuatro segundos y clustering coseno; no garantiza diarización por turnos. | BDD-10 sigue cubriendo el fallback implementado. DEC-16/BDD-19..21 evalúan Sortformer de forma exploratoria; Sherpa permanece sin cambios hasta una decisión explícita. |
| DEC-12 | **Confirmada por el usuario el 2026-10-20:** cola por fuente acotada a unos 10 s de audio (valor del coordinador dentro de los 5–10 s aprobados); al saturarse descarta lo más antiguo sin reiniciar el ASR ni marcar discontinuidad, avisa una vez por fuente y la sesión sigue. Una discontinuidad notificada por la captura sigue reiniciando el stream de esa fuente y, si su bloque se descarta, la marca pasa al siguiente. Sustituye la política provisional de 96 bloques. No fija umbral de latencia ni garantiza conservación sin pérdidas. | BDD-12 reescrito como comportamiento confirmado y trazado en TDD v0.15 (T-03, T-32, T-33). El retraso previo al descarte se avisa según BDD-29, con valores operativos del coordinador. Pendientes: la prueba de UI del aviso de pérdida (T-32) y la cola llena en una sesión real. |
| DEC-13 | Preferencia confirmada para esta ronda: excluir GPU dedicada y priorizar la evaluación de Intel NPU con OpenVINO. SKU identificado el 2026-10-20: Intel Core Ultra 7 255U (12 núcleos/14 hilos, 32 GB). Driver de la NPU, detección por el runtime, compatibilidad y aceleración real siguen pendientes. | `nemo-speech doctor` solo enumera CPU en el i5-13400F; las mediciones de la ronda en el Core Ultra 7 255U son solo de CPU. BDD-14 comprueba el dispositivo real cuando haya driver y ruta NPU, y evita llamar NPU a una ejecución CPU. BDD-15 compara rutas solo con hardware identificado y sin umbrales de aceptación inventados. |
| DEC-14 | Hipótesis técnica propuesta: evaluar ASR online modular por componentes, con encoder en Intel NPU vía OpenVINO y decoder/joiner pequeños en CPU si la combinación está soportada. No hay modelo ni partición seleccionados; Ollama y Whisper no son motores de la ruta evaluada. | No se encontró exportación oficial Nemotron para OpenVINO/NPU. La exportación comunitaria revisada solo sugiere formas estáticas y no se ha probado; el soporte de formas dinámicas NPU está en vista previa y la validación consultada es de visión, no ASR. No aceptar ni recomendar la migración. BDD-14..15 siguen pendientes de hardware/modelo y ejecución demostrable; BDD-16 registra el candidato bilingüe de DEC-15 para CPU, no para producción ni para desbloquear NPU. |
| DEC-15 | NeMo-Speech.cpp v0.2.0 por C ABI/CPU dentro del proceso está integrado en el prototipo; usa el modelo Q8_0 `nvidia/nemotron-3.5-asr-streaming-0.6b`, sin GPU ni servidor. | BDD-16 verifica la evidencia bilingüe declarada; BDD-17/18 describen el recorrido integrado y sus criterios aún no satisfechos con voz de llamada. Reporte previo a la ronda de tiempo real: 40/40 pruebas, incluidas dos de T-34 que verifican parcialmente un fallo sintético de ASR con origen/etapa visibles y tres pruebas T-08 de diagnóstico process-loopback seguro con dobles. El smoke `--paced` con TTS en RAM alimentó en paralelo dos consumidores Babel (Teams/micrófono), con streams independientes del reconocedor, y produjo dos mensajes finales traducidos por fuente en cada dirección EN→ES/ES→EN en CPU/i5-13400F. En el flujo remoto sintético, el primer mensaje corto quedó «Voz sin clasificar» y el segundo «Participante 1»; no demuestra estabilidad. Esto no prueba captura WASAPI/Teams ni explica la sesión real previa de 20 s con 0 hipótesis/finales; la llamada real 1 a 1 posterior, con la salida completa (sección 3.4), produjo texto impreciso según el usuario. No se acepta ASR→MT en llamada, aislamiento RF-03, calidad/latencia real, NPU ni RF-05. El 2026-10-20 el prototipo se ejecutó en CPU del Core Ultra 7 255U en los E2E sin Teams de ambas rondas (sección 3). |
| DEC-16 | Evaluación propuesta de la API nativa streaming Sortformer en CPU para diarización acústica local y etiquetas pseudónimas; no integra ni selecciona motor de diarización ni sustituye Sherpa/DEC-11. | BDD-19 registra la repetición del smoke sintético (14.31 s TTS, 3.51 s acumulados en `push`, 14.65 s transcurridos, RTF de `push` 0.25×; IDs `[1, 2]`, cinco segmentos; p50/p95 de `push` 1.1/314.6 ms; primera aparición de segmentos p50/p95 369.9/553.2 ms desde el bloque que contenía su fin). Los cuatro turnos sintéticos A/B/A/B se asignaron consistentemente (4/4) a dos IDs. BDD-20 sigue pendiente con voz real de Teams. BDD-21 tiene solo evidencia sintética exploratoria: no se midió fin acústico/latencia final ni se estableció estabilidad con voz real. Sin umbrales aprobados, no se afirma aceptación, tiempo real ni RF-05. Revisar la licencia OpenMDW 1.1 y redistribución del peso antes de distribuir. |
| DEC-17 | Propuesta provisional implementada: indicador efímero por origen con RMS del último chunk y disposición real (omitido/enviado); no altera 0.008 ni infiere voz, no crea criterio de aceptación ni guarda historial. | BDD-22 y las tres pruebas T-56 verifican consumidor/UI con datos sintéticos, incluyendo bajo gate durante endpointing y limpieza al parar/cerrar. La validación manual con la captura real de la salida (DEC-27) y el micrófono real sigue pendiente; no se fija latencia de actualización. Con DEC-23, un chunk mostrado como omitido puede llegar después al ASR como pre-roll; BDD-22 y BDD-26 exigen que el indicador no se reescriba. |
| DEC-18 | **Confirmada por el usuario el 2026-10-20:** precargar y calentar al abrir Babel el ASR (`en-US` y `es-ES`), la traducción en ambas direcciones y el modelo de embeddings, sin fijar dirección ni abrir capturas; Play durante la preparación espera; detener no descarga los modelos y cerrar los libera. | BDD-23; actualiza BDD-01, BDD-07, BDD-08 y BDD-13. Riesgo: memoria ocupada desde el arranque, con presupuesto pendiente (DEC-08). Trazada en TDD v0.15 (T-57). |
| DEC-19 | **Confirmada por el usuario el 2026-10-20:** traducción y etiquetado en un hilo de postproceso con cola FIFO e identificador de emisión por fuente. La capacidad de 32 frases y la espera del reconocimiento al llenarse son concreción del coordinador, que el SDD v0.6 registra como detalle de implementación; desde DEC-25 se conserva además la última hipótesis provisional de cada fuente, y lo confirmado tiene prioridad. | BDD-24; actualiza BDD-10, BDD-13 y BDD-18, y BDD-27 añade la traducción provisional. Trazada en TDD v0.15 (T-58, T-59). |
| DEC-20 | **Confirmada por el usuario el 2026-10-20** en la segunda ronda, de forma genérica («Haz lo que sea para poder bajar los tiempos»); propuesta del coordinador con medición preliminar: un único hilo ASR por turnos, con streams, estado y colas separados por origen. | BDD-25 exige el resultado observable (mensajes de ambas fuentes con su procedencia) con o sin esta técnica; BDD-17 registra la medición y BDD-29 avisa por fuente del retraso que una fuente puede causar a la otra. |
| DEC-21 | **Confirmada por el usuario el 2026-10-20 (revisada):** contexto derecho RNNT 1, con paso efectivo de 160 ms; sustituye el contexto 3 (paso de 320 ms) que la primera ronda había propuesto, y el contexto 0 queda descartado. | Sin escenario propio: no cambia comportamiento observable salvo la latencia y el consumo, que no tienen umbral (RNF-04). BDD-17 lo registra. Riesgo: con batería y dos voces solapadas durante mucho tiempo puede superarse el tiempo real; el retraso se avisa según BDD-29 y la pérdida según BDD-12. Sin prueba automatizada propia; calidad y latencia con voz real y con batería pendientes. |
| DEC-22 | **Confirmada por el usuario el 2026-10-20** en la segunda ronda, de forma genérica; propuesta del coordinador con medición preliminar: fijar `OMP_NUM_THREADS` de forma adaptativa si el usuario no lo fijó y excluir el proceso de EcoQoS; sigue en CPU. | Sin escenario propio; ajuste interno verificable en TDD. BDD-14 y BDD-17 siguen exigiendo que no se use GPU ni NPU y que no cambie el dispositivo en silencio. |
| DEC-23 | **Confirmada por el usuario el 2026-10-20** en la segunda ronda, de forma genérica; propuesta del coordinador, no medida con voz real: pre-roll de hasta 320 ms al abrir el gate, en memoria y por fuente; gate 0.008 sin cambios. | BDD-26; BDD-22 exige que el indicador no reescriba la disposición y BDD-11 aclara que «no se envían a ASR» describe el momento. Con DEC-24, cada fragmento de una frase partida vuelve a abrir el gate con su pre-roll (BDD-28). |
| DEC-24 | **Confirmada por el usuario el 2026-10-20:** el silencio de fin de frase pasa de 800 ms a 300 ms; no cambian el gate 0.008 ni el pre-roll. | BDD-28: una pausa breve cierra la frase y una frase partida puede llegar en varios mensajes, cada uno con su traducción, sin perder palabras; «Voz sin clasificar» será más frecuente (BDD-10). Actualiza BDD-17, BDD-18 y BDD-26. Sin prueba automatizada propia; validar con voz humana y en Teams la partición, la calidad de la traducción de los fragmentos y la frecuencia de «Voz sin clasificar». |
| DEC-25 | **Confirmada por el usuario el 2026-10-20:** traducción provisional de la última hipótesis de cada fuente en los huecos que dejan las frases confirmadas, que tienen prioridad; se muestra solo en la tarjeta provisional de su emisión, marcada como provisional, y la sustituye la traducción del mensaje confirmado. | BDD-27; actualiza BDD-05, BDD-07, BDD-08, BDD-13, BDD-17, BDD-18 y BDD-24. El SDD v0.7 registra, como la copia de trabajo y BDD-27, que un fallo al traducir texto provisional no detiene la sesión. Pruebas con dobles; TDD v0.16 lo traza en T-65. |
| DEC-26 | **Confirmada por el usuario el 2026-10-20** (propuesta del coordinador): MT con decodificación voraz (beam 1; antes, 2) e `intra_threads=2`, y recogida de eventos de la vista cada 20 ms (antes, 80 ms); sigue en CPU. | Sin escenario propio: no cambia qué se muestra ni su orden, solo la latencia y el consumo, sin umbral (RNF-04). BDD-05 registra la comprobación acotada de 12 frases. Sin prueba automatizada propia; validar la calidad de traducción con voz real. |
| Aviso de retraso (registrado en DEC-25 del SDD v0.7) | Propuesta del coordinador implementada para cerrar el hueco de RF-09 que el SDD v0.6 señalaba en DEC-12, DEC-19 y DEC-20: aviso por fuente cuando el audio pendiente alcanza 1.5 s y retirada al bajar a 0.5 s o menos. Valores operativos, no umbrales de aceptación (RNF-04). | BDD-29; actualiza BDD-11, BDD-12, BDD-24 y BDD-25. La copia de trabajo corrige las tres discrepancias que registraba la v0.17; quedan preguntas de prioridad entre avisos (BDD-29). Pruebas con dobles; TDD v0.16 lo traza en T-68. |
| DEC-27 | **Confirmada por el usuario el 2026-10-20** («Él pillaba todo el audio de salida. Así que a lo mejor en vez de enfocarnos en el de teams explícitamente deberíamos capturar todo el audio del ordenador si eso lo arregla. Lo de separar lo dejamos para después»), tras la advertencia del coordinador sobre el coste. La fuente remota capta por WASAPI loopback toda la salida elegida: selector con la predeterminada de Windows preseleccionada, aviso visible, «Actualizar dispositivos», inicio que exige una salida, relleno de silencio a partir de 0.2 s (valor operativo) y ningún cambio de modo en silencio. La concreción como la salida de un dispositivo elegido, con aviso visible, es del coordinador. Aplaza la exclusión de otras aplicaciones (DEC-02, RF-03). | BDD-30 a BDD-34; BDD-03 queda aplazado y BDD-04 histórico; actualiza BDD-01, BDD-02, BDD-05, BDD-06, BDD-10, BDD-11, BDD-12, BDD-17, BDD-20, BDD-22 y BDD-23. Pruebas de UI y del adaptador con dobles; suite 77/77 en ese registro y 90/90 con DEC-28. La primera llamada real 1 a 1 recogió la voz remota, condición del usuario, con transcripción imprecisa según el usuario (sección 3.4). Pendientes: precisión, latencia y micrófono físico en una llamada real; salida Hands-Free de un auricular Bluetooth; duplicación con altavoces; rótulo «Teams» de la fuente remota; selectores deshabilitados durante la sesión sin decisión registrada; modo aislado futuro con Teams Web en un Edge dedicado, probado solo con WebAudio. En una llamada 1 a 1 con nombre (DEC-28), el sonido de otras aplicaciones se atribuye a la otra persona (BDD-35). No fija umbrales; RF-05 sigue bloqueado. |
| DEC-28 | **Confirmada por el usuario el 2026-10-20 como solución provisional** («de momento»), tras la advertencia del coordinador sobre sus límites: «Sin problema, de momento hacemos eso, he validado que ese subproceso es correcto y trae el nombre de la otra persona correctamente. Lo ideal sería no tener que indicar yo en la interfaz mi nombre y que lo pillemos de algún lado como vamos a hacer con la otra persona de la llamada». En llamadas 1 a 1, el nombre de la otra persona se lee, con la API pública de títulos de ventana de Win32, del título de la ventana de llamada de Teams («Nombre \| Organización \| email \| Microsoft Teams») y, con nombre, no se ejecuta el etiquetado acústico. El nombre del micrófono se rellena con el de la cuenta de Windows, con Office y el email del UPN como respaldo, y sigue siendo editable. Las reglas del título, los respaldos y la relectura como máximo cada 2 s (valor operativo) son concreción del coordinador. | BDD-35 y BDD-36; actualiza BDD-06, BDD-07, BDD-08, BDD-10, BDD-24, BDD-28 y BDD-30. Cobertura parcial y provisional de RF-05 en 1 a 1, sin correlación por turno; BDD-06 sigue BLOCKED para reuniones de grupo y para la atribución por turno. Pruebas con dobles; suite 90/90 según el coordinador. Pendientes: reuniones de grupo, secciones no listadas y Teams en otro idioma (escenario de grupo pendiente de validar); nombre consultado al publicar, no al hablar; atribución a esa persona de cualquier sonido de la salida (DEC-27); llamada 1 a 1 completa con Babel; cuenta y tenant de las pruebas. Huecos: la primera tarjeta provisional remota no lleva el nombre, y el estado de procedencia y el de etiquetas acústicas pueden quedar sustituidos (BDD-35). |
| DEC-29 | Investigación ASR opt-in en `main`, sin cambiar modelo ni valores predeterminados. | T-83..85 se implementaron y probaron; la matriz TTS tuvo WER 0.857 en las doce corridas, sin diferencia por configuración. La segunda pasada conservó WER y añadió ~2.297 s en EN / ~343 ms en ES antes de traducir. Falta audio humano/Teams, referencias MT, boosting consentido y alternativa ASR; no se acepta mejora general. |
| DEC-30 | Evaluación OpenVINO/NPU en worktree separado, Intel Core Ultra 7 255U, sin GPU. | Probe y 11 pruebas unitarias implementados en `experiment/openvino-npu-asr`; driver, detección real, modelo compatible y ejecución efectiva pendientes. No cambia `main` ni los valores predeterminados, y no hay aceleración demostrada. |
| DEC-05 | Confirmada: dirección ES↔EN seleccionable por sesión, sin valor predeterminado. | El selector está implementado; falta comprobar con voz la propagación a ASR y MT. La calidad de modelos sigue pendiente. |
| DEC-06 | Python 3.12.10 y dependencias directas están fijados; imports comprobados en el entorno local. | Falta verificar una instalación limpia desde el lock en otro equipo Windows. No se prescribe un modelo ASR predeterminado. |
| DEC-07 | Propuesta; fuera de la ruta activa desde DEC-27 (2026-10-20). Process-loopback dio silencio con el nuevo Teams Desktop en el portátil de pruebas y se conserva para un modo aislado futuro. La validación del micrófono en dispositivos objetivo sigue pendiente. | Desde DEC-27, BDD-03 queda aplazado, BDD-04 es histórico y BDD-02 ya no depende de process-loopback. Histórico: la implementación usa PID raíz + `INCLUDE_TREE`, PCM16 estéreo a 44.1 kHz. T-23 observó muestras de magnitud 1 en el PID 46308, con RMS por paquete p50/p95/máximo 0.000015 y pico PCM 1, menor que el gate 0.008, sin voz confirmada. La comparación con el medidor de sesión se hizo después en una llamada real: SlimCore reproducía con picos de 0.36–0.61 mientras process-loopback recibía RMS 0.00002, lo que reproduce el síntoma del issue #414 sin identificar la causa (sección 3.3). El adaptador real, apuntado a un proceso no Teams, excluyó un proceso distractor simultáneo en ambas rondas (sección 3). No se guardaron audio ni texto. |
| DEC-08 | Acordar latencia/calidad, hardware mínimo y presupuestos de recursos. Las dos rondas del 2026-10-20 optimizan sin umbrales; la RAM libre condiciona mucho el RTF, la precarga (DEC-18) ocupa memoria desde el arranque y la configuración de la segunda ronda solo se ha medido con el portátil enchufado. | No se establecen umbrales en BDD-05, BDD-23, BDD-27, BDD-28, BDD-29 ni en la sección 3. |
| DEC-09 | Acordar empaquetado y estrategia de entrega de pesos tras revisar licencias. | No se declara distribución final. |

**Decisiones confirmadas aplicadas:** DEC-01 (escritorio Windows local, sin bot), DEC-02 (audio de la llamada y micrófono como orígenes separados; exclusión de otras aplicaciones aplazada por DEC-27), DEC-03 (nombres automáticos como requisito), DEC-04 (sin persistencia ni historial), DEC-05 (selector ES↔EN sin valor predeterminado), DEC-10 (fallback acústico/local autorizado, sin sustituir identidad real), DEC-12 (cola por duración que descarta lo más antiguo sin reiniciar el ASR), DEC-18 (precarga y calentamiento antes de Play), DEC-19 (traducción y etiquetado fuera del hilo de reconocimiento), DEC-20 (un único hilo ASR por turnos), DEC-21 (contexto derecho RNNT 1), DEC-22 (ajuste de hilos y exclusión de EcoQoS), DEC-23 (pre-roll), DEC-24 (endpointing de 300 ms), DEC-25 (traducción provisional), DEC-26 (MT voraz y recogida de eventos cada 20 ms), DEC-27 (captura de toda la salida elegida, con aviso visible y sin cambio de modo en silencio; aislamiento aplazado) y DEC-28 (en llamadas 1 a 1, nombre de la otra persona leído del título de la ventana de Teams y nombre del micrófono desde la cuenta de Windows, como solución provisional y cobertura parcial de RF-05). DEC-20 a DEC-26 se confirmaron el 2026-10-20 de forma genérica, no punto por punto, y DEC-20 a DEC-23 y DEC-26 nacieron como propuestas del coordinador. La vía técnica de DEC-03 y la validación en una llamada real de la captura de DEC-02 y DEC-27 permanecen pendientes aunque el requisito de producto esté confirmado. El aviso de retraso de BDD-29 es una propuesta del coordinador implementada que el SDD v0.7 registra en DEC-25; sus valores no son requisitos de aceptación.
