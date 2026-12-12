"""Prueba el .tflite de "oye robot" en el PC (corre en WSL con ~/mww: numpy, scipy, pymicro-features, ai-edge-litert).
Uso:  ~/mww/bin/python probar_modelo.py modelo.tflite [--escala 1|0.0390625] [--normalizar]
Las características van SIN escalar (--escala 1, el valor por defecto): con 0.0390625 la salida queda casi constante y da 0 %
en todo, que fue lo que confundió la medición del 14-nov.
Por cada WAV (16 kHz mono) da el máximo de la probabilidad (media móvil de 5 pasos de 30 ms) y cuenta aciertos / falsos positivos
para varios umbrales. Positivas = 'positivas/', negativas = 'negativas/' dentro de cada carpeta de datos.
"""
import sys, glob, wave, argparse
import numpy as np
from pymicro_features import MicroFrontend
from ai_edge_litert.interpreter import Interpreter


def leer(f):
    w = wave.open(f)
    a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    assert w.getframerate() == 16000, f
    return a


def caracteristicas(a):
    fe = MicroFrontend(); b = a.tobytes(); i = 0; out = []
    while i + 320 < len(b):
        r = fe.process_samples(b[i:i + 320]); i += r.samples_read * 2
        if r.features: out.append(r.features)
    return np.array(out, dtype=np.float32)


def predecir(modelo, feats, escala):
    it = Interpreter(model_path=modelo); it.allocate_tensors()
    ent = it.get_input_details()[0]; sal = it.get_output_details()[0]
    n = ent["shape"][1]
    sc, zp = ent["quantization_parameters"]["scales"][0], ent["quantization_parameters"]["zero_points"][0]
    zs = sal["quantization_parameters"]["zero_points"][0]
    p = []
    for k in range(n, len(feats) + 1, n):
        x = feats[k - n:k] * escala
        x = np.clip(np.round(x / sc + zp), -128, 127).astype(np.int8)
        it.set_tensor(ent["index"], x.reshape(ent["shape"])); it.invoke()
        p.append((float(it.get_tensor(sal["index"])[0][0]) - zs) / 255.0)
    return np.array(p)


def maximo_ventana(p, ventana=5):
    if len(p) < ventana: return float(p.max()) if len(p) else 0.0
    return float(np.convolve(p, np.ones(ventana) / ventana, mode="valid").max())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("modelo"); ap.add_argument("--escala", type=float, default=1.0)
    ap.add_argument("--normalizar", action="store_true")
    ap.add_argument("--carpetas", nargs="+", default=["reales", "muestras"])
    a = ap.parse_args()
    for c in a.carpetas:
        res = {}
        for clase in ("positivas", "negativas"):
            m = []
            for f in sorted(glob.glob(f"{c}/{clase}/*.wav")):
                x = leer(f)
                if a.normalizar and np.abs(x).max() > 0: x = (x.astype(np.float32) * (12000 / np.abs(x).max())).astype(np.int16)
                x = np.concatenate([np.zeros(8000, np.int16), x, np.zeros(8000, np.int16)])   # medio segundo de silencio a cada lado
                m.append(maximo_ventana(predecir(a.modelo, caracteristicas(x), a.escala)))
            res[clase] = np.array(m)
        print(f"== {c}: {len(res['positivas'])} positivas, {len(res['negativas'])} negativas "
              f"(escala {a.escala}{', normalizado' if a.normalizar else ''})")
        print("   mediana positivas %.2f | mediana negativas %.2f | máx negativas %.2f" % (np.median(res["positivas"]), np.median(res["negativas"]), res["negativas"].max() if len(res["negativas"]) else 0))
        for u in (0.5, 0.7, 0.8, 0.9, 0.95, 0.97):
            print("   umbral %.2f: aciertos %5.1f %%   falsos positivos %5.1f %%" % (u, 100 * (res["positivas"] >= u).mean(), 100 * (res["negativas"] >= u).mean()))
