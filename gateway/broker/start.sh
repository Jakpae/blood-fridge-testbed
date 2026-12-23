#!/bin/sh
set -eu
umask 077
data=/mosquitto/data
mkdir -p "$data"
chown mosquitto "$data"
chmod 700 "$data"
# 권한을 내린 뒤 실제로 파일을 만들 수 있는지 확인한다.
python - "$data" <<'PY'
import os, pwd, sys, tempfile

user = pwd.getpwnam("mosquitto")
os.setgroups([])
os.setgid(user.pw_gid)
os.setuid(user.pw_uid)
with tempfile.NamedTemporaryFile(dir=sys.argv[1]) as probe:
    probe.write(b"1")
    probe.flush()
PY
python -m broker.policy /run/dynsec.json
sh /certs/make_certs.sh check
cp /certs/generated/server.key /run/server.key
chmod 600 /run/server.key
chown mosquitto /run/dynsec.json /run/server.key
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
