"""Graba muestras REALES de "oye robot" con el micrófono del PC (para validar y afinar el detector).

Quedan solo en este PC (robot/palabra/reales/, fuera de git); no se suben a ningún sitio.
Uso:  python grabar_muestras.py [--quien adulto] [--positivas 40] [--negativas 40]
Cada muestra: Enter para empezar, habla, y se graba 2 s (16 kHz, mono). Se pide variar distancia, tono y velocidad.
Requiere: pip install sounddevice numpy
"""
import argparse, os, wave, time
import numpy as np
import sounddevice as sd

FS = 16000
SEG = 2.0

CONSIGNAS_POS = [
    "normal, a 50 cm", "normal, a 1 m", "suave, a 50 cm", "fuerte, a 1 m", "rápido", "lento y claro",
    "agudo, como niño", "grave", "a 2 m, desde el sofá", "mirando hacia otro lado", "con la tele de fondo", "cansado, medio dormido",
]
CONSIGNAS_NEG = [
    "di 'oye'", "di 'robot'", "di 'oye Roberto'", "di 'hola robot'", "di 'oye papá'", "di 'oye mamá'", "di 'oye, mira'",
    "frase cualquiera: 'voy a tomar agua'", "frase cualquiera: 'qué rico el almuerzo'", "tose o carraspea", "silencio", "'los robots son geniales'",
]


def grabar(ruta):
    a = sd.rec(int(FS * SEG), samplerate=FS, channels=1, dtype="int16")
    sd.wait()
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(FS); w.writeframes(a.tobytes())
    return int(np.abs(a).max())


def serie(carpeta, quien, n, consignas, etiqueta):
    os.makedirs(carpeta, exist_ok=True)
    for k in range(n):
        c = consignas[k % len(consignas)]
        input(f"[{etiqueta} {k + 1}/{n}] {c}. Enter, y habla justo después... ")
        time.sleep(0.2)
        pico = grabar(os.path.join(carpeta, f"{quien}_{etiqueta}_{int(time.time())}_{k}.wav"))
        print(f"   grabado (pico {pico}){'  ¡MUY BAJO!' if pico < 1500 else ''}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--quien", default="adulto")
    ap.add_argument("--positivas", type=int, default=40)
    ap.add_argument("--negativas", type=int, default=40)
    ap.add_argument("--salida", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "reales"))
    a = ap.parse_args()
    print("Se grabará con el micrófono por defecto del PC. Ctrl+C para parar cuando quieras.")
    serie(os.path.join(a.salida, "positivas"), a.quien, a.positivas, CONSIGNAS_POS, "pos")
    serie(os.path.join(a.salida, "negativas"), a.quien, a.negativas, CONSIGNAS_NEG, "neg")
