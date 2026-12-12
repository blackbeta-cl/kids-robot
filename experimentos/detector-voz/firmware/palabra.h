/*
  palabra.h — detector de la palabra de activación ("oye robot") en la propia placa. MODO PRUEBA: mide, no activa nada.

  Todo es local: el audio del micrófono (INMP441, ya leído por la tarea de voz) pasa por el frontal de audio de TFLite Micro
  (40 canales, ventana de 30 ms, paso de 10 ms; las mismas opciones que microWakeWord) y por un modelo microWakeWord
  (stream_state_internal_quant, int8) que da una probabilidad cada 30 ms. Nada de este audio sale de la placa por sí solo.

  Solo se alimenta en reposo (no mientras graba por toque, piensa o habla: así no se oye a sí mismo ni compite por CPU).
  Lo que se ve, con el token, en GET /estado:  palabra_max (máximo de la media móvil de 5 pasos desde la última lectura),
  palabra_disparos (veces que pasó el umbral), palabra_pico y palabra_rms (nivel del micrófono, 16 bits), palabra_us_prom /
  palabra_us_max (tiempo de cálculo por paso de 30 ms), palabra_pasos.
  Con PALABRA_AUDIO_ATRAS 1 se guardan en RAM (PSRAM) los últimos 8 s de audio y GET /palabra/audio (con token) los entrega como WAV:
  sirve para medir con el canal real de la placa. Es solo RAM; no se envía a ningún sitio salvo que se pida con el token desde la red local.
  Para quitar esta parte: PALABRA_AUDIO_ATRAS 0.
*/
#pragma once

#include <esp_heap_caps.h>
#include <Chirale_TensorFlowLite.h>      // hace que Arduino añada la librería (TFLite Micro) a la compilación
#include "tensorflow/lite/experimental/microfrontend/lib/frontend.h"
#include "tensorflow/lite/experimental/microfrontend/lib/frontend_util.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/micro/micro_allocator.h"
#include "tensorflow/lite/micro/micro_resource_variable.h"
#include "tensorflow/lite/schema/schema_generated.h"
#include "palabra_modelos.h"      // varios modelos (el propio "oye robot" y preentrenados de prueba)

#ifndef PALABRA_ACTIVA
#define PALABRA_ACTIVA 1
#endif
#define PALABRA_UMBRAL 0.90f            // media móvil mínima para contar un disparo (en modo prueba solo se cuenta)
#define PALABRA_VENTANA 5               // pasos de 30 ms en la media móvil
#define PALABRA_REFRACTARIO_MS 1500     // tras un disparo no se vuelve a contar durante este tiempo
#define PALABRA_ARENA_BYTES (64 * 1024)
#define PALABRA_AUDIO_ATRAS 1
#define PALABRA_DESPLAZAR 6          // 24 bits -> 16 bits con ganancia x4. Antes iba en x1 porque "saturaba": lo que saturaba era la deriva lenta, que ahora quita microfono.h
#define PALABRA_ATRAS_SEG 8
#define PALABRA_ENTRADA_ESCALA 0.10196079f   // cuantización de la entrada del modelo (zero point -128)

#define PALABRA_MAX_MODELOS 4
struct PalabraModelo {
  const char* nombre = "";
  tflite::MicroInterpreter* interprete = nullptr;
  tflite::MicroResourceVariables* variables = nullptr;
  TfLiteTensor* entrada = nullptr;
  TfLiteTensor* salida = nullptr;
  int columnas = 3;                     // pasos de 10 ms por invocación (3 en el modelo propio, 2 en los preentrenados)
  int8_t trozo[3 * 40];
  int ntrozo = 0;
  uint8_t autotest[8] = {0};            // salidas con una entrada fija conocida (para comparar con el PC)
  float prob[PALABRA_VENTANA] = {0};
  int iprob = 0;
  uint32_t ultimoDisparo = 0;
  volatile float maxDesdeLeido = 0;
  volatile uint32_t disparos = 0;
  volatile uint32_t invocaciones = 0, usAcum = 0, usMax = 0;
};

struct PalabraEstado {
  bool lista = false;
  FrontendState frontal;
  PalabraModelo m[PALABRA_MAX_MODELOS];
  int nm = 0;
  int16_t pend[160];                    // muestras a la espera de completar 10 ms
  int npend = 0;
  float featSuma[40] = {0}; volatile uint32_t featN = 0;   // media por canal de las características int8 (para depurar)
  int8_t trozo_actual[40];              // última columna de 10 ms cuantizada
  bool alimentando = false;             // true si el último bloque se alimentó (para reiniciar al volver de una pausa)
  // estadísticas (las escribe la tarea de voz; /estado las lee y reinicia)
  volatile int32_t picoDesdeLeido = 0;
  volatile float rmsUltimo = 0;
  volatile uint32_t pasos = 0;          // columnas de 10 ms procesadas por el frontal
  // anillo de audio
  int16_t* anillo = nullptr;
  volatile uint32_t anilloPos = 0;
  volatile uint32_t anilloTotal = 0;
} palabra;

static void palabraReiniciarFlujo() {
  FrontendReset(&palabra.frontal);
  palabra.npend = 0;
  for (int j = 0; j < palabra.nm; j++) {
    PalabraModelo& m = palabra.m[j];
    m.ntrozo = 0; m.iprob = 0;
    for (int i = 0; i < PALABRA_VENTANA; i++) m.prob[i] = 0;
    if (m.variables) m.variables->ResetAll();
  }
}

bool palabraIniciar() {
#if !PALABRA_ACTIVA
  return false;
#else
  struct FrontendConfig c;
  FrontendFillConfigWithDefaults(&c);
  c.window.size_ms = 30; c.window.step_size_ms = 10;
  c.filterbank.num_channels = 40; c.filterbank.lower_band_limit = 125.0f; c.filterbank.upper_band_limit = 7500.0f;
  c.noise_reduction.smoothing_bits = 10; c.noise_reduction.even_smoothing = 0.025f; c.noise_reduction.odd_smoothing = 0.06f; c.noise_reduction.min_signal_remaining = 0.05f;
  c.pcan_gain_control.enable_pcan = 1; c.pcan_gain_control.strength = 0.95f; c.pcan_gain_control.offset = 80.0f; c.pcan_gain_control.gain_bits = 21;
  c.log_scale.enable_log = 1; c.log_scale.scale_shift = 6;
  if (!FrontendPopulateState(&c, &palabra.frontal, 16000)) { Serial.println("Palabra: no pude iniciar el frontal de audio."); return false; }

  static tflite::MicroMutableOpResolver<13> resolutor;
  resolutor.AddCallOnce(); resolutor.AddVarHandle(); resolutor.AddReadVariable(); resolutor.AddAssignVariable();
  resolutor.AddConv2D(); resolutor.AddDepthwiseConv2D(); resolutor.AddFullyConnected(); resolutor.AddReshape();
  resolutor.AddConcatenation(); resolutor.AddSplitV(); resolutor.AddStridedSlice(); resolutor.AddQuantize(); resolutor.AddLogistic();

  for (int j = 0; j < PALABRA_NUM_MODELOS && j < PALABRA_MAX_MODELOS; j++) {
    PalabraModelo& m = palabra.m[palabra.nm];
    m.nombre = PALABRA_MODELOS[j].nombre;
    const tflite::Model* modelo = tflite::GetModel(PALABRA_MODELOS[j].datos);
    if (modelo->version() != TFLITE_SCHEMA_VERSION) { Serial.printf("Palabra: %s: versión de modelo no soportada.\n", m.nombre); continue; }
    // En PSRAM: la memoria interna la necesita el TLS de la voz (con la arena dentro quedaban ~26 KB y la voz se colgaba).
    uint8_t* arena = (uint8_t*)heap_caps_malloc(PALABRA_ARENA_BYTES, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (!arena) arena = (uint8_t*)heap_caps_malloc(PALABRA_ARENA_BYTES, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    if (!arena) { Serial.printf("Palabra: %s: no hay memoria para el modelo.\n", m.nombre); continue; }
    tflite::MicroAllocator* ma = tflite::MicroAllocator::Create(arena, PALABRA_ARENA_BYTES);
    m.variables = tflite::MicroResourceVariables::Create(ma, 20);
    m.interprete = new tflite::MicroInterpreter(modelo, resolutor, ma, m.variables);
    if (m.interprete->AllocateTensors() != kTfLiteOk) { Serial.printf("Palabra: %s: AllocateTensors falló.\n", m.nombre); continue; }
    m.entrada = m.interprete->input(0);
    m.salida = m.interprete->output(0);
    if (m.entrada->type != kTfLiteInt8 || m.entrada->dims->data[2] != 40 || m.entrada->dims->data[1] < 1 || m.entrada->dims->data[1] > 3) { Serial.printf("Palabra: %s: entrada inesperada.\n", m.nombre); continue; }
    m.columnas = m.entrada->dims->data[1];
    Serial.printf("Palabra: %s listo (%d columnas, arena usada %u de %u).\n", m.nombre, m.columnas, (unsigned)m.interprete->arena_used_bytes(), (unsigned)PALABRA_ARENA_BYTES);
    for (int st = 0; st < 8; st++) {      // autotest: entrada determinista; el PC calcula lo mismo con LiteRT
      for (int c = 0; c < m.columnas; c++) for (int k = 0; k < 40; k++) m.entrada->data.int8[c * 40 + k] = (int8_t)(((st * 31 + c * 17 + k * 13) % 255) - 128);
      if (m.interprete->Invoke() == kTfLiteOk) m.autotest[st] = m.salida->data.uint8[0];
    }
    m.variables->ResetAll();
    palabra.nm++;
  }
  if (!palabra.nm) return false;
#if PALABRA_AUDIO_ATRAS
  palabra.anillo = (int16_t*)ps_malloc(16000 * PALABRA_ATRAS_SEG * 2);
  if (palabra.anillo) memset(palabra.anillo, 0, 16000 * PALABRA_ATRAS_SEG * 2);
#endif
  palabra.lista = true;
  Serial.printf("Palabra: %d modelos listos (modo prueba, solo miden).\n", palabra.nm);
  return true;
#endif
}

// Corre un modelo con sus columnas ya cuantizadas y actualiza su media móvil.
static void palabraPaso(PalabraModelo& m) {
  uint32_t t0 = micros();
  memcpy(m.entrada->data.int8, m.trozo, m.columnas * 40);
  if (m.interprete->Invoke() != kTfLiteOk) return;
  float p = m.salida->data.uint8[0] / 255.0f;
  m.prob[m.iprob] = p;
  m.iprob = (m.iprob + 1) % PALABRA_VENTANA;
  float media = 0;
  for (int i = 0; i < PALABRA_VENTANA; i++) media += m.prob[i];
  media /= PALABRA_VENTANA;
  if (media > m.maxDesdeLeido) m.maxDesdeLeido = media;
  uint32_t ahora = millis();
  if (media >= PALABRA_UMBRAL && ahora - m.ultimoDisparo > PALABRA_REFRACTARIO_MS) {
    m.ultimoDisparo = ahora;
    m.disparos = m.disparos + 1;
    Serial.printf("Palabra: DISPARO %s (media %.2f) [solo prueba]\n", m.nombre, media);
  }
  uint32_t us = micros() - t0;
  m.usAcum = m.usAcum + us;
  m.invocaciones = m.invocaciones + 1;
  if (us > m.usMax) m.usMax = us;
}

// Alimenta el detector con muestras de 16 bits a 16 kHz.
void palabraAlimentar(const int16_t* x, size_t n) {
  if (!palabra.lista) return;
  int32_t pico = 0; double suma = 0;
  for (size_t i = 0; i < n; i++) { int32_t v = abs((int32_t)x[i]); if (v > pico) pico = v; suma += (double)v * v; }
  if (pico > palabra.picoDesdeLeido) palabra.picoDesdeLeido = pico;
  if (n) palabra.rmsUltimo = sqrt(suma / n);
#if PALABRA_AUDIO_ATRAS
  if (palabra.anillo) {
    const uint32_t cap = 16000 * PALABRA_ATRAS_SEG;
    uint32_t pos = palabra.anilloPos;
    for (size_t i = 0; i < n; i++) { palabra.anillo[pos] = x[i]; if (++pos >= cap) pos = 0; }
    palabra.anilloPos = pos;
    palabra.anilloTotal = palabra.anilloTotal + n;
  }
#endif
  size_t i = 0;
  while (i < n) {
    size_t falta = 160 - palabra.npend, tomar = min(falta, n - i);
    memcpy(palabra.pend + palabra.npend, x + i, tomar * 2);
    palabra.npend += tomar; i += tomar;
    if (palabra.npend < 160) break;
    palabra.npend = 0;
    size_t leidas = 0;
    struct FrontendOutput o = FrontendProcessSamples(&palabra.frontal, palabra.pend, 160, &leidas);
    if (!o.size) continue;
    for (size_t k = 0; k < 40 && k < o.size; k++) {
      float v = o.values[k] * 0.0390625f / PALABRA_ENTRADA_ESCALA - 128.0f;
      palabra.trozo_actual[k] = (int8_t)constrain((int)lroundf(v), -128, 127);
    }
    palabra.pasos = palabra.pasos + 1;
    for (int k = 0; k < 40; k++) palabra.featSuma[k] += palabra.trozo_actual[k];
    palabra.featN = palabra.featN + 1;
    for (int j = 0; j < palabra.nm; j++) {
      PalabraModelo& m = palabra.m[j];
      memcpy(m.trozo + m.ntrozo * 40, palabra.trozo_actual, 40);
      if (++m.ntrozo == m.columnas) { m.ntrozo = 0; palabraPaso(m); }
    }
  }
}

// La tarea de voz la llama cuando NO está en reposo (grabando, pensando o hablando): se corta el flujo para no mezclar épocas.
void palabraPausa() {
  if (palabra.lista && palabra.alimentando) { palabra.alimentando = false; palabraReiniciarFlujo(); }
}
void palabraReanuda() { palabra.alimentando = true; }

// Copia ordenada de los últimos segundos de audio (para GET /palabra/audio). Devuelve bytes de PCM; el llamador libera con free().
size_t palabraCopiarAnillo(int16_t** salida) {
#if PALABRA_AUDIO_ATRAS
  if (!palabra.anillo) return 0;
  const uint32_t cap = 16000 * PALABRA_ATRAS_SEG;
  uint32_t validas = min((uint32_t)palabra.anilloTotal, cap);
  int16_t* b = (int16_t*)ps_malloc(validas * 2 + 4);
  if (!b) return 0;
  uint32_t pos = palabra.anilloPos;
  uint32_t ini = (pos + cap - validas) % cap;
  for (uint32_t i = 0; i < validas; i++) b[i] = palabra.anillo[(ini + i) % cap];
  *salida = b;
  return (size_t)validas * 2;
#else
  return 0;
#endif
}
