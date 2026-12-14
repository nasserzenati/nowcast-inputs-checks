#!/bin/bash
# Arrête la collecte automatique quotidienne.
PL="$HOME/Library/LaunchAgents/ch.nasserzenati.collecte-cnuced.plist"
launchctl bootout "gui/$(id -u)" "$PL" 2>/dev/null; rm -f "$PL"; echo "Collecte automatique arrêtée."
