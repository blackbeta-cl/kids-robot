"""Crea entrenar_colab_v2.ipynb a partir de entrenar_colab.ipynb: añade el audio REAL del robot (placa_real.zip) al entrenamiento."""
import json, copy, os

AQUI = os.path.dirname(os.path.abspath(__file__))
nb = json.load(open(os.path.join(AQUI, "entrenar_colab.ipynb"), encoding="utf8"))
celdas = nb["cells"]


def src(c): return "".join(c["source"])
def poner(c, texto): c["source"] = texto.splitlines(keepends=True)


# 0) texto de introducción
poner(celdas[0], """# Entrenar "oye robot" (kids-robot) con microWakeWord — v2 con audio REAL del robot

Adaptado del cuaderno oficial de microWakeWord. Usa datos sintéticos (`muestras.zip`) **y** grabaciones reales hechas con el micrófono del robot (`placa_real.zip`: voz del adulto y del niño, con permiso del adulto para este entrenamiento). Úsalo solo en una sesión tuya y **borra el entorno de ejecución al terminar** (Entorno de ejecución > Cancelar la conexión y eliminar entorno) para que no queden los audios en Colab.
Pasos: 1) activa GPU (T4). 2) Ejecuta las celdas en orden; tras la celda de instalación **reinicia la sesión**. 3) Sube `muestras.zip` y luego `placa_real.zip` (carpetas `positivas/` y `negativas/`). 4) Al final descarga el `.tflite`.
Las muestras reales son pocas (~80 positivas y ~60 negativas): se repiten con más aumentos que las sintéticas.
""")

# 1) celda nueva: subir el zip real (después de la celda 2)
nueva = copy.deepcopy(celdas[2])
nueva["outputs"] = []
poner(nueva, """# Sube placa_real.zip (positivas/ y negativas/ con audio REAL del robot) -> real_pos/ y real_neg/
import os, shutil, zipfile
from google.colab import files
if not os.path.exists("real_pos"):
    up = files.upload()                      # elige placa_real.zip
    zipfile.ZipFile(next(iter(up))).extractall("real_zip")
    shutil.move("real_zip/positivas", "real_pos")
    shutil.move("real_zip/negativas", "real_neg")
print(len(os.listdir("real_pos")), "positivas reales;", len(os.listdir("real_neg")), "negativas reales")
""")
celdas.insert(3, nueva)

# 2) generación de características: parámetro de repeticiones + las reales
for c in celdas:
    s = src(c)
    if "def hacer_features(directorio, salida):" in s:
        s = s.replace("def hacer_features(directorio, salida):", "def hacer_features(directorio, salida, rep_train=2, split_count=0.1):")
        s = s.replace("random_split_seed=10, split_count=0.1)", "random_split_seed=10, split_count=split_count)")
        s = s.replace('nombre, rep, slide = "train", 2, 10', 'nombre, rep, slide = "train", rep_train, 10')
        s += "\n# Audio real del robot (pocas muestras: mas repeticiones y mas muestras de validacion/prueba)\nhacer_features('real_pos', 'real_pos_features', rep_train=20, split_count=0.15)\nhacer_features('real_neg', 'real_neg_features', rep_train=6, split_count=0.15)\n"
        poner(c, s)

# 3) configuración: añadir los conjuntos reales
for c in celdas:
    s = src(c)
    marca = "# Number of training steps in each iteration"
    if marca in s and 'config["features"]' in s:
        extra = '''# Audio REAL del robot (voz del adulto y del niño, micrófono INMP441)
config["features"] += [
    {"features_dir": "real_pos_features", "sampling_weight": 4.0, "penalty_weight": 1.0, "truth": True,
     "truncation_strategy": "truncate_start", "type": "mmap"},
    {"features_dir": "real_neg_features", "sampling_weight": 4.0, "penalty_weight": 1.5, "truth": False,
     "truncation_strategy": "random", "type": "mmap"},
]

'''
        s = s.replace(marca, extra + marca, 1)
        # Parche que hizo falta en Colab (se quedaba sin RAM al evaluar): sin dinner_party_eval y evaluar cada 1000 pasos
        quitar = ('config["features"] = [f for f in config["features"] if f["features_dir"] != "negative_datasets/dinner_party_eval"]' + chr(10))
        s = s.replace('config["training_steps"] = [10000]', quitar + 'config["training_steps"] = [10000]', 1)
        s = s.replace("    500  # Test the validation sets", "    1000  # Test the validation sets", 1)
        poner(c, s)

for c in celdas:
    if c["cell_type"] == "code": c["outputs"] = []; c["execution_count"] = None
json.dump(nb, open(os.path.join(AQUI, "entrenar_colab_v2.ipynb"), "w", encoding="utf8"), ensure_ascii=False, indent=1)

# comprobación de sintaxis (ignorando las líneas de shell de Colab)
import ast
for i, c in enumerate(nb["cells"]):
    if c["cell_type"] != "code": continue
    limpio = "\n".join(l for l in src(c).splitlines() if not l.lstrip().startswith("!"))
    try: ast.parse(limpio)
    except SyntaxError as e: print("celda", i, "error de sintaxis:", e)
print("cuaderno v2 con", len(nb["cells"]), "celdas")
