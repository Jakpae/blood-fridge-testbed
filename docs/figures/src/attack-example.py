"""README용 공격 예시 그래프를 만든다. 가상 냉장고에 공격 한 번을 넣고 실제 탐지 엔진으로 돌린다.

저장소 루트에서 실행한다.
    python -m detection calibrate --sim 0 --out detection/artifacts/fr01.joblib
    python docs/figures/src/attack-example.py --artifact detection/artifacts/fr01.joblib
"""
import argparse
import sys
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

FIGURES = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(FIGURES.parents[1]))

from detection.calibrate import load_artifact  # noqa: E402
from detection.engine import StreamingDetector  # noqa: E402
from emulator.scenario import AttackSpec, build_scenario  # noqa: E402

START, BEFORE, AFTER = 1800, 120, 240   # 공격 시작과 그래프 범위 [분]
INK, MUTED, LINE = "#102944", "#4A6378", "#9DB4C8"
RED, GREEN, BLUE = "#B43C35", "#1B7A4B", "#1D5FA8"


def run(artifact, kind, seed):
    """1분씩 엔진에 넣는다. 추정에는 그 시점까지의 값만 쓰인다."""
    data = build_scenario(START + AFTER, seed, attack=AttackSpec(kind, START))
    engine = StreamingDetector(load_artifact(artifact))
    estimate, alarms = np.full(len(data), np.nan), []
    for i, row in enumerate(data.itertuples(index=False)):
        result = engine.process(i * 60_000, row.T_rep, row.P_rep, row.W, row.Ta)
        if result is not None:
            estimate[i] = result.T_est
            alarms += [i for event in result.events if event["event"] == "start"]
    return data, estimate, alarms


def draw(data, estimate, alarms, seed, output):
    view = slice(START - BEFORE, START + AFTER)
    minute = np.arange(len(data))[view] - START
    true, reported, restored = data.T_true.to_numpy()[view], data.T_rep.to_numpy()[view], estimate[view]
    alarm = next(i for i in alarms if i >= START) - START

    fig = plt.figure(figsize=(16, 8.4), facecolor="#F6F9FD")
    grid = fig.add_gridspec(2, 2, width_ratios=[1.75, 1], left=.05, right=.98, top=.84, bottom=.125,
                            wspace=.16, hspace=.42)
    temp, power, error = fig.add_subplot(grid[:, 0]), fig.add_subplot(grid[0, 1]), fig.add_subplot(grid[1, 1])
    fig.suptitle("Cooling turned off while yesterday's readings are replayed", x=.05, y=.955, ha="left", fontsize=25,
                 fontweight="bold", color=INK)

    temp.plot(minute, true, color=INK, lw=3, label="Actual")
    temp.plot(minute, restored, color=GREEN, lw=3, ls=(0, (4, 1.5)), label="Restored")
    temp.plot(minute, reported, color=RED, lw=2.4, label="Reported")
    temp.set_title("Fridge temperature (°C)", loc="left")
    temp.legend(loc="lower right", bbox_to_anchor=(1.01, .99), ncols=3, frameon=False, borderpad=0,
                handlelength=1.8, columnspacing=1.2, labelcolor=INK)

    power.plot(minute, data.W.to_numpy()[view], color=BLUE, lw=1.8)
    power.set_title("Power use (W)", loc="left")
    power.set_ylim(bottom=0)

    error.plot(minute, np.abs(reported - true), color=RED, lw=2.4, label="Reported")
    error.plot(minute, np.abs(restored - true), color=GREEN, lw=2.4, label="Restored")
    error.set_title("Error (°C)", loc="left")
    error.legend(loc="lower right", bbox_to_anchor=(1.02, .99), ncols=2, frameon=False, borderpad=0,
                 handlelength=1.2, columnspacing=1, labelcolor=INK)

    for ax in (temp, power, error):
        ax.axvspan(0, AFTER, color=RED, alpha=.05, lw=0)
        ax.axvline(0, color=MUTED, lw=1.8, ls=":")
        ax.axvline(alarm, color="#C2570C", lw=2)
        ax.set_xlim(-BEFORE, AFTER)
        ax.set_xticks(range(-BEFORE, AFTER + 1, 60))
        ax.grid(axis="y", color="#E3EAF1")
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines[["left", "bottom"]].set_color(LINE)
    for ax in (temp, error):
        ax.set_xlabel("Minutes since the attack started")
    low, high = temp.get_ylim()
    y = low + (high - low) * .56
    temp.text(-5, y, "Attack starts", ha="right", color=MUTED, fontsize=16)
    temp.text(alarm + 5, y, f"Alarm after {alarm} min", color="#C2570C", fontsize=16, fontweight="bold")
    fig.text(.05, .025, f"Simulation of one virtual fridge  |  one compoff_replay run, seed {seed}  |  not a hardware measurement",
             color=MUTED, fontsize=15)
    fig.savefig(output, dpi=120, facecolor=fig.get_facecolor())
    late = minute >= alarm
    print(f"경보 {alarm}분 뒤 | 경보 뒤 평균 오차: 표시 {np.abs(reported - true)[late].mean():.2f} °C, "
          f"복원 {np.abs(restored - true)[late].mean():.2f} °C | 끝 온도 {true[-1]:.1f} °C | "
          f"공격 전 경보 {[i - START for i in alarms if i < START]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--artifact", required=True)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--output", type=Path, default=FIGURES / "attack-example-en.png")
    args = parser.parse_args()
    plt.rcParams.update({"font.size": 14, "axes.titlesize": 18, "axes.titleweight": "bold", "axes.titlecolor": INK,
                         "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
                         "axes.facecolor": "white", "axes.unicode_minus": False})
    draw(*run(args.artifact, "compoff_replay", args.seed), args.seed, args.output)


if __name__ == "__main__":
    main()
