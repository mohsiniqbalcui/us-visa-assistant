#!/bin/bash
# Sets up everything the first time and then starts the app. Run it with: bash run.sh
set -e
cd "$(dirname "$0")"

# Find a Python that all libraries support.
PYTHON=""
for name in python3.13 python3.12 python3.11 python3.14 python3; do
  if command -v "$name" >/dev/null && "$name" -c 'import sys; sys.exit(not (3, 11) <= sys.version_info[:2] <= (3, 14))'; then
    PYTHON="$name"
    break
  fi
done
if [ -z "$PYTHON" ] && [ ! -d .venv ]; then
  echo "Python 3.11 to 3.14 is needed. Install it with: brew install python@3.12"
  exit 1
fi

# Keep the libraries inside this folder, apart from other projects.
[ -d .venv ] || "$PYTHON" -m venv .venv
# Install again only when requirements.txt has changed.
if ! cmp -s requirements.txt .venv/installed.txt; then
  echo "Installing libraries. The first time takes a few minutes."
  .venv/bin/python -m pip install --quiet --upgrade pip
  .venv/bin/python -m pip install --quiet -r requirements.txt
  cp requirements.txt .venv/installed.txt
fi

# Make the settings file, but never replace one that exists.
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env. Put your Groq key in it to turn on the AI explanations."
fi

# "localhost" means that only this computer can open the app, because it handles private documents.
exec .venv/bin/python -m streamlit run streamlit_app.py --server.address localhost
