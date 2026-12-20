"""한 개의 배치와 두 언어의 라벨로 논문용 벡터 그림을 만든다."""
import argparse
import math
import re
import string
from io import BytesIO
from pathlib import Path

import pymupdf
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont as PdfFont
from reportlab.pdfgen import canvas

OUT = Path(__file__).resolve().parents[1]
W, H = 175 * mm, 582
INK, MUTED, WHITE = "#13283A", "#354E61", "#FFFFFF"
BLUE, ICE = "#174C70", "#EFF5F9"
TEAL, MINT = "#00675F", "#EBF6F2"
RUST, SAND = "#873F20", "#FCF3EC"
EDGE = "#738795"

# 한국어, 영어 순서. 좌표와 글자 크기는 공통이다.
LABELS = {
    "control": ("비신뢰  /  제어망", "Untrusted  /  Control network"),
    "meter": ("신뢰 1  /  대역 외 계측", "Trusted 1  /  Out-of-band metering"),
    "controller": ("냉장고 제어기", "Refrigerator controller"),
    "loads": ("압축기 · 제상 히터", "Compressor and defrost heater"),
    "load": ("전력 소비", "AC load"),
    "line": ("AC 전원선", "AC supply line"),
    "ct": ("비접촉 CT · PZEM-004T", "Non-contact CT · PZEM-004T"),
    "l2": ("계층 2   제어기·센서 장악", "Layer 2   Controller or sensor takeover"),
    "l2note": ("제어 조작 · 표시값 위장", "Control changes and false readings"),
    "a1": ("A1   공격자의 계측 채널 접근 불가", "A1   No attacker access to metering"),
    "a1note": ("계측부 · 전력 노드 · 전송 경로 · 키", "Meter, power node, link and key"),
    "env": ("환경 노드   env", "Environmental node   env"),
    "envdata": ("표시 온도 T · 증발기 배관 온도 Te", "Display T · evaporator pipe temperature Te"),
    "pressure": ("압력 P(선택)", "Optional pressure P"),
    "pwr": ("전력 노드   pwr", "Power node   pwr"),
    "pwrdata": ("W, V, I, PF, Wh · 외기 온도 Ta", "W, V, I, PF, Wh · ambient Ta"),
    "l1": ("계층 1   제어망 네트워크 공격자", "Layer 1   Control network attacker"),
    "l1note": ("메시지 주입 · 재전송 · 지연", "Injection, replay and delay"),
    "logical": ("시험 환경의 논리적 분리", "Logical separation in the testbed"),
    "accounts": ("노드별 MQTT 계정과 독립 HMAC 키", "Per-node MQTT accounts and HMAC keys"),
    "tcb": ("신뢰 2   /   게이트웨이 TCB 및 격리망", "Trusted 2   /   Gateway TCB and isolated LAN"),
    "broker": ("Mosquitto   ·   노드별 계정과 ACL", "Mosquitto   ·   Per-node accounts and ACLs"),
    "ports": ("MQTT 1883 평문   /   8883 TLS", "MQTT 1883 plaintext   /   8883 TLS"),
    "in": ("구독", "Subscribe"),
    "out": ("발행", "Publish"),
    "collector": ("수집기   collector", "Collector"),
    "checks": ("HMAC · (boot, seq) · ts 검증", "Verify HMAC, (boot, seq) and ts"),
    "all": ("모든 판정", "All verdicts"),
    "ok": ("통과한 값만", "Accepted only"),
    "init": ("buckets  ·  gt 버킷 생성", "buckets: creates gt bucket"),
    "separate": ("별도 실행", "Separate process"),
    "detector": ("탐지 엔진   det", "Detector   det"),
    "minute": ("1분 집계  ›  전력 상태 GMM", "1 min bins  ›  Power state GMM"),
    "model": ("열모델  ›  CUSUM  ›  복원·경보", "Thermal model › CUSUM › Est. / alerts"),
    "dash": ("대시보드", "Dashboard"),
    "dashsep": ("별도 Compose", "Separate Compose"),
    "bridge": ("브리지와 Prometheus", "Bridge and Prometheus"),
    "view": ("Grafana  ·  tele 조회, gt 제외", "Grafana  ·  Read tele, exclude gt"),
    "notify": ("det/alarm 경보 알림   ·   텔레그램 / 이메일", "det/alarm notifications   ·   Telegram / email"),
    "signed": ("서명", "Signed"),
    "unsigned": ("미서명", "Unsigned"),
    "other": ("물리·저장·조회", "Physical / storage / query"),
    "foot": ("실물 대신 emulator/가 pwr와 env를 모사한다. gt는 평가용 정답이며 탐지기에는 전달하지 않는다.",
             "emulator/ can replace pwr and env. Only evaluation uses ground truth (gt). The detector never receives it."),
}


def fonts(path):
    # 원본 폰트는 배포하지 않고 그림에 쓰인 글리프만 정적 서브셋으로 만든다.
    chars = string.printable + Path(__file__).read_text(encoding="utf-8")
    base = TTFont(path, recalcTimestamp=False)
    sub = subset.Subsetter()
    sub.populate(text=chars)
    sub.subset(base)
    for name, weight in (("Text", 450), ("Bold", 720)):
        font = instantiateVariableFont(base, {"wght": weight}, inplace=False)
        font["name"].setName(f"NotoSansKR-{weight}", 6, 3, 1, 1033)
        buf = BytesIO()
        font.save(buf)
        buf.seek(0)
        pdfmetrics.registerFont(PdfFont(name, buf))


class Figure:
    def __init__(self, lang, path):
        self.lang = lang
        self.c = canvas.Canvas(str(path), pagesize=(W, H), invariant=1, pageCompression=1,
                               initialFontName="Text", initialFontSize=8.5)
        self.c.setTitle("혈액 냉장고 테스트베드 구성도" if lang == "ko" else "Blood refrigerator testbed architecture")
        self.c.setAuthor("Blood Fridge Testbed")
        self.sizes = []

    def tr(self, key):
        return LABELS[key][self.lang == "en"]

    def rect(self, x, y, w, h, fill=WHITE, edge=EDGE, lw=.8, radius=3):
        c = self.c
        c.setFillColor(HexColor(fill))
        c.setStrokeColor(HexColor(edge or fill))
        c.setLineWidth(lw)
        c.roundRect(x, H-y-h, w, h, radius, stroke=bool(edge), fill=1)

    def label(self, x, y, value, width, size=8.6, bold=False, color=INK):
        value = self.tr(value) if value in LABELS else value
        font = "Bold" if bold else "Text"
        missing = [ch for ch in value if ord(ch) not in pdfmetrics.getFont(font).face.charWidths]
        if missing:
            raise ValueError(f"글리프 누락 {missing}")
        size = min(size, width / pdfmetrics.stringWidth(value, font, 1))
        if size < 8:
            raise ValueError(f"{value} 글자 크기 {size:.2f} pt")
        self.sizes.append(size)
        self.c.setFillColor(HexColor(color))
        self.c.setFont(font, size)
        self.c.drawCentredString(x, H-y-size*.35, value)

    def arrow(self, x, y, end_x, end_y, kind="signed", color=INK):
        # 채운 삼각형은 MQTT, 열린 화살촉은 물리적 영향과 저장·조회다.
        c = self.c
        c.saveState()
        c.translate(x, H-y)
        c.rotate(math.degrees(math.atan2(y-end_y, end_x-x)))
        length = math.hypot(end_x-x, end_y-y)
        c.setStrokeColor(HexColor(color))
        c.setFillColor(HexColor(color))
        c.setLineWidth(1 if kind == "other" else 1.45)
        if kind == "unsigned":
            c.setDash([4, 2.6])
        c.line(0, 0, length-(.8 if kind == "other" else 4), 0)
        c.setDash([])
        head = c.beginPath()
        head.moveTo(length-5, 2.6)
        head.lineTo(length-.6, 0)
        head.lineTo(length-5, -2.6)
        if kind != "other":
            head.close()
        c.drawPath(head, stroke=1, fill=kind != "other")
        c.restoreState()

    def draw(self):
        r, t, a, tr = self.rect, self.label, self.arrow, self.tr
        # SVG를 어두운 배경에 삽입해도 범례와 각주의 대비를 유지한다.
        r(0, 0, W, H, WHITE, None, radius=0)
        # 위쪽 두 구역에서 물리적 영향과 전력 소비를 나란히 읽는다.
        for x, title, tint, accent in [(5, "control", SAND, RUST), (255, "meter", MINT, TEAL)]:
            r(x, 5, 236, 198, tint, accent, 1)
            r(x, 5, 236, 23, accent, None, radius=2)
            t(x+118, 16, title, 222, 10.3, True, WHITE)
        for x, title, sub, accent in [(15, "controller", "loads", RUST), (275, "line", "ct", TEAL)]:
            r(x, 37, 206, 39, WHITE, accent)
            t(x+103, 48, title, 198, 10, True)
            t(x+103, 64, sub, 198)
        r(228, 38, 40, 14, WHITE, None, radius=2)
        t(248, 45, "load", 39, 8.2, True)
        a(221, 58, 275, 58, "other")
        for x, pos, title, note, accent in [(34, 137, "l2", "l2note", RUST), (462, 359, "a1", "a1note", TEAL)]:
            a(x, 76, x, 115, "other", accent)
            t(pos, 88, title, 185, 8.8, True, accent)
            t(pos, 102, note, 185, 8.3)
        for x, title, sub, accent in [(15, "env", "envdata", RUST), (265, "pwr", "pwrdata", TEAL)]:
            r(x, 115, 216, 47, WHITE, accent, 1.15)
            t(x+108, 126, title, 205, 10.4, True)
            t(x+108, 140, sub, 207)
            prefix = tr("pressure")+"   /   " if title == "env" else ""
            t(x+108, 153, prefix+"ESP32   /   HMAC-SHA256", 205, 8.1, True, accent)
        for x, title, note, color in [(149, "l1", "l1note", RUST), (347, "logical", "accounts", TEAL)]:
            t(x, 175, title, 177, 8.7, True, color)
            t(x, 189, note, 177, 8.3)

        # TCB와 Compose 경계는 서로 다르다.
        r(5, 211, 486, 314, ICE, BLUE, 1.3)
        t(248, 223, tr("tcb")+"   ·   10.42.0.0/24", 362, 10.1, True, BLUE)
        r(15, 236, 466, 185, WHITE, EDGE, .95)
        t(169, 247, "gateway/   ·   Docker Compose", 195, 9, True, BLUE)
        t(342, 247, "chrony   ·   NTP / UDP 123", 150, 8.5, True, MUTED)
        r(24, 259, 448, 36, INK, None)
        t(248, 270, "broker   /   "+tr("broker"), 421, 10.3, True, WHITE)
        t(248, 285, "ports", 413, 8.7, False, WHITE)
        for x, k in [(34, "signed"), (51, "unsigned"), (445, "unsigned"), (462, "signed")]:
            a(x, 162, x, 259, k)

        # 수집기는 브로커에서 서명된 원본과 탐지 결과를 받는다.
        a(301, 295, 301, 321)
        t(247, 308, "tele", 65, 8.5, True)
        t(358, 308, "det/est · det/alarm", 103, 8.3, True)
        r(192, 321, 218, 36, ICE, BLUE)
        t(301, 332, "collector", 202, 9.5, True)
        t(301, 346, "checks", 209, 8.6)
        for x, title in [(202, "all"), (309, "ok")]:
            a(x, 357, x, 378, "other")
            t(x+48, 367, title, 80, 8.2, True, MUTED)
        r(192, 378, 99, 38)
        t(241.5, 390, "SQLite", 92, 9.3, True)
        t(241.5, 404, "verdict", 92)
        r(299, 378, 111, 38)
        t(354.5, 386, "InfluxDB   /   influx", 105, 9.1, True)
        t(354.5, 397, "tele   ·   gt", 105, 8.5)
        t(354.5, 408, "init", 105, 8.1)

        # 독립 프로세스와 게이트웨이 사이의 왕복 경로.
        a(31, 295, 31, 452)
        a(156, 452, 156, 295)
        a(174, 452, 174, 295, "unsigned")
        t(93, 312, "in", 110, 8.7, True, BLUE)
        t(93, 326, "pwr/tele · env/tele", 111, 8.5)
        r(48, 341, 90, .6, EDGE, None, radius=0)
        t(93, 357, "out", 110, 8.7, True, BLUE)
        t(93, 371, "det/est · det/alarm", 111, 8.6)
        t(93, 389, "status / LWT", 110, 8.2, False, MUTED)
        for x, label in [(242, "verdict"), (354, "tele")]:
            a(x, 416, x, 452, "other")
            t(x+28, 436, label, 50, 8.2, True)
        a(432, 295, 432, 452)
        a(462, 295, 462, 452, "unsigned")
        for x, label in [(432, "det/alarm"), (462, "status / LWT")]:
            self.c.saveState()
            self.c.translate(x+1, H-368)
            self.c.rotate(90)
            self.c.translate(-x, -(H-368))
            r(x-35, 361, 70, 14, WHITE, None, radius=0)
            t(x, 368, label, 67, 8.4, True)
            self.c.restoreState()

        r(15, 452, 169, 63, WHITE, BLUE, 1.15)
        t(99.5, 464, "detector", 162, 10.1, True, BLUE)
        t(99.5, 478, "separate", 158, 8.1, True, MUTED)
        t(99.5, 492, "minute", 161, 8.5)
        t(99.5, 505, "model", 162, 8.5)
        r(192, 452, 289, 63, WHITE, BLUE, 1.15)
        t(336.5, 464, tr("dash")+"   /   "+tr("dashsep"), 276, 10, True, BLUE)
        t(336.5, 480, tr("bridge")+"   ·   "+tr("view"), 277, 8.5)
        r(209, 491, 255, .6, EDGE, None, radius=0)
        t(336.5, 503, "notify", 273, 8.8, True)

        # 두 문자 체계 모두 인쇄 폭에서 최소 8 pt를 보장한다.
        for x, msg, k in [(6, "signed", "signed"), (208, "unsigned", "unsigned"), (362, "other", "other")]:
            a(x, 543, x+24, 543, k)
            text = tr(msg) + {"signed": "  tele · det/est · det/alarm",
                              "unsigned": "  status · LWT", "other": ""}[k]
            width = pdfmetrics.stringWidth(text, "Bold", 8.25)
            t(x+30+width/2, 543, text, width+.1, 8.25, True)
        r(6, 555, 484, .65, EDGE, None, radius=0)
        t(248, 568, "foot", 482, 8.35, False, MUTED)
        self.c.save()


def generate(font_path):
    fonts(font_path)
    for lang in ("ko", "en"):
        stem = OUT / f"system-architecture-{lang}"
        fig = Figure(lang, stem.with_suffix(".pdf"))
        fig.draw()
        with pymupdf.open(stem.with_suffix(".pdf")) as doc:
            page = doc[0]
            svg = page.get_svg_image(text_as_path=True)
            # viewBox는 포인트 좌표 그대로 보존하고 출력 치수만 물리 단위로 지정한다.
            svg = re.sub(r'width="[^"]+" height="[^"]+"',
                         f'width="175mm" height="{H/mm:.5f}mm"', svg, count=1)
            stem.with_suffix(".svg").write_text(svg, encoding="utf-8")
            page.get_pixmap(dpi=300).save(str(stem.with_suffix(".png")))
            page.get_pixmap(dpi=300, colorspace=pymupdf.csGRAY).save(str(OUT / f"{stem.name}-gray.png"))
            view_width = float(re.search(r'viewBox="([^"]+)"', svg)[1].split()[2])
            height_mm = min(fig.sizes) * 175 / view_width
            print(lang, f"{min(fig.sizes):.4f} × 175 / {view_width} = {height_mm:.5f} mm")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--font", type=Path, default=Path("C:/Windows/Fonts/NotoSansKR-VF.ttf"))
    generate(cli.parse_args().font)
