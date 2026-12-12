"""Diagnóstico: reproduce muestras sintéticas por los parlantes y las graba de vuelta con el micrófono del PC.
Sirve para saber si el modelo falla por la voz (sintética vs humana) o por el micrófono/sala.
Uso: python diagnostico_altavoz.py [--n 24] [--amp 0.25] [--salida diagnostico]
"""
import argparse, glob, os, wave, random
import numpy as np
import sounddevice as sd

FS = 16000


def leer(f):
    w = wave.open(f); return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)


def guardar(f, a):
    with wave.open(f, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(FS); w.writeframes(a.astype(np.int16).tobytes())


ap = argparse.ArgumentParser()
ap.add_argument("--n", type=int, default=24); ap.add_argument("--amp", type=float, default=0.25)
ap.add_argument("--salida", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "diagnostico"))
a = ap.parse_args()
random.seed(3)
base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "muestras")
for clase in ("positivas", "negativas"):
    os.makedirs(os.path.join(a.salida, clase), exist_ok=True)
    arch = sorted(glob.glob(os.path.join(base, clase, "*.wav")))
    # variedad: una muestra por voz y por variante, mezcladas
    elegidas = random.sample(arch, min(a.n, len(arch)))
    picos = []
    for i, f in enumerate(elegidas):
        x = leer(f).astype(np.float32)
        x = x / max(1, np.abs(x).max()) * 32767 * a.amp
        pad = np.zeros(int(0.5 * FS), np.float32)
        y = np.concatenate([pad, x, pad, pad])
        rec = sd.playrec(y.astype(np.int16), samplerate=FS, channels=1, dtype="int16")
        sd.wait()
        guardar(os.path.join(a.salida, clase, f"{os.path.basename(f)}"), rec[:, 0])
        picos.append(int(np.abs(rec).max()))
        if i == 0: print(f"[{clase}] primer pico grabado: {picos[0]} de 32767 (si es < 1000 el volumen del PC está muy bajo)", flush=True)
    print(f"{clase}: {len(elegidas)} grabadas, pico mediana {int(np.median(picos))}", flush=True)
