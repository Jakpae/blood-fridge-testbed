"""Grafana 프로비저닝(데이터소스·대시보드 JSON)과 compose 설정을 검증한다."""
import json
from pathlib import Path
import re

import yaml

DASHBOARD_DIR = Path(__file__).resolve().parents[1]
DATASOURCES_YAML = DASHBOARD_DIR / "grafana" / "provisioning" / "datasources" / "datasources.yaml"
DASHBOARDS_YAML = DASHBOARD_DIR / "grafana" / "provisioning" / "dashboards" / "dashboards.yaml"
OVERVIEW_JSON = (
    DASHBOARD_DIR / "grafana" / "provisioning" / "dashboards" / "blood-fridge-overview.json"
)
COMPOSE_YAML = DASHBOARD_DIR / "compose.yaml"


def test_datasources_yaml_uses_tele_readonly_token_only():
    data = yaml.safe_load(DATASOURCES_YAML.read_text(encoding="utf-8"))
    assert data["apiVersion"] == 1
    by_uid = {ds["uid"]: ds for ds in data["datasources"]}
    assert "bft-influx-tele" in by_uid
    assert "bft-prom-gateway" in by_uid

    influx = by_uid["bft-influx-tele"]
    assert influx["type"] == "influxdb"
    assert influx["jsonData"]["version"] == "Flux"
    assert influx["jsonData"]["defaultBucket"] == "tele"
    assert influx["secureJsonData"]["token"] == "${INFLUX_TELE_READ_TOKEN}"

    raw = DATASOURCES_YAML.read_text(encoding="utf-8")
    assert 'defaultBucket: gt' not in raw
    assert "${INFLUX_TOKEN}" not in raw


def test_dashboards_provider_yaml_valid():
    data = yaml.safe_load(DASHBOARDS_YAML.read_text(encoding="utf-8"))
    assert data["apiVersion"] == 1
    assert len(data["providers"]) >= 1
    provider = data["providers"][0]
    assert provider["type"] == "file"
    assert provider["options"]["path"] == "/etc/grafana/provisioning/dashboards"


def test_overview_dashboard_required_panels_and_no_gt_references():
    raw = OVERVIEW_JSON.read_text(encoding="utf-8")
    doc = json.loads(raw)

    assert doc["uid"] == "bft-overview"
    panels = doc["panels"]
    assert len(panels) >= 8

    # 모든 Flux 쿼리와 PromQL을 수집한다.
    flux_queries = []
    prom_exprs = []
    for panel in panels:
        for target in panel.get("targets", []):
            if "query" in target:
                flux_queries.append(target["query"])
            if "expr" in target:
                prom_exprs.append(target["expr"])
    for ann in doc.get("annotations", {}).get("list", []):
        if "target" in ann and "query" in ann["target"]:
            flux_queries.append(ann["target"]["query"])

    joined_flux = "\n".join(flux_queries)
    joined_prom = "\n".join(prom_exprs)

    # 필수 항목: T_rep, T_est 겹쳐 보기, 전력 W, 경보 구간/이벤트, 노드 online, verdict 개수
    assert "v_T_rep" in joined_flux
    assert "v_T_est" in joined_flux
    assert "v_W" in joined_flux
    assert "v_alarm" in joined_flux
    assert "v_state" in joined_flux
    assert 'r._measurement == "alarm"' in joined_flux
    assert "bft_node_online" in joined_prom
    assert "bft_verdict_total" in joined_prom

    # T_rep과 T_est가 같은 시계열 패널에 겹쳐 그려지고, 규약 v1.5 늦은 발행에 대비해 timeShift(-1m) 대신 v_bin_ts 기준으로 그리는지 확인
    overlay_panels = [
        p for p in panels
        if p.get("type") == "timeseries"
        and any("v_T_rep" in t.get("query", "") for t in p.get("targets", []))
        and any("v_T_est" in t.get("query", "") for t in p.get("targets", []))
    ]
    assert len(overlay_panels) == 1
    for target in overlay_panels[0]["targets"]:
        q = target["query"]
        assert "v_bin_ts" in q
        assert "time(v: int(v: r.v_bin_ts) * 1000000)" in q
        assert "date.add(d: 3m, to: v.timeRangeStop)" in q
        assert "timeShift(duration: -1m)" not in q
    steps = overlay_panels[0]["fieldConfig"]["defaults"]["thresholds"]["steps"]
    threshold_vals = {s["value"] for s in steps if s["value"] is not None}
    assert {1, 6}.issubset(threshold_vals)

    # 경보·운전상태 타임라인 및 det/alarm 주석 검증 (주석은 env_lost/power_lost를 위변조 경보와 구별)
    timeline_panels = [p for p in panels if p.get("type") == "state-timeline"]
    assert len(timeline_panels) == 1
    for target in timeline_panels[0]["targets"]:
        assert "date.add(d: 1m, to: v.timeRangeStop)" in target["query"]
        assert "timeShift(duration: -1m)" in target["query"]

    alarm_annotations = [
        ann for ann in doc.get("annotations", {}).get("list", [])
        if "target" in ann and 'r._measurement == "alarm"' in ann["target"].get("query", "")
    ]
    assert len(alarm_annotations) == 1
    ann_q = alarm_annotations[0]["target"]["query"]
    assert "date.add(d: 1m, to: v.timeRangeStop)" in ann_q
    assert "timeShift(duration: -1m)" in ann_q
    assert "온도 채널 두절 경보" in ann_q and "전력 채널 두절 경보" in ann_q

    alarm_table = next(p for p in panels if p["id"] == 8)
    mod_ov = next(ov for ov in alarm_table["fieldConfig"]["overrides"] if ov["matcher"]["options"] == "v_module")
    mod_map = next(prop["value"][0]["options"] for prop in mod_ov["properties"] if prop["id"] == "mappings")
    assert "온도 채널 두절 경보" in mod_map["env_lost"]["text"]
    assert "전력 채널 두절 경보" in mod_map["power_lost"]["text"]

    # 정답(gt) 버킷 및 gt 토픽/노드 완전 배제 검증
    for q in flux_queries:
        assert 'from(bucket: "tele")' in q
        assert not re.search(r'bucket:\s*"gt"', q)
        assert "/gt/" not in q
    for expr in prom_exprs:
        assert "gt" not in expr

    # verdict 패널(id 10, 11)이 late를 거부(빨강)가 아닌 수용 계열 별도 색(blue)으로 구분하는지 확인
    verdict_bar = next(p for p in panels if p["id"] == 10)
    bar_colors = {
        ov["matcher"]["options"]: ov["properties"][0]["value"]["fixedColor"]
        for ov in verdict_bar["fieldConfig"]["overrides"]
    }
    assert bar_colors["ok"] == "green"
    assert bar_colors["late"] == "blue"
    assert bar_colors["late"] not in {"red", "dark-red"}

    verdict_trend = next(p for p in panels if p["id"] == 11)
    trend_colors = {
        ov["matcher"]["options"]: ov["properties"][0]["value"]["fixedColor"]
        for ov in verdict_trend["fieldConfig"]["overrides"]
    }
    assert trend_colors["late"] == "blue"


def test_compose_mounts_collector_state_readonly_and_uses_tele_token():
    data = yaml.safe_load(COMPOSE_YAML.read_text(encoding="utf-8"))
    services = data["services"]
    assert {"bridge", "prometheus", "grafana"}.issubset(services.keys())

    bridge_vols = services["bridge"]["volumes"]
    assert any(v.endswith(":ro") and "collector-state" in v for v in bridge_vols)
    assert any("bridge-state:" in v for v in bridge_vols)
    assert "ALARM_STATE_PATH" in services["bridge"]["environment"]

    grafana_env = services["grafana"]["environment"]
    assert "INFLUX_TELE_READ_TOKEN" in grafana_env
    assert "INFLUX_TOKEN" not in grafana_env


def test_alarm_panels_distinguish_late_alarms():
    doc = json.loads(OVERVIEW_JSON.read_text(encoding="utf-8"))
    panels = doc["panels"]

    # 경보 주석은 late 필드가 없는 조회 범위에서도 exists r.late로 안전하게 동작하고 [늦게 도착]을 붙인다.
    alarm_ann = next(
        ann for ann in doc["annotations"]["list"]
        if "target" in ann and 'r._measurement == "alarm"' in ann["target"].get("query", "")
    )
    ann_q = alarm_ann["target"]["query"]
    assert 'r._field == "late"' in ann_q
    assert "exists r.late" in ann_q
    assert "[늦게 도착]" in ann_q

    # 경보 이벤트 목록 표(id 8)는 late 필드를 안전하게 처리해 "늦게 도착" 열로 구별한다.
    alarm_table = next(p for p in panels if p["id"] == 8)
    table_q = alarm_table["targets"][0]["query"]
    assert 'r._field == "late"' in table_q
    assert "exists r.late" in table_q
    assert '"late"' in table_q
    late_ov = next(ov for ov in alarm_table["fieldConfig"]["overrides"] if ov["matcher"]["options"] == "late")
    assert next(prop["value"] for prop in late_ov["properties"] if prop["id"] == "displayName") == "늦게 도착"
    late_map = next(prop["value"][0]["options"] for prop in late_ov["properties"] if prop["id"] == "mappings")
    assert late_map["true"]["text"] == "늦게 도착"
    assert late_map["true"]["color"] == "blue"
    assert late_map["false"]["text"] == "제때"

    # 현재 경보 상태 패널(id 3)은 est를 쓰므로 바꾸지 않는다.
    status_panel = next(p for p in panels if p["id"] == 3)
    status_q = status_panel["targets"][0]["query"]
    assert 'r._measurement == "est"' in status_q
    assert '"alarm"' not in status_q
    assert "late" not in status_q

    # 판정 패널(id 10) 설명에 30초~24시간 늦은 det/alarm(v1.7)이 포함된다.
    verdict_bar = next(p for p in panels if p["id"] == 10)
    assert "30초~1시간 늦은 tele" in verdict_bar["description"]
    assert "30초~24시간 늦은 det/alarm(v1.7)" in verdict_bar["description"]


def test_string_stat_panels_set_reduce_fields():
    doc = json.loads(OVERVIEW_JSON.read_text(encoding="utf-8"))
    string_stats = []
    for panel in doc["panels"]:
        if panel.get("type") != "stat":
            continue
        mappings = panel.get("fieldConfig", {}).get("defaults", {}).get("mappings", [])
        has_string_mapping = any(
            m.get("type") == "value"
            and any(not re.fullmatch(r"-?\d+(\.\d+)?", k) for k in m.get("options", {}))
            for m in mappings
        )
        if has_string_mapping:
            string_stats.append(panel)
            fields = panel.get("options", {}).get("reduceOptions", {}).get("fields", "")
            assert fields, f"stat panel id={panel['id']} uses string values but missing reduceOptions.fields"

    state_panel = next(p for p in string_stats if p["id"] == 4)
    assert state_panel["options"]["reduceOptions"]["fields"] == "/.*/"
    assert 'keep(columns: ["_value"])' in state_panel["targets"][0]["query"]
