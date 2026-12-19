#!/bin/sh
set -eu
umask 077
python /broker/policy.py /run/dynsec.json
if [ ! -s /certs/generated/server.crt ]; then
  sh /certs/make_certs.sh
fi
chmod 755 /certs/generated
chown mosquitto /run/dynsec.json /certs/generated/server.key
exec mosquitto -c /broker/mosquitto.conf
