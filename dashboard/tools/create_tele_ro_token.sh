#!/usr/bin/env sh
# gateway InfluxDB에서 tele 버킷 전용 읽기 토큰(read-only)을 발급한다.
# 주의: gt 버킷 권한은 일절 부여하지 않는다.
# 사용 예 (gateway/가 실행 중인 상태에서):
#   INFLUX_TOKEN=$(cat gateway/influx-secrets/admin/token) sh dashboard/tools/create_tele_ro_token.sh
set -eu

ORG="${INFLUX_ORG:-bft}"
CONTAINER="${INFLUX_CONTAINER:-gateway-influx-1}"

if [ -z "${INFLUX_TOKEN:-}" ]; then
  echo "오류: gateway/influx-secrets/admin/token의 관리자 토큰을 INFLUX_TOKEN 환경변수로 전달하세요." >&2
  exit 1
fi

BUCKET_ID=$(docker exec -e INFLUX_TOKEN="$INFLUX_TOKEN" "$CONTAINER" \
  influx bucket list --org "$ORG" --name tele --hide-headers | awk '{print $1}')

if [ -z "$BUCKET_ID" ]; then
  echo "오류: tele 버킷을 찾을 수 없습니다 (org=$ORG, container=$CONTAINER)." >&2
  exit 1
fi

echo "tele 버킷 ID: $BUCKET_ID (read-only 토큰 발급, gt 버킷 제외)" >&2
docker exec -e INFLUX_TOKEN="$INFLUX_TOKEN" "$CONTAINER" \
  influx auth create \
    --org "$ORG" \
    --read-bucket "$BUCKET_ID" \
    --description "dashboard-tele-readonly"
