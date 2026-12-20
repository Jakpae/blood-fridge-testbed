"""테스트 도우미 emulator.testing: 브로커가 바로 죽으면 로그를 담아 알려 주는지."""
import sys

import pytest

from emulator.testing import BrokerError, mosquitto


def test_broker_that_exits_reports_its_log(tmp_path):
    # `python -c <설정 파일 경로>`는 경로를 코드로 실행하다 바로 오류로 끝난다 → 바로 죽는 브로커 흉내
    with pytest.raises(BrokerError) as e:
        with mosquitto(tmp_path, exe=sys.executable, timeout_s=5):
            pass
    msg = str(e.value)
    assert "시작 직후 종료됨" in msg
    assert "Error" in msg                 # 브로커(여기서는 파이썬)가 남긴 오류 출력이 메시지에 들어간다
