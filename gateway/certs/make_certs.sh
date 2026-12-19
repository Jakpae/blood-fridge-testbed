#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
mkdir -p generated
cd generated
if [ ! -s ca.crt ]; then
  openssl req -x509 -newkey rsa:3072 -nodes -days 3650 -subj /CN=BFT-Lab-CA \
    -addext basicConstraints=critical,CA:TRUE -keyout ca.key -out ca.crt
fi
openssl req -newkey rsa:2048 -nodes -subj /CN=broker -keyout server.key -out server.csr
printf 'subjectAltName=DNS:broker,DNS:localhost,IP:127.0.0.1,IP:%s\nextendedKeyUsage=serverAuth\n' \
  "${BIND_IP:-127.0.0.1}" > server.ext
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
  -days 365 -extfile server.ext -out server.crt
chmod 644 ca.crt server.crt
