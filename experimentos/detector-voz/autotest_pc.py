"""Repite en el PC el autotest de palabra.h (entrada determinista) para comparar con /estado -> palabra_autotest."""
import sys, numpy as np
from ai_edge_litert.interpreter import Interpreter
for m in sys.argv[1:]:
    it = Interpreter(model_path=m); it.allocate_tensors()
    e = it.get_input_details()[0]; o = it.get_output_details()[0]; n = e["shape"][1]
    r = []
    for st in range(8):
        x = np.array([[((st * 31 + c * 17 + k * 13) % 255) - 128 for k in range(40)] for c in range(n)], dtype=np.int8)
        it.set_tensor(e["index"], x.reshape(e["shape"])); it.invoke()
        r.append(int(it.get_tensor(o["index"])[0][0]))
    print(m, r)
