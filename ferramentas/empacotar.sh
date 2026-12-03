#!/usr/bin/env bash
# monta build/ com as dependências para Linux e confere o limite da Lambda (250 MB descompactado)
set -euo pipefail
rm -rf build && mkdir build
pip install -q -r requirements.txt -t build --no-compile --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 --python-version 3.13 --only-binary=:all:
rm -rf build/pyarrow/tests build/pyarrow/include
cp -r ingestao build/
tamanho=$(du -sm build | cut -f1)
echo "pacote: ${tamanho} MB"
[ "$tamanho" -lt 250 ]
