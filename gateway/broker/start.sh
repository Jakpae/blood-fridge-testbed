#!/bin/sh
set -eu
umask 077
python -m broker.policy /run/dynsec.json
if [ ! -s /certs/generated/server.crt ]; then
  sh /certs/make_certs.sh
fi
chmod 755 /certs/generated
chown mosquitto /run/dynsec.json /certs/generated/server.key
case "${MQTT_TLS_ONLY:-0}" in
  0)
    conf=/run/mosquitto.conf
    cat /broker/mosquitto.conf > "$conf"
    echo 'listener 1883' >> "$conf"
    ;;
  1)
    # 수집기에는 공개 CA만 전달한다.
    cp /certs/generated/ca.crt /public/ca.crt
    chmod 644 /public/ca.crt
    conf=/broker/mosquitto.conf
    ;;
  *) echo "MQTT_TLS_ONLY 값은 0 또는 1이어야 합니다" >&2; exit 1 ;;
esac
exec env -i PATH="$PATH" mosquitto -c "$conf"
