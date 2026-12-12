"""Captura muestras REALES de "oye robot" con el micrófono del propio robot (INMP441), para reentrenar el detector.

Cómo funciona: tú dices la frase frente al robot; el script espera, baja con /palabra/audio los últimos 8 s que oyó la placa
y recorta 2 s (16 kHz, mono) alrededor de lo más fuerte. Los archivos quedan SOLO en este PC (robot/palabra/placa_real/<quien>/,
fuera de git); no se sube nada a ningún sitio.

Uso (PC del adulto, con el robot encendido y en la misma red, en reposo: sin tocar el sensor):
    python capturar_placa.py --quien adulto            # 50 positivas + 40 negativas
    python capturar_placa.py --quien nino --positivas 30 --negativas 20
    python capturar_placa.py --probar                # baja un audio y muestra su nivel, sin guardar
Cada ronda: lee la consigna, pulsa Enter y di la frase dentro de los 3 s siguientes. Ctrl+C para parar cuando quieras.
Solo usa la librería estándar de Python. El token se lee de robot_rostro/wifi_config.h (no se muestra).
"""
import argparse, array, os, re, struct, sys, time, urllib.request, wave

AQUI = os.path.dirname(os.path.abspath(__file__))
FS = 16000
SEG = 2.0

CONSIGNAS_POS = [
    "normal, a 1 m", "normal, a 50 cm", "suave, a 1 m", "fuerte, a 1 m", "rápido", "lento y claro",
    "agudo, como niño", "grave", "a 2 m, desde el sofá", "mirando hacia otro lado", "con la tele o música de fondo",
    "cansado, medio dormido", "desde el costado del robot", "a 1,5 m, de pie",
]
CONSIGNAS_NEG = [
    "di 'oye'", "di 'robot'", "di 'oye Roberto'", "di 'hola robot'", "di 'oye papá'", "di 'oye mamá'", "di 'oye, mira'",
    "frase cualquiera: 'voy a tomar agua'", "frase cualquiera: 'qué rico el almuerzo'", "tose o carraspea",
    "silencio (no digas nada)", "'los robots son geniales'", "habla normal con alguien de otra cosa",
    "aplaude una vez", "música o tele sin hablar tú",
]


# Versión para niños (--nino): consignas cortas y juguetonas, menos rondas.
CONSIGNAS_POS_NINO = [
    "normal, parado frente al robot", "como si lo llamaras de lejos", "bajito, como un secreto", "fuerte, ¡como si estuviera sordo!",
    "rápido", "lento, como un robot", "con voz de robot", "sentado en el suelo", "desde el sillón", "mirando hacia otro lado",
    "cantando la frase", "con voz de dormido",
]
CONSIGNAS_NEG_NINO = [
    "di solo 'oye'", "di solo 'robot'", "di 'hola robot'", "di 'oye papá'", "di 'oye mamá'", "cuéntale algo al robot, pero sin decir 'oye robot'",
    "di 'voy a tomar agua'", "di 'qué rico el almuerzo'", "tose o estornuda", "no digas nada (silencio)", "aplaude una vez", "ríete",
]


def leer_config():
    ruta = os.path.join(AQUI, "..", "robot_rostro", "wifi_config.h")
    t = open(ruta, encoding="utf8").read()
    tok = re.search(r'#define\s+TOKEN_ROBOT\s+"([^"]*)"', t).group(1)
    return tok


def bajar_audio(ip, token):
    req = urllib.request.Request(f"http://{ip}/palabra/audio", headers={"x-token": token})
    with urllib.request.urlopen(req, timeout=15) as r:
        datos = r.read()
    w = wave.open(__import__("io").BytesIO(datos))
    assert w.getframerate() == FS and w.getnchannels() == 1
    a = array.array("h"); a.frombytes(w.readframes(w.getnframes()))
    return a


def energia_ventanas(a, paso=1600):                 # 100 ms
    return [sum(x * x for x in a[i:i + paso]) / paso for i in range(0, len(a) - paso + 1, paso)]


def recortar(a, ultimos=False):
    n = int(FS * SEG)
    if len(a) <= n: return a
    if ultimos: return a[-n:]
    e = energia_ventanas(a)
    k = int(SEG * 10)                                  # ventanas por segmento
    mejor, ini = -1, 0
    for i in range(0, len(e) - k + 1):
        s = sum(e[i:i + k])
        if s > mejor: mejor, ini = s, i
    ini = min(ini * 1600, len(a) - n)
    return a[ini:ini + n]


def nivel(a):
    pico = max((abs(x) for x in a), default=0)
    rms = (sum(x * x for x in a) / max(1, len(a))) ** 0.5
    return int(pico), int(rms)


def guardar(a, ruta):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(FS); w.writeframes(a.tobytes())


def serie(ip, token, carpeta, quien, n, consignas, etiqueta):
    for k in range(n):
        c = consignas[k % len(consignas)]
        input(f"[{etiqueta} {k + 1}/{n}] {c}. Enter y habla (tienes 3 s)... ")
        time.sleep(4.5)
        try:
            a = bajar_audio(ip, token)
        except Exception as e:
            print("   no pude bajar el audio:", e); continue
        sol = recortar(a, ultimos=c.startswith("silencio"))
        pico, rms = nivel(sol)
        aviso = ""
        if etiqueta == "pos" and rms < 150: aviso = "  ¡MUY BAJO, repite más fuerte o más cerca!"
        if pico >= 32000: aviso = "  ¡SATURADO!"
        guardar(sol, os.path.join(carpeta, etiqueta == "pos" and "positivas" or "negativas", f"{quien}_{etiqueta}_{int(time.time())}_{k}.wav"))
        print(f"   guardado (pico {pico}, rms {rms}){aviso}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--quien", default="adulto")
    ap.add_argument("--ip", default="192.168.1.100")
    ap.add_argument("--positivas", type=int, default=50)
    ap.add_argument("--negativas", type=int, default=40)
    ap.add_argument("--probar", action="store_true")
    ap.add_argument("--nino", action="store_true", help="consignas simples y 30+20 rondas")
    ap.add_argument("--salida", default=os.path.join(AQUI, "placa_real"))
    a = ap.parse_args()
    token = leer_config()
    if a.probar:
        x = bajar_audio(a.ip, token)
        print("audio de %.1f s, pico %d, rms %d" % ((len(x) / FS,) + nivel(x)))
        sys.exit(0)
    print("Robot en reposo (sin tocar el sensor). Ctrl+C para parar.")
    carpeta = os.path.join(a.salida, a.quien)
    pos, neg = CONSIGNAS_POS, CONSIGNAS_NEG
    if a.nino:
        pos, neg = CONSIGNAS_POS_NINO, CONSIGNAS_NEG_NINO
        if a.positivas == 50: a.positivas = 30
        if a.negativas == 40: a.negativas = 20
        print("\n¡Hola! Vas a enseñarle al robot a oír su nombre. Pulsa Enter, y cuando quieras di: OYE ROBOT.\n"
              "Cuando diga 'di ...' haz lo que dice. ¡Tú puedes! (Primero las 30 de 'oye robot', luego 20 de otras cosas.)\n")
    serie(a.ip, token, carpeta, a.quien, a.positivas, pos, "pos")
    if a.nino: print("\n¡Muy bien! Ahora vienen cosas que NO son 'oye robot'.\n")
    serie(a.ip, token, carpeta, a.quien, a.negativas, neg, "neg")
    print("Listo. Muestras en", carpeta)
