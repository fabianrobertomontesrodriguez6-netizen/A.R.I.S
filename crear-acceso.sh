#!/bin/sh
# Crea (o arregla) el acceso a ARIS en el menú y en el escritorio de ESTE PC, apuntando a donde esté ahora su
# carpeta. Úsalo al llegar a otro PC o si cambias el disco de nombre. No instala nada ni necesita internet.
AQUI="$(cd "$(dirname "$0")" && pwd)"
ESCRITORIO="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
ENTRADA="[Desktop Entry]
Type=Application
Name=A.R.I.S
Comment=Asistente personal local
StartupNotify=true
StartupWMClass=ARIS
Exec=\"$AQUI/ARIS\"
Path=$AQUI
Icon=$AQUI/ui/aris.svg
Terminal=false
Categories=Utility;
"
mkdir -p "$HOME/.local/share/applications"
printf '%s' "$ENTRADA" > "$HOME/.local/share/applications/aris.desktop"
if [ -d "$ESCRITORIO" ]; then
    printf '%s' "$ENTRADA" > "$ESCRITORIO/ARIS.desktop"
    chmod +x "$ESCRITORIO/ARIS.desktop"
    command -v gio >/dev/null && gio set "$ESCRITORIO/ARIS.desktop" metadata::trusted true 2>/dev/null
fi
chmod +x "$AQUI/ARIS" "$AQUI/aris-consola" 2>/dev/null
echo "Listo: ARIS en el menú y en el escritorio, apuntando a $AQUI"
