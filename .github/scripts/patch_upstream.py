"""Changes Deep-Live-Cam's code so that it works as a packaged app.

Run in the folder with Deep-Live-Cam's code:
    python patch_upstream.py <repository> <commit>
"""
import pathlib
import sys


def replace(path, old, new):
    file = pathlib.Path(path)
    text = file.read_text(encoding='utf-8')
    if old not in text:
        print(f'::warning::The patch for {path} no longer matches upstream: {old.strip()}')
    file.write_text(text.replace(old, new), encoding='utf-8')


repository, commit = sys.argv[1:]

# quit() does not exist in a packaged app
replace('modules/core.py', ' quit()', ' sys.exit()')

# OpenVINO rejects the whole provider if a listed device (e.g. NPU) is missing,
# plain AUTO picks from the devices that exist
replace('modules/platform_info.py', 'AUTO:GPU,NPU,CPU', 'AUTO')

# Show in the console what the app was built from
run = pathlib.Path('run.py')
run.write_text(f'print("Build commit: {commit} ({repository})")\n' + run.read_text(encoding='utf-8'), encoding='utf-8')
