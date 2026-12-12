"""Compara el frontal TFLM compilado (frontal_pc) con pymicro-features sobre unos WAV. Correr en WSL: ~/mww/bin/python pc/comparar_frontal.py"""
import subprocess, glob, wave, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from probar_modelo import leer, caracteristicas
exe = os.path.expanduser("~/mww_pc/frontal_pc")
for f in sorted(glob.glob("reales/positivas/*.wav"))[:3] + sorted(glob.glob("muestras/positivas/*.wav"))[:2]:
    x = leer(f)
    x.tofile("/tmp/x.raw")
    c = np.frombuffer(subprocess.run([exe, "/tmp/x.raw"], capture_output=True).stdout, dtype=np.float32).reshape(-1, 40)
    p = caracteristicas(x)
    n = min(len(c), len(p))
    d = np.abs(c[:n] - p[:n])
    print(os.path.basename(f), "pasos", len(c), len(p), "dif máx %.4f media %.5f" % (d.max(), d.mean()), "rango", round(float(p.max()), 1))
