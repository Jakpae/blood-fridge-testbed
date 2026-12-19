# 실험 인증서

브로커가 최초 기동할 때 생성한다. 수동 생성은 gateway/에서 OpenSSL이 있는 셸로
`sh certs/make_certs.sh`를 실행한다. 기존 CA를 재사용하고 서버 키와 인증서를 교체한다.
`openssl verify -CAfile certs/generated/ca.crt certs/generated/server.crt`로 확인한다.
