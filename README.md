[![Build Deep-Live-Cam](https://github.com/iikuzmychov/deep-live-cam-builds/actions/workflows/build.yml/badge.svg)](https://github.com/iikuzmychov/deep-live-cam-builds/actions/workflows/build.yml)
[![GitHub Downloads (all assets, all releases)](https://img.shields.io/github/downloads/iikuzmychov/deep-live-cam-builds/total)](https://github.com/iikuzmychov/deep-live-cam-builds/releases/latest)

> This is an **unofficial** community project. Not affiliated with the Deep-Live-Cam developers.

> **Disclaimer:** This software can swap faces in real time. If using a real person's face, get their consent and label any output as a deepfake when sharing. You are responsible for how you use it. See the [upstream disclaimer](https://github.com/hacksider/Deep-Live-Cam#disclaimer) for full terms.

# Deep-Live-Cam Builds

Portable builds of [Deep-Live-Cam](https://github.com/hacksider/Deep-Live-Cam) — real-time face swap and video deepfake tool.

**No Python, no pip, no setup.**  Download, extract, run.

![Demo](img/demo.gif)

## Download

Go to [Releases](../../releases/latest) and grab the right build for your setup:

| Platform | Build | GPU | Dependencies | Recommended for |
|----------|-------|-----|--------------|-----------------|
| Windows | **directml** | Any | None | Most Windows users |
| Windows | **cuda** | NVIDIA (GTX 16 / RTX 20 or newer) | [CUDA 13.2](https://developer.nvidia.com/cuda-13-2-0-download-archive) + [cuDNN 9 for CUDA 13](https://developer.nvidia.com/cudnn-downloads) | Best performance on modern NVIDIA GPU |
| Windows | **openvino** | Intel | None | Best performance on modern Intel GPU |
| macOS 14+ | **coreml** | Apple Silicon | None | macOS users |

> **cuda** needs an [NVIDIA driver](https://www.nvidia.com/en-us/drivers/) version 580 or newer. CUDA 12 is not supported. On an older NVIDIA GPU, use **directml**.

> **openvino** needs an up-to-date [Intel graphics driver](https://www.intel.com/content/www/us/en/support/detect.html).

> **Slow?** With an outdated driver the app doesn't show an error, it just runs on the CPU. Update your GPU driver first.

> **Don't trust our binaries?** Fork this repo and run the workflow yourself!

If your GPU isn't supported or unavailable, the app automatically falls back to CPU. CPU mode is **much slower** but works on any machine.

## Usage

### Windows

1. Extract the zip
2. Run `DeepLiveCam.bat`
3. Select a source face and click Live


### macOS

1. Extract the zip
2. Double-click `DeepLiveCam.command` — macOS will block it the first time. Go to **System Settings → Privacy & Security**, scroll down and click **Open Anyway**
3. Select a source face and click Live
4. The first time you click **Live**, macOS will ask for camera access. Approve it, then click **Live** again.
5. The first launch on macOS can take around 2 minutes. This is expected; later launches should be much faster.

## Virtual camera (OBS)

To use Deep-Live-Cam in Google Meet, Discord, Zoom, or any other video call app, you need a virtual camera. [OBS Studio](https://obsproject.com/) (free) makes this easy:

1. Open OBS
2. Under Sources, click **+** > **Window Capture** > select the Deep-Live-Cam preview window
3. Click **Start Virtual Camera**
4. In your video call app, choose **OBS Virtual Camera** as the camera

> **Tip:** In OBS, go to Settings > Audio and set all Mic/Auxiliary Audio devices to **Disabled** — otherwise OBS may interfere with your Bluetooth audio quality.

## How builds work

A [GitHub Actions workflow](.github/workflows/build.yml) checks [upstream](https://github.com/hacksider/Deep-Live-Cam) daily at 6 AM UTC for new commits. If anything changed, it builds all variants and creates a new draft release.

Every build is then [tested](.github/workflows/test.yml) automatically: a script opens the app, clicks through a face swap and checks that the faces in the result really changed. GitHub's free machines have no usable GPU, so these tests run on the CPU.
