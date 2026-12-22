---
name: phonesim
description: "Run or preview a mobile app (Flutter, Expo or any web build) inside a phone simulator in the browser, with a phone-size picker, Rotate, Reload app and zoom buttons. Use whenever the user asks to run, start, open, preview, test or see an app in the simulator, the mobile view, on a phone or in an emulator, or types /phonesim, instead of an Android emulator, `flutter run` or `expo start`. Not for installing or running an .apk file."
argument-hint: "[project folder]"
---

# phonesim

`phonesim <folder>` runs an app in a phone frame in the browser, in one command:

- **Flutter**: builds the app for the web, rebuilds after every saved change in
  `lib/`, `assets/`, `web/` or `pubspec.yaml`, and reloads the phone. The first
  build takes a few minutes; later starts skip the build when it is current.
- **Expo**: starts Expo's web server, which updates the phone as files are
  saved. It uses the Node version in `.nvmrc` when nvm has it.
- **Web build**: shows an existing build (`build/web`, `dist`, ...).
- **Address**: `phonesim http://localhost:8081` frames an app already served.

## Run it

1. Pick the folder: the one the user named (`$ARGUMENTS`), else the current
   project. Give the project folder; phonesim finds the app up to three
   folders down. If it answers that there is more than one app, it lists them:
   take the one the user means, or ask.
2. Check whether a phonesim for that project is already running
   (`pgrep -af phonesim`). If one is, give the user its address instead of
   starting a second copy. Restart it only after phonesim itself changed.
3. Start it as a background command, since it runs until stopped:
   `phonesim <folder>`. Add `--no-open` when the user already has the
   simulator open in a tab. If `phonesim` is not on PATH, run
   `python3 <this skill's folder>/../../phonesim.py` instead, and tell the user
   that `install.sh` in the phonesim repo puts it on PATH.
4. Read its first lines for the address
   (`<app> (<kind>) is running in the phone simulator: http://localhost:8090`)
   and give it to the user. In VS Code: Command Palette, then
   **Simple Browser: Show**, then the address.
5. Flutter builds: check progress with
   `curl -s localhost:<port>/__phonesim/build`, which returns
   `{"state": "building" | "ready" | "failed", "message": ...}`. Check it once
   the build should be done, not in a tight loop. When a build fails, report
   the message: the phone keeps showing the last good build meanwhile.

## Rules

- Do not run `flutter build web`, `flutter run -d web-server`, `expo start` or
  a project's own preview watcher for the same project while phonesim watches
  it: they compete for the same build folder or port.
- Some projects need a step before their web build, such as copying models
  into `web/`. Look for a web-preview section in the project's README or
  tools before the first run, and run that step first.
- An `.apk` cannot run here: it needs an Android emulator or a real phone.
  Say so, and offer to run the project's web version instead.
- The web version differs from Android where native features are involved
  (Bluetooth, background work, some storage and camera plugins). Point the
  user to a real phone for those.
- To stop it, stop the background command (Ctrl+C in a terminal). That also
  stops Expo and any build in progress.

## Options

| Option | Effect |
| --- | --- |
| `--port 8095` | Simulator port (default: the first free one from 8090) |
| `--no-open` | Print the address only, do not open a browser |
| `--rebuild` | Flutter: build afresh at start, even if the last build is current |
| `--no-watch` | Flutter: build once if needed, do not rebuild on changes |
| `--flutter PATH` | The flutter command, when it is not on PATH, in `$FLUTTER` or in a `flutter_sdk` folder above the project |

The simulator page has a phone-size picker (Galaxy A17, small, large, tablet),
Rotate, Reload app, and zoom out, Fit and zoom in buttons. Zoom changes only
how big the phone looks, not the screen size the app sees.
