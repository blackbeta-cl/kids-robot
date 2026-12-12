"""Puntajes en el tiempo de un WAV bajado de la placa (/palabra/audio), con distintas ganancias.
Uso (WSL):  ~/mww/bin/python analizar_placa.py placa/robot_2.wav [modelo.tflite]"""
import sys
import numpy as np
from probar_modelo import leer, caracteristicas, predecir

wav = sys.argv[1]
modelo = sys.argv[2] if len(sys.argv) > 2 else "stream_state_internal_quant.tflite"
a = leer(wav).astype(np.float32)
print("duracion %.1f s, pico %d, rms %d" % (len(a) / 16000, np.abs(a).max(), (a ** 2).mean() ** .5))
for g in (1, 2, 4, 8):
    x = np.clip(a * g, -32768, 32767).astype(np.int16)
    p = predecir(modelo, caracteristicas(x), 1.0)
    # p tiene un valor por cada 3 columnas de 10 ms = 30 ms; media movil de 5
    m = np.convolve(p, np.ones(5) / 5, mode="valid")
    m[:25] = 0   # ignora el arranque del frontend
    t = np.argsort(m)[::-1][:3]
    print("ganancia x%d: max %.3f; picos en t(s)=%s" % (g, m.max(), ", ".join("%.1f:%.2f" % (i * .03 + .15, m[i]) for i in sorted(t))))
