#!/bin/sh
# SOLO para montar ARIS desde cero con internet. Una ARIS ya montada es portátil: lleva dentro de su carpeta
# Python, Node, librerías y modelos (sistema/linux-x64, datos/), y funciona en otro PC Linux sin instalar nada.
set -e
PROYECTO="$(cd "$(dirname "$0")" && pwd)"
DATOS="${ARIS_DATOS:-$PROYECTO/datos/usuario}"
M="$PROYECTO/datos/modelos"
mkdir -p "$DATOS"
VOCES="https://huggingface.co/rhasspy/piper-voices/resolve/main/es"
mkdir -p "$M/piper-voz" "$M/descargas"

bajar() {  # bajar URL DESTINO
    [ -s "$2" ] || { echo "Descargando $(basename "$2")..."; curl -fL --retry 3 -sS -o "$2" "$1"; }
}

# Voz femenina (Piper): rápida por defecto y una de más calidad como alternativa.
for v in es_ES/sharvard/medium/es_ES-sharvard-medium es_AR/daniela/high/es_AR-daniela-high; do
    bajar "$VOCES/$v.onnx" "$M/piper-voz/$(basename "$v").onnx"
    bajar "$VOCES/$v.onnx.json" "$M/piper-voz/$(basename "$v").onnx.json"
done

# Transcripción en español (Vosk): modelo, y biblioteca para el futuro aris-audio en C++.
if [ ! -d "$M/vosk-es" ]; then
    bajar https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip "$M/descargas/vosk-es.zip"
    unzip -q -o "$M/descargas/vosk-es.zip" -d "$M" && mv "$M/vosk-model-small-es-0.42" "$M/vosk-es"
fi
if [ ! -d "$M/vosk-lib" ]; then
    bajar https://github.com/alphacep/vosk-api/releases/download/v0.3.45/vosk-linux-x86_64-0.3.45.zip "$M/descargas/vosk-lib.zip"
    unzip -q -o "$M/descargas/vosk-lib.zip" -d "$M" && mv "$M/vosk-linux-x86_64-0.3.45" "$M/vosk-lib"
fi

# Sentido (embeddings multilingües, ~120 MB): entender frases nuevas y buscar por significado.
# Va en la carpeta de ARIS (datos/), junto a la Wikipedia.
SENTIDO_URL=https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2/resolve/main
S="$PROYECTO/datos/modelos/sentido"
mkdir -p "$S"
bajar "$SENTIDO_URL/onnx/model_quantized.onnx" "$S/model_quantized.onnx"
bajar "$SENTIDO_URL/tokenizer.json" "$S/tokenizer.json"

# Wikipedia en español sin conexión (Kiwix «mini», ~3,8 GB: la introducción de cada artículo).
W="$PROYECTO/datos/wikipedia"
mkdir -p "$W"
if ! ls "$W"/*.zim >/dev/null 2>&1; then
    ZIM=$(curl -fsSL https://download.kiwix.org/zim/wikipedia/ | grep -o 'wikipedia_es_all_mini_[0-9-]*\.zim' | sort -u | tail -1)
    curl -fL -C - --retry 10 -o "$W/$ZIM.parcial" "https://download.kiwix.org/zim/wikipedia/$ZIM" && mv "$W/$ZIM.parcial" "$W/$ZIM"
fi

# Python portátil (python-build-standalone, vía uv) con los motores de voz, sentido y lectura de libros.
R="$PROYECTO/sistema/linux-x64"
if [ ! -x "$R/python/bin/python3" ]; then
    command -v uv >/dev/null || { echo "Hace falta uv (https://docs.astral.sh/uv/) para bajar el Python portátil"; exit 1; }
    T="$(mktemp -d)"; uv python install 3.13 --install-dir "$T" --no-bin
    mkdir -p "$R"; cp -a "$T"/cpython-3.13*/. "$R/python/"; rm -rf "$T"
fi
"$R/python/bin/python3" -m pip install -q --break-system-packages vosk piper-tts pymupdf snowballstemmer onnxruntime \
    tokenizers numpy libzim pyflakes icalendar recurring-ical-events python-docx ruff groq playwright
# Navegador interno de ARIS (Firefox sin ventana, dentro de su carpeta): buscar, leer y aprender sin tu navegador.
PLAYWRIGHT_BROWSERS_PATH="$R/navegador" "$R/python/bin/python3" -m playwright install firefox
mkdir -p "$PROYECTO/Biblioteca"
echo "Listo. Node portátil: descomprime node-v22-linux-x64 en $R/node; voz clonada: Python 3.11 en $R/python-voz."
