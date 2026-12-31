"""Swap faces through the window of a packaged Deep-Live-Cam build and check the result.

Usage: python face_swap_test.py <DeepLiveCam folder> <provider> [--allow-cpu] [--live]

Starts the app with its launcher and presses its buttons the way a user would:
  1. "Select a face" and "Select a target", choosing files in the file dialogs
  2. "Many faces", then "Start", choosing where to save the result
  3. with --live: picks the OBS virtual camera (fed with a photo) and presses "Live"
  4. "Exit"

Then checks that every face in the results is recognized as the source person, and
that the models ran on the requested provider. ONNX Runtime silently falls back to
CPU, --allow-cpu accepts that on machines without the hardware.

The photo is the group photo bundled with InsightFace.
"""
import argparse
import ast
import os
import re
import subprocess
import sys
import tempfile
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
SWAP_TIMEOUT = 900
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

    def text(self) -> str:
        return ' | '.join(t for t in self.window.child_window(control_type='StatusBar').wrapper_object().texts() if t)

    def select_camera(self, name: str) -> None:
        import win32gui
        import win32process
        for box in self.window.descendants(control_type='ComboBox'):
            if box.iface_value.CurrentValue == name:
                return
            box.expand()
            time.sleep(1)
            item = next((i for i in box.descendants(control_type='ListItem') if i.window_text() == name), None)
            if item is None:
                box.collapse()
                continue
            center = item.rectangle().mid_point()
            popup = win32gui.WindowFromPoint((center.x, center.y))
            if win32process.GetWindowThreadProcessId(popup)[1] != self.window.process_id():
                raise TestFailure('the camera list is covered by another window')
            self.click(popup, item.rectangle())
            wait_until(f'camera "{name}" to be selected', lambda: box.iface_value.CurrentValue == name, 10)
            return
        raise TestFailure(f'camera "{name}" is not in the list')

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

    def text(self) -> str:
        return self.script(f'get value of static texts of {self.WINDOW}')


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
    status = wait_until('the swap to finish', lambda: (t := ui.text()) and 'Processing to image' in t and t,
                        SWAP_TIMEOUT, app)
    log(f'App status: {status}')
    result = cv2.imread(str(output))
    if result is None:
        raise TestFailure('the app did not write an output image')
    before, after = faces.similarities(faces.photo), faces.similarities(result)
    log(f'Photo: similarity to the source person before {before}, after {after}')
    if len(after) != len(before) or min(after) < MIN_SIMILARITY:
        raise TestFailure('not every face in the photo was swapped')


def swap_live(ui, app, faces: Faces, work: Path) -> None:
    import threading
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
            time.sleep(3)
            ui.select_camera('OBS Virtual Camera')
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
    parser.add_argument('--work-dir', type=Path)
    args = parser.parse_args()

    work = (args.work_dir or Path(tempfile.mkdtemp())).resolve()
    work.mkdir(parents=True, exist_ok=True)
    for old in work.glob('*.png'):
        old.unlink()
    faces = Faces()
    source = work / 'source.png'
    cv2.imwrite(str(source), faces.crop(faces.source, 0.5))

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
            ui.press('Exit')
            try:
                app.wait(60)
            except subprocess.TimeoutExpired:
                raise TestFailure('the app did not close after pressing Exit')
            log(f'App closed with code {app.returncode}')
        except Exception:
            if os.environ.get('CI'):
                take_screenshot(work / 'failure.png')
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
    if args.allow_cpu:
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
