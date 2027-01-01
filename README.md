<picture>
  <source media="(prefers-color-scheme: dark)" srcset="logo-dark.svg">
  <img src="logo.svg" alt="Düppel" width="328">
</picture>

# Düppel

Try and test the interface of a Mac app without a Mac, while an AI builds it.

*[METHOD.md](METHOD.md) is the full reference. A few file names are still in French.*

A Mac app doesn't open in the cloud, where many coding agents work. On a Mac, testing it takes over the screen and the mouse. Düppel splits the problem in two:

- **on the Mac**, once, it runs the app hidden, on made-up data, and records its answers;
- **everywhere else**, it opens the real interface in a browser and answers in the app's place.

The agent can then click everything, compare before and after each change, and fix what broke, without using your computer. You open the same interface in your own browser. The [presentation page](https://duppel.gildas.fyi/en/) shows it in pictures.

## Which apps it works with

**The interface has to be a web page**, shown in the window by a `WKWebView`, by Tauri or by Electron, and everything it asks of the app has to go through a single place. An interface written in SwiftUI or AppKit can't be tested this way. The exact requirements, and the kinds of apps Düppel doesn't suit, are in [METHOD.md](METHOD.md), under “The architecture it requires”.

## First run

The repository includes a small to-do app, made up for the purpose and already connected. You need Python 3.10 or later, and git.

Clone it and move into its folder. Every command below runs from there:

```bash
git clone https://github.com/gildasfremont/duppel.git
cd duppel
```

On a Mac:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install playwright
playwright install webkit
```

On Linux there is nothing to prepare: the first tool that needs something installs it (see “Before you run it”). To leave the system Python untouched, create the same virtual environment as on a Mac first.

Check that the fake Mac answers like the real one (a few seconds):

```bash
python3 method/fake_mac.py example/contract/app.json
```

Open the interface and use it. The command prints an address to open in a browser, then returns after a few seconds. A background server keeps serving the page, and closes by itself after 30 minutes with nobody looking at it. The second command closes it right away:

```bash
python3 method/window.py example/contract/app.json
python3 method/window.py --stop
```

Let the tool click everything, on every screen and at every window size (one to several minutes):

```bash
python3 method/interface.py example/contract/app.json
```

## The commands, in English

| Command | What it does |
|---|---|
| `fake_mac.py` | Replays on the fake Mac the checks recorded on the real app, and compares the answers |
| `window.py` | Serves the interface so that you can use it |
| `interface.py` | Clicks through every screen and reports what is hidden, dead or broken |
| `compare.py` | Compares every screen before and after a change |
| `tour.py` | Puts every screen side by side on contact sheets |
| `inconsistencies.py` | Looks for screens that disagree with each other |
| `drive.py` | Lets an agent drive the interface freely |
| `screenshots.py` | Retakes the screenshots you described, for each version |
| `mac_side.py` | On a Mac: runs the real app, hidden, and checks its answers |

## With your own app

With Claude Code, register the MCP server once for all your projects:

```bash
claude mcp add --scope user duppel -- python3 <path to this repository>/method/mcp_server.py
```

If you created a virtual environment, replace `python3` with `<path to this repository>/.venv/bin/python3`.

Then ask the agent, in your project: “Use Düppel to test this app.” It reads the guide, tells you whether the app is a good fit, then connects it setting by setting. Any other agent that speaks MCP can use it, and every tool also runs by hand. The steps are in [METHOD.md](METHOD.md), under “Using it for another app”.

## Before you run it

Düppel runs code on your machine. This is what it does there:

- It launches your app, hidden, when you test the Mac side. Its actions are real, on the data you give it, so give it made-up data. The `bac` setting confines it (`sandbox-exec`): it can no longer read your home folder outside the project, it writes only to temporary folders, it can't reach your contacts, calendar, photos or keychain, and its outgoing connections are refused. This is not a complete network cut-off: domain names still resolve, and the app can open a port on your machine.
- On Linux, if Playwright or WebKit is missing, the first tool that needs them installs them: Playwright with `pip`, into the Python that runs it (with `--break-system-packages` if the distribution protects its own); the system libraries with `apt-get`, as root or through `sudo`; and WebKit from Playwright's site or, if that is refused, from Microsoft's Playwright image (`mcr.microsoft.com`). On a Mac nothing installs itself: the tool tells you which command to run.
- On a Mac, it compiles a small library (`method/invisible.m`) and loads it into Playwright's WebKit, so that its window stays transparent. It doesn't touch Safari.
- `window` leaves one background server running per machine, listening only on that machine (`127.0.0.1`). It closes after 30 minutes with nobody looking at the page, or with `window.py --stop`. Its address and log are in the temporary folder (`duppel-atelier-<you>`).
- Screen comparisons keep their images in the temporary folder, for the last 10 versions.
- `install` writes to your project: `tools/duppel` (or the `outils/duppel` of an earlier install), `.claude/skills` and `.mcp.json`.
- `pending`, and the page's “Update” button, write `pending.json` to your project (`attente.json`, if it already has that one).
- `together`, which lets several agents work together, commits and pushes your project's current branch, never another one. On the main branch it refuses unless you ask for it. The sentence an agent announces becomes a `work/*.json` file and a commit message, both public if your repository is.
- `together` and the test page (`window`, every 10 s while someone is looking) read the branches of your remote repository and store them separately (`refs/duppel/*`). To merge, they complete a shallow clone. The other tools don't use the network.
- At startup, the MCP server asks the repository you cloned Düppel from (`git ls-remote`, on GitHub if you got it here) whether there is a newer version. If there is, it fetches it into a temporary folder to count how far behind you are.
- On Linux, the installations above download their packages. No other data leaves your machine.

The recorded answers are saved with your project. If you recorded them on real data, that data is in there too.

`method/symbols.py` has macOS draw the SF Symbols icons your interface asks for. Those drawings belong to Apple, which restricts their use: read its licence before you publish them. This repository contains none.

## Project status

This is a personal project, published as is, with no warranty and no promise of support. Names and settings may change without notice.

This repository is a copy, rebuilt after each step from the repository where the tool is developed, so pull requests can't be merged here directly. An issue describing your case is welcome, in English or French, though I may not reply.

Düppel is not affiliated with Apple, Anthropic or Microsoft.

## Licence

[MIT](LICENSE): you may use it, change it and redistribute it, even in a paid product, as long as you keep the author's notice.

The fonts in `method/` (`font.woff2`, `font-mono.woff2`) are not under MIT. Each keeps its own licence, stored next to it (`font-licence.txt`, `font-mono-licence.txt`).
