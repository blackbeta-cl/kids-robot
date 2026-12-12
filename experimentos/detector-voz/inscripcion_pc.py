"""Prueba en el PC de la activación "por inscripción" (como el "repite Ok Google"): sin entrenar nada.

Idea: se guardan K repeticiones de la frase como PLANTILLAS (secuencias de 12 MFCC, uno cada 10 ms, calculados
aquí mismo sin ningún modelo) y cada audio nuevo se compara con ellas por alineamiento temporal (DTW de subsecuencia). Distancia baja = es la frase.

Mide con los clips válidos hechos con la 0.8.5 (placa_real/clips/<quien>/positivas|negativas; las grabaciones viejas
de placa_real/<quien>/ no se usan porque perdían audio): se eligen K positivas al azar como plantillas y se prueba con
el resto de positivas y con las negativas. Se repite varias veces.

Corre en WSL con ~/mww (numpy, scipy):
  ~/mww/bin/python inscripcion_pc.py [--k 3 5 8] [--rondas 30]
No toca la placa ni la red.
"""
import argparse, glob, os, wave
import numpy as np
from scipy.spatial.distance import cdist

AQUI = os.path.dirname(os.path.abspath(__file__))


def leer(f):
    w = wave.open(f)
    assert w.getframerate() == 16000 and w.getnchannels() == 1, f
    return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)


def _filtros_mel(n_fft=512, n_mel=40, fmin=100.0, fmax=7500.0, fs=16000):
    mel = lambda f: 2595 * np.log10(1 + f / 700.0)
    inv = lambda m: 700 * (10 ** (m / 2595.0) - 1)
    pts = inv(np.linspace(mel(fmin), mel(fmax), n_mel + 2)); bins = pts * n_fft / fs
    k = np.arange(n_fft // 2 + 1)[None, :]
    izq, cen, der = bins[:-2, None], bins[1:-1, None], bins[2:, None]
    return np.maximum(0, np.minimum((k - izq) / (cen - izq), (der - k) / (der - cen)))


MEL = _filtros_mel()
DCT = np.cos(np.pi / 40 * (np.arange(40)[None, :] + 0.5) * np.arange(13)[:, None])   # DCT-II, 13 coeficientes


def caracteristicas(a):
    """Hechas de cero (sin modelo): por cada 10 ms, energía en dB y 12 MFCC (ventana de 25 ms, 40 bandas mel).
    Devuelve (energia_db[n], mfcc[n, 12])."""
    x = a.astype(np.float32); x = np.append(x[0], x[1:] - 0.97 * x[:-1])
    n = 1 + (len(x) - 400) // 160
    idx = np.arange(400)[None, :] + 160 * np.arange(n)[:, None]
    tr = x[idx] * np.hamming(400)
    pot = np.abs(np.fft.rfft(tr, 512)) ** 2
    e = 10 * np.log10(pot.sum(axis=1) + 1.0)
    logmel = np.log(pot @ MEL.T + 1.0)
    return e, (logmel @ DCT.T)[:, 1:]


def tramo_voz(e, margen=5, hueco=25):
    """Índices [ini, fin) del tramo con voz: cuadros 9 dB sobre el ruido de fondo, uniendo huecos de hasta 250 ms;
    se queda con el tramo de más energía total."""
    piso = np.percentile(e, 15); act = np.convolve(e, np.ones(3) / 3, mode="same") > piso + 9
    idx = np.where(act)[0]
    if len(idx) < 8: return 0, len(e)
    grupos = np.split(idx, np.where(np.diff(idx) > hueco)[0] + 1)
    g = max(grupos, key=lambda g: (e[g] - piso).sum())
    return max(0, g[0] - margen), min(len(e), g[-1] + 1 + margen)


def con_deltas(f):
    d = np.zeros_like(f); d[1:-1] = (f[2:] - f[:-2]) / 2
    return np.hstack([f, d])


def preparar(em, variante, recorte):
    e, f = em
    if "cmn" in variante: f = f - f.mean(axis=0)          # media de todo el clip (igual para plantilla y prueba)
    if "delta" in variante: f = con_deltas(f)
    if recorte:
        i, j = tramo_voz(e); f = f[i:j]
    return f


def dtw_sub(plantilla, clip, metrica):
    """DTW de subsecuencia: la plantilla entera contra cualquier tramo del clip. Cada fila avanza un cuadro de la plantilla y
    0, 1 o 2 cuadros del clip. Devuelve el coste medio por cuadro de plantilla (menor = más parecido)."""
    c = cdist(plantilla, clip, metrica)
    d = c[0].copy()
    inf = np.float64(1e18)
    for i in range(1, len(c)):
        a1 = np.concatenate(([inf], d[:-1]))
        a2 = np.concatenate(([inf, inf], d[:-2]))
        d = c[i] + np.minimum(d, np.minimum(a1, a2))
    return float(d.min() / len(c))


def cargar(quien):
    """Solo clips de la 0.8.5. Si un hablante no tiene clips, devuelve listas vacías."""
    r = {}
    for clase in ("positivas", "negativas"):
        carpeta = os.path.join(AQUI, "placa_real", "clips", quien, clase)
        r[clase] = [caracteristicas(leer(f)) for f in sorted(glob.glob(os.path.join(carpeta, "*.wav")))]
    return r


def tabla(plantillas, clips, variante, metrica):
    """Matriz de costes [plantilla, clip]."""
    P = [preparar(p, variante, True) for p in plantillas]
    C = [preparar(c, variante, False) for c in clips]
    return np.array([[dtw_sub(p, c, metrica) for c in C] for p in P])


def evaluar(Mpp, Mpn, k, rondas, rng, combinar):
    """Mpp: costes positiva-como-plantilla x positiva-como-prueba. Mpn: plantilla x negativa."""
    n = Mpp.shape[0]
    res = {"tpr_fp0": [], "tpr_fp5": [], "tpr_auto": [], "fpr_auto": []}
    for _ in range(rondas):
        ins = rng.choice(n, k, replace=False)
        resto = np.setdiff1d(np.arange(n), ins)
        sp = combinar(Mpp[np.ix_(ins, resto)])
        sn = combinar(Mpn[ins])
        res["tpr_fp0"].append(np.mean(sp < sn.min()))
        res["tpr_fp5"].append(np.mean(sp < np.quantile(sn, 0.05)))
        # Umbral realista: sale solo de la inscripción (cada plantilla contra las otras), sin mirar negativas.
        entre = np.array([combinar(Mpp[np.ix_(np.setdiff1d(ins, [i]), [i])])[0] for i in ins])
        umbral = entre.max() * 1.10
        res["tpr_auto"].append(np.mean(sp < umbral)); res["fpr_auto"].append(np.mean(sn < umbral))
    return {a: 100 * float(np.mean(b)) for a, b in res.items()}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, nargs="+", default=[3, 5, 8])
    ap.add_argument("--rondas", type=int, default=30)
    ap.add_argument("--variantes", nargs="+", default=["cmn", "cmn+delta"])
    ap.add_argument("--metricas", nargs="+", default=["euclidean", "cosine"])
    a = ap.parse_args()
    datos = {q: cargar(q) for q in ("adulto", "nino")}
    hablantes = [q for q in ("adulto", "nino") if datos[q]["positivas"] and datos[q]["negativas"]]
    if not hablantes:
        raise SystemExit("No hay clips en placa_real/clips/<quien>/positivas|negativas. Graba y corta primero.")
    for q in ("adulto", "nino"):
        print(f"{q}: {len(datos[q]['positivas'])} positivas, {len(datos[q]['negativas'])} negativas")
    todas_neg = [c for q in hablantes for c in datos[q]["negativas"]]
    print("k = repeticiones de inscripción. fp0 = aciertos sin ningún falso positivo; fp5 = con 5 % de falsos;")
    print(f"auto = umbral sacado solo de la inscripción (aciertos / falsos). Negativas: las {len(todas_neg)} disponibles.\n")
    for variante in a.variantes:
        for metrica in a.metricas:
            for q in hablantes:
                otro = "nino" if q == "adulto" else "adulto"
                pos = datos[q]["positivas"]
                Mpp = tabla(pos, pos, variante, metrica)
                Mpn = tabla(pos, todas_neg, variante, metrica)
                Mpo = tabla(pos, datos[otro]["positivas"], variante, metrica) if datos[otro]["positivas"] else None
                for k in a.k:
                    if len(pos) <= k + 1:
                        print(f"{variante:10s} {metrica:9s} {q:8s} k={k}: hacen falta más positivas; se omite")
                        continue
                    for nombre, comb in (("min", lambda m: m.min(axis=0)), ("media", lambda m: m.mean(axis=0))):
                        rng = np.random.default_rng(0)
                        r = evaluar(Mpp, Mpn, k, a.rondas, rng, comb)
                        cruz = None
                        if Mpo is not None:
                            # ¿Se activa también con el otro hablante? (mismo umbral automático no disponible aquí: se usa fp5)
                            rng = np.random.default_rng(0); cruz = []
                            for _ in range(a.rondas):
                                ins = rng.choice(len(pos), k, replace=False)
                                cruz.append(np.mean(comb(Mpo[ins]) < np.quantile(comb(Mpn[ins]), 0.05)))
                        texto_cruz = f"{100 * np.mean(cruz):5.1f} %" if cruz else "sin datos"
                        print(f"{variante:10s} {metrica:9s} {q:8s} k={k} {nombre:5s} | fp0 {r['tpr_fp0']:5.1f} %  fp5 {r['tpr_fp5']:5.1f} %"
                              f"  auto {r['tpr_auto']:5.1f} % / {r['fpr_auto']:4.1f} %  | otro hablante (fp5) {texto_cruz}")
            print()
