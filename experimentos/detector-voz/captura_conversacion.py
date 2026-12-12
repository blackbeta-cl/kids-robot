"""Graba el audio REAL que oye el robot durante una conversación y lo alinea con su estado de voz.

Sirve para ver qué dispara la ventana de escucha: tu voz, el eco del propio robot o ruido. Cada 4 s baja los últimos 8 s del
micrófono (GET /mic/audio), los empalma, y a ~2 lecturas por segundo anota el estado de voz (/estado).
Guarda, SOLO en este PC (robot/palabra/placa_real/conversaciones/, fuera de git):
  conv_<hora>.wav   el audio continuo (16 kHz, ya filtrado y con ganancia x4)
  conv_<hora>.log   t_s, estado, ventanas, disparos, piso, umbral... una línea por lectura
Uso (PC del adulto, desde robot\palabra):  python captura_conversacion.py [--segundos 150]
Solo usa la librería estándar de Python.
"""
import argparse, json, os, sys, threading, time
import grabar_largo as g

AQUI = os.path.dirname(os.path.abspath(__file__))
NOMBRES = {0: "reposo", 1: "grabando", 2: "pensando", 3: "hablando", 4: "ESPERANDO"}

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--ip", default="192.168.1.100")
    ap.add_argument("--segundos", type=int, default=150)
    a = ap.parse_args()
    tok = g.leer_token()
    carpeta = os.path.join(AQUI, "placa_real", "conversaciones")
    os.makedirs(carpeta, exist_ok=True)
    base = os.path.join(carpeta, f"conv_{int(time.time())}")
    log = open(base + ".log", "w", encoding="utf-8", buffering=1)
    emp = g.Empalme(); inicio = [None]; fin = threading.Event()

    def audio():
        while not fin.is_set():
            try:
                t = time.time(); trozo = g.bajar_audio(a.ip, tok)
                if inicio[0] is None: inicio[0] = t - len(trozo) / 2 / g.FS
                emp.agregar(trozo)
            except Exception as ex: print("audio:", ex, file=sys.stderr)
            fin.wait(4.0)
    hilo = threading.Thread(target=audio, daemon=True); hilo.start()
    t0 = time.time()
    print("t_s estado vent auto turnos piso max_pico max_umbral win_it win_fin disp_ms disp_pico", file=log)
    print(f"Capturando {a.segundos} s. Haz la conversación AHORA. Ctrl+C para cortar.")
    try:
        while time.time() - t0 < a.segundos:
            try:
                e = json.loads(g.pedir(a.ip, tok, "/estado", 4))
                rel = time.time() - (inicio[0] or t0)
                print(f"{rel:.2f} {NOMBRES.get(e.get('voz_estado'))} {e.get('voz_ventanas')} {e.get('voz_autos')} {e.get('voz_turnos')} {e.get('voz_piso')} "
                      f"{e.get('voz_max_pico')} {e.get('voz_max_umbral')} {e.get('voz_win_it')} {e.get('voz_win_fin')} {e.get('voz_disparo_ms')} {e.get('voz_disparo_pico')}", file=log)
            except Exception as ex: print("estado:", ex, file=sys.stderr)
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    fin.set(); hilo.join(timeout=8)
    try: emp.agregar(g.bajar_audio(a.ip, tok))
    except Exception: pass
    import array
    x = array.array("h"); x.frombytes(bytes(emp.pcm[:len(emp.pcm) // 2 * 2]))
    g.guardar(x, base + ".wav")
    print(f"Listo: {len(x) / g.FS:.1f} s de audio, cortes de empalme {len(emp.cortes)}\n  {base}.wav\n  {base}.log")
