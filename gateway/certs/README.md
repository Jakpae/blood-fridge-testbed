# 실험 인증서

명령은 Linux 게이트웨이의 `gateway/`에서 실행한다. 평소와 같은 Compose 파일과
`BIND_IP`를 유지한다. 인터넷이 없으면 먼저 호스트 UTC 시각을 대조한다.

## 기존 CA 키 이전

기존 설치에서만 수행한다. 전송과 대기 표본 처리를 마치고 브로커를 중지한다.
기존 CA 개인키를 백업한 뒤 아래 명령으로 옮긴다. 대상에 키가 이미 있으면 덮어쓰지 말고
CA 인증서와 일치하는 백업을 확인한다. 이전 경로에 키가 남아 있으면 새 구성은 시작하지 않는다.

```sh
docker compose stop broker
sudo install -d -m 700 certs/private
sudo mv -n certs/generated/ca.key certs/private/ca.key
sudo chmod 600 certs/private/ca.key
docker compose up -d --build
```

## 최초 발급과 보관

새 설치는 `docker compose up -d --build` 시 네트워크가 없는 일회성 `cert-init`이 발급한다.
`certs/private/ca.key`는 이 작업에만 마운트한다. 별도의 접근 제한된 오프라인 저장소에
백업한 뒤 평상시에는 키를 분리해 보관할 수 있다. 기존 인증서로 재시작할 때는 CA 개인키가 필요 없다.
`certs/generated/`에는 공개 CA 인증서와 서버 인증서·개인키가 있다. 노드에는 `ca.crt`만 배포한다.
`private/`와 `generated/`는 Git과 이미지 빌드 대상에서 제외한다.

### 최초 CA 발급이 중단된 경우

최초 설치 중 발급이 끊겨 `certs/private/ca.key`만 있고 `certs/generated/`에 CA 인증서와
서버 키·인증서가 모두 없다면 자동 발급이 중단된다. **아직 CA를 배포하거나 사용한 적이 없는
새 설치**임을 확인한 경우에만 `certs/private/ca.key`를 삭제한 뒤
`docker compose up -d --build`를 다시 실행한다.
기존 설치이거나 사용 이력이 불분명하면 키를 보존하고 백업에서 원래 CA 인증서를 복원한다.

## ESP32용 서버 이름

서버 인증서의 SAN에 같은 주소를 두 종류로 넣는다. 예를 들어 `BIND_IP=10.42.0.1`이면
OpenSSL의 IP 검증을 위해 `IP:10.42.0.1`을 유지하고 ESP32를 위해 `DNS:10.42.0.1`도 넣는다.
노드가 쓰는 [mbedTLS 2.28의 이름 검사](https://github.com/Mbed-TLS/mbedtls/blob/v2.28.8/library/x509_crt.c#L3016)는
IP 문자열로 접속해도 DNS 항목을 비교한다. 주소를 설정하지 않으면 두 항목 모두 `127.0.0.1`을 쓴다.

기존 인증서에 해당 DNS 항목이 없으면 `check`와 재기동 시 경고만 표시하고 인증서를 그대로 쓴다.
ESP32를 연결하기 전에 아래 [서버 인증서 갱신](#서버-인증서-갱신) 절차를 따라 같은 CA로 갱신하고
`check`에서 DNS 경고가 사라졌는지 확인한다.

## 매월 점검

```sh
docker compose run --rm cert-init sh /certs/make_certs.sh check
```

격리망 주소를 변경한 뒤에도 `docker compose run --rm cert-init sh /certs/make_certs.sh check`로 점검한다.
`cert-init`은 Compose가 전달한 `BIND_IP`를 사용하고 컨테이너 안에서 root로 서버 키를 읽는다.
호스트의 `server.key` 권한은 `600`으로 유지한다.
인증서에서 해당 IP를 검증할 수 없으면 기동은 계속되지만 그 IP로 연결하는 노드의 TLS 검증이
실패할 수 있다. 주소를 확인하고 아래 절차로 갱신한다. 서버 키와 인증서의 공개키가 다르면
기동이 중단되므로 같은 백업에서 올바른 한 쌍을 복원하거나 갱신한다.

[OpenSSL 만료 점검](https://docs.openssl.org/3.0/man1/openssl-x509/#certificate-checking-options)으로
두 인증서의 만료일을 표시하고 남은 기간이 30일 이하면 경고한다. 브로커 기동 시에도 같은 검사를 한다.
시간이 잘못됐거나 인증서가 만료됐으면 검증에 실패한다. 가동 중에는 자동으로 교체하지 않는다.

## 서버 인증서 갱신

서버 인증서(365일) 만료 30일 전 또는 IP 변경 시 진행한다. 새 IP는 먼저 `.env`의 `BIND_IP`에 반영한다.
CA 개인키를 원래 `certs/private/ca.key`에 복원하고, 현재 인증서와 서버 키를 별도로 백업한다.
브로커 중단 전에 전송과 대기 표본 처리를 마친다.

```sh
docker compose stop broker
docker compose run --rm cert-init sh /certs/make_certs.sh renew
docker compose run --rm cert-init sh /certs/make_certs.sh check
docker compose up -d --force-recreate broker
docker compose logs --tail 30 broker
```

각 단계가 성공한 뒤 다음 단계로 넘어간다. 같은 CA로 갱신하면 노드의 신뢰 인증서는 유지된다.
실패하면 시각과 CA 키를 확인하고 필요한 경우 백업한 서버 키와 인증서를 한 쌍으로 복원한다.
작업이 끝나면 CA 개인키를 다시 분리한다.

CA(3,650일) 자체의 만료나 개인키 분실 시에는 서버 인증서만 갱신할 수 없다.
별도 환경에서 새 CA와 서버 인증서를 만들고 노드·수집기·외부 클라이언트의 신뢰 인증서를
교체하는 작업을 만료 전에 계획한다. 기존 CA를 임의로 덮어쓰지 않는다.
