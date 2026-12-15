#!/bin/sh
set -eu
cd "$(dirname "$0")"
test "$(git -C "$1" rev-parse HEAD)" = f907c7e8b94fa1080672d79284998ffc9a885e85
mkdir sources
mkdir sources/erp sources/design
git -C "$1" archive HEAD -- '*.py' VERSION static schema.sql requirements-server.txt ':!tests' >sources/erp.tar
git -C .. archive HEAD -- '*.py' templates static VERSION requirements.txt ':!tests' ':!deploy' >sources/design.tar
for app in erp design; do
  tar xf sources/$app.tar -C sources/$app
done
