import sys, numpy as np
from probar_modelo import leer, caracteristicas
a = leer(sys.argv[1])
f = caracteristicas(a)[30:]                     # sin el arranque del frontal
sc, zp = 0.10196078568696976, -128
for esc in (1.0, 0.0390625):
    q = np.clip(np.round(f * esc / sc + zp), -128, 127)
    print("escala", esc, "media por canal:", [int(round(x)) for x in q.mean(0)])
print("rango de las caracteristicas float: min %.1f max %.1f" % (f.min(), f.max()))
