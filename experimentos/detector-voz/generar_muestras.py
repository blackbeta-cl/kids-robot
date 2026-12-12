"""Genera muestras SINTETICAS de "oye robot" (y negativos parecidos) con edge-tts, en voces en español.

Solo se manda a edge-tts el texto de las frases (nada de audio ni datos del niño).
Salida (en --salida, por defecto robot/palabra/muestras/, fuera de git):
  positivas/*.wav   16 kHz mono 16 bits
  negativas/*.wav   frases parecidas y habla normal
Uso:  python generar_muestras.py [--voces 12] [--salida carpeta]
Requiere: pip install edge-tts   y ffmpeg en el PATH.
"""
import argparse, asyncio, os, subprocess, sys, tempfile, random
import edge_tts

POSITIVAS = ["Oye robot", "Oye, robot", "¡Oye robot!", "Oye Robot."]
# Parecidas (negativas duras): comparten medio nombre, o suenan casi igual.
NEGATIVAS = [
    "Oye", "Robot", "Oye roberto", "Oye Roberto, ven", "Oye rodrigo", "Hola robot", "Ey robot", "Oye, el robot es genial",
    "Oye ropa", "Oye robo", "Oye bot", "Oye, rojo", "Hoy no", "Oye <nombre>", "Oye papá", "Oye mamá", "Oye, mira esto",
    "Los robots son geniales", "Quiero construir un robot", "El robot se movió", "Oye, ¿qué hora es?", "¿Me ayudas con la tarea?",
    "Voy a jugar un rato", "Mira ese dinosaurio", "¿Qué hay para almorzar?", "Ya terminé de comer", "Apaga la tele, por favor",
    "Vamos al colegio", "Hoy tuve prueba de matemáticas", "Me duele la cabeza", "Buenas noches", "Qué bien, gané",
]
# Variaciones de velocidad y tono (el tono alto imita voces más agudas; no es una voz de niño real).
VARIANTES = [("+0%", "+0Hz"), ("-15%", "+0Hz"), ("+15%", "+0Hz"), ("+0%", "+25Hz"), ("+10%", "+40Hz"), ("-10%", "-15Hz"), ("+5%", "+60Hz")]


async def listar_voces(n):
    todas = [v["ShortName"] for v in await edge_tts.list_voices() if v["Locale"].startswith("es-")]
    # Prioridad a es-CL, luego el resto; se alterna para tener variedad de acentos
    cl = [v for v in todas if v.startswith("es-CL")]
    resto = [v for v in todas if not v.startswith("es-CL")]
    random.Random(1).shuffle(resto)
    return (cl + resto)[:n]


def a_wav16k(mp3, wav):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3, "-ar", "16000", "-ac", "1", "-sample_fmt", "s16", wav], check=True)


async def una(voz, texto, rate, pitch, destino, sem):
    async with sem:
        for intento in range(3):
            try:
                with tempfile.TemporaryDirectory() as t:
                    mp3 = os.path.join(t, "a.mp3")
                    await edge_tts.Communicate(texto, voz, rate=rate, pitch=pitch).save(mp3)
                    a_wav16k(mp3, destino)
                return True
            except Exception as e:  # reintenta; si falla 3 veces, se salta
                await asyncio.sleep(1 + intento)
        print("  falló:", voz, texto, file=sys.stderr)
        return False


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voces", type=int, default=12)
    ap.add_argument("--salida", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "muestras"))
    a = ap.parse_args()
    voces = await listar_voces(a.voces)
    print("Voces:", ", ".join(voces))
    for c in ("positivas", "negativas"):
        os.makedirs(os.path.join(a.salida, c), exist_ok=True)
    sem = asyncio.Semaphore(6)
    tareas = []
    for v in voces:
        for i, texto in enumerate(POSITIVAS):
            for j, (r, p) in enumerate(VARIANTES):
                tareas.append(una(v, texto, r, p, os.path.join(a.salida, "positivas", f"{v}_p{i}_{j}.wav"), sem))
        for i, texto in enumerate(NEGATIVAS):
            r, p = VARIANTES[i % len(VARIANTES)]
            tareas.append(una(v, texto, r, p, os.path.join(a.salida, "negativas", f"{v}_n{i}.wav"), sem))
    res = await asyncio.gather(*tareas)
    print(f"Listo: {sum(res)} de {len(res)} muestras en {a.salida}")


asyncio.run(main())
