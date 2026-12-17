<p align="center">
  <img src="docs/banner.png" alt="iR Live Timing — real-time iRacing telemetry dashboard" width="100%">
</p>

# iRacing Live Telemetry Dashboard

<p align="center">
  <img src="docs/screenshot.png" alt="Dashboard screenshot: speed and gear, lap and sector timing, speed trace, lap history, track map, inputs, delta, steering, G-force and car status" width="100%">
  <br>
  <sub>Dashboard view on a MacBook Air-sized screen (simulated data). Everything fits on one screen with no scrolling.</sub>
</p>

<p align="center">
  <img src="docs/timing.png" alt="Timing view: leaderboard with intervals, gaps, last and best laps and sector times for every car, plus battle, relative and driver lap panels" width="100%">
  <br>
  <sub>Timing view: every car's lap times, sectors and gaps, F1 Dash style (simulated data).</sub>
</p>

Streams live iRacing data from your Windows PC to a small relay server and shows it as a dashboard in the browser.
The local server is exposed temporarily through Cloudflare Tunnel (`cloudflared`), so people watching remotely see the same screen.

```
[iRacing] ──shared memory──> [collector.py] ──ws://127.0.0.1──> [server.py :8080]
                                                                       │
                                                 cloudflared tunnel ───┘
                                                                       │
                                                 https://xxxx.trycloudflare.com/?key=...
                                                      (browsers: remote viewers and you)
```

## 1. Setup (on the iRacing PC)

```powershell
pip install -r requirements.txt
```

Install `cloudflared` as well (on Windows: `winget install Cloudflare.cloudflared`).

## Quick start (Windows)

Double-click **`start.cmd`**. It starts the relay server, opens the Cloudflare tunnel and starts the collector, all in one window:

- New secrets (`COLLECTOR_TOKEN`, `VIEW_KEY`) are made on every start.
- The share URL (`https://xxxx.trycloudflare.com/?key=...`) is printed, copied to the clipboard and saved to `logs/share-url.txt`. A new tunnel can take up to a minute before the URL opens. Wait about 30 s after "Tunnel is connected" before opening it: opening it too early gives "Server not found", and that answer is remembered for a while.
- Your own browser opens the local page (`http://127.0.0.1:8080/?key=...`), which works right away without waiting for the tunnel.
- CSV recordings go to `recordings/`; server and tunnel logs go to `logs/`.
- Press **Ctrl+C** or close the window to stop everything.

The steps below do the same thing by hand.

## 2. Start the relay server

```powershell
$env:COLLECTOR_TOKEN = "a-long-random-string"   # shared secret with the collector (keep it private)
$env:VIEW_KEY       = "viewer-passphrase"       # key needed to open the dashboard
python server.py
```

## 3. Publish it (in another terminal)

```powershell
cloudflared tunnel --url http://localhost:8080
```

Append `?key=<viewer passphrase>` to the `https://xxxx.trycloudflare.com` URL it prints and share that.
Example: `https://xxxx.trycloudflare.com/?key=viewer-passphrase`

## 4. Start collecting (before or after you get on track)

```powershell
python collector.py --token a-long-random-string --record
```

- With `--record`, data is also saved to `telemetry_<date>_<time>.csv`, handy for reviewing a session afterwards or sharing it as reference data.
- While iRacing is not running, the dashboard shows **WAITING**.

## Reading the dashboard

On a MacBook or an iPad (landscape or portrait) the whole dashboard fits on one screen with no scrolling. On phones the panels stack vertically and scroll.

- **Left**: speed, gear and RPM with F1-style rev lights (green → red → purple, flashing blue at the shift point), and **Timing** (current, last and best lap, sectors).
- **Timing**: the lap is split by distance into three equal sectors (S1–S3) and 24 mini-sectors. Colours follow F1 timing screens: purple = session fastest, green = improved on the previous lap / personal best, yellow = slower.
- **Speed trace**: speed on the current lap (white) and the best lap (purple), aligned by position on track (0–100%). Below it, throttle (up) and brake (down).
- **Track**: the current lap's line, coloured by input: throttle (green), brake (red), coast (grey).
- **Bottom row**: pedal inputs, delta to best lap, steering angle and G-force, fuel (usage per lap and laps remaining), oil and water temperature.
- **Lap history**: lap time, sector times (purple / green / yellow), gap to best, fuel used and top speed per lap. When the list grows, only this panel scrolls. On narrower screens some columns are hidden.

### Edit mode: rearrange the dashboard

Click **Edit layout** in the header.

- Drag a panel onto another panel to swap their places.
- Extra panels that are hidden by default (**Standings**, **Battle**, **Relative**) are listed at the top. Drag one onto a panel to replace it. The replaced panel moves to the list.
- On touch screens, tap one panel (or a hidden panel in the list), then tap the panel you want to swap it with.
- **Reset** restores the default layout. **Done** (or Esc) leaves edit mode.

Every panel adapts to the size of the slot it's in. The layout is saved in the browser, so each viewer can have their own.

<p align="center"><img src="docs/edit.png" alt="Edit mode with dashed outlines on every panel and a tray of hidden panels" width="80%"></p>

## Reading the Timing view

Open the **Timing** tab in the header (or add `#timing` to the URL). It shows every car in the session, similar to F1 Dash.

- **Leaderboard**: position, number (coloured by car class), driver, car, interval to the car ahead, gap to the leader, last and best lap, the latest S1–S3 sector times with mini-sector bars, laps completed, iRating, and pit status (**PIT**, number of stops). Your row is marked in red. In multi-class sessions, each driver's class and class position are shown next to the name.
  - In races, interval and gap are real time gaps on track. Cars a lap or more down show **+1 LAP** etc.
  - In practice and qualifying, interval and gap compare best lap times.
- **Mini-sector bars**: under each sector time, 8 thin vertical bars (24 per lap) fill in as the car goes round, so you can see where on the lap each driver is faster or slower. Each bar is coloured when the car leaves that mini-sector: purple = fastest in the class, green = the driver's personal best, yellow = slower, blue-grey = in the pit lane. They reset when the car crosses the line. On narrower screens, the sector times are replaced by one compact column of all 24 bars.
- **Battle**: the cars directly ahead of and behind you, the gap to each, their last lap compared with yours, and whether the gap is shrinking or growing per lap (shown after you complete two laps).
- **Relative**: the cars nearest to you on track, with the time gap. Cars a lap ahead of you are orange, cars a lap behind are blue.
- **Driver laps**: lap-by-lap times with sectors for any driver. Tap a row in the leaderboard to switch driver. **vs your best** compares each lap with your best lap.

Colours are the same as on the dashboard: purple = fastest in the class, green = personal best, yellow = slower.

The server keeps the last 10 minutes of your telemetry and every car's lap times for the current session, so viewers who open the page mid-session can still compare with earlier laps. Sector times of other cars are measured in the browser, so they start appearing once the page has been open for a sector or two.

## Notes

- **The quick-tunnel URL changes every time you start it.** For a fixed URL, consider a named Cloudflare Tunnel with Cloudflare Access (email login).
- The viewer key is part of the URL, so don't paste it into public chats.
- Going through Cloudflare adds a few hundred milliseconds of delay. That's fine for watching together on a call.
- The sign (left/right) of `SteeringWheelAngle` and `LatAccel` can appear reversed depending on the car or settings. Flip the sign in `public/index.html` if needed.
- The Timing view needs the updated `collector.py` (it now also sends every car's position, lap times and the driver list, about 10 times a second). With an older collector the Timing view stays empty.
- Sectors are the lap split into three equal parts by distance, not iRacing's official sector lines.
- iRacing does not provide latitude/longitude live, so `collector.py` draws the track map by integrating the car's speed and heading, starting from the start/finish line. The map appears after you cross the line once, and each lap is corrected so it closes on itself. If the map comes out mirrored, press **Flip** on the Track panel (the choice is saved in the browser).
- iRacing resets its lap clock 1–2 seconds after you cross the line, so the dashboard times each lap itself from the line crossing. When the session changes or you reset to the garage, lap numbers start again, and the dashboard starts its own lap list again too.
- The page has Open Graph tags, so a shared link shows a preview card (`docs/ogp.png`). The preview only works for links that include `?key=`, because the page is not served without it.
- iRacing variable names follow pyirsdk. If a field has no value on your setup, remove it from `FIELDS` in `collector.py`.
