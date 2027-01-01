## Download

| OS | Your GPU | Download | You also need |
|----|----------|----------|---------------|
| Windows | Any | [**directml**](https://github.com/${REPO}/releases/download/${TAG}/DeepLiveCam-windows-directml.zip) | Nothing |
| Windows | NVIDIA GTX 16, RTX 20+ | [**cuda**](https://github.com/${REPO}/releases/download/${TAG}/DeepLiveCam-windows-cuda.zip) | [Driver 580+](https://www.nvidia.com/en-us/drivers/), [CUDA 13.2](https://developer.nvidia.com/cuda-13-2-0-download-archive), [cuDNN 9 for CUDA 13](https://developer.nvidia.com/cudnn-downloads) |
| Windows | Intel | [**openvino**](https://github.com/${REPO}/releases/download/${TAG}/DeepLiveCam-windows-openvino.zip) | [Up-to-date driver](https://www.intel.com/content/www/us/en/support/detect.html) |
| macOS 14+ | Apple Silicon | [**coreml**](https://github.com/${REPO}/releases/download/${TAG}/DeepLiveCam-macos-coreml.zip) | Nothing |

> [!TIP]
> Not sure which one? On Windows, take **directml**. If the app is slow, update your GPU driver.

> [!IMPORTANT]
> **Don't trust our binaries?** [Fork this repo](https://github.com/${REPO}/fork) and run the workflow yourself!

## Usage

### Windows

1. Extract the zip
2. Run `DeepLiveCam.bat`
3. [Turn on Live](https://github.com/${REPO}#turn-on-live)

### macOS

1. Extract the zip
2. Double-click `DeepLiveCam.command`. macOS blocks it the first time: go to **System Settings → Privacy & Security**, scroll down and click **Open Anyway**
3. [Turn on Live](https://github.com/${REPO}#turn-on-live)
4. Allow camera access when macOS asks, then click **Live** again

The first launch on macOS can take around 2 minutes. Later launches are much faster.

---

Built from [${UPSTREAM_REPO}](https://github.com/${UPSTREAM_REPO}) @ [`${SHORT_SHA}`](https://github.com/${UPSTREAM_REPO}/commit/${UPSTREAM_SHA})
