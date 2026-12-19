#!/bin/sh
set -eu
printf 'local stratum 10\nallow %s\nallow 127.0.0.1\ncmdport 0\n' "$NTP_NET" > /etc/chrony/chrony.conf
exec chronyd -d -x -f /etc/chrony/chrony.conf
