# Propuesta: palabra de activación "Oye robot" (13-nov-2026, borrador para visto bueno del adulto)

Estado: **solo propuesta; no se ha instalado ni entrenado nada, la placa no se ha tocado.**

## Punto de partida (leído en el código)
- `tareaVoz` (núcleo 0) **ya lee el micrófono I2S siempre** (16 kHz, 32 bits → 16 bits) y tira el audio si no se toca. Un detector local puede alimentarse de esas mismas muestras sin tocar el I2S ni los pines 4/5/6.
- La grabación, el envío (TLS anticipado, streaming) y la respuesta ya funcionan: la activación solo tiene que "hacer de toque" (llamar al mismo camino) con un fin de grabación por silencio en vez de por soltar.
- Compilado hoy (v0.6.0): 1,34 MB de flash (42 % de la ranura de 3 MB) y 68 KB de RAM estática (20 %). PSRAM de 8 MB casi libre (usa ~2,6 MB). Hay margen.
- `atenderVoz()` en `loop()` es lo único que toca pantalla/servo: la cara "escuchando" se añade ahí.

## Opciones
| | (a1) microWakeWord en la placa | (a2) ESP-SR WakeNet | (a3) Edge Impulse | (b) servidor, audio continuo | (c) híbrido (local + verificar en servidor) |
|---|---|---|---|---|---|
| Privacidad | Todo local; sale audio solo tras activarse | Local | Local en uso, pero el entrenamiento sube voz de personas a un tercero | **Descartada**: audio continuo del niño a la nube | Local, pero un falso positivo manda audio al servidor |
| CPU/RAM S3 | Modelo ~50-60 KB, arena ~20-40 KB, frontal de espectrograma; ESPHome lo corre en S3 con PSRAM junto a otras tareas (estimo 10-20 % de un núcleo; **a medir**) | Más pesado, usa partición de modelos | Medio | Casi nada en la placa, pero Wi-Fi continuo | Igual que a1 |
| "Oye robot" en español | Se entrena con voces sintéticas (Piper tiene voces es_ES/es_MX) + aumentos; gratis, código abierto | **Palabra propia = proceso de personalización de Espressif**: contacto comercial, precio no publicado, ≥20.000 muestras si es con grabaciones propias; el español es "planeado", no listado | Hay que grabar cientos de ejemplos reales | Whisper `base` o texto: se podría, pero con voz de niño falla ya hoy | — |
| Falsos +/- con voz de niño | Se mitiga entrenando con voces agudas (cambio de tono) y, opcionalmente, grabaciones reales del niño **que se quedan en el PC** | Bueno si existiera el modelo | Depende de los datos | Whisper confunde | Reduce falsos + a costa de privacidad |
| Riesgo principal | **Integración**: correr TFLite Micro en Arduino con core 3.3.12 (hay que hacer una prueba de humo antes) | Dependencia de Espressif | Datos/privacidad | Privacidad | Privacidad |

## Recomendación: (a1) microWakeWord, detección 100 % local
Es la única que cumple "no transmitir audio continuo", es gratis, el español se consigue entrenando nosotros, y la placa tiene margen. ESP-SR queda como plan B si microWakeWord no alcanza (habría que pedir la palabra a Espressif). La opción (c) la dejo descartada por defecto: un falso positivo no debe mandar audio de la casa al servidor. Los falsos positivos se contienen sin red: confirmación con "Sí, te escucho", y si en 5 s no hay habla vuelve a reposo en silencio.

## Diseño (lo que implementaría)
1. **Detector** (`palabra.h`, dentro de `tareaVoz`, solo en `VOZ_REPOSO` y no pausada por OTA): mismas muestras del micrófono → frontal de espectrograma (40 canales, paso de 10 ms) → modelo streaming int8 → probabilidad media en ventana deslizante contra un umbral. Se apaga mientras piensa/habla (evita que se active con su propia voz) y durante OTA.
2. **Respuesta "Sí, te escucho"**: WAV corto **precalculado** (edge-tts, voz del robot) embebido en el firmware (~40-60 KB de flash): suena al instante, sin red. Se genera con un script en `voz\`.
3. **Cara "escuchando"** (nueva `VOZ_ESCUCHANDO` ya existe; añado un modo manos libres): ojos atentos + cuello quieto; icono pequeño en la esquina cuando el manos libres está activo (indicador de privacidad visible).
4. **Ventana de escucha**: tras el aviso, grabar con corte por silencio (energía relativa al ruido de fondo; fin tras ~1,0 s de silencio con al menos 0,3 s de habla; si no hay habla en 5 s → cancelar y volver a reposo; máximo 10 s). Se abre la conexión TLS al activar, en paralelo al aviso. Luego, el camino actual (`vozEnviar`).
5. **Convivencia**: el toque sigue igual y tiene prioridad (tocar durante la ventana toma el mando); `vozPausada` apaga el detector en OTA; consulta de versiones y cuenta regresiva solo con `VOZ_REPOSO` (ya es así); sin tocar `emociones.h` ni pines; comandos serie `manos on|off` (guardado en NVS) como interruptor para los padres.
6. **Medición antes de dar por bueno**: uso de CPU del núcleo 0 con el detector activo, 0 pausas de cara, tasa de falsos positivos con TV/música de fondo, y aciertos con voz de adulto y con voz aguda.

## Orden de trabajo propuesto (con puntos de parada)
- **P0 (seguro, sin tocar la placa):** prueba de humo en PC: compilar TFLite Micro + el frontal con `arduino-cli` para la S3 y comprobar tamaño y que enlaza. Necesita instalar una librería (ver abajo). Pido tu visto bueno.
- **P1 (pesado, pido visto bueno):** entrenar "oye robot" con el procedimiento de microWakeWord: Piper en español (varias voces + cambio de tono para voz infantil), ruido de fondo y negativos públicos (varios GB de descarga), idealmente en una GPU (Colab es un servicio de terceros: **solo datos sintéticos, nada del niño**). Resultado: un `.tflite` de decenas de KB.
- **P2:** simulación en PC (mismo modelo contra audios de prueba: positivos sintéticos con voz aguda, ruido, TV, hablar de otra cosa) para elegir el umbral.
- **P3:** firmware: detector + aviso + ventana de escucha. Compilar y **mostrarte el diff de `robot_rostro.ino` y `voz.h`**; subir a la placa solo con tu visto bueno explícito (OTA local; no publico al servidor).
- **P4:** pruebas con la placa y ajuste del umbral; recién después, decidir si se publica por OTA del servidor (firmada) con tu visto bueno.

## Lo que necesito de ti
1. ¿De acuerdo con (a1) microWakeWord, todo local?
2. ¿Puedo instalar en el PC (en carpetas aparte, sin tocar el proyecto) lo necesario para entrenar: Python con TensorFlow, Piper y los conjuntos de datos (varios GB)? ¿O prefieres otro sitio (tu GPU, Colab solo con datos sintéticos)?
3. ¿Quieres además grabar al niño diciendo "oye robot" para afinar? (opcional; se quedarían solo en tu PC, es tu decisión como padre).
4. ¿La frase es "Oye robot" o prefieres el nombre del robot ("Oye <nombre>")? Un nombre propio de 4-5 sílabas suele dar menos falsos positivos que una palabra común.
5. Falso toque conocido al arrancar: lo aprovecharía para ignorar el toque ~2 s tras el arranque (pendiente de higiene); ¿lo incluyo?

Riesgos abiertos: (1) integración de TFLite Micro en el core 3.3.12 (se descubre en P0); (2) con voz de niño no hay cifras hasta probar de verdad; (3) el CPU compartido del núcleo 0 con TLS: si se nota, se mueve el detector al núcleo 1 a baja prioridad o se pausa durante el apretón TLS.

Fuentes consultadas: [Micro Wake Word (ESPHome)](https://esphome.io/components/micro_wake_word.html), [microWakeWord (OHF-Voice)](https://docsearch.algolia.com/mcp/docs/repo/ohf-voice/micro-wake-word), [Personalización ESP-SR](https://docs.espressif.com/projects/esp-sr/en/latest/esp32p4/wake_word_engine/ESP_Wake_Words_Customization.html), [ESP-SR 2.5.0](https://components.espressif.com/components/espressif/esp-sr/versions/2.5.0/readme).
