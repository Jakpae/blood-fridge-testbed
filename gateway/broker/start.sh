#!/bin/sh
set -eu
umask 077
python -m broker.policy /run/dynsec.json
if [ ! -s /certs/generated/server.crt ]; then
  sh /certs/make_certs.sh
fi
chmod 755 /certs/generated
chown mosquitto /run/dynsec.json /certs/generated/server.key
exec env -i PATH="$PATH" mosquitto -c /broker/mosquitto.conf
