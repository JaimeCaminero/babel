# Babel

Babel es una aplicación de escritorio local para transcribir y traducir una sesión de Microsoft Teams en inglés o español. Captura toda la salida de audio del dispositivo que elijas y el micrófono seleccionado como dos fuentes separadas. No usa un bot. Desde el 2026-10-20 capta **todo lo que suena en esa salida, no solo Teams**: en este portátil, el process-loopback de Teams Desktop daba silencio. Evita reproducir otros sonidos durante la llamada.

El ASR del prototipo usa NeMo-Speech.cpp v0.2.0 mediante su C ABI, dentro del proceso y configurado explícitamente para CPU. La traducción usa CTranslate2 local en ambos sentidos. Whisper, Ollama, GPU y servidores de inferencia no forman parte de esta ruta. El texto y el audio de la sesión viven en memoria y se descartan al detener o cerrar Babel.

## Estado comprobado

- La interfaz, selección explícita EN→ES o ES→EN, dos colas y streams de ASR separados, hipótesis provisionales y traducción de resultados confirmados están implementados.
- Pipeline en tiempo real (2026-10-20): Babel precarga y calienta ASR, traducción y embeddings al abrirse, antes de pulsar Play. Un único hilo ASR atiende Teams y micrófono por turnos, con un stream por fuente y paso RNNT de 160 ms. Una pausa de 300 ms cierra la frase. La traducción y las etiquetas de voz van en otro hilo, que también traduce el texto provisional mientras se habla; esa traducción se marca como provisional hasta que llega la definitiva. Cada fuente guarda hasta 10 s de audio pendiente; si se llena, descarta lo más antiguo sin reiniciar el reconocedor y lo avisa. Al arrancar, fija `OMP_NUM_THREADS` a los núcleos más rápidos (salvo que ya esté definido) y saca el proceso del modo de ahorro EcoQoS.
- La suite `unittest` pasa 92/92 pruebas. Incluye pruebas sintéticas de los gates/UI, cola por duración, hilo ASR único, traducción fuera del hilo ASR, pre-roll, precarga y diagnóstico process-loopback. No demuestra voz real ni captura de Teams.
- Prueba en vivo sin Teams en el portátil Intel Core Ultra 7 255U, con batería (2026-10-20): un proceso reproducía voz TTS por el altavoz y otro proceso reproducía otra frase a la vez. Process-loopback del primer PID capturó solo su audio, y a la vez se inyectó otra voz en la fuente micrófono. En EN→ES y ES→EN salieron las frases completas y traducidas, sin desbordamientos y sin rastro del otro proceso. Con los ajustes de latencia y el portátil enchufado: texto y traducción provisionales ~0,75 s tras empezar la voz; traducción definitiva 0,7–0,9 s tras terminar la frase. Coste: una pausa corta puede partir una frase en varios mensajes, y los trozos cortos quedan más a menudo como «Voz sin clasificar». No es Teams ni voz humana.
- El adaptador real cargó la DLL NeMo y el modelo Q8_0 en CPU. `tools/nemo_streaming_smoke.py --paced` procesó TTS efímera a bloques de 160 ms en los consumidores de Teams y micrófono simultáneamente: obtuvo dos mensajes finales traducidos por fuente, tanto EN→ES como ES→EN. Es evidencia sintética de ASR/MT y streams concurrentes; no prueba captura WASAPI ni una llamada real.
- En el clip inglés sintético, la sonda del adaptador midió 80 ms de mediana y 90 ms en p95 por envío de bloque y lectura de resultados, en este PC Intel Core i5-13400F. La cifra no es latencia de extremo a extremo de Teams ni pronóstico para el Core Ultra 7.
- Una sonda efimera de process-loopback de 10 s observo muestras PCM no nulas en 997/997 paquetes, pero ninguna alcanzo magnitud 262 (aprox. RMS normalizado 0,008); no se confirmo habla. Una sesion integrada anterior de 20 s obtuvo cero hipotesis y cero mensajes finales. No se ha repetido una llamada real despues del ajuste estereo ni se ha validado ASR con voz de Teams.
- Nombres (2026-10-20): en una llamada 1 a 1, los mensajes remotos llevan el nombre de la otra persona, leído del título de la ventana de llamada de Teams. El micrófono usa el nombre de tu cuenta de Windows, que puedes editar. En reuniones de grupo, o si el título no encaja con el formato esperado, se vuelve a las etiquetas acústicas.
- El modelo de embeddings puede mostrar «Participante N» o «Voz sin clasificar». No son nombres de Teams y no separan con fiabilidad cada turno. En una repetición sintética, el primer mensaje corto quedó sin clasificar y el segundo recibió «Participante 1»; esto no prueba estabilidad. RF-05, la identificación automática con nombres reales, sigue bloqueada.
- El ASR activo corre en CPU. Este branch añade un probe OpenVINO/NPU opt-in, aún no ejecutado en el Core Ultra 7 255U ni integrado con ASR; falta comprobar su driver NPU.

## Requisitos

- Windows x64 y Python 3.12.10.
- Windows 10 build 20348 o posterior para process-loopback.
- Microsoft Teams Desktop, una entrada WASAPI y una llamada activa para probar la captura real.
- Conexión a Internet solo para instalar dependencias y descargar runtime/modelos. Una vez preparados, ASR y traducción funcionan localmente.

## Instalar desde VS Code

Abre una terminal PowerShell en la raíz de Babel. `uv` puede instalar Python 3.12.10 aunque `py -3.12` no esté disponible en Windows:

```powershell
uv python install 3.12.10
uv sync --locked --python 3.12.10
```

`uv sync` crea `.venv` e instala las versiones fijadas en `uv.lock`. Si ya tienes Python 3.12 registrado en el lanzador `py` y quieres usar `pip` en vez de `uv`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m ensurepip --upgrade
.\.venv\Scripts\python.exe -m pip install -e .
```

1. Instala NeMo-Speech.cpp v0.2.0 con backend CPU. El script usa el instalador oficial, no modifica `PATH` y no inicia ningún servidor:

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\install_nemo_speech.ps1
```

2. Descarga el modelo ASR, las dos direcciones de traducción y el modelo de embeddings acústicos:

```powershell
.\.venv\Scripts\python.exe -m babel.prepare_models --asr nemo-streaming --translation both --speakers
```

El modelo ASR Q8_0 ocupa aproximadamente 707 MiB. Los modelos se guardan bajo `.models/`, excluidos del repositorio. La licencia OpenMDW 1.1 y los términos de distribución del modelo NeMo siguen pendientes de revisión; no redistribuyas sus pesos desde Babel.

3. Inicia Babel:

```powershell
.\.venv\Scripts\python.exe -m babel
```

Si instalas el runtime en otra ubicación, define antes de ejecutar:

```powershell
$env:BABEL_NEMO_SPEECH_HOME = "C:\ruta\a\NeMoSpeech"
```

## Probar una sesión

1. Abre Teams Desktop y entra en una llamada de prueba.
2. Abre Babel y espera a «Modelos locales listos» (unos segundos mientras precarga y calienta los modelos). Elige el micrófono, revisa el nombre (viene de tu cuenta de Windows) y selecciona una dirección en el desplegable. No hay dirección predeterminada. Si pulsas Play antes, la sesión espera a que terminen de cargarse.
3. Ya dentro de la llamada, pulsa **Actualizar dispositivos** y elige en **Salida a capturar** el dispositivo por el que oyes la llamada. Con auriculares Bluetooth, si aparece una salida «Hands-Free», es la que usa Teams en la llamada. Pulsa **Iniciar sesión en directo**. Babel abre el micrófono y la captura de esa salida por separado. Usa auriculares: con altavoces, el micrófono también recoge la voz remota y sale duplicada.
4. Babel actualiza una tarjeta provisional con el texto y su traducción provisional mientras reconoce. Cuando el ASR confirma el segmento, la sustituye por el mensaje con la traducción definitiva. Una pausa de unos 300 ms cierra la frase; ese ajuste aún requiere probarse en una llamada real.
5. Pulsa **Detener y descartar** para borrar mensajes y buffers temporales.

Si la captura de la salida falla, Babel informa del error y se detiene. La interfaz muestra, por separado para Teams y el micrófono, el RMS del último bloque y si realmente se omitió o se envió al ASR. Antes de una emisión ASR activa, RMS menor que 0.008 se omite; durante una emisión activa, también se envían bloques bajos para cerrar la frase. RMS igual o mayor que 0.008 se envía, precedido de hasta 320 ms de audio omitido justo antes (pre-roll) para no cortar el inicio de la primera palabra. El nivel no confirma voz inteligible. Si una fuente acumula 1,5 s de audio pendiente, Babel avisa de que va con retraso y retira el aviso al ponerse al día. Si la cola de una fuente supera 10 s de audio pendiente, descarta lo más antiguo sin reiniciar el reconocedor y avisa de que puede faltar parte de una frase.

Para comprobar únicamente que Teams entrega señal aislada, hay una sonda que cuenta paquetes y no guarda audio:

```powershell
.\.venv\Scripts\python.exe .\tools\teams_process_loopback_probe.py --seconds 8 --threshold 1
```

Para repetir las pruebas:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Para comprobar ASR y traducción con TTS sintética en memoria y sin temporizar la entrada:

```powershell
.\.venv\Scripts\python.exe .\tools\nemo_streaming_smoke.py
```

Para comprobar ambos streams simultáneos alimentados a ritmo de 160 ms, que es la opción más parecida al flujo continuo:

```powershell
.\.venv\Scripts\python.exe .\tools\nemo_streaming_smoke.py --paced
```

Este smoke solo usa voz sintética generada en memoria. No requiere llamada, no prueba los dispositivos WASAPI ni confirma la calidad o latencia con voz humana.

Para probar por separado el candidato experimental de diarización local (no está conectado a Babel), descarga primero el modelo Sortformer de unos 102 MiB al caché local:

```powershell
.\.toolcache\NeMoSpeech\bin\nemo-speech.exe pull nvidia/Nemotron-3-Diarization
```

Después ejecuta la sonda con audio TTS sintético en memoria, acompasado a bloques de 160 ms:

```powershell
.\.venv\Scripts\python.exe .\tools\nemo_diarization_probe.py --paced
```

La sonda informa etiquetas anónimas, consistencia en cuatro turnos sintéticos y tiempos exploratorios de segmentos. No utiliza la llamada ni el audio del usuario, no guarda audio y no identifica nombres reales de Teams. Esta prueba no acepta Sortformer para la aplicación; Sherpa sigue siendo el prototipo vigente hasta completar la evaluación de voz real y decidir el cambio. No redistribuyas el peso antes de revisar su licencia OpenMDW 1.1 y condiciones.

## Limitaciones pendientes

- Nombres reales de participantes de Teams asociados a cada turno: no se encontró una API local soportada sin bot que permita esa correlación. Las etiquetas acústicas no cumplen ese requisito.
- Prueba en una llamada real de extremo a extremo con process-loopback, micrófono, otra aplicación reproduciendo audio, parada y una sesión sostenida.
- Prueba de OpenVINO/NPU en el portátil Core Ultra 7. El runtime elegido ahora corre explícitamente en CPU y no se presenta como aceleración NPU.
- Precisión y latencia de voz real, sesiones largas y voces solapadas; todavía no hay umbrales de aceptación acordados.
- Revisión de licencias y empaquetado antes de distribuir Babel o los pesos.
- Historial, base de datos y sesiones anteriores están aplazados; Babel no conserva audio ni transcripciones.

La evaluación de identidad y captura está en [FEASIBILITY.md](docs/FEASIBILITY.md). Las decisiones y trazabilidad están en [SDD](docs/SPEC_SDD.md), [BDD](docs/SPEC_BDD.md) y [TDD](docs/SPEC_TDD.md).
