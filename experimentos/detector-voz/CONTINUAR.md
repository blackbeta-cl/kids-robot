# Continuar: palabra de activación "oye robot" (traspaso del 14-nov-2026)

Para quien siga (Opencode con DeepSeek). Lee antes `CLAUDE.md` (reglas del proyecto) y las últimas líneas del Registro de `PLAN.md`. Habla con el adulto en español, directo, separando "seguro ahora" de "riesgoso después". Si no estás seguro de algo, dilo.

## Estado
- **Firmware 0.8.5 corre en el robot** (192.168.1.100), subido por OTA local. NO está publicado en el servidor y NO está commiteado. Trae `robot_rostro/microfono.h` (tarea de captura sin pérdidas, pasa-altos de 100 Hz, `GET /mic/audio`, contadores `mic_*` en `/estado`). Verificado: `mic_hz` ≈ 16000, `mic_huecos` 0, también durante una conversación por toque. Para volver atrás: la 0.8.4 es el commit `8b8e448`.
- **Decisión del 14-nov-2026 (el adulto): el toque es la activación oficial.** El wake word queda **en pausa**: no se le dedican más sesiones por ahora, reentrenar (camino B) está descartado y más adelante se evaluará una solución preentrenada de terceros (camino C). Los pasos de abajo son el experimento pausado; no hace falta grabarlos ahora. Firmware preparado **0.8.6** (no subido aún): el toque no se acepta hasta 3 s tras arrancar y con el sensor en reposo, descarta grabaciones sin voz y `/estado` informa `voz_armado`, `voz_linea`, `voz_estado`, `toque_cortos`, `toque_sin_voz` y `toque_ultimo_ms` para diagnosticar el TTP223.
- **El detector de "oye robot" está apagado en el firmware** (`PALABRA_ACTIVA 0` por defecto). No hay que encenderlo.
- **La causa de que nada funcionara era que la placa perdía audio** (y una deriva lenta tapaba la voz). Ya está arreglado. Por eso TODAS las grabaciones y mediciones anteriores a la 0.8.5 son inválidas: no las uses para decidir nada. Eso incluye `placa_real/adulto|nino/`, `reales/`, `placa_real/largas/adulto_pos_1794624779*`, `adulto_neg_1794624881*`, `nino_pos_1794624564*` (sin `.json`) y las cifras de modelos del Registro anterior al 14-nov.
- **Datos válidos (solo estos):** `robot/palabra/placa_real/largas/*.json` + `.wav` hechos con la 0.8.5, y los clips cortados en `placa_real/clips/adulto/positivas` (14) y `.../negativas` (13). Faltan los del niño. Todo está fuera de git y no se sube a ningún sitio.

## Pasos, en orden
1. **(el adulto, en su PC) Grabar al niño** con el robot en reposo, a 50 cm-1 m, sin tocar el sensor, desde `la carpeta del proyecto`:
   ```
   python robot\palabra\grabar_largo.py --quien nino --repeticiones 15
   python robot\palabra\grabar_largo.py --quien nino --etiqueta neg --repeticiones 15
   ```
   Cada vez que aparece "AHORA", decir la frase (en las negativas, una frase distinta cada vez, sin "oye robot"). Al final el script debe decir "SIN PÉRDIDAS"; si dice "SE PERDIÓ AUDIO", repetir. Opcional: más grabaciones del adulto (mismos comandos) porque salieron 14 y 13 clips de 20 (las primeras repeticiones se descartaron por empezar tarde).
2. **Cortar clips** (PC del adulto, desde `robot\palabra`): `python cortar_largo.py --limpiar`. Genera `placa_real/clips/<quien>/positivas|negativas/`. Revisa cuántos clips salieron; si salen pocos, ajusta el límite de 15 dB o de duración en `cortar_largo.py`.
3. **Escuchar y verificar** (Whisper local, sin red): ejemplo en el scratchpad de la sesión anterior; basta usar `faster_whisper` `small` con `HF_HUB_OFFLINE=1` sobre cada clip (Python del proyecto: `.venv\Scripts\python.exe`). Las positivas deberían transcribirse como "oye robot" la mayoría de las veces; las que no, revisarlas a mano.
4. **Medir el detector por inscripción** (idea del adulto: como "Ok Google", repites la frase unas veces y basta). Script `inscripcion_pc.py` (MFCC propios + DTW, sin entrenar). Ya lee `placa_real/clips/<quien>/positivas|negativas` (14-nov) y tolera que falte un hablante. Corre en WSL: `wsl -e bash -lc "cd robot/palabra && ~/mww/bin/python inscripcion_pc.py --rondas 30"`. Primer resultado solo con el adulto: 78,9 % de aciertos con 0 % de falsos (k=8, cmn, euclídea, min); falta el niño y más datos. Métricas que importan: aciertos con ≤5 % de falsos positivos, y si inscribir al adulto funciona con el niño (otro hablante).
5. **Medir los modelos ya entrenados** con los clips buenos (también en WSL): `probar_modelo.py stream_state_internal_quant.tflite --carpetas placa_real/clips/adulto` y lo mismo con `oye_robot_v2.tflite` y con `preentrenados/hey_robot.tflite`. **Ojo con `--escala`:** el valor correcto es 1 (ya es el de por defecto desde el 14-nov); con 0,0390625 la salida queda constante y da 0 % en todo. Umbral de referencia 0,90 (media móvil de 5 pasos de 30 ms). Primer resultado con el adulto (14/13 clips): propio 7,1 %, v2 14,3 %, hey_robot 28,6 % a 0,90 (57,1 % a 0,50), 0 falsos.
6. **Decidir** con números: (a) si inscripción o el modelo llega a algo usable (p. ej. ≥80 % de aciertos con ≤1 falso positivo por hora de ruido de fondo; por ahora solo se mide por clip, falta medir con conversación/TV de fondo grabada con `grabar_largo.py --etiqueta neg`); (b) si ninguno sirve, reentrenar en Colab con estos clips buenos (`entrenar_colab_v2.ipynb`; **subir voz real, y sobre todo la del niño que es menor, a Colab es decisión del adulto: pedirle visto bueno otra vez**), o cambiar de frase/nombre.
7. **Solo después, firmware:** encender el detector (`PALABRA_ACTIVA 1`, ganancia ×4 ya puesta con `PALABRA_DESPLAZAR 6`), con un solo modelo (4 modelos llevaban el núcleo 0 al 94 %; la tarea del micrófono ahora va en el núcleo 1). Mostrar el diff al adulto y pedir visto bueno ANTES de subir.

## Reglas que no se pueden olvidar
- Antes de subir algo a la placa, avisar al adulto y esperar su visto bueno (OTA local: `robot\robot_rostro\subir.bat ota`). No publicar en el servidor ni commitear sin que lo pida. Subir `FIRMWARE_VERSION` en `estado.h` con cada cambio (hoy "0.8.5").
- Si algo del firmware falla, volver a subir la 0.8.4 (commit `8b8e448`).
- Nunca mostrar ni pegar secretos (`wifi_config.h`: token, clave OTA). No subir `wifi_config.h` ni `voz_config.h`.
- Datos de voz del niño: solo en el PC del adulto, nunca a servicios externos sin su decisión expresa.
- Los datos y archivos de `placa_real/` están en `.gitignore`; no los saques de ahí.
- Al terminar cada paso, una línea en el Registro de `PLAN.md`.

## Herramientas que ya existen (en `robot/palabra/`)
`grabar_largo.py` (graba una sola vez larga, empalma, avisa pérdidas; `--autoprueba` prueba sin placa), `cortar_largo.py`, `inscripcion_pc.py`, `probar_modelo.py`, `capturar_placa.py` (obsoleto: recortaba mal), `entrenar_colab_v2.ipynb`. El firmware ofrece `GET /mic/audio` y `GET /estado` con la cabecera `x-token` (se lee de `robot_rostro/wifi_config.h`; no mostrarlo).
