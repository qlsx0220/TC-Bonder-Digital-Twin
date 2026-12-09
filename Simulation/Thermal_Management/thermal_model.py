"""Lumped thermal-network model for the educational TC Bonder concept.

The values are design assumptions for trend demonstration, not measured or calibrated data.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List

AMBIENT_C = 25.0
WATER_INLET_C = 25.0
DT_S = 0.1

# Effective thermal capacitances [J/K]. Geometry-based first estimates, rounded.
THERMAL_CAPACITANCE = {
    "heater": 480.0,
    "macor_hot": 41.5,
    "macor_cold": 41.5,
    "cooling_block": 435.0,
    "load_cell": 120.0,
}

# Thermal conductances [W/K]. See model assumptions in the report.
G_CONTACT = 18.0
G_MACOR = 0.292       # k*A/L = 1.46*(0.04*0.04)/0.008; 40x40 mm effective path
G_COOL_TO_LOAD = 0.70
G_HEATER_AMBIENT = 0.35
G_MACOR_AMBIENT = 0.02
G_BLOCK_AMBIENT = 0.15
G_LOAD_AMBIENT = 0.18
UA_COOLANT_ON = 8.0
UA_NATURAL = 0.35
UA_COOLANT_FAILURE = 0.12
HEATER_MAX_POWER_W = 260.0

NODE_LABELS = {
    "heater": "히터 블록",
    "macor_hot": "MACOR 고온면",
    "macor_cold": "MACOR 냉각면",
    "cooling_block": "알루미늄 냉각 블록",
    "load_cell": "로드셀 주변",
}

@dataclass
class ThermalState:
    time_s: float = 0.0
    heater: float = AMBIENT_C
    macor_hot: float = AMBIENT_C
    macor_cold: float = AMBIENT_C
    cooling_block: float = AMBIENT_C
    load_cell: float = AMBIENT_C
    heater_power_w: float = 0.0
    fault: str = ""
    heater_tripped: bool = False

    def as_dict(self) -> Dict[str, float]:
        return {
            "time_s": self.time_s,
            "heater": self.heater,
            "macor_hot": self.macor_hot,
            "macor_cold": self.macor_cold,
            "cooling_block": self.cooling_block,
            "load_cell": self.load_cell,
            "heater_power_w": self.heater_power_w,
        }

class ThermalNetwork:
    """Five-node explicit thermal RC network using a 0.1 s numerical step."""
    def __init__(self) -> None:
        self.state = ThermalState()

    def reset(self) -> None:
        self.state = ThermalState()

    def step(self, target_c: float, coolant_on: bool = True,
             coolant_failure: bool = False, interlock_enabled: bool = True) -> ThermalState:
        s = self.state
        dt = DT_S
        # A real design should use a flow switch to inhibit heating immediately.
        # This virtual input represents that safety-chain signal.
        if interlock_enabled and coolant_failure and not s.heater_tripped:
            s.fault = "냉각수 유량 이상 신호: 히터 출력 즉시 차단 인터록 작동"
            s.heater_tripped = True

        # Feed-forward uses the modeled hot-side losses at nominal ambient conditions;
        # proportional trim corrects the remaining setpoint error.
        p_ff = (G_HEATER_AMBIENT + G_MACOR) * max(0.0, target_c - AMBIENT_C)
        p_cmd = p_ff + 2.2 * (target_c - s.heater)
        if s.heater_tripped:
            p_cmd = 0.0
        heater_power = max(0.0, min(HEATER_MAX_POWER_W, p_cmd))

        if coolant_failure:
            ua = UA_COOLANT_FAILURE
        elif coolant_on:
            ua = UA_COOLANT_ON
        else:
            ua = UA_NATURAL

        # Positive heat flows follow heater -> MACOR hot face -> MACOR cold face
        # -> aluminum cooling block -> load-cell region.
        q_h_mh = G_CONTACT * (s.heater - s.macor_hot)
        q_macor = G_MACOR * (s.macor_hot - s.macor_cold)
        q_mc_block = G_CONTACT * (s.macor_cold - s.cooling_block)
        q_block_load = G_COOL_TO_LOAD * (s.cooling_block - s.load_cell)
        q_water = ua * (s.cooling_block - WATER_INLET_C)

        q = {
            "heater": heater_power - q_h_mh - G_HEATER_AMBIENT * (s.heater - AMBIENT_C),
            "macor_hot": q_h_mh - q_macor - G_MACOR_AMBIENT * (s.macor_hot - AMBIENT_C),
            "macor_cold": q_macor - q_mc_block - G_MACOR_AMBIENT * (s.macor_cold - AMBIENT_C),
            "cooling_block": q_mc_block - q_block_load - q_water - G_BLOCK_AMBIENT * (s.cooling_block - AMBIENT_C),
            "load_cell": q_block_load - G_LOAD_AMBIENT * (s.load_cell - AMBIENT_C),
        }

        # Explicit Euler integration with conservative per-node capacitances.
        for key, capacity in THERMAL_CAPACITANCE.items():
            setattr(s, key, getattr(s, key) + dt * q[key] / capacity)
        s.time_s += dt
        s.heater_power_w = heater_power

        if interlock_enabled and not s.heater_tripped:
            if s.cooling_block >= 95.0:
                s.fault = "냉각 블록 과온: 히터 차단 인터록 작동"
                s.heater_tripped = True
            elif s.load_cell >= 80.0:
                s.fault = "로드셀 주변 과온: 히터 차단 인터록 작동"
                s.heater_tripped = True
            # The heater over-temperature threshold is meaningful only while
            # actively heating above ambient. During COOL/RETURN, the controller
            # target is ambient; residual heater temperature must not be treated
            # as an over-temperature fault by comparing it with 25 C + 25 C.
            elif target_c > AMBIENT_C + 10.0 and s.heater >= target_c + 25.0:
                s.fault = "히터 과온: 히터 차단 인터록 작동"
                s.heater_tripped = True
        return s


def run_profile(target_c: float = 350.0, duration_s: float = 1800.0,
                coolant_on: bool = True, coolant_failure: bool = False,
                interlock_enabled: bool = False, sample_every_s: float = 1.0) -> List[Dict[str, float]]:
    """Headless deterministic run for report plots and regression tests."""
    model = ThermalNetwork()
    rows: List[Dict[str, float]] = [model.state.as_dict()]
    total_steps = int(duration_s / DT_S)
    sample_steps = max(1, int(sample_every_s / DT_S))
    for i in range(1, total_steps + 1):
        model.step(target_c, coolant_on, coolant_failure, interlock_enabled)
        if i % sample_steps == 0:
            row = model.state.as_dict()
            row["heater_tripped"] = float(model.state.heater_tripped)
            rows.append(row)
    return rows
