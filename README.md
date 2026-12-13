<p align="center">
  <img src="docs/banner.png" alt="iR Live Timing — real-time iRacing telemetry dashboard" width="100%">
</p>

# iRacing Live Telemetry Dashboard

<p align="center">
  <img src="docs/screenshot.png" alt="Dashboard screenshot: speed and gear, lap and sector timing, speed trace, lap history, track map, inputs, delta, steering, G-force and car status" width="100%">
  <br>
  <sub>The dashboard on a MacBook Air-sized screen (sample data). Everything fits on one screen with no scrolling.</sub>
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
- **Lap history**: lap time, sector times (purple / green / yellow), gap to best, fuel used and top speed per lap. When the list grows, only this panel scrolls. On narrower screens the top-speed column is hidden.

The server keeps the last 10 minutes, so viewers who open the page mid-session can still compare with earlier laps.

## Notes

- **The quick-tunnel URL changes every time you start it.** For a fixed URL, consider a named Cloudflare Tunnel with Cloudflare Access (email login).
- The viewer key is part of the URL, so don't paste it into public chats.
- Going through Cloudflare adds a few hundred milliseconds of delay. That's fine for watching together on a call.
- The sign (left/right) of `SteeringWheelAngle` and `LatAccel` can appear reversed depending on the car or settings. Flip the sign in `public/index.html` if needed.
- iRacing variable names follow pyirsdk. If a field has no value on your setup, remove it from `FIELDS` in `collector.py`.
