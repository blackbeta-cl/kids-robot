"""Graba UNA grabación larga con el micrófono del robot, con varias repeticiones seguidas (p. ej. "oye robot" cada 3 s).

Sin tocar el firmware: la placa guarda en RAM los últimos 8 s (GET /palabra/audio). Este script los baja cada 4 s y los empalma
buscando el trozo repetido, así que el resultado es continuo. Si un empalme no calza (se perdió audio) lo avisa y lo cuenta.

Al terminar guarda, SOLO en este PC (robot/palabra/placa_real/largas/, fuera de git):
  <quien>_<etiqueta>_<hora>.wav          tal como lo oyó la placa
  <quien>_<etiqueta>_<hora>_limpio.wav   sin lo que está bajo 100 Hz y amplificado: ESTE es el que conviene escuchar
y muestra cuántas veces detectó voz y a qué nivel, para saber al momento si sirvió.

Uso (PC del adulto; robot encendido, en la misma red y en reposo, sin tocar el sensor):
    python grabar_largo.py --quien adulto --repeticiones 20            # di "oye robot" cada vez que aparezca "AHORA"
    python grabar_largo.py --quien nino --repeticiones 15
    python grabar_largo.py --quien adulto --etiqueta neg --repeticiones 20   # otras frases, lo que NO es "oye robot"
    python grabar_largo.py --autoprueba                                   # prueba el empalme sin placa
Solo usa la librería estándar de Python. El token se lee de robot_rostro/wifi_config.h (no se muestra).
"""
import argparse, array, io, json, math, os, re, sys, threading, time, urllib.error, urllib.request, wave

AQUI = os.path.dirname(os.path.abspath(__file__))
FS = 16000
CLAVE = 4000        # muestras (0,25 s) que se buscan en el trozo nuevo para empalmar
COLA = 1600         # se descartan los últimos 0,1 s de cada bajada (la placa los está escribiendo mientras copia)


def leer_token():
    t = open(os.path.join(AQUI, "..", "robot_rostro", "wifi_config.h"), encoding="utf8").read()
    return re.search(r'#define\s+TOKEN_ROBOT\s+"([^"]*)"', t).group(1)


RUTA = None      # /mic/audio (firmware con microfono.h) o, si no existe, /palabra/audio (firmware 0.7.0 con el detector)


def pedir(ip, token, ruta, espera=15):
    req = urllib.request.Request(f"http://{ip}{ruta}", headers={"x-token": token})
    with urllib.request.urlopen(req, timeout=espera) as r:
        return r.read()


def estado_mic(ip, token):
    """Contadores de la captura (mic_hz, mic_huecos...) o None si el firmware no los tiene. Leerlos reinicia la ventana."""
    try: e = json.loads(pedir(ip, token, "/estado", 8))
    except Exception: return None
    return {k: e[k] for k in e if k.startswith("mic_")} or None


def bajar_audio(ip, token):
    global RUTA
    if RUTA is None:
        try: datos = pedir(ip, token, "/mic/audio"); RUTA = "/mic/audio"
        except urllib.error.HTTPError as ex:
            if ex.code != 404: raise
            RUTA = "/palabra/audio"; datos = pedir(ip, token, RUTA)
    else:
        datos = pedir(ip, token, RUTA)
    w = wave.open(io.BytesIO(datos))
    assert w.getframerate() == FS and w.getnchannels() == 1 and w.getsampwidth() == 2
    return w.readframes(w.getnframes())


class Empalme:
    """Une bajadas sucesivas (bytes PCM de 16 bits) que se solapan. Lleva la cuenta de los cortes."""
    def __init__(self):
        self.pcm = bytearray(); self.cortes = []

    def agregar(self, trozo):
        trozo = trozo[:max(0, len(trozo) - COLA * 2)]
        if not self.pcm:
            self.pcm += trozo; return
        clave = bytes(self.pcm[-CLAVE * 2:])
        p = trozo.rfind(clave)
        while p > 0 and p % 2: p = trozo.rfind(clave, 0, p + len(clave) - 1)   # solo posiciones de muestra entera
        if p < 0:
            self.cortes.append(len(self.pcm) // 2 / FS)        # no calza: faltó audio entre las dos bajadas
            self.pcm += trozo
        else:
            self.pcm += trozo[p + len(clave):]


def pasa_altos(a, fc=100.0):
    """Butterworth de 4.º orden (dos bicuadradas) que quita lo que está por debajo de fc. Devuelve lista de float."""
    y = [float(v) for v in a]
    for q in (0.5412, 1.3066):
        w = 2 * math.pi * fc / FS; al = math.sin(w) / (2 * q); c = math.cos(w)
        b0, b1, b2, a0, a1, a2 = (1 + c) / 2, -(1 + c), (1 + c) / 2, 1 + al, -2 * c, 1 - al
        b0, b1, b2, a1, a2 = b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0
        x1 = x2 = y1 = y2 = 0.0
        for i, x in enumerate(y):
            v = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
            x2, x1, y2, y1 = x1, x, y1, v
            y[i] = v
    return y


def tramos_de_voz(y, paso=160):
    """Tramos con voz sobre la señal ya filtrada: energía 10 dB sobre el ruido de fondo, uniendo huecos de hasta 0,25 s.
    Devuelve [(inicio_s, fin_s, rms)] de los que duran entre 0,25 y 2,5 s, y el rms del ruido de fondo."""
    e = [math.sqrt(sum(v * v for v in y[i:i + paso]) / paso) for i in range(0, len(y) - paso + 1, paso)]
    if not e: return [], 0.0
    piso = sorted(e)[len(e) // 5] + 1e-9
    act = [v > piso * 3.2 for v in e]
    tramos, ini, hueco = [], None, 0
    for k, on in enumerate(act + [False] * 30):
        if on:
            if ini is None: ini = k
            hueco = 0
        elif ini is not None:
            hueco += 1
            if hueco > 25:
                fin = k - hueco + 1
                if 25 <= fin - ini <= 250:
                    seg = e[ini:fin]; tramos.append((ini * paso / FS, fin * paso / FS, math.sqrt(sum(v * v for v in seg) / len(seg))))
                ini = None
    return tramos, piso


def guardar(muestras, ruta):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(FS); w.writeframes(array.array("h", muestras).tobytes())


def informe(pcm, cortes, base, esperadas=None):
    a = array.array("h"); a.frombytes(bytes(pcm[:len(pcm) // 2 * 2]))
    guardar(a, base + ".wav")
    y = pasa_altos(a)
    pico = max((abs(v) for v in y), default=1.0) or 1.0
    g = min(60.0, 20000 / pico)
    guardar([int(max(-32768, min(32767, v * g))) for v in y], base + "_limpio.wav")
    tramos, piso = tramos_de_voz(y)
    print(f"\nGrabado: {len(a) / FS:.1f} s. Pico original {max(abs(v) for v in a)}, pico de la voz (sin lo de <100 Hz) {int(pico)}, ruido de fondo {piso:.0f}.")
    print(f"Cortes en el empalme: {len(cortes)}" + (f" (en los segundos {', '.join('%.0f' % c for c in cortes)})" if cortes else " (audio continuo)"))
    print(f"Veces que se detectó voz: {len(tramos)}" + (f" de {esperadas} esperadas" if esperadas else ""))
    for k, (i, f, r) in enumerate(tramos, 1):
        nota = "  <- muy bajo" if r < piso * 6 else ""
        print(f"  {k:2d}. {i:6.1f} s - {f:6.1f} s  ({f - i:.2f} s)  nivel {r:5.0f}  ({20 * math.log10(r / piso):.0f} dB sobre el ruido){nota}")
    if pico < 150: print("OJO: la voz llegó muy baja. Acércate (50 cm) o habla más fuerte y repite.")
    print("\nArchivos:\n ", base + ".wav\n ", base + "_limpio.wav   <- escucha este")
    return tramos


def grabar(ip, token, segundos, cada, repeticiones):
    emp = Empalme(); fin = threading.Event()
    emp.avisos = []; emp.inicio = None       # hora de cada AHORA y hora (aprox.) de la primera muestra del archivo

    def metronomo():
        time.sleep(2.0)
        for k in range(1, repeticiones + 1):
            if fin.is_set(): return
            emp.avisos.append(time.time())
            print(f"  AHORA ({k}/{repeticiones})", flush=True)
            if fin.wait(cada): return
    threading.Thread(target=metronomo, daemon=True).start()
    t0 = time.time()
    try:
        while time.time() - t0 < segundos:
            time.sleep(4.0)
            try:
                t = time.time(); trozo = bajar_audio(ip, token)
                if emp.inicio is None: emp.inicio = t - len(trozo) / 2 / FS     # la placa copia el anillo al recibir el pedido
                emp.agregar(trozo)
            except Exception as ex: print("   (no pude bajar un trozo:", ex, ")")
    except KeyboardInterrupt:
        print("\nParado a mano; guardo lo que hay.")
    fin.set()
    return emp


def autoprueba():
    import random
    random.seed(1)
    largo = [int(300 * math.sin(i / 7.0) + random.gauss(0, 40)) for i in range(FS * 30)]
    total = array.array("h", largo).tobytes()
    emp = Empalme(); pos = FS * 8
    while pos <= len(largo):
        emp.agregar(total[(pos - FS * 8) * 2:pos * 2]); pos += int(FS * random.uniform(3.5, 5.5))
    esperado = total[:len(emp.pcm)]
    assert bytes(emp.pcm) == esperado and not emp.cortes, "el empalme no reproduce la señal"
    emp2 = Empalme(); emp2.agregar(total[:FS * 16]); emp2.agregar(total[FS * 40:FS * 56])      # hueco de 12 s: debe contarlo
    assert len(emp2.cortes) == 1, "no detectó el corte"
    y = pasa_altos(array.array("h", [int(2000 * math.sin(2 * math.pi * 2 * i / FS) + 500 * math.sin(2 * math.pi * 400 * i / FS)) for i in range(FS * 2)]))
    resto = max(abs(v) for v in y[FS:])
    assert 420 < resto < 560, f"el filtro no deja la voz y quita la deriva (pico {resto:.0f})"
    print("Autoprueba bien: empalme exacto, corte detectado, filtro correcto.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--quien", default="adulto")
    ap.add_argument("--etiqueta", default="pos", choices=["pos", "neg"])
    ap.add_argument("--ip", default="192.168.1.100")
    ap.add_argument("--repeticiones", type=int, default=20)
    ap.add_argument("--cada", type=float, default=3.0, help="segundos entre repeticiones")
    ap.add_argument("--salida", default=os.path.join(AQUI, "placa_real", "largas"))
    ap.add_argument("--autoprueba", action="store_true")
    a = ap.parse_args()
    if a.autoprueba: autoprueba(); sys.exit(0)
    token = leer_token()
    segundos = 2.0 + a.repeticiones * a.cada + 9.0          # +9 s para que la última repetición alcance a bajarse
    que = '"oye robot"' if a.etiqueta == "pos" else "una frase distinta cada vez (NO 'oye robot')"
    print(f"Robot en reposo, sin tocar el sensor. A 50 cm - 1 m del robot. Cada vez que aparezca AHORA, di {que}.\n"
          f"Son {a.repeticiones} veces, una cada {a.cada:.0f} s ({segundos:.0f} s en total). Ctrl+C para cortar antes.\n")
    input("Enter para empezar... ")
    estado_mic(a.ip, token)                                  # reinicia la ventana de los contadores
    emp = grabar(a.ip, token, segundos, a.cada, a.repeticiones)
    m = estado_mic(a.ip, token)
    if len(emp.pcm) < FS * 2: sys.exit("No se grabó nada (¿robot encendido y en la misma red?).")
    base = os.path.join(a.salida, f"{a.quien}_{a.etiqueta}_{int(time.time())}")
    informe(emp.pcm, emp.cortes, base, a.repeticiones)
    with open(base + ".json", "w", encoding="utf8") as f:      # para cortar_largo.py: en qué segundo del archivo cayó cada AHORA
        json.dump({"quien": a.quien, "etiqueta": a.etiqueta, "cada": a.cada, "cortes": emp.cortes, "mic": m,
                   "avisos": [round(t - emp.inicio, 2) for t in emp.avisos] if emp.inicio else []}, f)
    if m is None:
        print("\nOJO: este firmware no informa pérdidas de audio (sin mic_hz en /estado): la grabación puede tener huecos.")
    else:
        bien = m.get("mic_huecos", 0) == 0 and m.get("mic_desbordes", 0) == 0 and abs(m.get("mic_hz", 0) - FS) < FS * 0.01
        print(f"\nCaptura en la placa durante la grabación: {m.get('mic_hz', 0):.0f} muestras/s (deben ser {FS}), "
              f"huecos {m.get('mic_huecos')}, pausa más larga {m.get('mic_hueco_ms')} ms, desbordes {m.get('mic_desbordes')}"
              f" -> {'SIN PÉRDIDAS' if bien else 'SE PERDIÓ AUDIO: no usar esta grabación'}")
