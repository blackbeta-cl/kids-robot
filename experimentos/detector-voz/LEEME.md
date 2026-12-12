# Detector de comandos de voz ("oye robot") — EN PAUSA

Trabajo experimental guardado tal como quedó. No forma parte del firmware ni del servidor y no se compila ni se prueba en CI.

## Qué hay
- `PLAN.md`: propuesta y opciones comparadas. `CONTINUAR.md`: traspaso con los pasos pendientes.
- `inscripcion_pc.py`: detector "por inscripción" (MFCC + DTW), sin entrenar.
- `grabar_largo.py`, `cortar_largo.py`, `captura_conversacion.py`: grabar con el micrófono de la placa.
- `generar_muestras.py`, `entrenar_colab*.ipynb`, `probar_modelo.py`: entrenar y medir modelos microWakeWord.
- `firmware/palabra.h`: detector dentro de la placa.

## Qué no está aquí, a propósito
Audios, grabaciones, modelos `.tflite` y el `.h` generado con ellos (`palabra_modelos.h`, incluye un modelo de un tercero).
Para regenerarlo: `modelos_a_cabecera.py`. Los nombres e IP se reemplazaron por genéricos.

## Estado
En las pruebas en la placa ningún modelo se activó de forma fiable. Las mediciones anteriores al firmware 0.8.5 no valen:
la placa perdía audio. Con datos buenos falta volver a medir. Las rutas de los scripts suponen la distribución original
(`robot/palabra` junto a `robot/robot_rostro`), así que habrá que ajustarlas al retomarlo.
