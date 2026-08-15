#!/usr/bin/env python3
"""从导出的真实网表校验 TD4 时钟/复位拓扑并计算 RC 时序。"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
from pathlib import Path
from typing import Any


EXPECTED_PINS = {
    "C1": {"1": "MANUAL_DEBOUNCE", "2": "GND"},
    "C2": {"1": "RESET_DEBOUNCE", "2": "GND"},
    "C3": {"1": "OSC_OUT", "2": "OSC_SELECT"},
    "R1": {"1": "VCC", "2": "MANUAL_RAW"},
    "R2": {"1": "OSC_SELECT", "2": "OSC_RC_IN"},
    "R3": {"1": "MANUAL_RAW", "2": "MANUAL_DEBOUNCE"},
    "R4": {"1": "VCC", "2": "RESET_RAW"},
    "R5": {"1": "OSC_10HZ_R", "2": "OSC_MID"},
    "R6": {"1": "OSC_1HZ_R", "2": "OSC_MID"},
    "R7": {"1": "MANUAL_DEBOUNCE", "2": "MANUAL_RC_IN"},
    "R8": {"1": "RESET_RAW", "2": "RESET_DEBOUNCE"},
    "R9": {"1": "RESET_DEBOUNCE", "2": "RESET_BUF_IN"},
    "R10": {"1": "MANUAL_SHAPED", "2": "CLK_MANUAL"},
    "R11": {"1": "OSC_OUT", "2": "CLK_NORMAL"},
    "S129": {"1": "MANUAL_RAW", "2": "GND", "3": "MANUAL_RAW", "4": "GND"},
    "S130": {"1": "OSC_1HZ_R", "2": "OSC_SELECT", "3": "OSC_10HZ_R"},
    "S131": {"1": "RESET_RAW", "2": "GND", "3": "RESET_RAW", "4": "GND"},
    "S132": {"1": "CLK_MANUAL", "2": "CLOCK", "3": "CLK_NORMAL"},
    "U2": {
        "3": "RESET_BUF_IN", "4": "RESET_MID", "5": "RESET_MID", "6": "RESET_N",
        "7": "GND", "8": "OSC_OUT", "9": "OSC_MID", "10": "OSC_MID",
        "11": "OSC_RC_IN", "12": "MANUAL_SHAPED", "13": "MANUAL_RC_IN", "14": "VCC",
    },
}


def component_map(netlist: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        component["props"]["Designator"]: component
        for component in netlist["components"].values()
        if component.get("props", {}).get("Designator")
    }


def audit_topology(components: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    errors: list[dict[str, str]] = []
    for designator, expected in EXPECTED_PINS.items():
        component = components.get(designator)
        if component is None:
            errors.append({"pin": designator, "expected": "存在", "actual": "缺失"})
            continue
        actual = {str(pin["number"]): str(pin.get("net") or "") for pin in component["pinInfoMap"].values()}
        for number, net in expected.items():
            if actual.get(number) != net:
                errors.append({"pin": f"{designator}.{number}", "expected": net, "actual": actual.get(number, "缺失")})
    return errors


def oscillator_times(resistance: float, capacitance: float, vcc: float, vt_plus: float, vt_minus: float) -> tuple[float, float]:
    high = resistance * capacitance * math.log((vt_plus + vcc) / vt_minus)
    low = resistance * capacitance * math.log((2 * vcc - vt_minus) / (vcc - vt_plus))
    return high, low


def oscillator_envelope(resistance: float, capacitance: float, vcc: float) -> dict[str, float]:
    # TI SN74HC14 在 4.5 V 的阈值，按阈值/VCC 比例缩放到 5 V。
    scale = vcc / 4.5
    vt_plus_values = [1.55 * scale, 2.50 * scale, 3.13 * scale]
    vt_minus_values = [0.90 * scale, 1.60 * scale, 2.45 * scale]
    frequencies = []
    for r_factor, c_factor, vt_plus, vt_minus in itertools.product(
        (0.95, 1.05), (0.80, 1.20), vt_plus_values, vt_minus_values
    ):
        if vt_plus - vt_minus < 0.4 * scale:
            continue
        high, low = oscillator_times(resistance * r_factor, capacitance * c_factor, vcc, vt_plus, vt_minus)
        frequencies.append(1 / (high + low))
    nominal_plus = 2.50 * scale
    nominal_minus = 1.60 * scale
    high, low = oscillator_times(resistance, capacitance, vcc, nominal_plus, nominal_minus)
    return {
        "highSeconds": high,
        "lowSeconds": low,
        "periodSeconds": high + low,
        "frequencyHz": 1 / (high + low),
        "frequencyEnvelopeHzMin": min(frequencies),
        "frequencyEnvelopeHzMax": max(frequencies),
    }


def rc_edge_times(resistance_release: float, resistance_press: float, capacitance: float, vcc: float) -> dict[str, float]:
    scale = vcc / 4.5
    vt_plus = 2.50 * scale
    vt_minus = 1.60 * scale
    release = -resistance_release * capacitance * math.log(1 - vt_plus / vcc)
    press = -resistance_press * capacitance * math.log(vt_minus / vcc)
    return {"releaseSeconds": release, "pressSeconds": press}


def oscillator_sample(time_seconds: float, timing: dict[str, float], resistance: float, capacitance: float, vcc: float) -> tuple[float, float]:
    period = timing["periodSeconds"]
    high = timing["highSeconds"]
    phase = time_seconds % period
    scale = vcc / 4.5
    vt_plus = 2.50 * scale
    vt_minus = 1.60 * scale
    if phase < high:
        voltage = (vt_plus + vcc) * math.exp(-phase / (resistance * capacitance))
        return vcc, voltage
    low_phase = phase - high
    voltage = vcc + (vt_minus - 2 * vcc) * math.exp(-low_phase / (resistance * capacitance))
    return 0.0, voltage


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--netlist", type=Path, required=True)
    parser.add_argument("--report-json", type=Path, required=True)
    parser.add_argument("--report-markdown", type=Path, required=True)
    parser.add_argument("--waveform-csv", type=Path, required=True)
    args = parser.parse_args()

    netlist = json.loads(args.netlist.read_text(encoding="utf-8"))
    components = component_map(netlist)
    topology_errors = audit_topology(components)
    if topology_errors:
        raise RuntimeError(f"时钟/复位网表拓扑不匹配：{topology_errors}")

    vcc = 5.0
    capacitance = 10e-6
    clock_10hz = oscillator_envelope(3.3e3, capacitance, vcc)
    clock_1hz = oscillator_envelope(33e3, capacitance, vcc)
    manual = rc_edge_times(11e3, 10e3, capacitance, vcc)
    reset = rc_edge_times(101e3, 100e3, capacitance, vcc)
    report = {
        "result": "PASS",
        "topologyAudit": {"checkedPins": sum(map(len, EXPECTED_PINS.values())), "errors": topology_errors},
        "assumptions": {
            "vccVolts": vcc,
            "resistorTolerance": "±5%",
            "electrolyticCapacitorTolerance": "±20%",
            "schmittThresholdSource": "TI SN74HC14 datasheet, 4.5 V values scaled by VCC ratio",
            "schmittThresholdNominalVolts": {"VT+": 2.50 * vcc / 4.5, "VT-": 1.60 * vcc / 4.5},
        },
        "clock10HzPosition": clock_10hz,
        "clock1HzPosition": clock_1hz,
        "manualDebounce": manual,
        "resetDebounce": reset,
    }

    for path in (args.report_json, args.report_markdown, args.waveform_csv):
        path.parent.mkdir(parents=True, exist_ok=True)
    args.report_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    markdown = [
        "# TD4 时钟与复位时序模型报告",
        "",
        "**结果：PASS（网表拓扑检查通过）**",
        "",
        f"- 10 Hz 档标称：`{clock_10hz['frequencyHz']:.2f} Hz`，器件与阈值极限包络约 `{clock_10hz['frequencyEnvelopeHzMin']:.2f}–{clock_10hz['frequencyEnvelopeHzMax']:.2f} Hz`。",
        f"- 1 Hz 档标称：`{clock_1hz['frequencyHz']:.2f} Hz`，器件与阈值极限包络约 `{clock_1hz['frequencyEnvelopeHzMin']:.2f}–{clock_1hz['frequencyEnvelopeHzMax']:.2f} Hz`。",
        f"- 手动按键 RC：按下约 `{manual['pressSeconds'] * 1000:.0f} ms`，释放约 `{manual['releaseSeconds'] * 1000:.0f} ms`。",
        f"- 复位 RC：按下约 `{reset['pressSeconds']:.2f} s`，释放约 `{reset['releaseSeconds']:.2f} s`。",
        "",
        "频率包络包含电阻 ±5%、电解电容 ±20% 以及 SN74HC14 数据手册阈值范围，因此原板丝印的 10 Hz/1 Hz 是功能档位名称，不是精密频率规格。CSV 波形使用标称阈值。",
        "",
        f"本模型由导出的原理图网表驱动并先检查 {sum(map(len, EXPECTED_PINS.values()))} 个关键引脚网络；它用于验证拓扑和 RC 时间尺度，不能替代首板示波器测量。",
    ]
    args.report_markdown.write_text("\n".join(markdown) + "\n", encoding="utf-8")

    with args.waveform_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["time_s", "OSC_OUT_10HZ_V", "OSC_RC_IN_10HZ_V", "OSC_OUT_1HZ_V", "OSC_RC_IN_1HZ_V"])
        for index in range(1501):
            time_seconds = index * 0.002
            out10, rc10 = oscillator_sample(time_seconds, clock_10hz, 3.3e3, capacitance, vcc)
            out1, rc1 = oscillator_sample(time_seconds, clock_1hz, 33e3, capacitance, vcc)
            writer.writerow([f"{time_seconds:.6f}", f"{out10:.6f}", f"{rc10:.6f}", f"{out1:.6f}", f"{rc1:.6f}"])

    print(json.dumps({"clock10Hz": clock_10hz, "clock1Hz": clock_1hz, "manual": manual, "reset": reset}, ensure_ascii=False))
    print("PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
