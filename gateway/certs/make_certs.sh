#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
fail() { echo "$1" >&2; exit 1; }

check_certs() {
  openssl verify -purpose sslserver -CAfile generated/ca.crt generated/server.crt
  cert_pub=$(openssl x509 -in generated/server.crt -noout -pubkey)
  key_pub=$(openssl pkey -in generated/server.key -passin pass: -pubout) ||
    fail "서버 개인키를 읽을 수 없습니다."
  [ "$cert_pub" = "$key_pub" ] || fail "서버 인증서와 개인키가 일치하지 않습니다."
  if ! openssl verify -CAfile generated/ca.crt -verify_ip "${BIND_IP:-127.0.0.1}" generated/server.crt >/dev/null 2>&1; then
    echo "경고: 서버 인증서에서 BIND_IP=${BIND_IP:-127.0.0.1} 검증에 실패했습니다. 주소를 확인하고 인증서를 갱신하세요." >&2
  fi
  for cert in generated/ca.crt generated/server.crt; do
    openssl x509 -in "$cert" -noout -enddate
    openssl x509 -in "$cert" -noout -checkend 2592000 ||
      echo "경고: $cert 만료까지 30일 이하입니다. 갱신 절차를 확인하세요." >&2
  done
}

[ ! -e generated/ca.key ] || fail "기존 generated/ca.key를 private/ca.key로 먼저 옮기세요."
case "${1:-renew}" in
  check) check_certs; exit 0 ;;
  init)
    if [ -s generated/server.crt ]; then
      [ -s generated/server.key ] || fail "서버 키가 없습니다. 갱신이 필요합니다."
      check_certs
      exit 0
    fi ;;
  renew) ;;
  *) fail "사용법: make_certs.sh [init|check|renew]" ;;
esac

mkdir -p generated private
chmod 700 private
chmod 755 generated
tmp=$(mktemp -d generated/.issue.XXXXXX)
trap 'rm -f "$tmp/server.key" "$tmp/server.csr" "$tmp/server.ext" "$tmp/server.crt"; rmdir "$tmp"' EXIT
if [ ! -e generated/ca.crt ]; then
  [ ! -e private/ca.key ] && [ ! -e generated/server.crt ] && [ ! -e generated/server.key ] ||
    fail "CA 인증서가 없습니다. 기존 CA를 복구하세요."
  openssl req -x509 -newkey rsa:3072 -nodes -days 3650 -subj /CN=BFT-Lab-CA \
    -addext basicConstraints=critical,CA:TRUE -keyout private/ca.key -out generated/ca.crt
fi
[ -s private/ca.key ] || fail "갱신에는 private/ca.key가 필요합니다."
chmod 600 private/ca.key
openssl req -newkey rsa:2048 -nodes -subj /CN=broker -keyout "$tmp/server.key" -out "$tmp/server.csr"
printf 'subjectAltName=DNS:broker,DNS:localhost,IP:127.0.0.1,IP:%s\nextendedKeyUsage=serverAuth\n' \
  "${BIND_IP:-127.0.0.1}" > "$tmp/server.ext"
openssl x509 -req -in "$tmp/server.csr" -CA generated/ca.crt -CAkey private/ca.key \
  -set_serial "0x$(openssl rand -hex 16)" -days 365 -extfile "$tmp/server.ext" -out "$tmp/server.crt"
openssl verify -purpose sslserver -CAfile generated/ca.crt "$tmp/server.crt"
chmod 644 generated/ca.crt "$tmp/server.crt"
mv "$tmp/server.key" generated/server.key
mv "$tmp/server.crt" generated/server.crt
check_certs
