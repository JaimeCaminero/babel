# Babel

Babel es una aplicación de escritorio local para transcribir y traducir una sesión de Microsoft Teams en inglés o español. Captura el audio renderizado por el proceso de Teams y el micrófono seleccionado como dos fuentes separadas. No usa un bot ni la salida global del ordenador.

El ASR del prototipo usa NeMo-Speech.cpp v0.2.0 mediante su C ABI, dentro del proceso y configurado explícitamente para CPU. La traducción usa CTranslate2 local en ambos sentidos. Whisper, Ollama, GPU y servidores de inferencia no forman parte de esta ruta. El texto y el audio de la sesión viven en memoria y se descartan al detener o cerrar Babel.

## Estado comprobado

- La interfaz, selección explícita EN→ES o ES→EN, dos colas y streams de ASR separados, hipótesis provisionales y traducción de resultados confirmados están implementados.
- La suite `unittest` pasa 40/40 pruebas. Incluye pruebas sintéticas de los gates/UI, tres pruebas T-08 de diagnóstico process-loopback, dos pruebas de error ASR y tres pruebas T-56 de RMS/disposición por origen y limpieza. No demuestra voz real ni captura de Teams.
- El adaptador real cargó la DLL NeMo y el modelo Q8_0 en CPU. `tools/nemo_streaming_smoke.py --paced` procesó TTS efímera a bloques de 160 ms en los consumidores de Teams y micrófono simultáneamente: obtuvo dos mensajes finales traducidos por fuente, tanto EN→ES como ES→EN. Es evidencia sintética de ASR/MT y streams concurrentes; no prueba captura WASAPI ni una llamada real.
- En el clip inglés sintético, la sonda del adaptador midió 80 ms de mediana y 90 ms en p95 por envío de bloque y lectura de resultados, en este PC Intel Core i5-13400F. La cifra no es latencia de extremo a extremo de Teams ni pronóstico para el Core Ultra 7.
- Una sonda efimera de process-loopback de 10 s observo muestras PCM no nulas en 997/997 paquetes, pero ninguna alcanzo magnitud 262 (aprox. RMS normalizado 0,008); no se confirmo habla. Una sesion integrada anterior de 20 s obtuvo cero hipotesis y cero mensajes finales. No se ha repetido una llamada real despues del ajuste estereo ni se ha validado ASR con voz de Teams.
- El modelo de embeddings puede mostrar «Participante N» o «Voz sin clasificar». No son nombres de Teams y no separan con fiabilidad cada turno. En una repetición sintética, el primer mensaje corto quedó sin clasificar y el segundo recibió «Participante 1»; esto no prueba estabilidad. RF-05, la identificación automática con nombres reales, sigue bloqueada.
- Esta build corre en CPU. OpenVINO/NPU no está implementado ni medido; la prueba requiere el portátil Core Ultra 7, su SKU y su driver.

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
2. Abre Babel, elige el micrófono, escribe el nombre que debe etiquetar ese micrófono y selecciona una dirección en el desplegable. No hay dirección predeterminada.
3. Pulsa **Iniciar sesión en directo**. Babel abre la entrada de micrófono y el process-loopback de Teams por separado. Habla o pide a la otra persona que hable.
4. Babel actualiza una tarjeta provisional mientras reconoce. Cuando el ASR confirma el segmento, añade su traducción local. Una pausa de aproximadamente 800 ms permite cerrar una frase; ese ajuste aún requiere probarse en una llamada real.
5. Pulsa **Detener y descartar** para borrar mensajes y buffers temporales.

Si process-loopback falla, Babel informa del error y se detiene; no captura todo el audio del ordenador. La interfaz muestra, por separado para Teams y el micrófono, el RMS del último bloque y si realmente se omitió o se envió al ASR. Antes de una emisión ASR activa, RMS menor que 0.008 se omite; durante una emisión activa, también se envían bloques bajos para cerrar la frase. RMS igual o mayor que 0.008 se envía. El nivel no confirma voz inteligible. Si una cola se satura, la app avisa de que puede faltar parte de una frase.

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
