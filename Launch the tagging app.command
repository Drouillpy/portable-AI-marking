#!/bin/bash
# Ouvre la fenetre de marquage sur Mac / opens the marking window on a Mac.
# Laissez cette fenetre Terminal ouverte / leave this Terminal window open.
cd "$(dirname "$0")" || exit 1
PY="./python_mac/bin/python3.12"
if [ ! -x "$PY" ]; then
    echo "The kit is not prepared. First run '1_prepare the folder.command' (Internet required)."
    echo "Le kit n'est pas prepare. Lancez d'abord '1_prepare the folder.command' (avec Internet)."
    exit 1
fi
exec "$PY" app/fenetre.py "$@"
