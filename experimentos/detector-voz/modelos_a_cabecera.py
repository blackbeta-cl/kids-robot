"""Junta varios .tflite en un solo .h para el firmware: arreglos palabra_m_<nombre>[] y la tabla PALABRA_MODELOS.
Uso: python modelos_a_cabecera.py ../robot_rostro/palabra_modelos.h oye_robot=stream_state_internal_quant.tflite jarvis=preentrenados/jarvis.tflite ..."""
import sys
sal = sys.argv[1]; pares = [a.split("=", 1) for a in sys.argv[2:]]
with open(sal, "w") as f:
    f.write("// Generado por palabra/modelos_a_cabecera.py. No editar.\n#pragma once\n#include <stdint.h>\n")
    for n, ruta in pares:
        d = open(ruta, "rb").read()
        f.write("alignas(16) static const unsigned char palabra_m_%s[] = {\n" % n)
        for i in range(0, len(d), 16): f.write("  " + ",".join("0x%02x" % b for b in d[i:i + 16]) + ",\n")
        f.write("};\nstatic const unsigned int palabra_m_%s_len = %d;\n" % (n, len(d)))
    f.write("struct PalabraModeloDef { const char* nombre; const unsigned char* datos; unsigned int largo; };\n")
    f.write("static const PalabraModeloDef PALABRA_MODELOS[] = {\n")
    for n, _ in pares: f.write('  {"%s", palabra_m_%s, palabra_m_%s_len},\n' % (n, n, n))
    f.write("};\nstatic const int PALABRA_NUM_MODELOS = %d;\n" % len(pares))
