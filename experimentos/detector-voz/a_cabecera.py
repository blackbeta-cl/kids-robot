"""Convierte un .tflite en un .h con el arreglo de bytes (para meterlo en el firmware).
Uso: python a_cabecera.py modelo.tflite ../robot_rostro/palabra_modelo.h"""
import sys

d = open(sys.argv[1], "rb").read()
with open(sys.argv[2], "w") as f:
    f.write("// Generado por palabra/a_cabecera.py desde %s (%d bytes). No editar.\n#pragma once\n#include <stdint.h>\n" % (sys.argv[1], len(d)))
    f.write("alignas(16) const unsigned char palabra_modelo_tflite[] = {\n")
    for i in range(0, len(d), 16):
        f.write("  " + ",".join("0x%02x" % b for b in d[i:i + 16]) + ",\n")
    f.write("};\nconst unsigned int palabra_modelo_tflite_len = %d;\n" % len(d))
