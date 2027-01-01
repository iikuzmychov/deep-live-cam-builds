[![Build Deep-Live-Cam](https://github.com/iikuzmychov/deep-live-cam-builds/actions/workflows/build.yml/badge.svg)](https://github.com/iikuzmychov/deep-live-cam-builds/actions/workflows/build.yml)
[![GitHub Downloads (all assets, all releases)](https://img.shields.io/github/downloads/iikuzmychov/deep-live-cam-builds/total)](https://github.com/iikuzmychov/deep-live-cam-builds/releases/latest)

> This is an **unofficial** community project. Not affiliated with the Deep-Live-Cam developers.

> **Disclaimer:** This software can swap faces in real time. If using a real person's face, get their consent and label any output as a deepfake when sharing. You are responsible for how you use it. See the [upstream disclaimer](https://github.com/hacksider/Deep-Live-Cam#disclaimer) for full terms.

# Deep-Live-Cam Builds

Portable builds of [Deep-Live-Cam](https://github.com/hacksider/Deep-Live-Cam) — real-time face swap and video deepfake tool.

**No Python, no pip, no setup.**  Download, extract, run.

![Demo](img/demo.gif)

## Download

| OS | Your GPU | Download | You also need |
|----|----------|----------|---------------|
| Windows | Any | [**directml**](../../releases/latest/download/DeepLiveCam-windows-directml.zip) | Nothing |
| Windows | NVIDIA GTX 16, RTX 20+ | [**cuda**](../../releases/latest/download/DeepLiveCam-windows-cuda.zip) | [Driver 580+](https://www.nvidia.com/en-us/drivers/), [CUDA 13.2](https://developer.nvidia.com/cuda-13-2-0-download-archive), [cuDNN 9 for CUDA 13](https://developer.nvidia.com/cudnn-downloads) |
| Windows | Intel | [**openvino**](../../releases/latest/download/DeepLiveCam-windows-openvino.zip) | [Up-to-date driver](https://www.intel.com/content/www/us/en/support/detect.html) |
| macOS 14+ | Apple Silicon | [**coreml**](../../releases/latest/download/DeepLiveCam-macos-coreml.zip) | Nothing |

> [!TIP]
> Not sure which one? On Windows, take **directml**. If the app is slow, update your GPU driver.

> [!IMPORTANT]
> **Don't trust our binaries?** [Fork this repo](../../fork) and run the workflow yourself!

## Usage

### Windows

1. Extract the zip
2. Run `DeepLiveCam.bat`
3. [Turn on Live](#turn-on-live)


### macOS

1. Extract the zip
2. Double-click `DeepLiveCam.command` — macOS will block it the first time. Go to **System Settings → Privacy & Security**, scroll down and click **Open Anyway**
3. [Turn on Live](#turn-on-live)
4. The first time you click **Live**, macOS will ask for camera access. Approve it, then click **Live** again.
5. The first launch on macOS can take around 2 minutes. This is expected; later launches should be much faster.

## Turn on Live

<img src="img/live.png" width="420" alt="The app window with three steps marked: 1. Select a face, 2. the camera list, 3. the Live button at the bottom">

1. Click **Select a face** and pick a photo of the face you want to use
2. Choose your camera. If it's not in the list, click **⟳** next to it
3. Click the green **Live** button at the very bottom. You may need to scroll down

The **Live Preview** window opens with the swapped face. To stop, close that window.

> [!NOTE]
> You don't need to select a target. The other green button, **Start**, is only for photos and videos.
>
> The first time, the app downloads about 340 MB of face models, so it needs internet and may look frozen for a few minutes.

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
