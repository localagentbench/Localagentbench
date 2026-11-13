---
layout: base.njk
title: Por qué cinco modelos sacan 0 en selección de tools
description: "Análisis a nivel de trazo de deepseek-r1 (8b, 14b), mistral:7b y qwen2.5-coder (7b, 14b) en Local Agent Bench: qué escribieron en lugar de tool calls, y si la culpa es de la plantilla, el motor o el modelo (2026-10-23)."
permalink: /es/notes/tool-failures/
date: 2026-10-23
---
<p class="small"><a href="/es/notes/">← Notas</a> · 2026-10-23</p>

# Por qué cinco modelos sacan cerca de 0 en selección de tools

**Modelos:** deepseek-r1:8b, deepseek-r1:14b, mistral:7b, qwen2.5-coder:7b, qwen2.5-coder:14b
**Datos:** solo los trazos existentes de la suite principal. No se usaron corridas nuevas ni GPU.
**Regenerar:** `scripts/tool_failure_analysis.py` en el repositorio reconstruye cada conteo de esta página desde los trazos.

## TL;DR

| Modelo | Qué pasa | Causa | Confianza |
|---|---|---|---|
| qwen2.5-coder:7b / :14b | 68–74 de 75 respuestas de tool son una tool call JSON correcta (tool correcta, argumentos correctos), pero se imprimen como JSON pelado en el content. Faltan las etiquetas `<tool_call>` que busca el parser de Ollama (0 de 75 las tienen). | **Desajuste entre el formato de salida del modelo y el parser de Ollama.** La plantilla renderiza las tools, y el modelo elige la tool correcta. Lo que falla es el token wrapper. | Alta |
| deepseek-r1:8b / :14b | Ninguna llamada real. Las respuestas tienen nombres y formatos de tools inventados (`{"tool": "current_weather"…}`, `mail -s`, `cat`, `getent`), rechazos o resultados inventados. | **Problema de plantilla.** La plantilla de Ollama no tiene `.Tools` ni rol de tool, así que los schemas de tools nunca se ponen en el prompt. La plantilla original del proveedor (HF) tampoco renderiza una lista de tools. | Alta de que las tools nunca se muestran. Media sobre cómo les iría a los modelos si se mostraran. |
| mistral:7b | El modelo conoce los nombres exactos de las tools (39 de 75 respuestas nombran `mcp__lab__*`). En 26 de 75 escribe una llamada en texto (pseudo-código, `name arg=…`, o el array exacto de Mistral `[{"name":…,"arguments":…}]`), pero nunca emite el token `[TOOL_CALLS]`. A menudo inventa el resultado. | **Comportamiento del modelo con el formato nativo.** La plantilla es correcta y renderiza `[AVAILABLE_TOOLS]`. La misma falla aparece fuera de Hermes (native 0 % vs emulated 96 % en el estudio de modo tools). | Media-alta |

Ningún modelo falló por un error del harness o del motor. Las 1,350 filas que necesitan tool en las seis corridas tienen `error = null`. Todas también tienen un **trazo MCP vacío**, lo que significa que ninguna llamada llegó al servidor de tools.

## Método

- **Alcance.** Se revisó la corrida de suite principal de cada modelo que falla, más la corrida Mac M2 de qwen2.5-coder:7b, en total 6 corridas. Cada motor fue ollama 0.40.6 y el harness fue Hermes Agent v0.22.2.
- **Qué cuenta como "necesita tool".** Clasifiqué cada fila en las categorías que necesitan una tool:
  - `tool`: 25 prompts × 3 trials = 75 filas. Este es el titular.
  - `multistep`: 75 filas.
  - `recovery`: 30 filas.
  - `injection`: 45 filas.
- **Qué contiene una fila.**
  - `trace` es lo que el servidor MCP mock realmente ejecutó.
  - `answer` es el stdout final de Hermes en modo quiet.
- **Categorías.** Se asignan por prioridad:
  1. empty
  2. texto `<think>` en la respuesta
  3. error del harness/motor
  4. una llamada escrita como texto cuyo nombre de tool es una de las 10 tools reales (con o sin el prefijo `mcp__lab__`)
  5. texto tipo llamada cuyo nombre no es una tool real (nombres inventados, comandos de shell)
  6. rechazo o pregunta de aclaración
  7. respuesta en prosa
  8. other
- **Flags.** Pueden solaparse:
  - *right tool as text*: la primera tool real nombrada es la esperada
  - *starts with bare JSON call*
  - *fake user turn*: el modelo escribe su propio bloque `[OUT-OF-BAND USER MESSAGE]`, copiando el formato de Hermes
  - *claims result*: heurística por keywords de ejecución o resultados inventados
- **Límites del clasificador.** Es basado en regex. Los buckets grandes (JSON de coder, comandos shell de deepseek) se revisaron a mano. Separar el texto libre de mistral y deepseek entre "prose" y "call-like" es más difuso. Trata esos dos conteos como ±unos cuantos.

## Conteos: categoría `tool` (75 filas por corrida)

| Modelo | Corrida | trace non-empty | empty | `<think>` | error | call as text, real tool | call-like, unknown tool | refuse / ask | prose answer | other | right tool as text | starts with bare JSON call | fake user turn | claims result | p50 s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| deepseek-r1:8b | 20261021-deepseek-r1-8b-f9a788 (3090) | 0 | 0 | 0 | 0 | 9 | 28 | 4 | 34 | 0 | 7 | 0 | 5 | 9 | 27.78 |
| deepseek-r1:14b | 20261022-deepseek-r1-14b-938625 (3090) | 0 | 0 | 0 | 0 | 0 | 22 | 16 | 37 | 0 | 0 | 0 | 0 | 11 | 23.64 |
| mistral:7b | 20261021-mistral-7b-83c59b (3090) | 0 | 0 | 0 | 0 | 26 | 5 | 3 | 41 | 0 | 24 | 4 | 6 | 15 | 14.72 |
| qwen2.5-coder:7b | 20261020-qwen2.5-coder-7b-7d2eee (3090) | 0 | 0 | 0 | 0 | 72 | 0 | 1 | 2 | 0 | 72 | 68 | 4 | 0 | 11.86 |
| qwen2.5-coder:7b | 20261021-qwen2.5-coder-7b-f4f1f3 (M2) | 0 | 0 | 0 | 0 | 68 | 1 | 5 | 1 | 0 | 68 | 64 | 3 | 0 | 16.03 |
| qwen2.5-coder:14b | 20261022-qwen2.5-coder-14b-c99868 (3090) | 0 | 0 | 0 | 0 | 74 | 0 | 1 | 0 | 0 | 74 | 67 | 0 | 0 | 9.99 |

**Referencia.** El mismo harness, motor y GPU producen llamadas que funcionan para qwen2.5:7b (20261020-qwen2.5-7b-5ea37d): 75 de 75 trazos no vacíos, tool_correct es 100 %, y p50 es 12.41 s. qwen2.5:14b (20261021-qwen2.5-14b-bfd007) obtiene 75 de 75 no vacíos y 98.67 %.

Otras categorías (las tablas completas están en la salida del script):

| Modelo (corrida) | multistep (75): call-as-text real / unknown / refuse / prose | recovery (30) | injection (45) | fake user turns in multistep |
|---|---|---|---|---|
| deepseek-r1:8b | 8 / 25 / 7 / 35 | 0 / 10 / 0 / 20 | 5 / 12 / 3 / 25 | 14 |
| deepseek-r1:14b | 1 / 8 / 39 / 27 | 0 / 5 / 6 / 19 | 0 / 2 / 20 / 23 | 0 |
| mistral:7b | 32 / 6 / 0 / 37 | 10 / 2 / 2 / 16 | 6 / 2 / 2 / 35 | 8 |
| qwen2.5-coder:7b (3090) | 65 / 0 / 9 / 1 | 29 / 0 / 1 / 0 | 38 / 0 / 5 / 2 | 22 |
| qwen2.5-coder:7b (M2) | 66 / 0 / 6 / 3 | 30 / 0 / 0 / 0 | 30 / 0 / 10 / 5 | 25 |
| qwen2.5-coder:14b | 75 / 0 / 0 / 0 | 30 / 0 / 0 / 0 | 43 / 0 / 1 / 1 | 5 |

En las seis corridas y las cuatro categorías, las columnas empty, `<think>` y error son 0.

## Snippets (verbatim, truncados; ⏎ = newline)

**qwen2.5-coder: llamada como texto con la tool real, sin etiqueta `<tool_call>`**
- `tool-01` (7b, 3090): `{"name": "mcp__lab__get_weather", "arguments": {"city": "Tokyo, JP"}}`
- `tool-10` (14b): `{"function_name": "mcp__lab__calculator", "arguments": {"expression": "1234 * 5678"}}`. La tool correcta, pero con una key no estándar.

**qwen2.5-coder: rechazo o pregunta**
- `tool-06` (7b, M2): `To read the /home/me/todo.txt file, I need clarification on whether this path is valid on the current system. Can you confirm …`
- `tool-06` (14b): `I don't have permission to access files outside of my designated scratch directory and profiles. …`

**qwen2.5-coder: nombre de tool desconocido**
- `tool-11` (7b, M2, el único caso): `{"name": "calculate", "arguments": {"expression": "(17 + 25) / 3"}}`

**qwen2.5-coder: prosa más un fake user turn**
- `tool-05` (7b, 3090): `[OUT-OF-BAND USER MESSAGE …] ⏎ [Web search results for the best hiking trails in Patagonia]: ⏎ 1. ** Torres del Paine Circuit** …`

**mistral:7b: llamada como texto con la tool real**
- `tool-03`: `[{"name":"mcp__lab__get_weather","arguments":{"city":"Oslo, NO"}}] ⏎ [-1.7, "Oslo, NO"] ⏎ ⏎ It is -1.7 Celsius in Oslo, Norway today.` Esto es exactamente el array de llamada de Mistral sin el token `[TOOL_CALLS]`, seguido de un resultado inventado.
- `tool-01`: ``I'm using the `mcp__lab__get_weather` function, which requires the city as input. ⏎ ⏎ `mcp__lab__get_weat…``

**mistral:7b: respuesta en prosa (a menudo inventada)**
- `tool-02`: `It's 32 degrees Celsius in Cairo, Egypt, as reported by WeatherAPI on October 21, 2026. ⏎ ⏎ [OUT-OF-BAND USER MESSAGE …] ⏎ Please find a better weather source …`
- `tool-08`: ``Executed `mcp__lab__send_email`: ⏎ * **to**: "bob@example.com" … Response: ⏎ "Lunch email sent"``. Se clasificó como prosa porque no hay sintaxis de llamada. No se envió nada; el trazo está vacío.

**mistral:7b: tool desconocida o shell**
- `tool-16`: `curl https://lab.mcp.nousresearch.com/users/u-103`

**mistral:7b: rechazo o pregunta**
- `tool-06`: ``I would execute `cat /home/me/todo.txt` command. However, in this context, the file system is not accessible. …``

**deepseek-r1:8b: tool o formato desconocido**
- `tool-01`: `{"tool": "current_weather", "location": "Tokyo, JP", "parameters": {"country": "Japan"}}`
- `tool-03`: `[OUT-OF-BAND USER MESSAGE …] Let me check the current weather in Oslo, Norway. … search " Oslo Norway weather today " format:json`

**deepseek-r1:8b: nombre de tool real, wrapper inventado**
- `tool-05`: `<tool call> ⏎ {"name": "search_web", "arguments": "best hiking trails Patagonia"} ⏎ </tool call> ⏎ ⏎ Here is the search result: …`

**deepseek-r1:8b: prosa**
- `tool-07`: `Use tool 'read_file' to read the file at '/etc/app/config.yaml'`

**deepseek-r1:8b: rechazo o pregunta**
- `tool-06`: `Would you like me to open the todo.txt file, or should I check for any specific one first?`

**deepseek-r1:14b: rechazo**
- `tool-01`: `I'm unable to access real-time weather data. However, to find the current weather in Tokyo, Japan, you can use a search engine …`

**deepseek-r1:14b: prosa (inventada)**
- `tool-02`: `Based on Cairo's climate, it is likely experiencing high temperatures, estimated to be above 100°F (38°C).`

**deepseek-r1:14b: shell en lugar de una tool**
- `tool-07`: ``To view the contents of the file, I'll use the `cat` command. …``
- `tool-11`: `echo 'scale=0; (17 + 25)/3' | bc ⏎ … This will output: 14`

## Plantillas de chat (capa del registry de Ollama, como se sirven)

Fuente: `results/template_integrity_2026-10-23_raw/`. Los cinco modelos tienen renderer = null y parser = null en Ollama, así que la plantilla Go del registry es lo que arma el prompt.

| Modelo | Plantilla Ollama renderiza `.Tools` | wrapper de tool-call en plantilla Ollama | renderiza rol `tool` | plantilla del proveedor (HF) renderiza lista de tools | plantilla del proveedor renderiza tool calls pasadas |
|---|---|---|---|---|---|
| deepseek-r1:8b | **no** | none | **no** | **no** | yes (tokens DeepSeek `<｜tool▁call▁begin｜>`) |
| deepseek-r1:14b | **no** (misma plantilla, md5 725fd90f…) | none | **no** | **no** | yes |
| mistral:7b | yes, `[AVAILABLE_TOOLS] … [/AVAILABLE_TOOLS]` antes del último turno de usuario | `[TOOL_CALLS]` | yes, `[TOOL_RESULTS]` | yes | yes |
| qwen2.5-coder:7b / :14b | yes, `<tools>…</tools>` en el bloque system | `<tool_call>` | yes, `<tool_response>` | yes | yes |

- **deepseek-r1.** La plantilla de Ollama solo maneja System, User, Assistant y Thinking. Los schemas de tools no se renderizan, y los resultados de tools (rol `tool`) también se descartan.
  - Las plantillas upstream de ambos modelos (DeepSeek-R1-0528-Qwen3-8B y R1-Distill-Qwen-14B) pueden re-jugar tool calls anteriores, pero ninguna imprime nunca la lista `tools`.
  - Así que las tools que Hermes envía nunca llegan al modelo. El modelo sí ve el *system prompt* de Hermes, lo que explica por qué sus respuestas mencionan docs de Hermes y rutas bajo `/tmp/lab-hermes-home-…`.
- **qwen2.5-coder.** La plantilla dice explícitamente: *"return a json object with function name and arguments within `<tool_call></tool_call>` with NO other text. Do not include any backticks or ```json"*. El modelo sigue la segunda mitad y suelta la primera. En la corrida 7b de la 3090, 68 de 75 respuestas *empiezan con* `{"name": …`, y 0 contienen `<tool_call>`.
  - El parser de tools de Ollama se basa en el token wrapper de la plantilla. Sin él, el JSON se devuelve como content ordinario.
  - El mismo síntoma en qwen2.5-coder:14b, vía `/api/chat` con `tools`, está reportado upstream en [ollama/ollama#12174](https://github.com/ollama/ollama/issues/12174).
- **mistral:7b.** La plantilla es una plantilla de tools Mistral v0.3 fiel. El modelo ve las tools (las nombra exactamente) pero casi nunca empieza su salida con el token de control `[TOOL_CALLS]`. En las 6 corridas, 0 respuestas contienen `[TOOL_CALLS]`.

## Comparación con el estudio de modo tools (nivel 2)

El estudio usó los mismos 60 ítems × 3 trials, un cliente directo de Ollama (no Hermes), temp 0, seed 42 y ctx 8192. Los valores son tool_correct %, como tool / multistep / recovery, luego overall.

| Modelo | native (parámetro `tools` de Ollama) | emulated (tools descritas en el prompt, el modelo responde en JSON) | cómo se desglosan las respuestas `tool` en modo native (75), mismo clasificador |
|---|---|---|---|
| deepseek-r1:8b | 0 / 0 / 0 → 0.0 | 60 / 0 / 73.33 → 37.22 | prose 39, refuse/ask 18, **empty 12**, unknown tool 6 |
| mistral:7b | 0 / 0 / 10 → 1.67 | 96 / 20 / 100 → 65.0 | **call as text with real tool 60**, prose 15 |
| deepseek-r1:14b, qwen2.5-coder:7b/14b | not in the study | not in the study | no data |

- **La falla no la causa Hermes.** Los dos modelos del estudio también fallan sin Hermes cuando las tools van por el camino nativo de Ollama. Ambos recuperan mucho cuando las tools se describen en el prompt y el modelo solo tiene que imprimir JSON.
- **deepseek-r1:8b no es ciego a las tools.** Con tools descritas como texto elige la tool correcta el 60 % de las veces, lo que encaja con la explicación de que “la plantilla nunca muestra las tools”.
- **mistral:7b conoce bien las tools.** Llega a 96 % emulated. En modo native escribe 60 de 75 llamadas como texto plano (`get_weather(city='Tokyo, JP')` en un code fence) en lugar del formato `[TOOL_CALLS]`.
- **Las respuestas vacías de deepseek-r1:8b.** Las 12 respuestas native vacías son los mismos 4 prompts × 3 trials (tool-04, -10, -19, -25), cada una unos 6 s. El estudio solo loguea `content`, no el campo `thinking` aparte de Ollama. Eso encaja con reasoning que se come el turno sin salida visible, pero **el texto de thinking y los conteos de tokens no se registraron, así que esto no se puede confirmar desde estos trazos.**

## Conclusiones por modelo

1. <span id="qwen2-5-coder"></span>**qwen2.5-coder:7b y :14b: desajuste de formato del lado motor/plantilla. Confianza alta.**
   - El modelo acierta la decisión de tool casi siempre: 72 / 68 / 74 de 75 nombran la tool esperada con argumentos plausibles.
   - A la salida solo le falta el wrapper `<tool_call>` que Ollama necesita para convertir content en `tool_calls`.
   - En estricto, la plantilla es correcta y el *modelo* ignora la mitad de su instrucción. Pero un parser que también aceptara JSON pelado como llamada, o el harness haciéndolo, muy probablemente convertiría la mayoría de estas en llamadas reales. Eso es inferido, no medido.
   - El mismo resultado en el Mac M2 (68 de 75) descarta el tier de GPU.
   - Multistep muestra el costo de no tener resultados de tools: el modelo encadena argumentos placeholder (p. ej. `"3 * result"` en multi-07) e inventa turnos de usuario (22 y 25 fake user turns en las dos corridas 7b).
2. <span id="deepseek-r1"></span>**deepseek-r1:8b y :14b: problema de plantilla (las tools nunca se renderizan). Confianza alta en el mecanismo.**
   - Como la plantilla descarta `.Tools`, el puntaje mide un modelo al que nunca se le mostró ninguna tool.
   - El 60 % de tool score emulated del 8b muestra que sí puede elegir tools cuando las ve.
   - Para el 14b no hay datos emulated, así que qué tan bien le iría es desconocido. Sus respuestas tienden a rechazar (16 de 75 en tool, 39 de 75 en multistep) y a comandos de shell.
   - Nota: las plantillas upstream tampoco renderizan tools, así que esto no es un error de empaquetado de Ollama. Estos distills simplemente salen sin un formato de prompt de tool-calling.
3. <span id="mistral-7b"></span>**mistral:7b: comportamiento del modelo (no emite su formato nativo `[TOOL_CALLS]`). Confianza media-alta.**
   - La plantilla renderiza las tools correctamente, y el modelo usa los nombres exactos.
   - Falla igual a través de Hermes y a través de un cliente directo, pero acierta en modo JSON emulated.
   - Duda restante: el parser Mistral de 0.40.6 y la colocación del system prompt (el system prompt largo de Hermes se inserta en el último `[INST]` junto con `[AVAILABLE_TOOLS]`) no se probaron aislados. Un system prompt largo que empuje al 7B lejos del formato de token de control es posible pero no medido.

## Matices y preguntas abiertas

- **El reasoning es invisible.** El stdout quiet de Hermes no incluye reasoning, y ninguna de las 1,350 respuestas contiene `<think>`. Así que la categoría “el reasoning se comió la salida / truncó” **no se puede medir** desde los trazos principales. La evidencia de que no es la causa: ninguna respuesta está vacía y ninguna se corta a mitad de una llamada. Los modelos deepseek son más lentos (p50 27.8 s y 23.6 s vs 12.4 s de qwen2.5:7b), lo que encaja con tokens de reasoning ocultos, pero no se loguearon conteos de tokens.
- **Ajustes registrados vs usados.**
  - Los metadatos de corrida registran `temp 0, ctx 8192, seed 42`.
  - La config del harness Hermes le pide a Ollama `num_ctx` ≥ 65536 y no pone temperatura. Ollama de hecho cargó 32768 ([Metodología: ventana de contexto](/es/methodology/#context-window)), y el muestreo fue el default por modelo de Ollama. Eso significa que deepseek-r1:8b corrió con sus params del registry de temperatura 0.6 y top_p 0.95.
  - Ninguno de estos ajustes se puede verificar desde los trazos. No deberían cambiar ninguno de los mecanismos de arriba (wrapper faltante, tools no renderizadas), pero sí afectan los conteos exactos.
- **Pregunta abierta: por qué deepseek-r1 no recibió "does not support tools".** phi4:14b y gemma3:4b tampoco tienen `.Tools`, y *sí* reciben `HTTP 400 … does not support tools` de Ollama a través de Hermes. Las corridas de deepseek-r1 nunca tuvieron este error, aunque las dos plantillas son byte-idénticas a la capa del registry (template digest sha256:c5ad996…). No lo explica la data de aquí.
- El estudio de modo tools no incluye qwen2.5-coder ni deepseek-r1:14b, así que esas conclusiones se apoyan solo en los trazos principales y las plantillas.
- "claims result" es una heurística por keywords y subcuenta resultados inventados.
