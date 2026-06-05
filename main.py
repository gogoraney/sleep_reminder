import tkinter as tk
from tkinter import ttk, messagebox
import threading
import time
import datetime
import math
import random
import json
import os
import sys
import struct
import wave
import tempfile
import winreg

try:
    import pygame
    pygame.mixer.pre_init(frequency=44100, size=-16, channels=2, buffer=1024)
    pygame.mixer.init()
    PYGAME_AVAILABLE = True
except Exception:
    PYGAME_AVAILABLE = False

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

DEFAULT_CONFIG = {
    "sleep_hour": 23,
    "sleep_minute": 0,
}


def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return DEFAULT_CONFIG.copy()


def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


# ---------- 음악 생성 ----------

def generate_sine(freq, duration, sample_rate=44100, volume=0.3):
    n = int(sample_rate * duration)
    data = []
    for i in range(n):
        t = i / sample_rate
        # 부드러운 envelope (fade in/out)
        env = 1.0
        fade = int(sample_rate * 0.15)
        if i < fade:
            env = i / fade
        elif i > n - fade:
            env = (n - i) / fade
        val = int(32767 * volume * env * math.sin(2 * math.pi * freq * t))
        data.append(val)
    return data


def make_wav_bytes(pcm_data, sample_rate=44100):
    import io
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        stereo = []
        for s in pcm_data:
            clamped = max(-32768, min(32767, s))
            packed = struct.pack('<h', clamped)
            stereo.append(packed + packed)
        wf.writeframes(b''.join(stereo))
    buf.seek(0)
    return buf.read()


def create_lullaby():
    """잔잔한 펜타토닉 자장가 생성"""
    # C major pentatonic: C D E G A
    notes = [261.63, 293.66, 329.63, 392.00, 440.00,
             523.25, 587.33, 659.25, 783.99]
    melody = [
        (notes[4], 1.2), (notes[3], 0.8), (notes[2], 1.0),
        (notes[1], 0.8), (notes[0], 1.6),
        (notes[2], 0.8), (notes[3], 0.8), (notes[4], 1.4),
        (notes[3], 0.8), (notes[2], 1.2),
        (notes[1], 0.8), (notes[0], 2.0),
        (notes[5], 1.0), (notes[4], 0.8), (notes[3], 0.8),
        (notes[2], 1.2), (notes[1], 0.8), (notes[0], 2.4),
    ]
    all_samples = []
    for freq, dur in melody:
        # 약간의 진동(vibrato) 추가
        n = int(44100 * dur)
        for i in range(n):
            t = i / 44100
            vibrato = 1 + 0.007 * math.sin(2 * math.pi * 5.5 * t)
            env = 1.0
            fade = int(44100 * 0.12)
            if i < fade:
                env = i / fade
            elif i > n - fade:
                env = (n - i) / fade
            val = int(32767 * 0.28 * env * math.sin(2 * math.pi * freq * vibrato * t))
            all_samples.append(val)
        # 짧은 쉼표
        all_samples.extend([0] * int(44100 * 0.08))
    return make_wav_bytes(all_samples)


MUSIC_SEARCH_NAMES = ["music.mp3", "music.wav", "music.ogg", "music.flac"]

def find_custom_music():
    base = os.path.dirname(os.path.abspath(__file__))
    for name in MUSIC_SEARCH_NAMES:
        path = os.path.join(base, name)
        if os.path.exists(path):
            return path
    return None


def play_music_loop(stop_event):
    if not PYGAME_AVAILABLE:
        return
    try:
        custom = find_custom_music()
        if custom:
            # 외부 음악 파일 재생
            pygame.mixer.music.load(custom)
            pygame.mixer.music.set_volume(0)
            pygame.mixer.music.play(loops=-1)
            for v in range(0, 61):
                if stop_event.is_set():
                    break
                pygame.mixer.music.set_volume(v / 100)
                time.sleep(0.05)
            while not stop_event.is_set():
                time.sleep(0.2)
            for v in range(60, -1, -2):
                pygame.mixer.music.set_volume(v / 100)
                time.sleep(0.05)
            pygame.mixer.music.stop()
        else:
            # 내장 자장가 재생
            import io
            wav_data = create_lullaby()
            sound = pygame.mixer.Sound(io.BytesIO(wav_data))
            sound.set_volume(0)
            channel = sound.play(loops=-1)
            for v in range(0, 51):
                if stop_event.is_set():
                    break
                sound.set_volume(v / 100)
                time.sleep(0.05)
            while not stop_event.is_set():
                time.sleep(0.2)
            for v in range(50, -1, -2):
                sound.set_volume(v / 100)
                time.sleep(0.05)
            channel.stop()
    except Exception as e:
        print(f"음악 재생 오류: {e}")


# ---------- 오버레이 화면 ----------

class SleepOverlay:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("잘 자요")
        self.root.attributes("-fullscreen", True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg="#0a0a1a")
        self.root.lift()
        self.root.focus_force()

        self.stars = []
        self.music_stop = threading.Event()
        self.music_thread = None
        self._setup_ui()
        self._create_stars()
        self._animate_stars()
        self._update_clock()
        self._start_music()

    def _setup_ui(self):
        self.canvas = tk.Canvas(
            self.root, bg="#0a0a1a", highlightthickness=0
        )
        self.canvas.pack(fill="both", expand=True)

        w = self.root.winfo_screenwidth()
        h = self.root.winfo_screenheight()

        # 달 모양
        self.canvas.create_oval(
            w // 2 - 55, h // 6 - 55, w // 2 + 55, h // 6 + 55,
            fill="#fffbe6", outline="#ffe066", width=2
        )
        self.canvas.create_oval(
            w // 2 - 20, h // 6 - 60, w // 2 + 30, h // 6 + 25,
            fill="#0a0a1a", outline=""
        )

        # 메인 텍스트
        self.canvas.create_text(
            w // 2, h // 2 - 60,
            text="🌙  이제 잘 시간이에요",
            font=("맑은 고딕", 42, "bold"),
            fill="#e8e8ff",
            anchor="center"
        )
        self.canvas.create_text(
            w // 2, h // 2 + 10,
            text="오늘 하루도 수고 많았어요. 푹 쉬세요 ✨",
            font=("맑은 고딕", 20),
            fill="#a0a0cc",
            anchor="center"
        )

        # 시계
        self.clock_text = self.canvas.create_text(
            w // 2, h // 2 + 80,
            text="",
            font=("맑은 고딕", 28),
            fill="#7070aa",
            anchor="center"
        )

        # 닫기 버튼
        close_btn = tk.Button(
            self.root,
            text="닫기  (내일 또 봐요 👋)",
            font=("맑은 고딕", 14),
            bg="#1a1a3a", fg="#8080bb",
            activebackground="#2a2a4a", activeforeground="#ffffff",
            relief="flat", bd=0, padx=20, pady=10,
            cursor="hand2",
            command=self.close
        )
        close_btn.place(relx=0.5, rely=0.85, anchor="center")

        # ESC 키로도 닫기
        self.root.bind("<Escape>", lambda e: self.close())

    def _create_stars(self):
        w = self.root.winfo_screenwidth()
        h = self.root.winfo_screenheight()
        for _ in range(120):
            x = random.randint(0, w)
            y = random.randint(0, h)
            size = random.uniform(1, 3)
            alpha_phase = random.uniform(0, 2 * math.pi)
            star_id = self.canvas.create_oval(
                x - size, y - size, x + size, y + size,
                fill="white", outline=""
            )
            self.stars.append({"id": star_id, "phase": alpha_phase, "speed": random.uniform(0.02, 0.07)})

    def _animate_stars(self):
        colors = ["#ffffff", "#ddddff", "#aaaacc", "#888899", "#555566"]
        for star in self.stars:
            star["phase"] += star["speed"]
            brightness = int((math.sin(star["phase"]) + 1) / 2 * (len(colors) - 1))
            color = colors[brightness]
            self.canvas.itemconfig(star["id"], fill=color)
        self.root.after(80, self._animate_stars)

    def _update_clock(self):
        now = datetime.datetime.now().strftime("%H:%M:%S")
        self.canvas.itemconfig(self.clock_text, text=now)
        self.root.after(1000, self._update_clock)

    def _start_music(self):
        self.music_thread = threading.Thread(
            target=play_music_loop, args=(self.music_stop,), daemon=True
        )
        self.music_thread.start()

    def close(self):
        self.music_stop.set()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


# ---------- 설정 창 ----------

class SettingsWindow:
    def __init__(self):
        self.cfg = load_config()
        self.root = tk.Tk()
        self.root.title("수면 알림 설정")
        self.root.resizable(False, False)
        self.root.configure(bg="#1e1e2e")
        self._center_window(360, 330)
        self._setup_ui()
        self._start_monitor()

    def _center_window(self, w, h):
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _setup_ui(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TLabel", background="#1e1e2e", foreground="#c0c0e0", font=("맑은 고딕", 11))
        style.configure("TSpinbox", fieldbackground="#2a2a3e", foreground="#e0e0ff",
                        background="#2a2a3e", arrowcolor="#8080cc")
        style.configure("TButton", background="#3a3a5e", foreground="#e0e0ff",
                        font=("맑은 고딕", 11, "bold"), borderwidth=0)
        style.map("TButton", background=[("active", "#5050aa")])

        tk.Label(self.root, text="🌙  수면 알림 설정",
                 font=("맑은 고딕", 16, "bold"),
                 bg="#1e1e2e", fg="#a0a0ff").pack(pady=(22, 6))

        tk.Label(self.root, text="취침 시간을 설정하면 그 시각에\n전체화면 알림과 잔잔한 음악이 재생됩니다.",
                 font=("맑은 고딕", 10), bg="#1e1e2e", fg="#7070aa",
                 justify="center").pack(pady=(0, 18))

        frame = tk.Frame(self.root, bg="#1e1e2e")
        frame.pack()

        tk.Label(frame, text="취침 시간", bg="#1e1e2e", fg="#c0c0e0",
                 font=("맑은 고딕", 12)).grid(row=0, column=0, padx=10, pady=8)

        self.hour_var = tk.StringVar(value=str(self.cfg["sleep_hour"]).zfill(2))
        self.minute_var = tk.StringVar(value=str(self.cfg["sleep_minute"]).zfill(2))

        hour_spin = ttk.Spinbox(frame, from_=0, to=23, textvariable=self.hour_var,
                                width=4, format="%02.0f", font=("맑은 고딕", 14),
                                justify="center")
        hour_spin.grid(row=0, column=1, padx=4)

        tk.Label(frame, text=":", bg="#1e1e2e", fg="#c0c0e0",
                 font=("맑은 고딕", 16, "bold")).grid(row=0, column=2)

        min_spin = ttk.Spinbox(frame, from_=0, to=59, textvariable=self.minute_var,
                               width=4, format="%02.0f", font=("맑은 고딕", 14),
                               justify="center")
        min_spin.grid(row=0, column=3, padx=4)

        self.status_var = tk.StringVar(value="⏳ 대기 중...")
        tk.Label(self.root, textvariable=self.status_var,
                 bg="#1e1e2e", fg="#6060aa",
                 font=("맑은 고딕", 10)).pack(pady=(14, 4))

        btn_frame = tk.Frame(self.root, bg="#1e1e2e")
        btn_frame.pack(pady=8)

        ttk.Button(btn_frame, text="저장", width=10, command=self._save).pack(side="left", padx=8)
        ttk.Button(btn_frame, text="지금 미리보기", width=12, command=self._preview).pack(side="left", padx=8)

        # 자동 시작 등록 버튼
        self.autostart_var = tk.StringVar()
        self._refresh_autostart_label()
        ttk.Button(self.root, textvariable=self.autostart_var, width=28,
                   command=self._toggle_autostart).pack(pady=(4, 10))

    # ---- 자동 시작 ----
    REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
    REG_NAME = "SleepReminder"

    def _get_run_command(self):
        pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        if not os.path.exists(pythonw):
            pythonw = sys.executable
        script = os.path.abspath(__file__)
        return f'"{pythonw}" "{script}"'

    def _is_autostart_enabled(self):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.REG_KEY) as key:
                winreg.QueryValueEx(key, self.REG_NAME)
                return True
        except FileNotFoundError:
            return False

    def _refresh_autostart_label(self):
        if self._is_autostart_enabled():
            self.autostart_var.set("✅ 자동 시작 등록됨  (클릭하면 해제)")
        else:
            self.autostart_var.set("🔁 노트북 켤 때 자동 시작 등록")

    def _toggle_autostart(self):
        if self._is_autostart_enabled():
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.REG_KEY,
                                    access=winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, self.REG_NAME)
                messagebox.showinfo("자동 시작 해제", "자동 시작이 해제됐어요.")
            except Exception as e:
                messagebox.showerror("오류", str(e))
        else:
            try:
                cmd = self._get_run_command()
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.REG_KEY,
                                    access=winreg.KEY_SET_VALUE) as key:
                    winreg.SetValueEx(key, self.REG_NAME, 0, winreg.REG_SZ, cmd)
                messagebox.showinfo("자동 시작 등록 완료",
                                    "이제 노트북을 켤 때마다 자동으로 실행돼요! 🌙")
            except Exception as e:
                messagebox.showerror("오류", str(e))
        self._refresh_autostart_label()

    def _save(self):
        try:
            h = int(self.hour_var.get())
            m = int(self.minute_var.get())
            assert 0 <= h <= 23 and 0 <= m <= 59
        except Exception:
            messagebox.showerror("오류", "올바른 시간을 입력해주세요.")
            return
        self.cfg["sleep_hour"] = h
        self.cfg["sleep_minute"] = m
        save_config(self.cfg)
        self.status_var.set(f"✅ {h:02d}:{m:02d} 으로 설정됨")

    def _preview(self):
        self.root.withdraw()
        overlay = SleepOverlay()
        overlay.run()
        self.root.deiconify()

    def _start_monitor(self):
        self._monitor_running = True
        t = threading.Thread(target=self._monitor_loop, daemon=True)
        t.start()

    def _monitor_loop(self):
        triggered_today = None
        while self._monitor_running:
            now = datetime.datetime.now()
            cfg = load_config()
            target_h = cfg["sleep_hour"]
            target_m = cfg["sleep_minute"]
            today = now.date()

            remaining = (target_h * 60 + target_m) - (now.hour * 60 + now.minute)
            if remaining < 0:
                remaining += 24 * 60

            if remaining == 0:
                status = f"🔔 취침 시간입니다! ({target_h:02d}:{target_m:02d})"
            elif remaining <= 30:
                status = f"⏰ {target_h:02d}:{target_m:02d} 취침 — {remaining}분 남음"
            else:
                status = f"🌙 {target_h:02d}:{target_m:02d} 에 알림 예정"

            self.root.after(0, lambda s=status: self.status_var.set(s))

            if (now.hour == target_h and now.minute == target_m
                    and triggered_today != today):
                triggered_today = today
                self.root.after(0, self._trigger_overlay)

            time.sleep(30)

    def _trigger_overlay(self):
        self.root.withdraw()
        overlay = SleepOverlay()
        overlay.run()
        self.root.deiconify()

    def run(self):
        self.root.mainloop()
        self._monitor_running = False


if __name__ == "__main__":
    app = SettingsWindow()
    app.run()
