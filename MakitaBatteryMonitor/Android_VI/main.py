"""
Makita Battery Monitor v1.0  —  Android (bản tiếng Việt)
Battery diagnostic monitor for Makita LXT batteries.
Install APK, connect battery monitor via USB OTG cable.
"""

import re
import threading
import time

from kivy.app import App
from kivy.lang import Builder
from kivy.uix.boxlayout import BoxLayout
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.utils import escape_markup

from usb4a import usb as android_usb
from usbserial4a import serial4a

VERSION   = "1.0.0-vi"
BAUDRATE  = 115200
MAX_LINES = 500

# ─────────────────────────────────────────────
#  Colour mapping  (Kivy markup tags)
# ─────────────────────────────────────────────
def _c(col: str, text: str, bold: bool = False) -> str:
    inner = f"[b]{text}[/b]" if bold else text
    return f"[color={col}]{inner}[/color]"

# ─────────────────────────────────────────────
#  Bản dịch tiếng Việt cho các dòng firmware gửi lên.
#  Màu được chọn theo dòng tiếng Anh gốc, rồi mới dịch để hiển thị.
#  Thứ tự quan trọng: cụm dài / cụ thể đặt trước cụm ngắn.
# ─────────────────────────────────────────────
VI_PHRASES = [
    # Khởi động / chế độ
    ("Makita Monitor - Scan / Unlock Mode", "Makita Monitor - Chế độ Quét / Mở khóa"),
    ("Makita OMEGA LOCK Utility - Types 0 / 2 / 3 only", "Công cụ KHÓA OMEGA - chỉ Type 0 / 2 / 3"),
    ("'s' = rescan | auto-detects connect/disconnect", "'s' = quét lại | tự nhận cắm/rút pin"),
    ("Remove bridge to switch to scan/unlock mode.", "Bỏ nối tắt để về chế độ quét/mở khóa."),
    ("Bridge removed. Insert battery to scan.", "Đã bỏ nối tắt. Cắm pin để quét."),
    ("Mode changed -> OMEGA LOCK MODE", "Đổi chế độ -> KHÓA OMEGA"),
    ("Mode changed -> SCAN / UNLOCK MODE", "Đổi chế độ -> QUÉT / MỞ KHÓA"),
    ("Waiting for battery...", "Đang chờ pin..."),
    ("Manual rescan requested.", "Yêu cầu quét lại."),
    # Nhận / rút pin
    ("[Lock] Battery detected - omega locking...", "[Khóa] Đã nhận pin - đang khóa omega..."),
    ("[Lock] Battery removed. Waiting for next...", "[Khóa] Đã rút pin. Chờ pin tiếp theo..."),
    ("Battery detected - starting scan.", "Đã nhận pin - bắt đầu quét."),
    ("Battery removed during scan. Aborting.", "Pin bị rút giữa lúc quét. Dừng."),
    ("Battery removed. Waiting...", "Đã rút pin. Đang chờ..."),
    ("[No response] - waiting", "[Không phản hồi] - đang chờ"),
    ("TIMEOUT (", "HẾT THỜI GIAN ("),
    ("ERROR: Battery not responding after retries. Aborting.",
     "LỖI: Pin không phản hồi sau nhiều lần thử. Dừng."),
    ("Remove battery and try again.", "Rút pin ra rồi thử lại."),
    # Cảnh báo
    ("WARNING: Pre-type-0 HC08 battery detected!", "CẢNH BÁO: Pin đời cũ Pre-type-0 HC08 (hoặc pin nhái)!"),
    ("Freescale MC908JK3E BMS -- no cell protection.", "BMS Freescale MC908JK3E -- không có bảo vệ cell."),
    ("DO NOT charge on any charger.", "KHÔNG sạc trên bất kỳ bộ sạc nào."),
    ("WARNING: ROM ID read failed; using fallback type detection.",
     "CẢNH BÁO: Đọc ROM ID lỗi; dùng cách nhận dạng dự phòng."),
    ("WARNING: voltage read failed; cell data may be missing.",
     "CẢNH BÁO: Đọc điện áp lỗi; có thể thiếu dữ liệu cell."),
    ("WARNING: Cell imbalance ", "CẢNH BÁO: Lệch cell "),
    ("V — check balancing tabs.", "V — kiểm tra dây cân bằng."),
    # Thông tin pin
    ("Battery found  : ", "Pin            : "),
    ("Battery type   : ", "Loại pin       : "),
    ("Detected type  : ", "Type nhận được : "),
    ("Mfg date       : ", "Ngày sản xuất  : "),
    ("Capacity       : ", "Dung lượng     : "),
    ("Cycle count    : ", "Số lần sạc     : "),
    ("Health         : ", "Tình trạng     : "),
    ("Lock status    : ", "Trạng thái khóa: "),
    ("Lock causes    :", "Nguyên nhân khóa:"),
    ("Pack voltage   : ", "Áp tổng        : "),
    ("Cell imbalance : ", "Lệch cell      : "),
    ("Cell failure   : ", "Hỏng cell      : "),
    ("State of charge: ", "Mức pin (SOC)  : "),
    ("Temp (Cells)   : ", "Nhiệt độ cell  : "),
    ("Temp (Mosfet)  : ", "Nhiệt độ MOSFET: "),
    ("Overload #     : ", "Số lần quá tải : "),
    ("Overload %     : ", "% quá tải      : "),
    ("OD #           : ", "Số lần xả sâu  : "),
    ("OD %           : ", "% xả sâu       : "),
    ("Byte 1  origin : ", "Nguồn gốc cell : "),
    ("China/Murata", "Trung Quốc/Murata"),
    ("Old family", "Dòng cũ"),
    ("(no cells reported)", "(không có dữ liệu cell)"),
    ("(unavailable)", "(không có)"),
    ("BAD - Dead (15)", "HỎNG - Chết (15)"),
    ("BAD - Overloaded (1)", "XẤU - Từng quá tải (1)"),
    ("BAD - Warning (5)", "XẤU - Cảnh báo (5)"),
    ("BAD - Unknown (", "XẤU - Không rõ ("),
    ("10 cell BL36xx", "10 cell BL36xx"),
    # Mở khóa
    ("Battery successfully unlocked.", "Mở khóa pin THÀNH CÔNG."),
    ("Battery still locked.", "Pin vẫn còn bị khóa."),
    ("Battery UNLOCKED.", "Pin ĐÃ MỞ KHÓA (UNLOCKED)."),
    ("Battery LOCKED.", "Pin ĐANG BỊ KHÓA (LOCKED)."),
    ("-> UNLOCKED by DA04.", "-> ĐÃ MỞ KHÓA bằng DA04."),
    ("-> UNLOCKED.", "-> ĐÃ MỞ KHÓA."),
    ("-> Still locked. Retrying.", "-> Vẫn bị khóa. Thử lại."),
    ("-> Still locked. Trying frame repair.", "-> Vẫn bị khóa. Thử sửa frame."),
    ("-> Frame repair failed.", "-> Sửa frame thất bại."),
    ("--- Attempt 1: DA04 reset", "--- Lần thử 1: reset DA04"),
    ("--- Attempt ", "--- Lần thử "),
    (": Frame repair", ": Sửa frame"),
    ("Repair frame : ", "Frame sửa    : "),
    ("Unlock not supported for type ", "Không hỗ trợ mở khóa cho type "),
    (". Skipping.", ". Bỏ qua."),
    ("unsupported (5, 6, or unknown).", "không hỗ trợ (5, 6 hoặc không rõ)."),
    ("Arm already issued - power-cycle required.", "Đã gửi lệnh arm - cần rút pin ra cắm lại."),
    ("No response during verify.", "Không phản hồi khi kiểm tra lại."),
    ("Still no presence. Aborting write.", "Vẫn không thấy pin. Hủy ghi."),
    ("No presence entering testmode.", "Không thấy pin khi vào testmode."),
    ("Complete.", "Hoàn tất."),
    # Chế độ khóa
    ("[Lock] Battery already OMEGA LOCKED (nybble 34 != 0).", "[Khóa] Pin đã bị KHÓA OMEGA từ trước (nybble 34 != 0)."),
    ("[Lock] OMEGA LOCKED. Nybble 34 set non-zero.", "[Khóa] ĐÃ KHÓA OMEGA (nybble 34 khác 0)."),
    ("[Lock] Pre-type-0 HC08 - unsupported.", "[Khóa] Pin HC08 đời cũ - không hỗ trợ."),
    ("[Lock] WARNING: ROM ID read failed.", "[Khóa] CẢNH BÁO: Đọc ROM ID lỗi."),
    ("[Lock] ERROR: No valid frame.", "[Khóa] LỖI: Không có frame hợp lệ."),
    ("[Lock] FAILED.", "[Khóa] THẤT BẠI."),
    ("[Lock] No response.", "[Khóa] Không phản hồi."),
    ("[Lock] Attempt ", "[Khóa] Lần thử "),
    ("[Lock] ", "[Khóa] "),
]

VI_REGEX = [
    (re.compile(r"^(\s*)Waiting(\.*)$"), r"\1Đang chờ\2"),
    (re.compile(r"(\S+) bridged -> OMEGA LOCK MODE \(nybble 34\)"),
     r"Đã nối tắt \1 -> CHẾ ĐỘ KHÓA OMEGA (nybble 34)"),
    (re.compile(r"Bridge (\S+) for Omega lock\."), r"Nối tắt \1 để vào chế độ khóa Omega."),
    (re.compile(r"^(\s*Lock status\s*:\s*)UNLOCKED"), r"\1ĐÃ MỞ KHÓA (UNLOCKED)"),
    (re.compile(r"^(\s*Lock status\s*:\s*)LOCKED"), r"\1ĐANG BỊ KHÓA (LOCKED)"),
    (re.compile(r"^(\s*Cell failure\s*:\s*)YES"), r"\1CÓ"),
    (re.compile(r"^(\s*Cell failure\s*:\s*)No\b"), r"\1Không"),
]


def translate(line: str) -> str:
    out = line
    for rx, rep in VI_REGEX:
        out = rx.sub(rep, out)
    for en, vi in VI_PHRASES:
        if en in out:
            out = out.replace(en, vi)
    return out


def colourise(line: str) -> str:
    s = line.strip()
    if not s:
        return ""
    text = escape_markup(translate(line))
    if "UNLOCKED"         in line: return _c("#00e676", text, bold=True)
    if "LOCKED"           in line: return _c("#ff5252", text, bold=True)
    if "ERROR"            in line: return _c("#ffeb3b", text)
    if "WARN"             in line: return _c("#ffeb3b", text)
    if s.startswith("=") or s.startswith("-"):
                                   return _c("#40c4ff", text)
    if "Health"           in line: return _c("#69f0ae", text)
    if "Complete."        in line: return _c("#40c4ff", text, bold=True)
    if "Battery found"    in line: return _c("#69f0ae", text)
    if "Battery detected" in line: return _c("#69f0ae", text)
    if "Battery removed"  in line: return _c("#ff5252", text)
    return _c("#e0e0e0", text)

# ─────────────────────────────────────────────
#  Serial manager  (background thread)
#  UI callbacks dispatched via Clock.schedule_once
# ─────────────────────────────────────────────
class SerialManager:
    def __init__(self, on_line, on_status):
        self._on_line   = on_line
        self._on_status = on_status
        self._port      = None
        self._stop      = threading.Event()

    def start(self):
        self._stop.clear()
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        self._stop.set()
        self._close()

    def send(self, data: bytes):
        try:
            if self._port:
                self._port.write(data)
        except Exception:
            pass

    # ── private helpers ─────────────────────
    def _close(self):
        try:
            if self._port:
                self._port.close()
        except Exception:
            pass
        self._port = None

    def _status(self, msg: str, col: str):
        Clock.schedule_once(lambda dt: self._on_status(msg, col))

    def _emit(self, line: str):
        Clock.schedule_once(lambda dt, l=line: self._on_line(l))

    def _device_present(self) -> bool:
        """Check whether any USB device is still attached."""
        try:
            return len(android_usb.get_usb_device_list()) > 0
        except Exception:
            return False

    def _find_device(self):
        """Block until a USB device appears, updating status each second."""
        attempt = 0
        while not self._stop.is_set():
            devs = android_usb.get_usb_device_list()
            if devs:
                return devs[0]
            attempt += 1
            self._status(
                f"Đang chờ thiết bị USB...  ({attempt}s)", "#ffeb3b"
            )
            time.sleep(1.0)
        return None

    # ── main connection / read loop ──────────
    def _run(self):
        reconnect_count = 0

        while not self._stop.is_set():
            try:
                # ── wait for device ──────────────────
                dev = self._find_device()
                if dev is None:
                    return  # stop() was called

                # ── request USB permission ───────────
                if not android_usb.has_usb_permission(dev):
                    self._status("Đang xin quyền USB...", "#ffeb3b")
                    android_usb.request_usb_permission(dev)
                    time.sleep(2.0)
                    continue

                # ── open port ────────────────────────
                name = dev.getDeviceName()
                self._port = serial4a.get_serial_port(
                    name, BAUDRATE, 8, "N", 1, timeout=1
                )

                label = name.split("/")[-1]
                if reconnect_count == 0:
                    self._status(f"●  Đã kết nối  {label}", "#00e676")
                else:
                    self._status(
                        f"●  Kết nối lại  {label}  (#{reconnect_count})", "#00e676"
                    )

                # Wait for the Arduino to finish its reset/boot sequence.
                # USB enumeration toggles DTR which resets the MCU — without
                # this delay the 's' arrives before the firmware is ready and
                # triggers a redundant second scan.
                time.sleep(2.0)

                try:
                    self._port.reset_input_buffer()
                except AttributeError:
                    pass

                # ── read loop ────────────────────────
                empty_streak = 0
                while not self._stop.is_set():
                    raw = self._port.readline()

                    if raw:
                        empty_streak = 0
                        line = raw.decode("utf-8", errors="replace").rstrip()
                        if line:
                            self._emit(line)
                    else:
                        # readline() returned empty — check device still present
                        empty_streak += 1
                        if empty_streak >= 5 and not self._device_present():
                            raise IOError("USB device no longer present")

            except Exception as e:
                self._status(f"○  {e or 'Mất kết nối'}", "#ff5252")

            finally:
                self._close()

            if self._stop.is_set():
                return

            # ── disconnected — show status and retry ─
            reconnect_count += 1
            self._status(
                f"○  Mất kết nối — đang kết nối lại...  (#{reconnect_count})", "#ff5252"
            )
            time.sleep(2.0)

# ─────────────────────────────────────────────
#  KV layout
# ─────────────────────────────────────────────
KV = """
<RootLayout>:
    orientation: 'vertical'
    spacing: 0

    canvas.before:
        Color:
            rgba: 0.071, 0.071, 0.071, 1
        Rectangle:
            pos: self.pos
            size: self.size

    # Header ─────────────────────────────────
    BoxLayout:
        orientation: 'horizontal'
        size_hint_y: None
        height: dp(52)
        padding: [dp(14), dp(8), dp(8), dp(8)]
        spacing: dp(6)

        canvas.before:
            Color:
                rgba: 0.118, 0.118, 0.118, 1
            Rectangle:
                pos: self.pos
                size: self.size

        Label:
            markup: True
            text: "[b]Kiểm tra pin Makita[/b]"
            font_size: sp(13)
            color: 0.88, 0.88, 0.88, 1
            halign: 'left'
            valign: 'middle'
            size_hint_x: 0.40
            text_size: self.size

        Label:
            id: status_lbl
            markup: True
            text: "[color=#ffeb3b]Đang chờ USB...[/color]"
            font_size: sp(11)
            halign: 'left'
            valign: 'middle'
            size_hint_x: 1
            text_size: self.size

        Button:
            text: 'Quét lại'
            size_hint: None, None
            size: dp(74), dp(36)
            font_size: sp(12)
            color: 0.88, 0.88, 0.88, 1
            background_color: 0.22, 0.22, 0.22, 1
            background_normal: ''
            on_press: app.rescan()

        Button:
            text: 'Xóa'
            size_hint: None, None
            size: dp(56), dp(36)
            font_size: sp(12)
            color: 0.88, 0.88, 0.88, 1
            background_color: 0.18, 0.18, 0.18, 1
            background_normal: ''
            on_press: app.clear_output()

        Button:
            text: 'Thoát'
            size_hint: None, None
            size: dp(58), dp(36)
            font_size: sp(12)
            color: 1, 0.4, 0.4, 1
            background_color: 0.22, 0.10, 0.10, 1
            background_normal: ''
            on_press: app.quit_app()

    # Separator ──────────────────────────────
    Widget:
        size_hint_y: None
        height: dp(1)
        canvas:
            Color:
                rgba: 0.22, 0.22, 0.22, 1
            Rectangle:
                pos: self.pos
                size: self.size

    # Output area ────────────────────────────
    ScrollView:
        id: scroll
        do_scroll_x: False
        bar_width: dp(3)
        bar_color: 0.35, 0.35, 0.35, 1
        bar_inactive_color: 0.15, 0.15, 0.15, 1

        Label:
            id: output_lbl
            markup: True
            font_size: sp(12)
            color: 0.88, 0.88, 0.88, 1
            valign: 'top'
            halign: 'left'
            size_hint_y: None
            padding: [dp(12), dp(10)]
            text_size: self.width - dp(8), None
            size: self.texture_size
"""

Builder.load_string(KV)

# ─────────────────────────────────────────────
#  Root widget
# ─────────────────────────────────────────────
PLACEHOLDER = "[color=#555555]Cắm bộ đọc pin vào điện thoại bằng cáp OTG...[/color]"

class RootLayout(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._lines = []
        Clock.schedule_once(self._init_placeholder, 0.1)

    def _init_placeholder(self, dt):
        self.ids.output_lbl.text = PLACEHOLDER

    def append_line(self, line: str):
        coloured = colourise(line)
        if not coloured:
            return
        ts = time.strftime("%H:%M:%S")
        entry = f"[color=#444444]{ts}[/color]  {coloured}"
        self._lines.append(entry)
        if len(self._lines) > MAX_LINES:
            self._lines = self._lines[-MAX_LINES:]
        self.ids.output_lbl.text = "\n".join(self._lines)
        Clock.schedule_once(
            lambda dt: setattr(self.ids.scroll, "scroll_y", 0), 0.05
        )

    def clear_output(self):
        self._lines = []
        self.ids.output_lbl.text = PLACEHOLDER

    def set_status(self, msg: str, colour: str):
        self.ids.status_lbl.text = f"[color={colour}]{msg}[/color]"

# ─────────────────────────────────────────────
#  App entry point
# ─────────────────────────────────────────────
class MakitaBatteryMonitorApp(App):
    def build(self):
        Window.clearcolor = (0.071, 0.071, 0.071, 1)
        self._root   = RootLayout()
        self._serial = SerialManager(
            on_line=self._root.append_line,
            on_status=self._root.set_status,
        )
        self._serial.start()
        return self._root

    def rescan(self):
        self._serial.send(b"s")

    def clear_output(self):
        self._root.clear_output()

    def quit_app(self):
        self._serial.stop()
        self.stop()

    def on_stop(self):
        self._serial.stop()


if __name__ == "__main__":
    MakitaBatteryMonitorApp().run()