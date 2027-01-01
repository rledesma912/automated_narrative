#!/usr/bin/env bash
# Spec-990: deja la copia semanal en una carpeta fija (cambiar de rama no la toca), prepara
# los discos y dice cómo prenderla (eso pide sudo, así que lo corre la persona).
#   DESTINO=/otro/disco/respaldos [DESTINO_2=/un/tercero/respaldos] make respaldo-instalar
set -euo pipefail
cd "$(dirname "$0")/../.."

CARPETA="${RESPALDO_CARPETA:-$HOME/.local/share/storymaker-respaldo}"
CONF="$CARPETA/respaldo.conf"
mkdir -p "$CARPETA"
if [ ! -f "$CONF" ] || [ -n "${DESTINO:-}" ]; then
  [ -n "${DESTINO:-}" ] || { echo "Falta decir dónde: DESTINO=/otro/disco/respaldos make respaldo-instalar" >&2; exit 1; }
  printf 'PROYECTO=%s\nDESTINO=%s\nDESTINO_2=%s\n' "$PWD" "$DESTINO" "${DESTINO_2:-}" > "$CONF"
fi
install -m 644 scripts/respaldo/respaldo.py "$CARPETA/respaldo.py"
DATOS="$(sed -n "s/^PROYECTO=//p" "$CONF")/data/prod"
mkdir -p "$DATOS/respaldo"
for u in service timer path; do
  sed -e "s|@USUARIO@|$(id -un)|" -e "s|@CARPETA@|$CARPETA|" -e "s|@DATOS@|$DATOS|" \
    "scripts/respaldo/storymaker-respaldo.$u" > "$CARPETA/storymaker-respaldo.$u"
done
python3 "$CARPETA/respaldo.py" preparar

echo
echo "Para que ande el botón del inicio (y se haga sola a los 10 días si nadie lo toca):"
echo "  sudo install -m 644 $CARPETA/storymaker-respaldo.{service,timer,path} /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now storymaker-respaldo.timer storymaker-respaldo.path"
