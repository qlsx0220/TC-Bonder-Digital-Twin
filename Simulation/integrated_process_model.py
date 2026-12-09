"""Integrated TC Bonder process + thermal model (educational concept model).

This model connects the six-step process sequence with the five-node thermal RC
network. All numerical values are design assumptions, not measured machine data.
It is not suitable for controlling real hardware.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from Thermal_Management.thermal_model import (
    AMBIENT_C,
    DT_S,
    NODE_LABELS,
    ThermalNetwork,
)

STATES = ("READY", "ALIGN", "APPROACH", "BOND", "COOL", "RETURN", "COMPLETE", "FAULT")

@dataclass
class SafetyInputs:
    door_closed: bool = True
    vacuum_ok: bool = True
    home_ok: bool = True
    emergency_stop: bool = False
    inject_overtemp: bool = False
    inject_overload: bool = False
    coolant_failure: bool = False

@dataclass
class ProcessState:
    state: str = "READY"
    elapsed_s: float = 0.0
    phase_elapsed_s: float = 0.0
    hold_elapsed_s: float = 0.0
    z_position: float = 0.0
    force_n: float = 0.0
    xy_aligned: bool = False
    fault_message: str = ""
    detail: str = "안전 입력을 확인한 후 공정을 시작하세요."
    completed: bool = False

    def as_row(self, thermal_state, target_temp: float, target_force: float,
               hold_time: float, coolant_on: bool, safety: SafetyInputs) -> Dict[str, object]:
        return {
            "elapsed_s": round(self.elapsed_s, 2),
            "state": self.state,
            "target_temp_C": target_temp,
            "target_force_N": target_force,
            "hold_target_s": hold_time,
            "heater_C": round(thermal_state.heater, 3),
            "macor_hot_C": round(thermal_state.macor_hot, 3),
            "macor_cold_C": round(thermal_state.macor_cold, 3),
            "cooling_block_C": round(thermal_state.cooling_block, 3),
            "load_cell_C": round(thermal_state.load_cell, 3),
            "heater_power_W": round(thermal_state.heater_power_w, 3),
            "force_N": round(self.force_n, 3),
            "z_position_0_to_1": round(self.z_position, 4),
            "xy_aligned": safety_bool(self.xy_aligned),
            "coolant_pump_on": safety_bool(coolant_on),
            "coolant_failure": safety_bool(safety.coolant_failure),
            "heater_tripped": safety_bool(thermal_state.heater_tripped),
            "fault": self.fault_message,
        }

def safety_bool(value: bool) -> int:
    return 1 if value else 0

class IntegratedTCBonderModel:
    """Deterministic process state machine coupled to a five-node thermal network."""
    def __init__(self, target_temp_c: float = 350.0, target_force_n: float = 25.0,
                 hold_time_s: float = 5.0, coolant_on: bool = True,
                 interlock_enabled: bool = True) -> None:
        self.target_temp_c = float(target_temp_c)
        self.target_force_n = float(target_force_n)
        self.hold_time_s = float(hold_time_s)
        self.coolant_on = bool(coolant_on)
        self.interlock_enabled = bool(interlock_enabled)
        self.safety = SafetyInputs()
        self.process = ProcessState()
        self.thermal = ThermalNetwork()
        self.history: List[Dict[str, object]] = []
        self.log_interval_s = 1.0
        self._next_log_s = 0.0
        self._record()

    @property
    def thermal_state(self):
        return self.thermal.state

    @property
    def temperature_c(self) -> float:
        return self.thermal.state.heater

    @property
    def state(self) -> str:
        return self.process.state

    @property
    def running_state(self) -> bool:
        return self.process.state not in ("COMPLETE", "FAULT")

    def set_safety(self, **kwargs) -> None:
        for key, value in kwargs.items():
            if not hasattr(self.safety, key):
                raise ValueError(f"Unknown safety input: {key}")
            setattr(self.safety, key, bool(value))
        if self.process.state not in ("COMPLETE", "FAULT"):
            self._check_safety()

    def start(self) -> None:
        if self.process.state not in ("READY", "COMPLETE", "FAULT"):
            return
        # A fresh run always starts from ambient and clean sensor state.
        self.thermal.reset()
        self.process = ProcessState(state="READY", detail="초기 안전 조건 확인 완료. 자동 공정을 시작합니다.")
        self.history.clear()
        self._next_log_s = 0.0
        self._record(force=True)
        if not self._check_safety():
            return

    def reset(self) -> None:
        self.thermal.reset()
        self.process = ProcessState()
        self.safety = SafetyInputs()
        self.history.clear()
        self._next_log_s = 0.0
        self._record(force=True)

    def _trip(self, message: str) -> None:
        p = self.process
        p.state = "FAULT"
        p.fault_message = message
        p.detail = message
        p.force_n = 0.0
        p.z_position = 0.0
        p.completed = False
        # A simulated independent safety chain removes heater output.
        self.thermal.state.heater_tripped = True
        self.thermal.state.heater_power_w = 0.0
        self.thermal.state.fault = message
        self._record(force=True)

    def _check_safety(self) -> bool:
        p, s = self.process, self.safety
        if s.emergency_stop:
            self._trip("비상정지 입력: 가열 및 구동 출력을 차단했습니다.")
        elif not s.door_closed:
            self._trip("도어 열림: 가열 및 구동 Enable을 차단했습니다.")
        elif s.inject_overtemp:
            self._trip("과온 상황 주입: 히터 출력 차단 인터록이 작동했습니다.")
        elif s.inject_overload and p.state in ("APPROACH", "BOND"):
            self._trip("과하중 상황 주입: Z축 후퇴 및 본딩 중단 인터록이 작동했습니다.")
        elif not s.home_ok and p.state in ("READY", "RETURN"):
            self._trip("원점 센서 이상: 원점 확인 전 자동 운전을 차단했습니다.")
        elif not s.vacuum_ok and p.state in ("ALIGN", "APPROACH", "BOND"):
            self._trip("진공 손실: 정합·접근·본딩 동작을 차단했습니다.")
        elif s.coolant_failure and self.interlock_enabled:
            self._trip("냉각수 유량 이상: 히터 출력 즉시 차단 인터록이 작동했습니다.")
        return p.state != "FAULT"

    def _transition(self, state: str, detail: str) -> None:
        self.process.state = state
        self.process.phase_elapsed_s = 0.0
        self.process.detail = detail
        # Preserve every state boundary in the CSV/history, even when it occurs
        # between the regular one-second samples.
        self._record(force=True)
        self._next_log_s = self.process.elapsed_s + self.log_interval_s

    def step(self) -> ProcessState:
        p = self.process
        if p.state in ("COMPLETE", "FAULT"):
            return p
        if not self._check_safety():
            return p

        p.elapsed_s += DT_S
        p.phase_elapsed_s += DT_S

        # Heater follows the recipe only during BOND. During every other phase,
        # the thermal controller is commanded to ambient to remove heater power.
        thermal_target = self.target_temp_c if p.state == "BOND" else AMBIENT_C
        ts = self.thermal.step(
            target_c=thermal_target,
            coolant_on=self.coolant_on,
            coolant_failure=self.safety.coolant_failure,
            interlock_enabled=self.interlock_enabled,
        )
        if ts.heater_tripped:
            self._trip(ts.fault or "열관리 인터록 작동: 히터 출력을 차단했습니다.")
            return p

        # Z-axis and force response are first-order illustrative actuator models.
        if p.state == "APPROACH":
            p.z_position = min(1.0, p.phase_elapsed_s / 2.0)
            p.force_n += (0.0 - p.force_n) * min(1.0, DT_S / 0.25)
        elif p.state == "BOND":
            p.z_position = 1.0
            p.force_n += (self.target_force_n - p.force_n) * min(1.0, DT_S / 0.65)
        elif p.state == "COOL":
            p.z_position = max(0.0, p.z_position - DT_S / 2.0)
            p.force_n += (0.0 - p.force_n) * min(1.0, DT_S / 0.25)
        else:
            p.force_n += (0.0 - p.force_n) * min(1.0, DT_S / 0.25)

        # Six-step automation sequence.
        if p.state == "READY" and p.phase_elapsed_s >= 1.0:
            self._transition("ALIGN", "상·하부 피듀셜을 기준으로 XYθ 정합을 수행합니다.")
        elif p.state == "ALIGN" and p.phase_elapsed_s >= 2.0:
            p.xy_aligned = True
            self._transition("APPROACH", "XYθ 정합 완료: Z축이 저속으로 접촉 위치까지 접근합니다.")
        elif p.state == "APPROACH" and p.phase_elapsed_s >= 2.0:
            self._transition("BOND", "본딩 시작: 통합 열관리 모델이 목표 온도를 추종하고 하중을 인가합니다.")
        elif p.state == "BOND":
            temp_ok = ts.heater >= self.target_temp_c - 2.0
            force_ok = p.force_n >= self.target_force_n * 0.98
            if temp_ok and force_ok:
                p.hold_elapsed_s += DT_S
            if p.hold_elapsed_s >= self.hold_time_s:
                self._transition("COOL", "본딩 유지 완료: 히터를 끄고 냉각수 순환 및 하중 해제를 수행합니다.")
        elif p.state == "COOL":
            if ts.heater <= 80.0 and p.force_n <= 0.5 and p.z_position <= 0.02:
                self._transition("RETURN", "안전 온도 도달: Z축과 스테이지를 원점으로 복귀합니다.")
        elif p.state == "RETURN" and p.phase_elapsed_s >= 2.0:
            self._transition("COMPLETE", "전체 본딩 공정 완료: 온도·하중·상태 이력이 준비되었습니다.")
            p.completed = True

        if p.state == "FAULT":
            return p
        if p.elapsed_s + 1e-9 >= self._next_log_s:
            self._record(force=True)
            self._next_log_s = p.elapsed_s + self.log_interval_s
        return p

    def _record(self, force: bool = False) -> None:
        row = self.process.as_row(
            self.thermal.state, self.target_temp_c, self.target_force_n,
            self.hold_time_s, self.coolant_on, self.safety,
        )
        if force or not self.history or row["elapsed_s"] != self.history[-1]["elapsed_s"]:
            self.history.append(row)

    def run_to_terminal(self, max_sim_time_s: float = 12000.0) -> str:
        """Headless helper for regression tests; advances at native 0.1 s steps."""
        self.start()
        max_steps = int(max_sim_time_s / DT_S)
        for _ in range(max_steps):
            if self.state in ("COMPLETE", "FAULT"):
                break
            self.step()
        return self.state

    def results_summary(self) -> Dict[str, object]:
        ts = self.thermal.state
        return {
            "final_state": self.process.state,
            "simulated_time_s": round(self.process.elapsed_s, 2),
            "hold_elapsed_s": round(self.process.hold_elapsed_s, 2),
            "heater_final_C": round(ts.heater, 2),
            "cooling_block_final_C": round(ts.cooling_block, 2),
            "load_cell_final_C": round(ts.load_cell, 2),
            "max_heater_C": round(max((float(r["heater_C"]) for r in self.history), default=AMBIENT_C), 2),
            "max_cooling_block_C": round(max((float(r["cooling_block_C"]) for r in self.history), default=AMBIENT_C), 2),
            "max_load_cell_C": round(max((float(r["load_cell_C"]) for r in self.history), default=AMBIENT_C), 2),
            "max_force_N": round(max((float(r["force_N"]) for r in self.history), default=0.0), 2),
            "fault": self.process.fault_message,
        }
