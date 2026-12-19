#!/bin/sh
set -eu
printf 'local stratum 10\nallow %s\nallow 127.0.0.1\ncmdport 0\n' "$NTP_NET" > /etc/chrony/chrony.conf
# Docker Desktop은 호스트의 루프백 요청을 브리지 게이트웨이에서 전달한다.
if [ "$BIND_IP" = "127.0.0.1" ]; then
  gateway=$(ip -4 route show default | awk 'NR == 1 {print $3}')
  if [ -n "$gateway" ]; then
    printf 'allow %s/32\n' "$gateway" >> /etc/chrony/chrony.conf
  fi
fi
exec chronyd -d -x -f /etc/chrony/chrony.conf
