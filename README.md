# Golf Sim Vision

<img src="assets/icon.png" width="96" align="right" alt="">

Golf Sim Vision draws live guides on the floor of a golf simulator. An overhead camera watches the mat and a floor projector shows where to put the ball, your putting line, and your shot numbers after each swing. When the launch monitor moves, or you turn it around for a left-handed player, the graphics follow it.

It runs on your own Windows PC, is free, and needs no account.

![The Play screen during setup](docs/images/setup.png)

## What you need

| Item | Notes |
| --- | --- |
| Windows 10 or 11, 64-bit | No other software to install |
| Overhead USB camera | Above the mat, looking straight down. 1280 × 720 or better |
| Floor projector | 1920 × 1080, connected as an extended display |
| Launch monitor beside the mat | Built and used with a Spectrum Element. The camera follows other box-shaped monitors in tests with simulated pictures |
| SGT | Supplies ball detection and shot numbers. Optional: without it you get camera-only guides |
| Pureplay | Optional. Adds shot, club and course details |

## Install

1. Open the [Releases page](https://github.com/arehs9/golf-sim-vision/releases) and download `Golf-Sim-Vision-…-Setup.exe`.
2. Run it and choose **Install**. It installs for your Windows account only and does not ask for administrator rights.
3. Answer the first-run questions, then follow the seven setup steps on the Play screen.

The app is not code-signed, so Windows may show "Windows protected your PC". Check that you downloaded it from this project's Releases page, then choose **More info > Run anyway**. `SHA256SUMS.txt` lets you check the download.

**Read the [setup and user guide](docs/GUIDE.md)** for the room layout, each step in detail, daily use and troubleshooting.

## Works with Pureplay

Golf Sim Vision works with Pureplay through its accessory API. It is optional and off until you turn it on, and Vision only reads from Pureplay. This is an independent project. It is not made, approved or endorsed by Pureplay, SGT, Spectrum or any launch monitor maker.

## More

- [Setup and user guide](docs/GUIDE.md)
- [Privacy: what Vision reads and keeps](PRIVACY.md)
- [Advanced reference: OBS, replay, local API, building from source](docs/ADVANCED.md)
- [Changes](CHANGELOG.md)
- [Third-party software](THIRD-PARTY-NOTICES.md)

## License

Golf Sim Vision is free to use, change and share under the [MIT License](LICENSE). Bundled software keeps its own licenses. Pureplay's accessory API has separate terms: free apps are allowed, but a paid app needs Pureplay's written permission.
