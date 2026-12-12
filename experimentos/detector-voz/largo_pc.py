import sys, glob, numpy as np
from probar_modelo import leer, caracteristicas, predecir
a = np.concatenate([leer(f) for f in sorted(glob.glob("placa/*.wav"))])
print("audio total %.0f s" % (len(a) / 16000))
for m in sys.argv[1:]:
    p = predecir(m, caracteristicas(a), 1.0)
    med = np.convolve(p, np.ones(5) / 5, mode="valid")
    print(m, "max %.2f, fraccion de tiempo >0.9: %.1f %%, >0.5: %.1f %%" % (med.max(), 100 * (med > .9).mean(), 100 * (med > .5).mean()))
