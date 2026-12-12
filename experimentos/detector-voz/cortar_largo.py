"""Corta las grabaciones largas de grabar_largo.py en clips de 2 s, uno por repetición.

Por cada AHORA busca el tramo de voz que empieza poco después (entre -0,3 s y +2,6 s) y guarda 2 s centrados en él.
Se descarta la repetición si no hay voz clara (menos de 15 dB sobre el ruido), si dura menos de 0,3 s o más de 2,2 s,
o si la grabación perdió audio. Lo que se dijo fuera de los AHORA no se guarda.

Los clips quedan SOLO en este PC: robot/palabra/placa_real/clips/<quien>/positivas|negativas/ (fuera de git).
Uso (PC del adulto):  python cortar_largo.py            # todas las grabaciones de placa_real/largas que tengan su .json
                   python cortar_largo.py --limpiar  # borra antes los clips anteriores
Solo usa la librería estándar de Python.
"""
import argparse, array, glob, json, math, os, shutil, sys, wave
import grabar_largo as g

AQUI = os.path.dirname(os.path.abspath(__file__))
FS = 16000
CLIP = 2 * FS


def cortar(ruta_json, salida):
    meta = json.load(open(ruta_json, encoding="utf8"))
    base = ruta_json[:-5]
    a = array.array("h"); a.frombytes(wave.open(base + ".wav").readframes(10**9))
    nombre = os.path.basename(base)
    m = meta.get("mic") or {}
    if meta.get("cortes") or m.get("mic_huecos") or m.get("mic_desbordes"):
        print(f"{nombre}: la grabación perdió audio; no se usa."); return 0, 0
    tramos, piso = g.tramos_de_voz(g.pasa_altos(a))
    clase = "positivas" if meta["etiqueta"] == "pos" else "negativas"
    carpeta = os.path.join(salida, meta["quien"], clase)
    os.makedirs(carpeta, exist_ok=True)
    buenos, usados = 0, set()
    for k, t in enumerate(meta["avisos"], 1):
        cand = [(i, f, r) for (i, f, r) in tramos if t - 0.3 <= i <= t + 2.6 and (i, f) not in usados]
        cand = [c for c in cand if 0.3 <= c[1] - c[0] <= 2.2 and 20 * math.log10(c[2] / piso) >= 15]
        if not cand:
            print(f"  {nombre} #{k}: sin voz clara tras el aviso ({t:.1f} s); se descarta"); continue
        i, f, r = max(cand, key=lambda c: c[2])
        usados.add((i, f))
        centro = int((i + f) / 2 * FS)
        ini = max(0, min(len(a) - CLIP, centro - CLIP // 2))
        clip = a[ini:ini + CLIP]
        if max(abs(v) for v in clip) >= 32760:
            print(f"  {nombre} #{k}: saturado; se descarta"); continue
        g.guardar(clip, os.path.join(carpeta, f"{nombre}_{k:02d}.wav"))
        buenos += 1
    print(f"{nombre}: {buenos} de {len(meta['avisos'])} clips -> {carpeta}")
    return buenos, len(meta["avisos"])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--largas", default=os.path.join(AQUI, "placa_real", "largas"))
    ap.add_argument("--salida", default=os.path.join(AQUI, "placa_real", "clips"))
    ap.add_argument("--limpiar", action="store_true")
    a = ap.parse_args()
    if a.limpiar and os.path.isdir(a.salida): shutil.rmtree(a.salida)
    archivos = sorted(glob.glob(os.path.join(a.largas, "*.json")))
    if not archivos: sys.exit("No hay grabaciones con .json (hechas con el grabar_largo.py nuevo) en " + a.largas)
    total = [cortar(f, a.salida) for f in archivos]
    print(f"\nTotal: {sum(b for b, _ in total)} clips de {sum(n for _, n in total)} repeticiones.")
