# Descarga ruido de fondo y respuestas de sala (para aumentar). Puede tardar. Los datos mezclan licencias: solo uso personal no comercial.
# Versión adaptada a Colab con datasets nuevos (devuelve AudioDecoder) y sin depender de torchcodec para los archivos locales.
import os, subprocess, glob
import numpy as np
import scipy.io.wavfile
import datasets
from tqdm import tqdm

def fila_a_array(audio):
    """Devuelve (array float32 mono, tasa) tanto para dict clásico como para AudioDecoder."""
    if isinstance(audio, dict):
        return np.asarray(audio["array"], dtype=np.float32), audio["sampling_rate"]
    m = audio.get_all_samples()
    d = m.data.numpy()
    return d.mean(axis=0).astype(np.float32), m.sample_rate

# --- MIT RIR ---
if not (os.path.isdir("mit_rirs") and os.listdir("mit_rirs")):
    os.makedirs("mit_rirs", exist_ok=True)
    rir = datasets.load_dataset("davidscripka/MIT_environmental_impulse_responses", split="train", streaming=True)
    for i, row in enumerate(tqdm(rir)):
        arr, sr = fila_a_array(row["audio"])
        if sr != 16000:
            import scipy.signal
            arr = scipy.signal.resample_poly(arr, 16000, sr)
        scipy.io.wavfile.write(f"mit_rirs/rir_{i:04d}.wav", 16000, (np.clip(arr, -1, 1) * 32767).astype(np.int16))

def convertir(origen_glob, salida, maximo=None):
    os.makedirs(salida, exist_ok=True)
    archivos = sorted(glob.glob(origen_glob, recursive=True))[:maximo]
    for f in tqdm(archivos):
        nombre = os.path.splitext(os.path.basename(f))[0] + ".wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f, "-ar", "16000", "-ac", "1", "-sample_fmt", "s16", os.path.join(salida, nombre)], check=False)

# --- AudioSet (una parte) ---
if not (os.path.isdir("audioset_16k") and os.listdir("audioset_16k")):
    os.makedirs("audioset", exist_ok=True)
    !wget -q -O audioset/bal_train09.tar https://huggingface.co/datasets/agkphysics/AudioSet/resolve/main/data/bal_train09.tar
    !cd audioset && tar -xf bal_train09.tar
    convertir("audioset/audio/**/*.flac", "audioset_16k")

# --- Free Music Archive (xsmall) ---
if not (os.path.isdir("fma_16k") and os.listdir("fma_16k")):
    os.makedirs("fma", exist_ok=True)
    !wget -q -O fma/fma_xs.zip https://huggingface.co/datasets/mchl914/fma_xsmall/resolve/main/fma_xs.zip
    !cd fma && unzip -q fma_xs.zip
    convertir("fma/fma_small/**/*.mp3", "fma_16k")
print("audioset_16k:", len(os.listdir("audioset_16k")), " fma_16k:", len(os.listdir("fma_16k")), " mit_rirs:", len(os.listdir("mit_rirs")))
