#!/usr/bin/env bash
# Spec-910 P4: deja el muñeco de la Calabaza en una carpeta fija, para que cambiar de rama no
# toque el que usan dev y prod, y dice cómo prenderlo (eso pide sudo, así que lo corre la persona).
set -euo pipefail
cd "$(dirname "$0")/../.."

DESTINO="${MUNECO_CARPETA:-$HOME/.local/share/storymaker-muneco}"
BLENDER="${BLENDER:-$(command -v blender || true)}"
[ -x "$BLENDER" ] || { echo "No encuentro Blender: BLENDER=/ruta/blender make muneco-install" >&2; exit 1; }
command -v ffmpeg >/dev/null || { echo "Falta ffmpeg" >&2; exit 1; }

mkdir -p "$DESTINO/muneco"
install -m 644 muneco/*.py muneco/cara.json muneco/cripta_medio.png "$DESTINO/muneco/"
sed -e "s|@USUARIO@|$(id -un)|" -e "s|@CARPETA@|$DESTINO|" -e "s|@BLENDER@|$BLENDER|" \
  muneco/storymaker-muneco.service > "$DESTINO/storymaker-muneco.service"

echo "Listo en $DESTINO. Para prenderlo (o reiniciarlo con lo nuevo):"
echo "  sudo install -m 644 $DESTINO/storymaker-muneco.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable storymaker-muneco && sudo systemctl restart storymaker-muneco"
echo "Para ver si anda: curl http://localhost:8060/salud"
