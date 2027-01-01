# -*- mode: python ; coding: utf-8 -*-
import os
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

datas = [
    ('models', 'models'),
    ('modules/ui.json', 'modules'),
    ('locales', 'locales'),
    ('tkinter_fix.py', '.'),
]
datas += collect_data_files('customtkinter')
datas += collect_data_files('onnxruntime')
datas += collect_data_files('insightface')
if sys.platform != 'darwin':
    datas += collect_data_files('tensorflow')
datas += collect_data_files('opennsfw2')

binaries = collect_dynamic_libs('onnxruntime')
binaries += collect_dynamic_libs('cv2')
if os.environ['VARIANT'] == 'openvino':
    # onnxruntime looks for the OpenVINO DLLs in <prefix>/Lib/site-packages/openvino/libs
    binaries += [(src, 'Lib/site-packages/' + dest) for src, dest in collect_dynamic_libs('openvino')]

hiddenimports = [
    'tkinter', 'tkinter_fix', 'customtkinter',
    'PIL', 'PIL.Image', 'cv2', 'numpy',
    'onnx', 'onnxruntime', 'onnxruntime.capi',
    'insightface', 'insightface.app', 'insightface.model_zoo',
    'opennsfw2',
    'cv2_enumerate_cameras', 'psutil',
    'protobuf', 'google.protobuf',
    'scipy', 'sklearn', 'skimage', 'albumentations',
]
if sys.platform != 'darwin':
    hiddenimports += ['tensorflow', 'pygrabber', 'pygrabber.dshow_graph']
hiddenimports += collect_submodules('insightface')
hiddenimports += collect_submodules('onnxruntime')
# collect_submodules doesn't work for local source packages,
# so we discover them by scanning .py files on disk
import glob as _glob
for py_file in _glob.glob('modules/**/*.py', recursive=True):
    mod = py_file.replace('\\', '/').replace('/', '.').removesuffix('.py')
    if mod.endswith('.__init__'):
        mod = mod.removesuffix('.__init__')
    hiddenimports.append(mod)
print("Collected local modules:")
for h in sorted(set(h for h in hiddenimports if h.startswith('modules'))):
    print(f"  {h}")

a = Analysis(
    ['run.py'],
    pathex=['.'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=['tensorflow'] if sys.platform == 'darwin' else [],
    win_no_prefer_redirects=False,
    win_private_assemblies=False, cipher=None, noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=None)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True,
    name='DeepLiveCam', debug=False, bootloader_ignore_signals=False,
    strip=False, upx=False, console=True, icon=None
)
coll = COLLECT(
    exe, a.binaries, a.zipfiles, a.datas,
    strip=False, upx=False, name='DeepLiveCam'
)
