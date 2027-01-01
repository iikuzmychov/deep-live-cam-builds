"""Swap faces through the window of a packaged Deep-Live-Cam build and check the result.

Usage: python face_swap_test.py <DeepLiveCam folder> <provider> [--allow-cpu] [--live] [--require-gpu]

Starts the app with its launcher and presses its buttons the way a user would:
  1. "Select a face" and "Select a target", choosing files in the file dialogs
  2. "Many faces", then "Start", choosing where to save the result
  3. with --live: picks the OBS virtual camera (fed with a photo) and presses "Live"
  4. "Exit"

Then checks that every face in the results is recognized as the source person, and
that the models ran on the requested provider. ONNX Runtime silently falls back to
CPU, --allow-cpu accepts that on machines without the hardware.

An enabled provider can still do all the work on the CPU (OpenVINO and CoreML choose the
device themselves). --require-gpu fails unless a graphics card really worked for the app.
GitHub's free machines have no usable GPU, so run that on a PC that has one.

The photo is the group photo bundled with InsightFace.
"""
import argparse
import ast
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import cv2
import insightface
import numpy as np

PROVIDERS = {
    'cuda': 'CUDAExecutionProvider',
    'dml': 'DmlExecutionProvider',
    'openvino': 'OpenVINOExecutionProvider',
    'coreml': 'CoreMLExecutionProvider',
}
# Same person is usually above 0.4, different people are around 0
MIN_SIMILARITY = 0.4
START_TIMEOUT = 300
SWAP_TIMEOUT = 600
MIN_GPU_SECONDS = 0.1  # it is exactly 0 when only the CPU is used
LIVE_TIMEOUT = 300


class TestFailure(Exception):
    pass


def log(message: str) -> None:
    print(f'[test] {message}', flush=True)


def wait_until(what: str, check, timeout: float, app=None):
    """Call check() until it returns something truthy. The app's window does not
    respond while it is loading models, so errors only count once time is up."""
    deadline = time.monotonic() + timeout
    error = None
    while time.monotonic() < deadline:
        if app is not None and app.poll() is not None:
            raise TestFailure(f'the app exited with code {app.returncode} while waiting for {what}')
        try:
            result = check()
            if result:
                return result
        except Exception as e:
            error = e
        time.sleep(0.5)
    raise TestFailure(f'timed out waiting for {what}' + (f' ({error!r})' if error else ''))


class Faces:
    def __init__(self):
        self.analyser = insightface.app.FaceAnalysis(
            name='buffalo_l', allowed_modules=['detection', 'recognition'], providers=['CPUExecutionProvider'])
        self.analyser.prepare(ctx_id=-1, det_size=(640, 640))
        self.photo = cv2.imread(str(Path(insightface.__file__).parent / 'data' / 'images' / 't1.jpg'))
        by_size = sorted(self.analyser.get(self.photo), key=lambda f: f.bbox[2] - f.bbox[0], reverse=True)
        self.source, self.other = by_size[:2]

    def crop(self, face, margin: float) -> np.ndarray:
        x1, y1, x2, y2 = face.bbox.astype(int)
        m = int((x2 - x1) * margin)
        return self.photo[max(0, y1 - m):y2 + m, max(0, x1 - m):x2 + m]

    def similarities(self, image: np.ndarray) -> list:
        faces = self.analyser.get(image)
        return sorted(round(float(np.dot(f.normed_embedding, self.source.normed_embedding)), 2) for f in faces)


class WindowsWindow:
    """Finds controls through UI Automation and clicks them with mouse messages."""

    def __init__(self, exe_name: str):
        self.exe_name = exe_name
        self.window = None

    def find(self):
        import psutil
        from pywinauto import Desktop
        pids = {p.pid for p in psutil.process_iter(['name']) if p.info['name'] == self.exe_name}
        for window in Desktop(backend='uia').windows(title_re='^Deep-Live-Cam.*Edition'):
            if window.process_id() in pids:
                self.window = Desktop(backend='uia').window(handle=window.handle)
                return True
        return False

    def control(self, kind: str, title: str):
        return self.window.child_window(title=title, control_type=kind).wrapper_object()

    @staticmethod
    def click(handle: int, rectangle) -> None:
        """Send a left click to a window without moving the user's cursor."""
        import win32api
        import win32con
        import win32gui
        center = rectangle.mid_point()
        position = win32api.MAKELONG(*win32gui.ScreenToClient(handle, (center.x, center.y)))
        win32gui.PostMessage(handle, win32con.WM_MOUSEMOVE, 0, position)
        time.sleep(0.1)
        win32gui.PostMessage(handle, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, position)
        time.sleep(0.1)
        win32gui.PostMessage(handle, win32con.WM_LBUTTONUP, 0, position)

    def press(self, title: str, kind: str = 'Button') -> None:
        window = self.window.wrapper_object()
        area, target = window.rectangle(), self.control(kind, title).rectangle()
        if target.top < area.top or target.bottom > area.bottom:
            raise TestFailure(f'"{title}" is outside of the window, the screen is too small')
        self.click(window.handle, target)

    def switch_on(self, title: str) -> None:
        if not self.control('CheckBox', title).get_toggle_state():
            self.press(title, 'CheckBox')
        wait_until(f'"{title}" to turn on', lambda: self.control('CheckBox', title).get_toggle_state(), 10)

    def choose_file(self, path: Path, save: bool = False) -> None:
        import win32con
        import win32gui
        from pywinauto import Desktop

        def dialog():
            for d in Desktop(backend='win32').windows(class_name='#32770', visible_only=True):
                if d.process_id() == self.window.process_id():
                    return Desktop(backend='uia').window(handle=d.handle)

        found = wait_until('the file dialog', dialog, 60)
        edit = next(e for e in found.descendants(control_type='Edit') if e.automation_id() in ('1148', '1001'))

        def entered():
            # Typed as keystrokes, the save dialog can ignore text that is set directly.
            # Repeated because it fills in a default name shortly after it opens.
            win32gui.SendMessage(edit.handle, win32con.EM_SETSEL, 0, -1)
            for character in str(path):
                win32gui.SendMessage(edit.handle, win32con.WM_CHAR, ord(character), 0)
            time.sleep(1)
            return edit.iface_value.CurrentValue == str(path)

        wait_until('the path to be entered', entered, 30)
        found.child_window(auto_id='1', control_type='Button').wrapper_object().invoke()
        wait_until('the file dialog to close', lambda: dialog() is None, 60)

    def select_camera(self, name: str) -> bool:
        for box in self.window.descendants(control_type='ComboBox'):
            if box.iface_value.CurrentValue == name:
                return True
            box.expand()
            time.sleep(1)
            item = next((i for i in box.descendants(control_type='ListItem') if i.window_text() == name), None)
            if item is None:
                box.collapse()
                continue
            center = item.rectangle().mid_point()
            self.click(self.popup_at(center), item.rectangle())
            wait_until(f'camera "{name}" to be selected', lambda: box.iface_value.CurrentValue == name, 10)
            return True
        raise TestFailure(f'camera "{name}" is not in the list')

    def popup_at(self, point) -> int:
        """Find the app's open list. Unlike WindowFromPoint this also works when the
        screen is locked or another window covers it."""
        import win32gui
        import win32process
        found = []

        def visit(handle, _):
            left, top, right, bottom = win32gui.GetWindowRect(handle)
            if (handle != self.window.handle and win32gui.IsWindowVisible(handle)
                    and win32process.GetWindowThreadProcessId(handle)[1] == self.window.process_id()
                    and left <= point.x < right and top <= point.y < bottom):
                found.append(handle)

        win32gui.EnumWindows(visit, None)
        if not found:
            raise TestFailure('the camera list did not open')
        return found[0]  # the topmost one

    def capture(self, title: str):
        """Read a window's pixels, even if another window covers it."""
        import ctypes
        import win32gui
        import win32ui
        handle = win32gui.FindWindow(None, title)
        if not handle:
            return None
        left, top, right, bottom = win32gui.GetClientRect(handle)
        window_dc = win32gui.GetWindowDC(handle)
        source = win32ui.CreateDCFromHandle(window_dc)
        memory = source.CreateCompatibleDC()
        bitmap = win32ui.CreateBitmap()
        bitmap.CreateCompatibleBitmap(source, right, bottom)
        memory.SelectObject(bitmap)
        ctypes.windll.user32.PrintWindow(handle, memory.GetSafeHdc(), 3)  # client area, full content
        pixels = np.frombuffer(bitmap.GetBitmapBits(True), np.uint8).reshape(bottom, right, 4)
        win32gui.DeleteObject(bitmap.GetHandle())
        memory.DeleteDC()
        source.DeleteDC()
        win32gui.ReleaseDC(handle, window_dc)
        return pixels[:, :, :3].copy()


class MacWindow:
    """Presses buttons through System Events (needs the Accessibility permission)."""

    WINDOW = '(first window whose name starts with "Deep-Live-Cam")'
    GROUPS = {
        'Select a face': 'group "Source Face" of',
        'Select a target': 'group "Target Face" of',
        'Many faces': 'group "Face Swapper" of',
        'Start': 'group "Video Swapping" of',
        'Exit': 'static text 1 of',
    }

    def __init__(self, exe_name: str):
        self.exe_name = exe_name

    def command(self, body: str) -> list:
        return ['osascript', '-e', f'tell application "System Events" to tell process "{self.exe_name}"\n{body}\nend tell']

    def script(self, body: str) -> str:
        result = subprocess.run(self.command(body), capture_output=True, text=True, timeout=120)
        if result.returncode:
            raise RuntimeError(result.stderr.strip())
        return result.stdout.strip()

    def element(self, kind: str, title: str) -> str:
        return f'{kind} "{title}" of {self.GROUPS.get(title, "")} {self.WINDOW}'

    def find(self):
        return 'Deep-Live-Cam' in self.script('get name of windows')

    def press(self, title: str) -> None:
        button = self.element('button', title)
        self.script(f'get name of {button}')
        # Not waiting, the click does not return while the file dialog it opened is showing
        subprocess.Popen(self.command(f'click {button}'), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def switch_on(self, title: str) -> None:
        box = self.element('checkbox', title)
        self.script(f'if value of {box} is 0 then click {box}')
        wait_until(f'"{title}" to turn on', lambda: self.script(f'get value of {box}') == '1', 10)

    def choose_file(self, path: Path, save: bool = False) -> None:
        """Use the "Go to folder" shortcut, which works in every macOS file dialog."""
        time.sleep(3)
        self.script('set frontmost to true')
        self.script('keystroke "g" using {command down, shift down}')
        time.sleep(2)
        # The save dialog already suggests the file name, it only needs the folder
        self.script(f'keystroke "{path.parent if save else path}"')
        time.sleep(2)
        self.script('key code 36')
        time.sleep(3)
        self.script('key code 36')
        time.sleep(3)


class GpuMeter:
    """Reads how long each graphics card has worked for the app (Windows only), from the
    same counters as Task Manager. A provider being enabled does not prove that.
    On Nvidia cards these counters sometimes stand still or go below zero, see NvidiaMeter."""

    def __init__(self, exe_name: str):
        import win32pdh
        self.exe_name = exe_name
        self.names = self.adapters()
        self.query = win32pdh.OpenQuery()
        self.counter = win32pdh.AddEnglishCounter(self.query, r'\GPU Engine(*)\Running Time')

    @staticmethod
    def adapters() -> dict:
        """Map adapter LUIDs to names through DXGI."""
        import ctypes
        import uuid
        from ctypes import wintypes

        class Description(ctypes.Structure):
            _fields_ = [('name', wintypes.WCHAR * 128), ('ids', wintypes.UINT * 4), ('memory', ctypes.c_size_t * 3),
                        ('luid_low', wintypes.DWORD), ('luid_high', wintypes.LONG), ('flags', wintypes.UINT)]

        def method(this, index, *types):
            table = ctypes.cast(this, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
            return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)(table[index])

        iid = (ctypes.c_ubyte * 16)(*uuid.UUID('770aae78-f26f-4dba-a829-253c83d1b387').bytes_le)
        factory, names = ctypes.c_void_p(), {}
        if ctypes.windll.dxgi.CreateDXGIFactory1(iid, ctypes.byref(factory)):
            return names
        while True:
            adapter, description = ctypes.c_void_p(), Description()
            if method(factory, 12, wintypes.UINT, ctypes.c_void_p)(factory, len(names), ctypes.byref(adapter)):
                return names
            method(adapter, 10, ctypes.c_void_p)(adapter, ctypes.byref(description))
            names[description.luid_high, description.luid_low] = description.name
            method(adapter, 2)(adapter)

    def seconds(self) -> dict:
        import psutil
        import win32pdh
        pids = {str(p.pid) for p in psutil.process_iter(['name']) if p.info['name'] == self.exe_name}
        win32pdh.CollectQueryData(self.query)
        total = {}
        for instance, value in win32pdh.GetFormattedCounterArray(self.counter, win32pdh.PDH_FMT_LARGE).items():
            match = re.match(r'pid_(\d+)_luid_0x([0-9A-Fa-f]+)_0x([0-9A-Fa-f]+)_', instance)
            if match and match[1] in pids:
                name = self.names.get((int(match[2], 16), int(match[3], 16)), 'unknown GPU')
                total[name] = total.get(name, 0) + value / 1e7
        return {name: round(seconds, 2) for name, seconds in total.items()}


def gpu_meter(provider: str, exe_name: str):
    if provider in ('cuda', 'dml'):  # openvino never uses an Nvidia card
        try:
            return NvidiaMeter(exe_name)
        except (OSError, RuntimeError):
            pass  # no Nvidia card
    return GpuMeter(exe_name)


class NvidiaMeter:
    """Reads how long the Nvidia card has worked for the app, from Nvidia's driver."""

    def __init__(self, exe_name: str):
        import ctypes

        class Sample(ctypes.Structure):
            _fields_ = [('pid', ctypes.c_uint), ('time', ctypes.c_ulonglong), ('load', ctypes.c_uint),
                        ('memory', ctypes.c_uint), ('encoder', ctypes.c_uint), ('decoder', ctypes.c_uint)]

        self.ctypes, self.Sample, self.exe_name = ctypes, Sample, exe_name
        self.nvml = ctypes.WinDLL('nvml.dll')
        self.card = ctypes.c_void_p()
        name = ctypes.create_string_buffer(96)
        if (self.nvml.nvmlInit_v2() or self.nvml.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(self.card))
                or self.nvml.nvmlDeviceGetName(self.card, name, 96)):
            raise RuntimeError('the Nvidia driver does not answer')
        self.name = name.value.decode()
        self.total, self.last = 0.0, 0
        self.read(count=False)  # skip what happened before the test
        # The driver remembers only the last seconds
        threading.Thread(target=self.watch, daemon=True).start()

    def watch(self) -> None:
        while True:
            self.read()
            time.sleep(0.5)

    def read(self, count: bool = True) -> None:
        import psutil
        since, size = self.ctypes.c_ulonglong(self.last), self.ctypes.c_uint(0)
        self.nvml.nvmlDeviceGetProcessUtilization(self.card, None, self.ctypes.byref(size), since)
        samples = (self.Sample * max(size.value, 1))()
        if self.nvml.nvmlDeviceGetProcessUtilization(self.card, samples, self.ctypes.byref(size), since):
            return  # nothing has used the card since then
        samples = samples[:size.value]
        pids = {p.pid for p in psutil.process_iter(['name']) if p.info['name'] == self.exe_name}
        for sample in samples:
            if count and self.last and sample.pid in pids:
                # After a pause in the samples the load is known only for the last moment
                self.total += sample.load / 100 * min(max(sample.time - self.last, 0) / 1e6, 1)
        self.last = max([self.last, *(s.time for s in samples)])

    def seconds(self) -> dict:
        return {self.name: round(self.total, 2)}


def start_app(folder: Path, provider: str, allow_cpu: bool, log_file) -> subprocess.Popen:
    env = os.environ.copy()
    if sys.platform == 'darwin':
        command = ['bash', str(folder / 'DeepLiveCam.command')]
    elif provider == 'cuda' and allow_cpu:
        # The launcher refuses to start without CUDA installed
        env['PATH'] = f'{folder};{env["PATH"]}'
        command = [str(folder / 'DeepLiveCam.exe'), '--execution-provider', 'cuda']
    else:
        # Same launcher, but the app shares our console so that its output can be read
        launcher = folder / 'DeepLiveCam.test.bat'
        launcher.write_text((folder / 'DeepLiveCam.bat').read_text().replace('start ""', 'start "" /b /wait'))
        command = ['cmd', '/c', str(launcher)]
    log(f'Starting {command[-1] if len(command) < 3 else command[0]}')
    return subprocess.Popen(command, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                            stdout=log_file, stderr=subprocess.STDOUT)


def swap_photo(ui, app, faces: Faces, source: Path, work: Path) -> None:
    target, output = work / 'target.png', work / 'output.png'
    cv2.imwrite(str(target), faces.photo)
    ui.press('Select a target')
    ui.choose_file(target)
    ui.switch_on('Many faces')
    log('Pressing Start')
    ui.press('Start')
    ui.choose_file(output, save=True)
    before, after = faces.similarities(faces.photo), []

    def swapped():
        # The app first copies the photo to the output file and then replaces it. Only the
        # file is watched, macOS loses track of a window that is asked while it is busy.
        result = cv2.imread(str(output)) if output.exists() else None
        if result is None:
            return False
        after[:] = faces.similarities(result)
        return len(after) == len(before) and min(after) >= MIN_SIMILARITY

    try:
        wait_until('every face in the photo to be swapped', swapped, SWAP_TIMEOUT, app)
    finally:
        log(f'Photo: similarity to the source person before {before}, after {after}')
    time.sleep(5)


def swap_live(ui, app, faces: Faces, work: Path) -> None:
    import pyvirtualcam
    crop = faces.crop(faces.other, 1.0)
    scale = min(640 / crop.shape[1], 480 / crop.shape[0])
    crop = cv2.resize(crop, None, fx=scale, fy=scale)
    frame = np.zeros((480, 640, 3), np.uint8)
    y, x = (480 - crop.shape[0]) // 2, (640 - crop.shape[1]) // 2
    frame[y:y + crop.shape[0], x:x + crop.shape[1]] = crop
    stop = threading.Event()

    with pyvirtualcam.Camera(640, 480, 20, fmt=pyvirtualcam.PixelFormat.BGR, backend='obs') as camera:
        def feed():
            while not stop.is_set():
                camera.send(frame)
                camera.sleep_until_next_frame()

        thread = threading.Thread(target=feed, daemon=True)
        thread.start()
        try:
            ui.press('⟳')
            # Looking for cameras can take a while
            wait_until('the camera to be selected', lambda: ui.select_camera('OBS Virtual Camera'), 60, app)
            log('Pressing Live')
            ui.press('Live')
            seen = []

            def swapped():
                image = ui.capture('Live Preview')
                if image is None:
                    return False
                cv2.imwrite(str(work / 'live.png'), image)
                seen[:] = faces.similarities(image)
                return seen and min(seen) >= MIN_SIMILARITY

            before = faces.similarities(frame)
            try:
                wait_until('a swapped face in the live window', swapped, LIVE_TIMEOUT, app)
            finally:
                log(f'Live: similarity to the source person before {before}, after {seen}')
            time.sleep(10)  # keep running for a while, so that the load can be measured
        finally:
            stop.set()
            thread.join(5)


def check_provider(app_log: str, expected: str) -> None:
    applied = [ast.literal_eval(p) for p in re.findall(r'Applied providers: (\[.*?\])', app_log)]
    if not applied:
        raise TestFailure('no models were loaded')
    wrong = [p for p in applied if p[0] != expected]
    if wrong:
        raise TestFailure(f'{len(wrong)} of {len(applied)} models did not run on {expected}, got {wrong[0]}')
    log(f'All {len(applied)} models ran on {expected}')


def check_errors(app_log: str) -> None:
    if 'Traceback (most recent call last)' in app_log:
        raise TestFailure('the app logged a Python error, see its output above')


def take_screenshot(path: Path) -> None:
    if sys.platform == 'darwin':
        subprocess.run(['screencapture', '-x', str(path)])
    else:
        from PIL import ImageGrab
        ImageGrab.grab().save(path)


def kill(app) -> None:
    if sys.platform == 'win32':
        subprocess.run(['taskkill', '/f', '/t', '/pid', str(app.pid)], capture_output=True)
    app.kill()
    app.wait()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('folder', type=Path)
    parser.add_argument('provider', choices=PROVIDERS)
    parser.add_argument('--allow-cpu', action='store_true')
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--require-gpu', action='store_true')
    parser.add_argument('--work-dir', type=Path)
    args = parser.parse_args()
    if args.require_gpu and not args.live:
        parser.error('--require-gpu needs --live, a single photo is too short to measure the work')

    work = (args.work_dir or Path(tempfile.mkdtemp())).resolve()
    work.mkdir(parents=True, exist_ok=True)
    for old in work.glob('*.png'):
        old.unlink()
    faces = Faces()
    source = work / 'source.png'
    cv2.imwrite(str(source), faces.crop(faces.source, 0.5))

    meter = None
    if sys.platform == 'win32':
        try:
            meter = gpu_meter(args.provider, 'DeepLiveCam.exe')
        except Exception as e:
            log(f'Cannot measure GPU work: {e}')
    if args.require_gpu and meter is None:
        raise TestFailure('GPU work can only be measured on Windows with a graphics card')
    gpu_used = {}
    ui = MacWindow('DeepLiveCam') if sys.platform == 'darwin' else WindowsWindow('DeepLiveCam.exe')
    app_log = work / 'app.log'
    with open(app_log, 'wb') as log_file:
        app = start_app(args.folder.resolve(), args.provider, args.allow_cpu, log_file)
        try:
            wait_until('the app window', ui.find, START_TIMEOUT, app)
            log('Window is open')
            time.sleep(2)
            ui.press('Select a face')
            ui.choose_file(source)
            swap_photo(ui, app, faces, source, work)
            if args.live:
                swap_live(ui, app, faces, work)
            gpu_used = meter.seconds() if meter else {}
            log(f'Seconds of GPU work: {gpu_used}')
            ui.press('Exit')
            try:
                app.wait(60)
            except subprocess.TimeoutExpired:
                raise TestFailure('the app did not close after pressing Exit')
            log(f'App closed with code {app.returncode}')
        except Exception:
            if os.environ.get('CI'):
                take_screenshot(work / 'failure.png')
            elif sys.platform == 'win32' and ui.window:
                # Only the app, the rest of a person's screen is private
                image = ui.capture(ui.window.window_text())
                if image is not None:
                    cv2.imwrite(str(work / 'window.png'), image)
            try:
                ui.press('Exit')  # the app writes out its log only when it closes by itself
                app.wait(30)
            except Exception:
                pass
            raise
        finally:
            if app.poll() is None:
                kill(app)
            log_file.flush()
            print(app_log.read_text('utf-8', 'replace'), flush=True)

    check_errors(app_log.read_text('utf-8', 'replace'))
    if args.require_gpu and min(gpu_used.values(), default=0) < 0:
        raise TestFailure('Windows reported an impossible amount of GPU work, this says nothing about the build')
    if args.require_gpu and max(gpu_used.values(), default=0) < MIN_GPU_SECONDS:
        raise TestFailure('the graphics card did not do the work')
    if args.allow_cpu and not args.require_gpu:
        log('Not checking the provider, this machine may not have the hardware')
    else:
        check_provider(app_log.read_text('utf-8', 'replace'), PROVIDERS[args.provider])
    log('PASSED')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    try:
        main()
    except TestFailure as failure:
        log(f'FAILED: {failure}')
        sys.exit(1)
