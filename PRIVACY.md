# Privacy

Golf Sim Vision runs on your PC. It has no account, no advertising and no usage tracking, and it sends nothing to the developer or to any online service.

| What | Why | Where it stays |
| --- | --- | --- |
| Camera picture | To find the mat, the launch monitor and the ball | In memory. The learned picture of your launch monitor is saved in your profile. **Save diagnostic image** and replay export save a picture or video only when you choose them |
| SGT: ball state, shot and club numbers, Club Data setting | To show ball status and shot numbers | In memory, from SGT on your own network. If SGT cannot be reached directly, Vision reads the SGT page open in Chrome |
| Pureplay: shot, club, aim, player position and hole details | To show them on the floor. Only if you turn Pureplay on and approve Vision inside Pureplay | In memory. The approval key is saved in `pureplay-access.json` |
| Settings, calibration and backups | So you set up once | `profile.json` and `backups` |
| Log | To find problems | `vision.log`. It holds technical messages |

The files are in `%LOCALAPPDATA%\Golf Sim Vision`. Delete that folder to remove everything. To withdraw Pureplay access, remove Golf Sim Vision in Pureplay under Settings > Accessories.

**What Vision changes on other devices.** Nothing, with one exception. If you turn on **Bigger hitting area for putts**, Vision switches Club Data off and on in SGT. It never sends shots, aim or club commands.

**Local page.** Vision serves the floor graphics at `http://127.0.0.1:8765`, for OBS and for control by programs on the same PC. Other devices cannot open it.

**Before asking for help in public,** look through any log, picture or profile you attach. A diagnostic picture shows your room.
