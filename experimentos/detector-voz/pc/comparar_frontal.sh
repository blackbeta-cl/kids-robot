# Compila el frontal de TFLM en PC (WSL) y lo deja en ~/mww_pc/frontal_pc. Uso (en WSL): bash comparar_frontal.sh
set -e
cd robot/palabra
L=/mnt/c/Users/el adulto/OneDrive/Documentos/Arduino/libraries/Chirale_TensorFLowLite/src
M=$L/tensorflow/lite/experimental/microfrontend/lib
mkdir -p ~/mww_pc/o && cd ~/mww_pc/o
for f in $M/*.c; do gcc -O2 -c -I$L $f; done
for f in $M/*.cpp; do g++ -O2 -c -I$L $f; done
gcc -O2 -c -I$L robot/palabra/pc/frontal_pc.c
g++ -o ~/mww_pc/frontal_pc *.o -lm
ls -la ~/mww_pc/frontal_pc
