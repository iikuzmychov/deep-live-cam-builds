"""Checks that the installed ONNX Runtime can use the GPU provider of a build.

ONNX Runtime silently falls back to the CPU when a provider can't load, so a
broken build would still start.

Run in the folder with Deep-Live-Cam's code:
    python verify_provider.py cuda|openvino|coreml
"""
import os
import pathlib
import sys

import onnxruntime as ort


def verify_cuda_version():
    # GitHub's machines have no NVIDIA GPU, so only check which CUDA the provider needs
    dll = pathlib.Path(ort.__file__).parent / 'capi' / 'onnxruntime_providers_cuda.dll'
    if b'cublas64_13.dll' not in dll.read_bytes():
        raise SystemExit(f'onnxruntime-gpu {ort.__version__} is not built for CUDA 13, update the launcher and the docs')
    print(f'onnxruntime-gpu {ort.__version__} is built for CUDA 13')


def verify_provider_runs(name, provider):
    import numpy as np
    from onnx import TensorProto, helper

    tensor = lambda n: helper.make_tensor_value_info(n, TensorProto.FLOAT, [1, 4])
    graph = helper.make_graph([helper.make_node('Add', ['x', 'x'], ['y'])], 'g', [tensor('x')], [tensor('y')])
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid('', 17)], ir_version=8)
    session = ort.InferenceSession(model.SerializeToString(), providers=[provider])
    if session.get_providers()[0] != name:
        raise SystemExit(f'{name} did not load, got {session.get_providers()}')
    result = session.run(None, {'x': np.ones((1, 4), np.float32)})[0]
    if not (result == 2).all():
        raise SystemExit(f'{name} returned a wrong result: {result}')
    print(f'{name} works (onnxruntime {ort.__version__})')


variant = sys.argv[1]
if variant == 'cuda':
    verify_cuda_version()
elif variant == 'openvino':
    from onnxruntime.tools.add_openvino_win_libs import add_openvino_libs_to_path
    add_openvino_libs_to_path()
    # Use the same settings as the app
    sys.path.insert(0, os.getcwd())
    from modules import platform_info
    name = 'OpenVINOExecutionProvider'
    verify_provider_runs(name, getattr(platform_info, 'OPENVINO_PROVIDER_CONFIG', name))
elif variant == 'coreml':
    verify_provider_runs('CoreMLExecutionProvider', 'CoreMLExecutionProvider')
else:
    raise SystemExit(f'Unknown build: {variant}')
