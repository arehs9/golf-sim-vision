# Setup and user guide

Allow about 30 minutes the first time, most of it for placing the camera and projector. The on-screen steps take about ten.

1. [Prepare the room](#1-prepare-the-room)
2. [Install](#2-install)
3. [First-run questions](#3-first-run-questions)
4. [The seven setup steps](#4-the-seven-setup-steps)
5. [Playing](#5-playing)
6. [Pureplay](#6-pureplay)
7. [When something changes](#7-when-something-changes)
8. [Troubleshooting](#8-troubleshooting)
9. [Backups, updates and removal](#9-backups-updates-and-removal)

## 1. Prepare the room

```
            seen from above, as the camera picture should look

   +--------------------------------------------------+   |
   |        [ monitor: left-handed player ]            |   |
   |      +----------------------------------+         |   |  impact
   |      |            mat         o ball    |  ---->  |   |  screen
   |      +----------------------------------+         |   |
   |        [ monitor: right-handed player ]           |   |
   +--------------------------------------------------+   |
```

**Camera**
- Mount it above the mat, looking straight down, as close to the middle of the mat as you can.
- The picture must show the whole mat, plus the monitor on either side, with some space around them.
- Fix it firmly. If the camera moves, the mat has to be marked again.
- Close other programs that use the same camera.

**Floor projector**
- Connect it to the same PC. Press **Win+P** and choose **Extend**.
- In Windows **Settings > System > Display**, set it to 1920 × 1080.
- Aim it so the picture covers the mat with some space around it. Set its focus and keystone now, because changing them later means mapping it again.

**Launch monitor**
- Place it where you normally use it, beside the mat, pointing straight at the screen.
- It must stand out from what it sits on. A dark monitor on a dark floor is hard to see. Put it on something lighter.
- For left-handed players, move it to the other side of the mat and turn it around by 180 degrees.

**Light**
- Use steady, even light. Avoid strong reflections on top of the monitor.

**Measure, in inches**
- mat width, left to right in the camera picture
- mat depth, top to bottom in the camera picture
- height from the mat to the camera lens
- the monitor's width (the end facing the screen), its length, and the height of its top above the mat

If you mark a marked-out rectangle instead of the whole mat, measure that rectangle.

## 2. Install

**With the installer (recommended)**
1. Download `Golf-Sim-Vision-…-Setup.exe` from the project's [Releases page](https://github.com/arehs9/golf-sim-vision/releases).
2. Run it. If Windows shows "Windows protected your PC", choose **More info**, then **Run anyway**. This appears because the app is not code-signed. Only continue if the file came from this project's Releases page.
3. Choose **Install**.

The app goes in `%LOCALAPPDATA%\Programs\Golf Sim Vision`, with a Start menu shortcut. To keep it on the taskbar, open it, right-click its taskbar icon and choose **Pin to taskbar**.

**With the portable zip**
Extract the whole zip, then open `Golf Sim Vision.exe`. Keep it together with the `_internal` folder.

**Checking the download (optional)**
In PowerShell, run `Get-FileHash` on the file and compare the result with `SHA256SUMS.txt`.

## 3. First-run questions

Vision asks these once. You can change every answer later, or run them again from **Advanced > Start here > Run the first-time questions again**.

**Camera.** Choose the overhead camera, then say where the impact screen is in the picture. Vision turns the picture so the screen is on the right.

![Choosing the camera](images/welcome-camera.png)

**Floor projector.** Choose the projector from the list. If it is missing, turn it on, set Windows to Extend, and choose **Look for displays again**. Your main display is never listed or covered.

**How you play**

![Choosing how you play](images/welcome-options.png)

| Option | What it does | Suggested |
| --- | --- | --- |
| I use a Spectrum Element with SGT | Uses SGT to know when a ball is ready, and for shot numbers. Turn it off for camera-only guides | On if you use SGT |
| I play in Pureplay | Shows Pureplay's shot and course details. See [Pureplay](#6-pureplay) | On only if you play there |
| Use a bigger hitting area for putts | Turns SGT's Club Data off on the green, and back on for full shots. Putts then have no club numbers. Needs SGT and Pureplay | Off until everything else works |
| Turn the hitting area red until a ball is ready | A clear signal on the floor | On |
| Show my numbers on the floor after each shot | Distance, club path, launch direction and impact | On |
| Start the camera when Vision opens | One step less every time | On |

**Floor graphics.** *Minimal* shows the hitting area and ball. *Putting* adds the putting line, distances and club path. *Everything* shows every guide.

## 4. The seven setup steps

The **Play** screen shows one step at a time. When you mark points, you can drag a mark to correct it, right-click to undo, or choose **Clear all**. Nothing is saved until you choose **Save**.

**Step 1: Start the camera.** Check that the picture shows the whole mat with the screen on the right.

**Step 2: Mark the mat.** Enter the mat size and camera height. Click the corners in this order: top left, top right, bottom right, bottom left. Be careful here, because everything else is measured from these points.

**Step 3: Map the floor projector.** Clear the mat and stand back. Vision projects a grid of dots and reads them with the camera. This takes a few seconds. If it fails, see [Troubleshooting](#8-troubleshooting).

**Step 4: Point toward the screen.** Click two points on a line that runs straight at the screen, starting near the ball. A long line is more accurate than a short one. A seam or edge of the mat is a good guide.

**Step 5: Teach the launch monitor.** Enter its size, then click the four corners of its **top** surface: front left, front right, rear right, rear left. The front is the end pointing toward the screen, and left and right are as seen looking at the screen. Vision remembers how it looks and checks that it can find it again.

**Step 6: Mark four ball spots.** This teaches Vision where the monitor can read a ball.
1. Leave the monitor still. If you use SGT, open it and check whether Club Data is on or off, because each setting has its own hitting area.
2. Put a white ball at the top left of the area the monitor can read. Move it outward until the monitor loses it, then back a little.
3. Choose **Locate**, check the yellow circle, and confirm.
4. Repeat for the top right, bottom right and bottom left.

**Step 7: Check tracking.** Clear the view of the monitor and wait for a match. Compare the outline on the floor with the real mat and monitor. Move the monitor a few inches and check that the graphics follow it.

When Play says **Ready to play**, hit a few easy shots before relying on the guides.

### Setting up both sides

Move the monitor to the other side and turn it around. Wait until Play shows it as found on that side. Vision starts with a mirrored hitting area. If it is off, use **Something changed > The hitting area is off**.

### Setting up both Club Data areas

SGT reads a bigger area with Club Data off. To mark both, finish setup with your usual setting. Then change Club Data in SGT, wait a few seconds, and use **Something changed > The hitting area is off > Mark all four with a ball instead**.

## 5. Playing

1. Turn on the projector, camera and launch monitor, and open SGT.
2. Open Golf Sim Vision. If the camera does not start by itself, choose **Start Vision**.
3. Wait for **Ready to play**, then choose **Hide to tray** if you want the window out of the way. Click the icon near the clock to bring it back.

| Play shows | Meaning |
| --- | --- |
| Ready to play | Everything works |
| Looking for the monitor | Vision is searching. Clear anything covering it |
| Can't see the monitor | The floor holds its last position. Choose **Look again** |
| SGT is not connected | Open SGT and check the launch monitor |
| Projector not found | Turn on the projector and check Windows is set to Extend |

A red hitting area means the monitor is not seeing a ball yet.

**Graphics** changes what is shown on the floor. **Shot data** chooses SGT or Pureplay. **Advanced** has every setting. Closing the window exits Vision, and hiding it to the tray keeps it running.

## 6. Pureplay

1. Open Pureplay.
2. Go to **Settings > Accessories** and set **Allow apps from** to **This PC**.
3. In Vision, open **Shot data** and choose **Pureplay**.
4. Approve Golf Sim Vision when Pureplay asks. Read-only is enough.

Before a shot the floor shows the distance to the pin, height difference, slope, wind and lie. After it, you see the shot and club numbers. SGT still finds the ball. If Pureplay is closed, Vision goes back to SGT by itself.

If you declined the request, choose **Connect to Pureplay** to be asked again.

**Bigger hitting area for putts.** Turn this on under **Shot data**. When you reach the green or choose the putter, Vision turns Club Data off in SGT, and back on for full shots. Mark [both Club Data areas](#setting-up-both-club-data-areas) first. Your own setting returns when the round ends or you exit Vision. If Vision or the PC stops unexpectedly, check Club Data in SGT yourself. This uses an SGT setting that SGT does not document for other apps, so an SGT update could stop it working.

## 7. When something changes

Open **Something changed** and choose what happened. Vision repeats only that part.

| What happened | Choose |
| --- | --- |
| The projector moved, or its focus or keystone changed | I moved the projector |
| The camera was bumped or moved | I moved the camera |
| The monitor is no longer found, or the light changed a lot | Vision can't find the monitor |
| One edge of the hitting area is wrong | The hitting area is off |
| The putting line is not straight | The straight line is off |

If the camera height changed, update **Camera height** under **Advanced > Calibration** first.

## 8. Troubleshooting

**The camera does not open.** Close OBS, Teams and other programs that use it. Unplug it and plug it back in. Check **Windows Settings > Privacy & security > Camera** and allow desktop apps.

**Mapping the projector fails**
- Remove clubs, balls and shoes from the floor and stand back.
- Dim the room lights. The dots must be easy to see in the camera picture.
- Check that most of the projected picture is inside the camera picture.
- Check the projector is set to 1920 × 1080 and not mirrored. A projector set to rear projection shows a mirror image.
- As a fallback, use the checkerboard mapping under **Advanced**.

**"The monitor does not stand out clearly."** Improve the light, or put a plain, lighter surface under the monitor. Check that you clicked its top surface.

**Vision finds the monitor in the wrong place.** Remove similar dark boxes from the picture, then use **Vision can't find the monitor**.

**Graphics are in the wrong place.** First check the mat outline. If it does not match the mat, use **I moved the projector**. If the outline is right but the hitting area is off, adjust the hitting area. If everything near the monitor is slightly off, check the camera height and monitor height.

**The camera sees only one side of the mat.** Move the camera higher or closer to the middle. Both monitor positions must be fully visible.

**SGT is not connected.** SGT must be open on the same network. In a browser on this PC, check that `http://sgt.local` opens. If it opens but Vision still cannot connect, keep it open in Chrome.

**Port 8765 is in use.** Vision picks another port for this run. This only matters if you use OBS or another program that connects to Vision.

**Vision does not open.** It may already be running. Look for its icon near the clock.

**Asking for help.** Say which version you have, which step fails, and the exact message. The log is `%LOCALAPPDATA%\Golf Sim Vision\vision.log`. Check it before you post it, and look at any picture you attach, because it shows your room.

## 9. Backups, updates and removal

**Backups.** Vision saves a dated copy of your calibration before anything clears it, and keeps the last ten. Use **Something changed > Restore a calibration backup**. To make your own copy, exit Vision and copy the folder `%LOCALAPPDATA%\Golf Sim Vision`.

**Updates.** Exit Vision, then run the new installer. Your setup is kept. Vision does not check for updates by itself.

**Removal.** Use **Windows Settings > Apps > Installed apps**. Your calibration stays in case you install again. To remove that too, delete `%LOCALAPPDATA%\Golf Sim Vision`.
