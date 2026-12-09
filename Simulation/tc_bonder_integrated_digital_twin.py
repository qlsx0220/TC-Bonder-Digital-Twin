"""Integrated TC Bonder Digital Twin: six-step process + five-node thermal model.

Run by double-clicking 실행_통합_시뮬레이터.bat or:
    python tc_bonder_integrated_digital_twin.py

This is an educational concept simulator only. It does not control real equipment.
"""
from __future__ import annotations

import csv
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from datetime import datetime
from typing import Dict, List

from integrated_process_model import IntegratedTCBonderModel
from Thermal_Management.thermal_model import NODE_LABELS

BG = "#edf2f7"
NAVY = "#17324d"
BLUE = "#2878a8"
ORANGE = "#d97732"
GREEN = "#16835d"
RED = "#b42318"
TEXT = "#24364b"

class IntegratedApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("TC Bonder | Integrated Digital Twin")
        root.geometry("1480x960")
        root.minsize(1180, 800)
        root.configure(bg=BG)

        self.target_temp = tk.DoubleVar(value=350.0)
        self.target_force = tk.DoubleVar(value=25.0)
        self.hold_time = tk.DoubleVar(value=5.0)
        self.speed = tk.StringVar(value="50x")
        self.coolant_on = tk.BooleanVar(value=True)
        self.interlock = tk.BooleanVar(value=True)
        self.door_closed = tk.BooleanVar(value=True)
        self.vacuum_ok = tk.BooleanVar(value=True)
        self.home_ok = tk.BooleanVar(value=True)
        self.coolant_failure = tk.BooleanVar(value=False)
        self.inject_overtemp = tk.BooleanVar(value=False)
        self.inject_overload = tk.BooleanVar(value=False)
        self.estop = tk.BooleanVar(value=False)

        self.model = IntegratedTCBonderModel()
        self.running = False
        self.paused = False
        self.after_id = None
        self.csv_rows: List[Dict[str, object]] = []
        self.history: List[Dict[str, object]] = []
        self.last_row_time = -1.0
        self._style()
        self._build()
        self._capture(force=True)
        self._refresh()
        root.protocol("WM_DELETE_WINDOW", self._close)

    def _style(self) -> None:
        st = ttk.Style()
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("Title.TLabel", font=("Malgun Gothic", 19, "bold"), foreground=NAVY, background=BG)
        st.configure("Sub.TLabel", font=("Malgun Gothic", 9), foreground="#52657a", background=BG)
        st.configure("Metric.TLabel", font=("Malgun Gothic", 11, "bold"), foreground=TEXT)
        st.configure("State.TLabel", font=("Arial", 17, "bold"))
        st.configure("TLabelframe", background="white")
        st.configure("TLabelframe.Label", font=("Malgun Gothic", 10, "bold"), foreground=NAVY, background=BG)

    def _build(self) -> None:
        header = tk.Frame(self.root, bg=NAVY, padx=18, pady=12)
        header.pack(fill="x")
        tk.Label(header, text="TC BONDER  /  INTEGRATED DIGITAL TWIN", bg=NAVY, fg="white",
                 font=("Malgun Gothic", 18, "bold")).pack(side="left")
        tk.Label(header, text="6-step automation + 5-node thermal network", bg=NAVY, fg="#d9e8f3",
                 font=("Arial", 10)).pack(side="right")

        body = tk.Frame(self.root, bg=BG, padx=12, pady=12)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=5)
        body.columnconfigure(1, weight=3)
        body.rowconfigure(0, weight=3)
        body.rowconfigure(1, weight=2)

        machine_box = self._box(body, "1. 본딩 장비 동작 모사")
        machine_box.grid(row=0, column=0, sticky="nsew", padx=(0, 9), pady=(0, 9))
        self.machine = tk.Canvas(machine_box, bg="#f8fafc", height=360, highlightthickness=0)
        self.machine.pack(fill="both", expand=True, padx=8, pady=8)

        side = tk.Frame(body, bg=BG)
        side.grid(row=0, column=1, sticky="nsew", pady=(0, 9))
        side.rowconfigure(1, weight=1)

        recipe = self._box(side, "2. 본딩 레시피 및 운전")
        recipe.pack(fill="x", pady=(0, 8))
        self._scale_row(recipe, "목표 온도", self.target_temp, 250, 400, "°C")
        self._scale_row(recipe, "목표 하중", self.target_force, 5, 50, "N")
        self._scale_row(recipe, "유지 시간", self.hold_time, 1, 20, "s")
        ttk.Label(recipe, text="시뮬레이션 배속").pack(anchor="w", padx=12, pady=(5, 0))
        speedrow = ttk.Frame(recipe)
        speedrow.pack(fill="x", padx=12, pady=3)
        ttk.Combobox(speedrow, textvariable=self.speed, values=["10x", "20x", "50x"], state="readonly", width=8).pack(side="left")
        ttk.Label(speedrow, text="※ 배속은 모델 시간 진행 속도이며 실제 장비 속도가 아닙니다.", wraplength=330).pack(side="left", padx=7)
        btns = ttk.Frame(recipe)
        btns.pack(fill="x", padx=12, pady=10)
        self.start_btn = ttk.Button(btns, text="▶ 전체 공정 시작", command=self.start)
        self.start_btn.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.pause_btn = ttk.Button(btns, text="Ⅱ 일시정지", command=self.pause, state="disabled")
        self.pause_btn.pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(btns, text="초기화", command=self.reset).pack(side="left", fill="x", expand=True, padx=(4, 0))

        safety = self._box(side, "3. 냉각·안전 입력 및 고장 주입")
        safety.pack(fill="both", expand=True)
        checks = [
            (self.coolant_on, "냉각수 펌프 ON", self._inputs_changed),
            (self.coolant_failure, "냉각수 유량 이상 주입", self._inputs_changed),
            (self.interlock, "안전 인터록 활성화", self._inputs_changed),
            (self.door_closed, "도어 닫힘", self._inputs_changed),
            (self.vacuum_ok, "진공 정상", self._inputs_changed),
            (self.home_ok, "원점 센서 정상", self._inputs_changed),
            (self.inject_overtemp, "과온 상황 주입", self._inputs_changed),
            (self.inject_overload, "과하중 상황 주입", self._inputs_changed),
            (self.estop, "비상정지 (E-STOP)", self._inputs_changed),
        ]
        for var, label, command in checks:
            ttk.Checkbutton(safety, text=label, variable=var, command=command).pack(anchor="w", padx=12, pady=1)

        chart_box = self._box(body, "4. 실시간 통합 센서 모델")
        chart_box.grid(row=1, column=0, sticky="nsew", padx=(0, 9))
        self.chart = tk.Canvas(chart_box, bg="white", height=245, highlightthickness=0)
        self.chart.pack(fill="both", expand=True, padx=8, pady=8)

        status = self._box(body, "5. 공정 상태 및 온도")
        status.grid(row=1, column=1, sticky="nsew")
        self.state_label = tk.Label(status, text="READY / 대기", bg="white", fg=GREEN, font=("Arial", 17, "bold"))
        self.state_label.pack(anchor="w", padx=12, pady=(9, 2))
        self.detail_label = tk.Label(status, text="안전 입력을 확인한 후 공정을 시작하세요.", bg="white", fg=TEXT,
                                     justify="left", wraplength=390, font=("Malgun Gothic", 9))
        self.detail_label.pack(anchor="w", padx=12, pady=(0, 7))
        self.metrics = tk.Label(status, text="", bg="white", fg=TEXT, justify="left", font=("Consolas", 10))
        self.metrics.pack(anchor="w", padx=12, pady=3)
        self.sequence = tk.Label(status, text="READY → ALIGN → APPROACH → BOND → COOL → RETURN → COMPLETE",
                                  bg="white", fg="#52657a", justify="left", wraplength=390,
                                  font=("Malgun Gothic", 9, "bold"))
        self.sequence.pack(anchor="w", padx=12, pady=8)
        self.log_label = tk.Label(status, text="CSV 로그: 공정 완료 후 저장 가능", bg="white", fg="#52657a",
                                  justify="left", wraplength=390, font=("Malgun Gothic", 8))
        self.log_label.pack(anchor="w", padx=12, pady=4)
        self.export_btn = ttk.Button(status, text="CSV 결과 저장", command=self.export_csv, state="disabled")
        self.export_btn.pack(fill="x", padx=12, pady=(6, 10))

        footer = tk.Label(self.root,
            text="주의: 설계 가정 기반 교육용 수치 모델입니다. 실제 TC Bonder, 히터, 모터, 펌프 또는 로드셀을 제어하지 않습니다.",
            bg=BG, fg="#9b2c2c", font=("Malgun Gothic", 9), padx=12, pady=6)
        footer.pack(fill="x")

    def _box(self, parent, title: str) -> tk.Frame:
        frame = tk.Frame(parent, bg="white", highlightbackground="#ccd6e0", highlightthickness=1)
        tk.Label(frame, text=title, bg="white", fg=NAVY, font=("Malgun Gothic", 10, "bold")).pack(anchor="w", padx=10, pady=(8, 1))
        return frame

    def _scale_row(self, parent, label, var, lo, hi, unit) -> None:
        row = tk.Frame(parent, bg="white")
        row.pack(fill="x", padx=12, pady=3)
        tk.Label(row, text=label, bg="white", fg=TEXT, width=10, anchor="w", font=("Malgun Gothic", 9)).pack(side="left")
        scale = ttk.Scale(row, variable=var, from_=lo, to=hi, orient="horizontal")
        scale.pack(side="left", fill="x", expand=True, padx=4)
        value = tk.Label(row, text=f"{var.get():.0f} {unit}", bg="white", fg=ORANGE, width=10,
                         font=("Arial", 10, "bold"))
        value.pack(side="right")
        var.trace_add("write", lambda *_: value.configure(text=f"{var.get():.0f} {unit}"))

    def _inputs_changed(self) -> None:
        if not self.running:
            return
        self._apply_inputs()
        if self.model.state not in ("COMPLETE", "FAULT"):
            self.model._check_safety()
        self._sync_runtime()
        self._refresh()
        if self.model.state == "FAULT":
            self.running = False
            self._set_buttons_terminal()

    def _apply_inputs(self) -> None:
        self.model.coolant_on = self.coolant_on.get()
        self.model.interlock_enabled = self.interlock.get()
        self.model.set_safety(
            door_closed=self.door_closed.get(),
            vacuum_ok=self.vacuum_ok.get(),
            home_ok=self.home_ok.get(),
            coolant_failure=self.coolant_failure.get(),
            inject_overtemp=self.inject_overtemp.get(),
            inject_overload=self.inject_overload.get(),
            emergency_stop=self.estop.get(),
        )

    def start(self) -> None:
        if self.running:
            return
        self._cancel_after()
        self.model = IntegratedTCBonderModel(
            target_temp_c=float(self.target_temp.get()),
            target_force_n=float(self.target_force.get()),
            hold_time_s=float(self.hold_time.get()),
            coolant_on=self.coolant_on.get(),
            interlock_enabled=self.interlock.get(),
        )
        self._apply_inputs()
        self.model.start()
        if self.model.state == "FAULT":
            self._refresh(); self._set_buttons_terminal(); return
        self.running = True
        self.paused = False
        self.history.clear(); self.csv_rows.clear(); self.last_row_time = -1
        self._capture(force=True)
        self.start_btn.configure(state="disabled")
        self.pause_btn.configure(state="normal", text="Ⅱ 일시정지")
        self.export_btn.configure(state="disabled")
        self._tick()

    def pause(self) -> None:
        if not self.running:
            return
        self.paused = not self.paused
        self.pause_btn.configure(text="▶ 재개" if self.paused else "Ⅱ 일시정지")
        if not self.paused:
            self._tick()

    def reset(self) -> None:
        self._cancel_after()
        self.running = self.paused = False
        self.model = IntegratedTCBonderModel()
        self.coolant_on.set(True); self.coolant_failure.set(False); self.interlock.set(True)
        self.door_closed.set(True); self.vacuum_ok.set(True); self.home_ok.set(True)
        self.inject_overtemp.set(False); self.inject_overload.set(False); self.estop.set(False)
        self.history.clear(); self.csv_rows.clear(); self.last_row_time = -1
        self._capture(force=True)
        self.start_btn.configure(state="normal")
        self.pause_btn.configure(state="disabled", text="Ⅱ 일시정지")
        self.export_btn.configure(state="disabled")
        self._refresh()

    def _cancel_after(self) -> None:
        if self.after_id:
            try: self.root.after_cancel(self.after_id)
            except tk.TclError: pass
            self.after_id = None

    def _set_buttons_terminal(self) -> None:
        self.start_btn.configure(state="normal")
        self.pause_btn.configure(state="disabled", text="Ⅱ 일시정지")
        self.export_btn.configure(state="normal" if self.csv_rows else "disabled")

    def _tick(self) -> None:
        if not self.running or self.paused:
            return
        self._apply_inputs()
        if self.model.state == "FAULT":
            self.running = False; self._capture(force=True); self._refresh(); self._set_buttons_terminal(); return
        speed = int(self.speed.get().replace("x", ""))
        substeps = speed  # Each native 0.1 s step is preserved; N substeps per 0.1 s wall tick gives Nx speed.
        for _ in range(substeps):
            self.model.step()
            self._capture()
            if self.model.state in ("COMPLETE", "FAULT"):
                break
        self._refresh()
        if self.model.state in ("COMPLETE", "FAULT"):
            self.running = False
            self._capture(force=True)
            self._set_buttons_terminal()
            return
        self.after_id = self.root.after(100, self._tick)

    def _capture(self, force: bool = False) -> None:
        if not self.model.history:
            return
        row = self.model.history[-1]
        if force or float(row["elapsed_s"]) != self.last_row_time:
            copied = dict(row)
            self.csv_rows.append(copied)
            self.history.append(copied)
            if len(self.history) > 600:
                self.history.pop(0)
            self.last_row_time = float(row["elapsed_s"])

    def _sync_runtime(self) -> None:
        if self.model.history:
            self._capture(force=True)

    def export_csv(self) -> None:
        if not self.csv_rows:
            messagebox.showinfo("저장할 데이터 없음", "먼저 공정 시뮬레이션을 실행하세요.")
            return
        default = f"TC_Bonder_Integrated_Run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile=default,
                                            filetypes=[("CSV 파일", "*.csv")])
        if not path:
            return
        fields = list(self.csv_rows[0].keys())
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader(); writer.writerows(self.csv_rows)
        self.log_label.configure(text=f"저장 완료: {Path(path).name}")
        messagebox.showinfo("CSV 저장 완료", f"공정 이력 {len(self.csv_rows)}개 행을 저장했습니다.")

    def _refresh(self) -> None:
        p, ts = self.model.process, self.model.thermal.state
        colors = {"READY":GREEN, "ALIGN":BLUE, "APPROACH":BLUE, "BOND":ORANGE,
                  "COOL":"#087e8b", "RETURN":BLUE, "COMPLETE":GREEN, "FAULT":RED}
        state_ko = {"READY":"대기", "ALIGN":"정합", "APPROACH":"Z축 접근", "BOND":"가열·가압", "COOL":"냉각", "RETURN":"원점 복귀", "COMPLETE":"완료", "FAULT":"안전 정지"}
        self.state_label.configure(text=f"{p.state} / {state_ko.get(p.state, '')}", fg=colors.get(p.state, TEXT))
        self.detail_label.configure(text=p.detail)
        self.metrics.configure(text=(
            f"히터          {ts.heater:7.1f} °C\n"
            f"MACOR 고온면  {ts.macor_hot:7.1f} °C\n"
            f"MACOR 냉각면  {ts.macor_cold:7.1f} °C\n"
            f"냉각 블록     {ts.cooling_block:7.1f} °C\n"
            f"로드셀 주변   {ts.load_cell:7.1f} °C\n"
            f"접합 하중     {p.force_n:7.1f} N\n"
            f"히터 출력     {ts.heater_power_w:7.1f} W\n"
            f"경과 시간     {p.elapsed_s:7.1f} s\n"
            f"유지 시간     {p.hold_elapsed_s:7.1f} / {self.model.hold_time_s:.1f} s"
        ))
        self._draw_machine()
        self._draw_chart()
        self.log_label.configure(text=f"로그 데이터: {len(self.csv_rows)}개 샘플")

    def _draw_machine(self) -> None:
        c = self.machine; c.delete("all")
        w, h = max(c.winfo_width(), 620), max(c.winfo_height(), 330)
        # Machine base and portal frame.
        c.create_rectangle(w*.12, h*.17, w*.88, h*.88, outline="#25364b", width=10)
        c.create_rectangle(w*.08, h*.83, w*.92, h*.94, fill="#34465a", outline="#1d2c3e", width=2)
        c.create_rectangle(w*.18, h*.20, w*.82, h*.27, fill="#23384f", outline="#23384f")
        c.create_rectangle(w*.18, h*.20, w*.23, h*.84, fill="#23384f", outline="#23384f")
        c.create_rectangle(w*.77, h*.20, w*.82, h*.84, fill="#23384f", outline="#23384f")
        # Stage and dummy package.
        sy = h*.72
        c.create_rectangle(w*.34, sy, w*.66, sy+h*.055, fill="#315978", outline="#17324d", width=2)
        c.create_rectangle(w*.41, sy-h*.07, w*.59, sy, fill="#d88945", outline="#8c552b", width=2)
        c.create_text(w*.5, sy+h*.11, text="XYθ STAGE / SUBSTRATE", fill=TEXT, font=("Arial", 9, "bold"))
        # Z axis and heated head lower during approach/bond.
        ram_top = h*.30 + self.model.process.z_position*h*.23
        c.create_rectangle(w*.475, h*.27, w*.525, ram_top, fill="#7b8998", outline="#475569")
        c.create_rectangle(w*.42, ram_top, w*.58, ram_top+h*.065, fill="#1685a5" if self.model.state == "BOND" else "#68798c", outline="#17445b", width=2)
        c.create_rectangle(w*.455, ram_top+h*.065, w*.545, ram_top+h*.09, fill="#d97732", outline="#934d1f")
        c.create_text(w*.5, ram_top-h*.035, text="Z / LOAD CELL / HEATER", fill=TEXT, font=("Arial", 8, "bold"))
        # Cooling loop: blue if pump on; red for fault.
        pipe_color = RED if self.coolant_failure.get() else ("#1685c5" if self.coolant_on.get() else "#9aa7b5")
        c.create_line(w*.69, h*.50, w*.79, h*.50, w*.79, h*.67, w*.65, h*.67,
                      fill=pipe_color, width=5, smooth=True)
        c.create_text(w*.75, h*.45, text="COOLANT LOOP", fill=pipe_color, font=("Arial", 8, "bold"))
        c.create_text(w*.5, h*.08, text=f"{self.model.state}  |  {self.model.process.detail[:42]}", fill=NAVY,
                      font=("Malgun Gothic", 10, "bold"))
        if self.model.state == "FAULT":
            c.create_rectangle(w*.25, h*.45, w*.75, h*.58, fill="#fee2e2", outline=RED, width=2)
            c.create_text(w*.5, h*.515, text="FAULT / OUTPUT DISABLED", fill=RED, font=("Arial", 12, "bold"))

    def _draw_chart(self) -> None:
        c = self.chart; c.delete("all")
        w, h = max(c.winfo_width(), 620), max(c.winfo_height(), 220)
        left, right, top, bottom = 62, w-18, 32, h-34
        c.create_text(left, 13, text="Temperature (°C) · heater / MACOR cold / cooling block / load cell", anchor="w",
                      fill=NAVY, font=("Arial", 9, "bold"))
        for i in range(5):
            y = top + i*(bottom-top)/4
            c.create_line(left, y, right, y, fill="#e5eaf0")
            c.create_text(left-10, y, text=str(400-i*100), anchor="e", fill="#64748b", font=("Arial", 8))
        c.create_line(left, top, left, bottom, fill="#94a3b8")
        c.create_line(left, bottom, right, bottom, fill="#94a3b8")
        if len(self.history) < 2:
            return
        keys = [("heater_C", "#d97706"), ("macor_hot_C", "#ef8a17"),
                ("macor_cold_C", "#0f8b8d"), ("cooling_block_C", "#2563eb"),
                ("load_cell_C", "#7c3aed")]
        n = len(self.history)
        for key, color in keys:
            pts = []
            for i, row in enumerate(self.history):
                x = left + i*(right-left)/max(1, n-1)
                val = max(0.0, min(400.0, float(row[key])))
                y = bottom - (val/400.0)*(bottom-top)
                pts.extend((x, y))
            if len(pts) >= 4:
                c.create_line(*pts, fill=color, width=2, smooth=True)
        legend_x = right - 490
        labels = [("Heater", "#d97706"), ("MACOR hot", "#ef8a17"),
                  ("MACOR cold", "#0f8b8d"), ("Cool block", "#2563eb"),
                  ("Load cell", "#7c3aed")]
        for label, color in labels:
            c.create_line(legend_x, 21, legend_x+13, 21, fill=color, width=3)
            c.create_text(legend_x+17, 21, text=label, anchor="w", fill=TEXT, font=("Arial", 8))
            legend_x += 98

    def _close(self) -> None:
        self._cancel_after()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    IntegratedApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
