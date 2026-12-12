// Banco de pruebas en PC: el mismo frontal de audio (TFLM microfrontend) que usará la placa. Lee int16 crudo (16 kHz) y escribe
// las características (uint16 x 0,0390625, 40 por paso de 10 ms) como float32 a stdout.
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include "tensorflow/lite/experimental/microfrontend/lib/frontend.h"
#include "tensorflow/lite/experimental/microfrontend/lib/frontend_util.h"

int main(int argc, char** argv) {
  struct FrontendConfig c;
  FrontendFillConfigWithDefaults(&c);
  c.window.size_ms = 30; c.window.step_size_ms = 10;
  c.filterbank.num_channels = 40; c.filterbank.lower_band_limit = 125.0f; c.filterbank.upper_band_limit = 7500.0f;
  c.noise_reduction.smoothing_bits = 10; c.noise_reduction.even_smoothing = 0.025f; c.noise_reduction.odd_smoothing = 0.06f; c.noise_reduction.min_signal_remaining = 0.05f;
  c.pcan_gain_control.enable_pcan = 1; c.pcan_gain_control.strength = 0.95f; c.pcan_gain_control.offset = 80.0f; c.pcan_gain_control.gain_bits = 21;
  c.log_scale.enable_log = 1; c.log_scale.scale_shift = 6;
  struct FrontendState s;
  if (!FrontendPopulateState(&c, &s, 16000)) { fprintf(stderr, "frontal: fallo\n"); return 1; }
  FILE* f = fopen(argv[1], "rb"); if (!f) return 2;
  fseek(f, 0, SEEK_END); long n = ftell(f) / 2; fseek(f, 0, SEEK_SET);
  int16_t* x = malloc(n * 2); fread(x, 2, n, f); fclose(f);
  size_t i = 0;
  while (i + 320 < (size_t)n) {
    size_t leidas = 0;
    struct FrontendOutput o = FrontendProcessSamples(&s, x + i, 160, &leidas);
    i += leidas;
    if (o.size) { for (size_t k = 0; k < o.size; k++) { float v = o.values[k] * 0.0390625f; fwrite(&v, 4, 1, stdout); } }
  }
  FrontendFreeStateContents(&s);
  return 0;
}
