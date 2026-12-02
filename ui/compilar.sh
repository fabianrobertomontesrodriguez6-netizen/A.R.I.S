#!/bin/sh
# Genera el binario ARIS (un solo archivo, no necesita .NET instalado para ejecutarse).
set -e
AQUI="$(cd "$(dirname "$0")" && pwd)"
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1 PATH="$HOME/.dotnet:$PATH"
dotnet publish "$AQUI/ArisUI.csproj" -c Release -r linux-x64 --self-contained true \
    -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true -p:DebugType=none \
    -o "$AQUI/publicado"
cp "$AQUI/publicado/ARIS" "$AQUI/../ARIS"
chmod +x "$AQUI/../ARIS"
echo "Listo: $AQUI/../ARIS"
