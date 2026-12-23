# Advanced reference

Most people never need this page. Start with the [guide](GUIDE.md).

## Command line

| Option | Effect |
| --- | --- |
| `--minimized` | Start in the tray |
| `--advanced` | The full original interface, with replay and performance pages |
| `--port N` | Use another local port for the overlay and API |

Only one copy runs per Windows account. Opening it again brings the first one forward.

## OBS instead of direct projection

Add a Browser Source at `http://127.0.0.1:8765/overlay`, 1920 × 1080, filling the canvas, and send that scene to the floor projector. The page is transparent. Keep the scale, crop and keystone fixed after mapping, and turn off **Project directly** in Vision. If Vision reports another port, use that one.

## Checkerboard mapping

The fallback when dots cannot be read. Show the pattern, check that all 35 inner corners are visible, then detect it. If the order is unclear, use Manual and click the four outer inner-corners in projector order: top left, top right, bottom right, bottom left.

## 1080p detail and corner stickers

Four small bright stickers on the top corners of the monitor can make its angle more exact. Choose **Monitor stickers > Auto** under Advanced > Calibration, then **Relearn four sticker positions**. The **1080p Element detail** switch is measured for one camera model, named `HD USB Camera`, and does nothing on others.

## Shot data details

- With SGT on, ball detection comes from SGT and the camera finds its position. With **Require SGT for ball moves** off, the camera does both.
- While Pureplay is connected it supplies shot and club numbers. If it does not report a shot within 1.5 seconds, SGT's numbers are used.
- Putting distance marks assume a flat green at 10 stimp. Use **Mark 6 ft in-game putt** after a putt that travels 6 ft in the game. Pureplay shots are never used for this calibration.

## Replay

Available with `--advanced`. Video stays in memory until you save it. Saving needs the source version, because the Windows download leaves out the separate FFmpeg program.

## Local API

Only programs on the same PC can use it. `GET /api/status`, `/api/performance` and `/api/measurements`. `POST` with an empty body to `/api/` followed by `start`, `stop`, `tracking/enable`, `tracking/disable`, `overlay/lock`, `overlay/unlock` or `overlay/refresh`. For example:

```
curl.exe -X POST http://127.0.0.1:8765/api/start
```

## Run from source

Needs Windows and 64-bit Python 3.12.

```
Install.cmd
Start.cmd
```

Tests use simulated cameras and projectors. Run one with, for example, `.venv\Scripts\python.exe -m unittest test_public`. Set `LOCALAPPDATA` to an empty folder first, so tests cannot touch your own profile.

## Build the app and installer

```
.venv\Scripts\python.exe build.py
```

The results go in `release`. The installer is compiled with the C# compiler that comes with Windows, so there is nothing more to download. Change the version in `version.py`.

| File | Purpose |
| --- | --- |
| `main.py`, `simple.py`, `welcome.py` | Window, everyday screens and first-run questions |
| `vision.py`, `steady.py`, `auto_floor.py`, `calibrate.py` | Finding the monitor and ball, floor mapping, marking tools |
| `overlay.py`, `floor_shots.py` | Floor graphics |
| `sgt.py`, `pureplay.py`, `club_data.py` | Shot sources and the Club Data switch |
| `packaging/Setup.cs`, `build.py` | Installer and build |
