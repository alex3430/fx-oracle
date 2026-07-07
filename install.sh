#!/data/data/com.termux/files/usr/bin/env bash
# ---------------------------------------------------------------------
# FX-Oracle Termux installer
# ---------------------------------------------------------------------
set -e

echo "==> Updating Termux packages..."
pkg update -y
pkg upgrade -y

echo "==> Installing Python 3 and toolchain..."
pkg install -y python python-pip clang libffi openssl git

echo "==> Ensuring pip is up to date..."
python -m pip install --upgrade pip wheel setuptools

echo "==> Installing Python dependencies..."
python -m pip install -r requirements.txt

if [ ! -f .env ]; then
    echo "==> Creating .env from .env.example..."
    cp .env.example .env
    echo "    Edit .env and add your API keys."
fi

mkdir -p logs

echo "==> Installation complete."
echo "Run: bash run.sh EURUSD"
