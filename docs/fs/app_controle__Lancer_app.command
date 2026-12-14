#!/bin/zsh
# Double-clic : ouvre l'application dans le navigateur (adresse localhost).
# Pour l'arrêter : fermer cette fenêtre du Terminal, ou Ctrl+C.
cd "$(dirname "$0")"
PY=python3
if ! $PY -c "import streamlit" 2>/dev/null; then
  PY=/opt/anaconda3/bin/python3
fi
exec $PY -m streamlit run app.py
