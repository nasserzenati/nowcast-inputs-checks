#!/bin/bash
# Installe la collecte automatique quotidienne (21h30) sur ce Mac. À lancer une seule fois.
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
PL="$HOME/Library/LaunchAgents/ch.nasserzenati.collecte-cnuced.plist"
mkdir -p "$HOME/Library/LaunchAgents" "$DIR/logs"
cp "$DIR/ch.nasserzenati.collecte-cnuced.plist" "$PL"
launchctl bootout "gui/$(id -u)" "$PL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PL"
echo "Installé. Test immédiat (la collecte du jour est déjà faite, le script doit simplement le dire)..."
launchctl kickstart -k "gui/$(id -u)/ch.nasserzenati.collecte-cnuced"
sleep 8
echo "---- dernières lignes du journal d'exécution ----"
tail -5 "$DIR/logs/collecte.log" || echo "(pas encore de journal)"
