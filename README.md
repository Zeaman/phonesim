# phonesim

Runs any app inside a phone, in the browser. One command builds, watches and
shows it:

    phonesim path/to/project

| App | What phonesim does |
| --- | --- |
| Flutter | Builds it for the web, rebuilds after every saved change in `lib/`, `assets/`, `web/` or `pubspec.yaml`, and reloads the phone. Skips the build at start when the last one is current. |
| Expo | Starts Expo's web server (`expo start --web`), which updates the phone as you save. Uses the Node version in `.nvmrc` when nvm has it. |
| Web build | Shows an existing build (`build/web`, `dist`, ...) and reloads the phone when it is rebuilt. |
| Address | `phonesim http://localhost:8081` shows an app that is already being served. |

The simulator page has a phone-size picker (Galaxy A17, small phone, large
phone, tablet), **Rotate**, **Reload app**, and **−**, **Fit** and **+** to
zoom from 25% to 300%. Zoom changes only how big the phone looks, not the
screen size the app sees; the phone size and zoom are remembered. While a
Flutter build runs the page shows *Building…*; a failed build shows the error
in a red bar, and the phone keeps the last good build.

## Install

Needs Python 3.8 or newer and nothing else; Flutter or Node only for the apps
that use them.

    git clone git@github.com:Zeaman/phonesim.git
    cd phonesim
    ./install.sh

`install.sh` sets up both ways of using it, as links into the clone, so
`git pull` updates them. `./install.sh command` or `./install.sh skill`
installs only one.

### Method 1: the `phonesim` command

Linked into `~/.local/bin/phonesim`. In a terminal:

    phonesim                         the app in this folder
    phonesim path/to/project         finds the app a few folders down
    phonesim http://localhost:8081   an app that is already being served

Stop it with Ctrl+C; that also stops Expo and any build in progress.

| Option | Effect |
| --- | --- |
| `--port 8095` | Simulator port (default: the first free one from 8090) |
| `--no-open` | Print the address only, do not open a browser |
| `--rebuild` | Flutter: build afresh at start, even if the last build is current |
| `--no-watch` | Flutter: build once if needed, do not rebuild on changes |
| `--flutter PATH` | The flutter command (default: PATH, `$FLUTTER`, or a `flutter_sdk` or `flutter` folder above the project) |

### Method 2: the Claude Code skill

Linked into `~/.claude/skills/phonesim`. In Claude Code, type
`/phonesim [project folder]`, or just ask ("run the app in the simulator").
Claude starts phonesim in the background, gives you the address, checks
whether a build failed, and reuses a simulator that is already running.
See [skills/phonesim/SKILL.md](skills/phonesim/SKILL.md).

## Notes

- phonesim finds the app up to three folders below the folder you give
  (`sena_seble` → `sena_seble/app`). When there is more than one app, it lists
  them so you can choose.
- It cannot run `.apk` files: those need an Android emulator or a real phone.
- An app that draws its own phone frame on the web should skip it when its
  address contains `phonesim=1`.
- Features that are native on Android (Bluetooth, background work, some
  storage and camera plugins) behave differently on the web: check those on a
  real phone.
