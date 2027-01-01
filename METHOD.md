# The method

Düppel's reference text. To discover it and run a first test: [README.md](README.md). The MCP server's `guide` tool reads this text section by section.

Düppel tests a Mac app built with an AI, in two halves. Everything that depends on the machine is checked on the Mac, with the app hidden. Everything you can see and click is checked on Linux, on a cloud machine, with no Mac at all.

The tools are in `method/`. `example/` is a small to-do app, made up for the purpose, that shows them at work. The commands, options and keys are in English, and their former French names keep working. A few file names are still in French. The example app's names and labels are quoted as the code has them today.

## The problem

An AI writes code fast, and it needs to know just as fast whether that code works. For a website, it opens a browser on its cloud machine, clicks, looks and tries again. For a Mac app, that road is closed, for three reasons.

- **The app's core is tied to the computer.** Written in Swift, or tied to macOS some other way (files, a device, a system permission), it only runs on a Mac. The cloud machines where an AI works, Claude's for instance, run Linux.
- **Trying it takes over the screen.** A test that opens the window, moves the mouse and types on the keyboard stops the person from using their computer. So it can't run for long, can't run again after every change, and can't run several at a time.
- **Tests written as click paths die with the screen they describe.** "Click the second button, then check that the right-hand panel opens" becomes wrong as soon as the interface changes. With an AI, it changes often.

## The idea

Everything rests on a cut, and on what passes through it.

```
          ON THE MAC                                       IN THE CLOUD (LINUX)

   ┌──────────────────┐                                 ┌──────────────────┐
   │ interface (web)  │                                 │ interface (web)  │   the same one,
   └────────┬─────────┘                                 └────────┬─────────┘   file for file
            │  contract                                          │  contract
   ┌────────┴─────────┐      recording of the answers   ┌────────┴─────────┐
   │ the real core    │ ──────────────────────────────▶ │ the fake Mac     │
   └──────────────────┘                                 └──────────────────┘

   Does the core keep the contract?                     Does the interface hold up?
```

The interface is a web page. The core is a Mac program. Between the two there is a single passage, described by a **contract**: the list of *objects* the interface can read and of *actions* it can ask for. Each side can then be tested on its own, against the contract.

That leaves answering for the Mac when it isn't there. On the Mac, we write down what the real app answers, on made-up data: this is the **recording**. In the cloud, a small program serves that recording to the real interface: this is the **fake Mac**. The interface can't tell the difference.

A fake Mac can lie, and tests that pass in front of a liar prove nothing. That is why **the same checks run against the real Mac and against the fake one**: the same action must return the same thing, change the same objects and give them the same value. This is the part that holds the others together.

### Test rules, not click paths

No check names a screen, a button or a sequence of clicks. This holds on both sides.

- **On the Mac side**, a check says: "from this scene, this action changes these objects, and no others". A *scene* is a situation in the app, reached through actions of the contract.
- **On the interface side**, the tool finds by itself everything that can be clicked, clicks it, and applies rules that hold for any interface: a visible button can be reached, a click has an effect, nothing hides under the window's buttons.

So the interface can be rebuilt from scratch without a single check to rewrite. Only a change to the contract calls for one, and a change to the contract deserves a pause.

## The architecture it requires

The method can't be bolted onto just any app. It needs four things.

| Requirement | Reason |
|---|---|
| **The interface is a web page**, shown in the Mac window by a `WKWebView` (the macOS view that displays web content with Safari's engine, WebKit) | WebKit also exists on Linux. An interface written with Apple's tools (SwiftUI, AppKit) can only be drawn on a Mac |
| **A single passage between the interface and the core**, with three operations: read an object, watch it, run an action | Anything that went around it would be neither checked on the Mac nor imitated by the fake Mac |
| **The core decides, the interface shows.** Where you are in the app is itself an object of the contract | A scene must be reachable without the interface, so that the Mac can record it |
| **The core can start fresh** on made-up data, at a given time | A check that depends on what the previous one left behind, or on today's date, fails without anyone knowing why |

The cost is real. A web interface in a Mac app has to rebuild by itself what Apple's components give for free: the look of the controls, the menus, part of the keyboard handling and of accessibility. The effect of each action also has to be written twice, once for real in the core, once in short for the fake Mac.

That cost pays off when the interface changes often and an AI does most of the work, because the AI can then try the interface on its own, as many times as needed, without waiting for a Mac.

### Apps it doesn't suit

- **Apps whose interface is in SwiftUI or AppKit**, and must stay that way. Nothing you can see could be tested in the cloud. The Mac half is still worth having if the core is cleanly separated.
- **Apps whose point is in the gesture or the image**: drawing, editing, games, 3D. The general rules say that a click does something, not that a stroke follows the hand.
- **Apps that live inside the system**: a Finder extension, a screen saver, a utility that is only a menu in the top bar. Almost everything there is out of reach of these tools.
- **Apps with almost no core tied to the Mac.** An ordinary web page is enough, with the usual web tools.
- **Very small apps**, built once and rarely touched again. The contract, the recording and the rules would cost more than the app.

## The parts

The example app is an ordinary to-do list. It isn't there to get organized: it gathers the cases found in most apps.

| Case | In the example |
|---|---|
| Panels | The lists on the left, a task's details on the right |
| Modals, one on top of another | Edit a task, then confirm its deletion |
| A menu and its submenu | ⋯ on a task, then "Move to" |
| A history | Back and forward, as in a browser |
| An action you can take back | Undo after a deletion |
| A search | Top right |
| An empty state | The "Someday" list |
| A calendar | Tasks placed on their due date |
| A bar floating over a scrolling list | "New Task" |
| A layout that changes with the window | Narrow, the details take the list's place; in full screen, the left column moves up |

Its core, in Swift, keeps everything in memory: it really answers the interface, and writes nothing to disk. The examples below come from it.

### The contract

One file (`example/contract/contract.json`), written once, checked on both sides:

```json
"objects": {
  "history": {"fields": {"back": "boolean", "forward": "boolean"}}
},
"actions": {
  "task.edit": {"args": {"id": "string", "title": "string", "list": "string", "note": "string?", "due": "string?"},
                "changes": ["tasks", "modal"],
                "errors": ["not-found", "invalid"]}
}
```

It reads like this: editing a task needs its id, a title and a list; it may change the tasks and close the modal, nothing else; the app can reject it for two named reasons. `changes` is a permission, and so a limit: an action that touches an object it didn't announce is a fault.

The types are `string`, `number`, `boolean`, `list` and `object`. A trailing `?` allows the value to be missing. Several types are separated by `|`: `string|number|boolean`. An object that may be empty (a closed modal) has `"nullable": true`; a list of them, `"list": true`.

An object that is only a value (a version, a setting, a translation) has `value` instead of `fields`: `"version": {"value": "string"}`, `"setting": {"params": {"key": "string"}, "value": "string|number|boolean?"}`. It is read, judged (M1, F2), recorded and served to the page like the others; a rule changes it by giving it a new value (`m.zoom += 1`). This is the shape of Electron channels and Tauri commands that return a string, a number or a boolean.

### The checks

Also one file (`example/contract/checks.json`), with three lists:

- **the scenes** (`scenes`): sequences of actions that lead to a situation, for example "the calendar" or "a deletion waiting for confirmation". The first one is the starting state, with no action at all;
- **the checks** (`checks`): an action, the scene it starts from (`scene`), what it returns (`returns`, left out when it is `done`; `error <code>` for a rejection), the objects it changes (`changes`);
- **the reads** (`reads`): objects that are asked for with a key, such as the public holidays of a given year.

An argument is written `$tasks.0.id`: the first task, *as the app has just returned it*. No data is ever copied into a check by hand.

Some objects change without any action being responsible, or depend on the Mac you're on, such as the first day of the week set in macOS. They are declared *ambient* (`ambient`): their shape is checked, their value isn't, and the recording keeps one example value.

### The recording, at a frozen time

`example/contract/recording.json` keeps what the real Mac answered in each scene, and the new value of whatever each check changed. It is written by a command and never edited by hand.

The app under test receives the time instead of asking the system for it, and the test browser starts from that same time. Without this, a task "due tomorrow" would become overdue as the recording aged, and the interface would be tested on a situation that never existed.

The recording also holds two measurements taken on the real window: where the three coloured buttons (the traffic lights) sit, and the minimum size allowed.

### The fake Mac

`method/fake-mac.js` is generic: it serves the recording, remembers what the interface watches, and tells it what changes. The effect of each action is written by the app, one short rule per action (`example/contract/rules.js`).

Some rules need a memory that no object provides: to go back, you have to know where you came from. So the fake Mac reaches a scene by the same path as the real one, action after action, and then relies on the recording. Along the way, it checks that this path led it to the right place: that is what proves that several actions in a row chain together as they do on the real Mac.

When the interface asks for something the recording doesn't hold, the fake Mac neither makes it up nor stays silent: the check fails and says which read to add.

### Simulating the outside world

Some actions leave the app: sending an email, signing in to a service, turning on the microphone. In the cloud there is no microphone and no mail server, and that's normal. The screen, though, must be tried all the way through, success and failures alike. So these actions are simulated: nothing goes out, and the page says so.

The app declares them in a file that its manifest names (`"simulations": "outside.json"`). The example is `example/contract/app-outside.json`: a sign-in, a send, a dictation.

```json
"actions": {
  "sending.start": {
    "imitates": "sending a list by email",
    "before": [{"action": "sending.open"}],
    "args": {"to": "sacha@example.com"},
    "outcomes": {
      "sent": "The sending makes progress, then arrives.",
      "address rejected": "Rejected at once: the address doesn't exist.",
      "connection lost": "The sending starts, then the connection drops."
    }
  }
}
```

- `outcomes`: the possible outcomes, each with its sentence. The first one is the default. `before` and `args` say how to try it: they are used by the check.
- `rules`: the file of rules for these actions. The rule receives the chosen outcome as its fourth argument. For an action that takes time, `f.later("sending", 700, (m) => …)` schedules a step, and `f.stop("sending")` removes the steps when it is cancelled.
- `contract` and `start`: only if the core doesn't know these objects and actions yet. The real core's contract and the recording stay untouched, and `mac_side.py` doesn't judge this part. Once the core is written, it moves into the ordinary contract.

**Which actions to simulate:** every action that depends on the network, a device, a system permission or another app, and those that take time. For each one, ask how it succeeds, how it is rejected straight away, and how it breaks halfway. `fake_mac.py` names those the contract marks `outside` and that nothing simulates.

It also checks each outcome (F4): it goes all the way through, stays within the contract, and can't be confused with any other. It doesn't check that the real service would react that way: a simulation is an assumption, written by the developer.

A person and a session have the same powers, each in their own way:

| | The person (`window.py`) | The session (`drive.py`) |
|---|---|---|
| Knowing it's simulated | A banner, under the "Essai" (Test) bar | The answer to each gesture: "SIMULÉ, rien n'est parti" (simulated, nothing was sent), with the other outcomes |
| Choosing the outcome | "Choisir le résultat" (Choose the outcome), in the banner | `outcome sending.start > connection lost` |
| Filling in a form | It fills itself in; the banner offers the other data sets | `fill Expired account` |
| Waiting | The steps take time, as they would for real | `finish` jumps straight to the end |
| Going straight to the point | | `run <action> <args>`, without going through the screen |

With no gesture, `drive.py` lists every simulated action at once, with its outcomes and the data sets.

### Made-up data

The recording is taken on made-up data, and forms are filled in with data sets declared in the same place as the simulations:

```json
"fill": [
  {"name": "Regular account", "fields": {"username": "camille@example.com", "current-password": "sunflower"}},
  {"name": "Expired account", "fields": {"username": "former@example.com", "current-password": "poppy"},
   "outcomes": {"account.signIn": "account expired"}}
]
```

A field is recognized by its `autocomplete`, its `name` or its `id`. The first data set fills in, once and by itself, the empty fields that appear: a value you type or clear stays as you left it. A data set can carry its own `outcomes`: choosing "Expired account" is enough to see the sign-in rejected.

The spirit: you should walk into the app as if someone had been using it for months, with nothing to make up. These are recommendations; no tool enforces them.

| Do | Avoid |
|---|---|
| Plausible names, titles and dates that tell the story of one life | "Test 1", "aaa", lorem ipsum |
| Extremes next to the ordinary: a very long title, a missing field, an empty list, a full list | Only clean cases, all the same length |
| Dates around the frozen time: yesterday, today, in a month | Dates far from that time |
| One data set per situation: normal account, empty, full, expired, rejected | A single account that always succeeds |
| Addresses at `exemple.fr` or `example.com`, the test card number published by the payment provider | Real data: nothing checks it here, so it adds nothing, and it travels with the repository and with any page you share |

A person who prefers their real data can use it: that is their choice. The session tells them once, without blocking.

### The interface test

`method/interface.py` opens the real interface in WebKit, in every scene of the recording, and clicks with a simulated mouse at the exact position of each element. Five rules, with no knowledge of the app:

| | Rule | Example of a fault found |
|---|---|---|
| **R1** | What can be clicked can be reached: neither covered nor outside the window | A banner sitting on the last button of a small window |
| **R2** | A click has an effect: a request to the Mac, or the screen changes | A button no longer connected to anything |
| **R3** | What goes to the Mac is in the contract, and the interface doesn't navigate elsewhere | An action renamed on one side only |
| **R4** | No error, no empty scene, no text in the page that isn't drawn, no `null`, `undefined` or `{variable}` on screen or in the names read by accessibility | A missing note shown as "null"; "Tâche confiée à {qui}" (task assigned to {who}); a white title on white |
| **R5** | Nothing sits under the window's buttons | A title running under the red button |

These rules need a few distinctions, or they would accuse healthy interfaces.

- **A row under a floating bar** isn't covered if scrolling uncovers it. The tool scrolls before judging, but only what a person could scroll. The bar must also be visible: a transparent strip swallows the click of a button you think is free, and that is a fault.
- **A modal covers the window on purpose.** So it is an object of the contract, empty when closed, and the manifest declares it as a *layer*. The tool judges what it offers, closes it through the fake Mac, then judges the window it was covering. A covered button that disappears with it belonged to it: that is a fault.
- **A menu that exists only in the interface** isn't in the contract. The interface then marks everything it covers as `inert`. The keyboard and screen readers need that too.
- **Hover is not the effect of a click**, and neither is the focus that the click gives a button.
- **Braces shown on purpose** (a text template you are learning to write, for example) aren't a forgotten variable: the manifest says so (`"intendedBraces": true`), and R4 no longer reports them.
- **A text is drawn if it changes the image.** In each resting state, the tool photographs the area of every text that should be visible, makes its ink transparent, and photographs it again: two identical photos, and the text wasn't visible. A pale text is drawn. A block made transparent on purpose (`opacity: 0`) doesn't count: it is a common way to hide things. A text that does get drawn, at most one second after things settle, was late: the tool reports it separately, without calling it a fault.
- **A choice already made expects no effect**: the selected tab (`aria-selected`), the checked radio button, the current page (`aria-current`). Clicking it does nothing, and that is normal. A checkbox and a toggle button (`aria-pressed`) change on every click: they are still judged.
- **An interface made of several pages**, a host page and nested pages (`iframe`), is tested as a whole, as the window shows it. Each frame's buttons are looked for in that frame, their position is counted in the window, and a layer of the host page placed over a frame covers its buttons. A single fake Mac, in the host page: each frame talks to it and receives its own answers.
- **A window that the Swift code assembles from several pages**, each in its own web view, side by side or on top of one another, has no page that contains the others. Düppel then rebuilds the window: it creates the host page and places each page where the real window put it. From there, everything works as for nested pages: a page placed over another covers its buttons, even when transparent, like a macOS view that receives clicks over its whole surface (see "A window made of several web views").

Most states of an app are reached through the contract, and one click per scene explores them. States that belong to the interface alone, such as a submenu, need several clicks in a row. The manifest says how many, shape by shape and scene by scene.

### Know before you change

A comment on the app doesn't always have the same consequence. A colour, a word, a layout change in the interface and show at once. Data the core doesn't provide, or an action it can't do, need a rebuild. The person making the comment needs to know this beforehand, not while waiting.

`method/plan.py` sorts each comment before anyone touches the code. The session says what the comment needs, in names from the contract or file names; the tool answers, with the sentence to tell the person.

| Verdict | When | Next |
|---|---|---|
| Instant | The recording shows that the core already does everything needed | The session does it, without waiting |
| Rebuild | Only the core changes | It doesn't build without approval, and groups the changes: one build for all the comments, at the moment the person chooses |
| Both | An object, a field or an action is missing from the contract, or both sides change | The screen first, in front of the fake Mac, saying what is simulated; the core afterwards |
| No effect | Tests, documentation | |
| Unknown | A name in the contract that the recording has never shown, a file the manifest doesn't classify | Read the code before announcing anything |

Being in the contract isn't enough: a field may have been written there before the core provides it. The recording is what counts. And the contract only holds names: a new value or a changed calculation belongs to the core, which the tool points out without being able to see it.

"Instant" holds in the test page. In the running app, it depends on how the app loads its interface, and the manifest says so in `scope`:

```json
"scope": {
  "core": ["../Sources", "../Package.swift"],
  "noEffect": ["../data"],
  "inApp": "relaunch",
  "duration": {"seconds": 28, "measured": "compilation complète, Mac M1, 30 décembre 2026"}
}
```

- `core`: the paths compiled into the app; `noEffect`: those that don't go into it; `interface`: the interface's sources, if a tool builds it somewhere other than its folder.
- `inApp`: `reload` if reloading its page is enough, `relaunch` if it has to be relaunched, `rebuild` if it embeds its interface. Without it, the tool answers "unknown".
- `duration`: only a measured duration, with the machine and the date. Without it, the tool says it has never been measured.

With `--since=<commit>`, the tool sorts the files already changed: a rebuild that slipped in along the way shows up before it is started.

#### The pending list

Changes that aren't in the app yet pile up in a list (`method/pending.py`), which the session keeps and the person reads in the test page's bar: "Mise à jour · 3" (Update · 3). A laptop icon marks those that go through the Mac, and so through a rebuild; the others have none. The menu shows each change in one sentence, "En préparation" (In progress) if its code isn't written yet, and the duration if it has been measured. "Mettre à jour" (Update) gives the go-ahead for every change shown; a change added afterwards waits for its own. The conversation doesn't need to sum them up.

- Page served on the machine (`window.py`): the list stays up to date by itself, and the go-ahead reaches the session, which waits for it with `pending.py --wait`.
- Page opened from a link: the list is the one at the time of the export, with its time, and the button copies a message to paste into the conversation.

The list is in `pending.json`, next to the manifest (a project set up before keeps its `attente.json`). It holds only the changes the session added: core code changed without being added doesn't appear (`prevoir --since` finds it). A session that drives the page can't give the go-ahead there.

Sessions learn this in three ways: the instructions the MCP server gives on connection, without calling anything; the `web-or-rebuild` skill, which `install` places in the project; and the guide.

### Before and after a change

The interface test says whether the interface holds up. It doesn't say whether the change you just made has the intended effect, or whether it touched something else. `method/compare.py` answers that. Whoever makes the change first says whether they expect a difference; the tool then compares the two versions.

| Expectation | The tool finds | Verdict |
|---|---|---|
| No difference (rewritten code, a changed dependency) | Nothing | Holds. Nobody has anything to look at |
| | A difference | Fault, with the difference |
| A difference | Nothing | Fault: the change doesn't show |
| | A difference, where it is intended | The session judges it, with the words and the image before and after |
| | A difference in a scene other than those it named (`--where`) | Fault |

Three things are compared: words and controls (appeared, gone, renamed, moved, disabled), the look down to the pixel, and the effect of clicks (the requests to the Mac, then the resulting screen). So a "Cancel" button that asks for a different action has a difference, even if it kept its name and its colour.

One change seen on fifty screens is reported once. A screen that differs is taken a second time: if it doesn't match itself (an animation, a random number), it is reported as unstable and doesn't count as a difference.

The version before is the last commit, a branch or another copy. Its screens are kept in the machine's temporary folder: on the next change, only the after is replayed.

### See every screen

Comparing requires knowing what you changed. To review a whole interface, or to look for defects in it, `method/tour.py` shows all its screens at a glance: every scene of the recording, in every setting, on contact sheets that the session looks at, and in a page for a person.

The settings come from the app. Its manifest declares as many as it wants, in `settings`, each with its values; the first value is the starting one, in every test. Sizes stay in `shapes`.

```json
"settings": {
  "language": ["fr-FR", "en-US"],
  "densité": {"aérée": {}, "serrée": {"stockage": {"densite": "serree"}}},
  "compte": {"gratuit": {}, "payant": {"poser": {"compte.payant": true}}}
}
```

| Means | What it sets |
|---|---|
| `language`, `theme` (`light`, `dark`), `contrast` (`more`) | The browser's setting, which the interface reads like the Mac's |
| `adresse`, `stockage` | A parameter in the page's URL, a value in `localStorage` |
| `poser` | A field of an object of the fake Mac, once the page is open |
| `script` | A file run before the page, for any other setting |

Düppel knows theme and contrast out of the box: if the interface contains `prefers-color-scheme` or `prefers-contrast`, they are added without declaring anything. The app redefines them by declaring them, or removes them with `"theme": false`. The tool also reports a language the interface follows but the manifest doesn't declare, and a width where the layout changes with no size of the manifest on the other side of it.

Only one setting changes at a time. `--pin` starts from another value (English in the smallest window), `--combine` plays every combination. A setting that changes no screen is reported: it is badly declared, or the interface ignores it.

### Screenshots for each version

A website shows the app, and its pictures age with every version. `method/screenshots.py` retakes them. A file describes what you want to see, once; it is kept with the code (`example/contract/captures.json`):

```json
{
  "manifest": "app.json",
  "out": "../captures",
  "common": {"size": "window", "scale": 2, "window": {"radius": 12}},
  "screenshots": {
    "home": {"scene": "list"},
    "move": {"scene": "list", "gestures": ["click Other actions: Replace the hallway light bulb", "hover Move to"]},
    "delete": {"scene": "confirmation", "around": "[role=alertdialog]"}
  }
}
```

Each screenshot starts from a scene of the recording, plays gestures if needed (those of `drive.py`), and takes a picture named after it. `common` applies to all of them. The other fields (setting, a single element, real images, WebP) are described at the top of the tool.

- **At each version**, run it again: only the images that change are rewritten, and the tool names them. If `out` is the website's image folder, the site has up-to-date pictures. `--check` only says which ones are out of date.
- **A past version**: `--version=v1.2` photographs the interface as it was, with today's descriptions. So old images don't need to be archived, as long as the interface and the recording are in git.
- **A description that no longer holds** (a renamed button, a scene that disappeared) fails and says why, and the old image stays. A click with no effect is reported.

Images for publication are taken on a Mac. Elsewhere, with `prive/police-apple.woff2`, the letters are Apple's, at the Mac's widths, but smoothed by the machine; without that file, they are the substitute font's. The app doesn't need to be built, or opened.

### Finding inconsistencies

An interface written piece by piece ends up saying the same thing in two ways: "14:45" here, "2:45 PM" there; a title black on one screen, grey on the next. No screen is wrong on its own, and no rule sees it. `method/inconsistencies.py` reads all the scenes together and compares them.

| Kind | Comparisons |
|---|---|
| Written, in each language of the manifest | Times, dates, durations, ellipses and apostrophes, the capitalization of the same label |
| Drawn | A control with the same name that changes look from one scene to another; similar titles that differ by a hair; a corner radius or button height one pixel away from the usual one; titles or tabs that are almost aligned |

A text from the recording (a name, a task title) belongs to the data: it isn't judged. Everything else is shown, each variant with its count and a crop of the screen, and the session decides. A fault gets fixed. An intended difference is declared in the manifest with its reason, and doesn't come back:

```json
"intended": {"dates (mois quantième)": "abrégée dans une ligne, entière dans un en-tête"}
```

The name to copy is in square brackets in the output. When the difference is gone, the tool says so, and the line is removed.

### Taking the controls

`method/window.py` shows the interface on its own in a browser, to a person who uses it themselves, with no Mac and nothing to build. A file that changes shows up in a second or two, without reloading and without losing the screen you were on. Exported as files (`--export`), it opens from a link; it is then a static copy.

It has two states, the two that the interface tells apart. **In a window**, it resizes by its edges, inside the page, down to the minimum size measured on the real Mac. The size appears next to the handle, on hover. **At full size**, it takes all the room. Nothing imitates a Mac: what you are trying is the inside of the window, and the page presents itself as a test. In place of the three traffic lights, three coloured dots show the space the interface must leave for them; they can't be clicked. At full size, they sit in a panel that a button lowers or puts away; the interface shrinks to fit below it. Whether the real Mac shrinks the interface or covers it has not been checked.

The example app has the gestures of a desktop app (`example/interface/gestures.js`): widen panels by their edge, drag a task onto a list or a day, right-click, double-click, keyboard. None of them adds anything to the contract: each ends with an action that is already there.

`method/drive.py` gives a session the same thing: it clicks, types, changes the size, and sees the image after its gestures. The interface stays open from one call to the next, and reloads when one of its files changes. It closes with `close`, together with the one connected to the real app, when the agent using it stops, or after `IDLE` minutes without a gesture; the next call says why. A request outside the contract, or an error, is reported along the way.

Each has their own: the session's gestures don't show in the person's page. Its changes do.

#### One address, one page per branch

The test page has a single address per machine, `http://127.0.0.1:8791`, however many pieces of work and apps there are (`method/workshop.py`). Running `window.py` from a second folder adds it to the page that is already open. If another program holds that port, it takes another one and says so.

| Page | Content | Updated |
|---|---|---|
| A branch open in a folder on this machine | The files as they are, even uncommitted | On every file written |
| A branch announced from elsewhere (cloud, another machine) | Its last push | On every push |
| **Ensemble** (Together) | The main branch and every announced piece of work, merged | On every commit here, on every push from elsewhere |

Each page shows the name of its work, its branch, its age and the files touched. It has its own address: you can keep several in browser tabs.

"Ensemble" touches no branch and no folder: the merge happens in git's objects (`git merge-tree`, git 2.38 or later). A piece of work that changes the same lines as another is left out, and the page names both. Two pieces of work that change the same files without contradicting each other are flagged "à vérifier" (to check). Separate work only goes in if you tick it.

The server lives as long as someone is looking at the page; with nobody for `IDLE` minutes, it closes by itself. `window.py --stop` closes it right away. It listens only on this machine. `--port=<n>` opens a single page, as before.

### Connected to the real app

On a Mac where the app is built, the same page can really talk to it:

```bash
python3 method/window.py example/contract/app-outside.json --real
python3 method/drive.py example/contract/app-outside.json --real "click New Task"
```

A web page can't reach a program. So the page's server acts as the go-between (`method/connect.py`): it launches the app hidden, on its made-up data, and passes every request on to it. A WebSocket would add nothing here: the page and its server are on the same machine, and ordinary requests are enough, with nothing to install.

**Nothing to add to the app.** It is queried as `mac_side.py` queries it: `launch` in the manifest, then the `neuf` and `message` bench commands. On opening, a handshake reads every object of the contract, and the page makes do with the answer:

| The app | The page |
|---|---|
| Returns an object, even one that departs from the contract | Shows it as is; judging it is `mac_side.py`'s job |
| Doesn't know an object or an action | Simulates it, and says so |
| Runs an action without answering | Treats it as done, and reads the objects again |
| Changes by itself | Sees it at the next read (`RELIRE`, `fake-mac.js`) |
| Isn't built, or stops | Carries on in front of the fake Mac, saying why; reloading the page tries again |

An app that has its own fake Mac can be connected too, with or without a contract ("An app that already has its own fake Mac").

**`sandbox`, to lock the app in a sandbox.** Test data in a throwaway folder isn't always enough: macOS serves contacts and the calendar through services, whatever the folder. With `"sandbox": true` in the manifest, the hidden app runs under the restrictions of `method/sandbox.sb`: in the home folder, it can read only its own repository; it writes only to temporary folders; it can reach neither contacts, calendar, clipboard and keychain, nor the network. Turn it on as soon as the app can read real data. The app can then no longer do anything "for real".

`launch` can name a small program that launches the app and translates the bench commands for it, if the app's bench speaks another language. At the end, everything it launched stops with it.

An action that acts outside the app (`outside` in the contract) only does so if you ask: "for real", in "Choose Outcome" or with `outcome <action> > for real`. It is real in the full sense: the email goes out, the microphone turns on.

The connection stays on the machine. An exported page, opened from a link, stays in front of the fake Mac: the browser forbids it from reaching another server. A cloud session leaves that part to a session running on the Mac. One app per server: two pages open at the same address share it.

### A window made of several web views

When the window is assembled in Swift, writing that assembly again as a web page for testing would make it live in two copies, which would drift apart. So the manifest names the pages, instead of one entry point:

```json
"composedWindow": {
  "title": "Tâches",
  "pages": {"listes": "frame-side.html", "barre": "page-bar.html", "centre": "page-center.html", "detail": "page-detail.html", "calques": "page-layers.html"},
  "dependsOn": ["ouverte?", "modale?", "confirmation?"]
}
```

Where each page goes comes from the recording (`placements`), taken on the Mac by the bench, in every scene and every window shape: the page, its subject if the same page appears several times, its frame in points from the top-left corner of the content, its stacking rank, and whether it is visible. A page absent from a scene has no placement: its frame disappears, and comes back fresh when the page comes back, like a view that SwiftUI recreates.

```json
{"scene": "detail", "size": [620, 440], "fullScreen": false, "pages": [
  {"page": "listes", "cadre": [0, 0, 72, 440], "z": 0, "visible": true},
  {"page": "centre", "cadre": [72, 52, 548, 388], "z": 0, "visible": false},
  {"page": "detail", "cadre": [72, 52, 548, 388], "z": 1, "visible": true}]}
```

After an action, the window is rebuilt at once, from the state and not from the starting scene: the placements are those of a recorded scene where the objects in `dependsOn` have their current values (`objet?`: only whether it is present or empty). Between two recorded sizes, or in a state no scene shows, the placement isn't known: the test takes the nearest one, by state, then by size, then by scene name (the order in which the recording lists its scenes doesn't matter), and says so ("place des pages non vérifiée", page placement not checked), without calling it either a fault or a proof.

The placement recording is part of M3 like everything else: a real window that places its pages differently from the day of the recording makes the recording stale, and the test rejects it (the mutation run of `mac_side.py` checks this with an "M3 places" break, a page shifted by 10 points).

On the Mac side, the app opens its other pages with the bridge's `Fenetre.page(_:transparente:)`, which connects them to the same core, and places them in its own content view (SwiftUI or AppKit). `mac_side.py --record` goes to each scene, then gives the bench the command `places <width> <height> <full screen>` for each shape in the manifest: the bench sets the hidden window to that size, lets the layout settle (two identical readings in a row), then returns each web view, in the order in which they overlap. A page's name comes from its URL, matched against the files of `composedWindow`; its rank `z` is 0 if it overlaps no page, otherwise one more than the highest of those it overlaps. `mac_side.py --photos=<folder>` also photographs the hidden window in each scene and each shape. Limits:

- full screen isn't macOS full screen: the bench tells the app it is in full screen (like `windowDidEnterFullScreen`), without the window actually going there, which would show it;
- a page is visible if neither it nor a view containing it is hidden or has zero opacity (`isHidden`, `alphaValue`, the layer's opacity); a page that SwiftUI turns off some other way counts as visible;
- the photo is made of the pages rendered by WebKit, placed where they belong: the title bar and its traffic lights aren't in it. Each page is photographed only once its document has loaded and its fonts are ready.

`method/likeness.py <app.json> <photo folder>`, without a Mac, places each photo next to the window rebuilt by Düppel, same scene, same size, and measures two differences per page: placement (the frame where Düppel put it against the one in the recording, in points; a page too many, too few, or visible on one side only) and rendering (the share of its points whose colour differs by more than `TINT`). A placement that differs, or a page of a single colour in its photo (not drawn yet), is a fault; rendering is shown without being judged, since the photo comes from the real app and the rebuilt window from the test browser. On the example's variant: 55 placements out of 55, exact to the point; rendering differs on at most 6% of a page's points, mostly because of dates written as days ("hier", yesterday, in front of the fake Mac, "13 mai" in the real app, which doesn't have the same date) and because of the focus ring.

The example's variant (`Taches --composed-window`, `example/Sources/Taches/FenetreFaite.swift`) places its five pages with SwiftUI. A SwiftUI view set as the content view gives the window its own minimum size (0×0): so it is placed inside an AppKit view.

`example/contract/app-window.json` tests this way the same interface made of five pages: the lists on the left, the bar at the top, the centre, the details next to the centre or over it when the window is narrow, and the layers over the whole window, with a transparent background, while a modal is open.

### An app with several windows

An app can open one of its objects in an extra window: a note, a recording, a task. For Düppel, it is a scene like any other, with its own page and size. The manifest says so:

```json
"extraWindows": {
  "detached task": {
    "entry": "task.html?id=$id",
    "object": "detached",
    "close": {"action": "task.closeDetached", "args": {"id": "$id"}}
  }
}
```

- The key is the scene of the checks where the window is open. `entry` is its page.
- `object` is the list in the contract that says which windows are open, and `$id` takes the `id` field of the one shown.
- A fake Mac that stores its objects by page writes `page/objet` (`cadre/fenetresAPart`): the list is looked up under that name, then under the page, then at the top level, as the recording read it; only the last part is in the contract.
- `close` is the action that closes it.
- `from` saves writing one more scene: this one takes the state of another scene of the recording, shown in the other window.
- `size`, `minSize` and `trafficLights` come from the recording, measured on the real window. An app that has its own fake Mac writes them here.

**The core says which windows are open, and the app follows.** Deleting a task removes it from the list, so its window closes. The rule is then checked through the contract, like the others, without touching a window. On the Swift side, each window is a `Fenetre` on the same `Pont`, which answers all of them (`example/Sources/Taches/FenetresAPart.swift`).

Three tools use it:

- **The interface test** opens that scene's page on its own and clicks everywhere in it. Its shapes are those of the manifest, with two exceptions: the first is the size at which this window opens, and "la plus petite" (the smallest) is its own. Screenshots, comparison and contact sheets do the same.
- **`mac_side.py`** checks that the app has as many separate windows as the core says, after each scene and each check, and that each one's page talks to the core (M4).
- **The test page** shows these windows over the main one, in front of the same fake Mac: what you do in one shows in the other. A bar above each one moves it and closes it. For this, the manifest must give `object`.

Where the windows sit on screen, and which one comes to the front, isn't tested: that is macOS's business.

### An app without a main window

For `mac_side.py`, the main interface is the first window the app opens. A menu bar app often opens a hidden working page first, with no text (sounds, notifications), and only shows its interface, preferences for example, on request. Judged on the working page, it would fail M4 for no reason. The manifest then says where its interface is:

```json
"main": {"open": {"action": "preferences.ouvrir", "args": {}}}
```

- **`main`** makes the tool look for the entry page (`entry`) among all open windows, the first one as well as the others. `{}` is enough when it is already open at launch.
- **`open`** is the contract action that opens it, run at the end of the pass, after the reset. M4 is then judged on that page, and the minimum size and traffic lights of the recording are its own.
- **`"main": false`**: the app has no main interface. M4 judges only its separate windows, and the recording measures no main window.
- With `main`, only windows that show a page from `extraWindows` count as separate windows: the working page isn't one.

Without `main`, nothing changes. A silent first window says so in its M4 fault, with the manifest key to write. The Electron and Tauri bridges follow the same rule: for Tauri, the first window is the one called `main`, otherwise the first by name.

### Window shapes

What sets a Mac app apart from a web page is its window. You shrink it, enlarge it, switch it to full screen. So the interface is tried in several shapes, which the app chooses, including the minimum size allowed.

Full screen isn't just a large size: the three coloured buttons at the top left, the *traffic lights*, disappear. In a window, the interface leaves room for them; in full screen, it takes that room back. So rule R5 only applies in a window, and the interface learns from an object of the contract which case it is in.

### The mutation run

A test that finds nothing may mean that all is well, or that the test is blind. So each tool has a `--mutate` option, which deliberately plants one break per rule (a veil over the whole page, swallowed clicks, a made-up message…) and checks that each one is caught. Against the fake Mac, the mutation run removes an action's rule and checks that the check for that action fails. Run it again whenever you change the tools.

### Wait for an effect, never a delay

"Click, wait half a second, look" works on an idle machine and fails on a busy one. The failure then says the app is broken, when the computer was just busy. You lose trust in the test, then stop listening to it.

The tools here wait for the effect itself. On the Mac, the app acknowledges each command once it is done. In the browser, the page watches itself: it looks until the screen changes, then until it stops moving. There is a limit, so as not to wait forever for something that won't happen; only a dead click reaches it.

## The Mac side, without taking over the screen

The app has a test mode, the *bench*. In it, the app starts with no icon in the Dock and can't become the active app. It creates its real window, with the real interface inside, without ever showing it. It then obeys written commands, one line each (`methode/pont/Sources/Pont/Banc.swift`).

A `message` command comes in through the same function as the page's messages. So the test goes through the real path, with no page and no mouse. Five rules:

- **M1** each object returns what the contract declares;
- **M2** each check changes exactly the objects it announced;
- **M3** the recording is up to date: if the app answers differently from the day of the recording, the fake Mac is imitating an app that no longer exists;
- **M4** the real interface, in the real hidden window, does reach the core, and each of its nested pages shows what the core answers it;
- **M5** no visible window, no focus taken, at any moment of the test: the fault names the window, and the command after which it appeared.

macOS itself can bring the hidden window onto the screen: as soon as some text is selected in it, WebKit attaches the Writing Tools button to that window, which shows it. The bench refuses that button, and only that one (`sansPastille`, `Banc.swift`). A bench that doesn't use `methode/pont` must guard against it itself.

Some machines show no page at all: a session locked in a sandbox, for example. An empty interface there doesn't put the blame on the app. A control page, with nothing from the app, tells the two apart: if it stays empty too, the output says so ("poste", the machine) and says where to go instead. In the same way, `installer` tries everything it has to write before copying anything.

## Using it

On a Mac, with Xcode or its command line tools:

```bash
swift build --package-path example
python3 method/mac_side.py example/contract/app.json
```

After an intended change to the core or the contract, `--record` rewrites the recording and the expected effects. Read them over before keeping them: they become the reference.

Everywhere, Linux included:

```bash
python3 method/fake_mac.py example/contract/app.json
python3 method/interface.py example/contract/app.json
```

`example/contract/app-frames.json` tests the same interface made of three pages: the top bar and the layers in `frames.html`, the lists and the centre each in its own frame.

`example/contract/app-window.json` tests the same interface made of five pages that the Swift code assembles, with no host page ("A window made of several web views").

On Linux, WebKit installs itself the first time. So the cloud environment must be able to download it, from one of these two sources:

- the site of Playwright, the tool that drives the browser: `cdn.playwright.dev` or `playwright.download.prss.microsoft.com`;
- failing that, its official Docker image, on `mcr.microsoft.com`. The tool switches to it by itself and doesn't need Docker, but the download is heavier (866 MB, the size read from the registry for version 1.66.1).

PyPI and the distribution's package repositories must be reachable too. If everything is refused, the test stops and says so. Chromium doesn't replace WebKit: it is a different engine.

Before a change, its consequence:

```bash
python3 method/plan.py example/contract/app.json "Grey dates => example/interface/tasks.css" "Pin a task => tasks.pinned, task.pin"
```

Pending changes, to add and then read in the test page's bar:

```bash
python3 method/pending.py example/contract/app.json --add "Pin a task at the top of its list"
```

At each change, the difference from the last commit; `--quick` sticks to the screens, and scene names to those scenes:

```bash
python3 method/compare.py example/contract/app.json --expect=none
python3 method/compare.py example/contract/app.json --expect=change --where=calendar --quick
```

Every screen, in every setting:

```bash
python3 method/tour.py example/contract/app.json
```

The website's screenshots, at each version:

```bash
python3 method/screenshots.py example/contract/captures.json
```

Inconsistencies, the same thing written or drawn in two ways:

```bash
python3 method/inconsistencies.py example/contract/app.json
```

To take the controls, a session first, then a person:

```bash
python3 method/drive.py example/contract/app.json "click New Task" "click Title" "type Water the plants" "key Enter"
python3 method/window.py example/contract/app.json
```

`interface.py --serve` opens the same interface, without those two states, in an ordinary browser, in front of the fake Mac, to look at it and use it.

### Working together

Several agents can change the same app at the same time, some in the cloud, others on a machine. By default they work **together**: each knows what the others are doing, pulls their work as it goes and pushes its own. Conflicts are settled one by one, while those who caused them are still around, and not all at the end.

```bash
python3 method/together.py example/contract/app.json --announce "Redo the calendar"
python3 method/together.py example/contract/app.json --pull
python3 method/together.py example/contract/app.json --push
```

| When | Op | Effect |
|---|---|---|
| On arrival | `announce` | The others know who is doing what |
| Before each small step, then once that step is committed | `pull` | The others' work is merged here. Pulled before writing, it avoids the conflict |
| The app still holds up (`comparer`, `interface`) | `push` | The others can pull it |
| Finished | `done` | It stays to be pulled until the main branch has it |
| Abandoned | `drop` | Nobody will pull it any more; the commits stay on the branch |
| At any time | no op | Who is working, on which files, what is left to pull, what overlaps |

**It is git branches, and nothing else.** Each agent keeps its own, because a cloud session is often allowed to push only that one; they pull from one another and end up carrying the same work. An announcement is a small file in the `work/` folder, next to the manifest (or in `travaux/`, where a project set up before already has it). A branch with no announcement is never pulled: the repository's old branches don't come back.

**What gets written and what goes out.** Each op commits on the current branch and pushes it to the remote repository; `pull` also merges the others' work into it. The announced sentence becomes a file in `work/` and a commit message: in a public repository, everyone can read it. Every call to `ensemble`, with or without an op, fetches the branches of the remote repository and stores them separately (`refs/duppel/*`); `pull`, like the test page that reads them again every `RELEVER` seconds while someone is looking at it, also completes a shallow clone, without which nothing can be merged. The other tools don't use the network and write nothing to the repository: the news they give dates from the last call to `ensemble`.

**Never on the main branch without being asked.** The ops refuse there, without committing or pushing anything: the agent takes a branch of its own (`git switch -c <name>`). `--main` allows them there, only if the person asked to work on it.

**Separate, only on request.** `--announce "New navigation" --separate="<reason>"`: nobody pulls this work, and it pulls only the main branch. The others see it, with its reason. `--rejoin` brings it back. An agent that would find it safer to isolate itself suggests it; it doesn't decide it.

**To see** every piece of work, one by one or merged: the test page, "One address, one page per branch".

**In a conflict**, the tool leaves the merge open and says what each side meant to do. The agent keeps both intentions, commits, and runs `--pull` again. The pending list merges by itself; two changes that had the same ref get two, and this is reported.

Over MCP, the news comes without being asked for: each tool's answer ends with what there is to pull and what overlaps.

Worth knowing:

- between two machines, work arrives with each push, not with each keystroke; and an agent finds out when it uses Düppel;
- git sees two hands on the same lines, not two ideas that contradict each other in two files: hence the check between `pull` and `push`;
- delivering a branch also delivers the work pulled from others, even unfinished. `done` reminds you of this, with the names;
- two agents in the same folder share the same files: commit often, with explicit paths.

### Who runs what, when an AI builds the app

| What changes | Where the AI works | What it runs |
|---|---|---|
| The interface | In the cloud, with no Mac | `drive.py` during, `compare.py` after each change, `fake_mac.py` and `interface.py` before delivering |
| The core, without changing its answers | On the Mac | `mac_side.py` |
| The contract | On the Mac first, then in the cloud | `mac_side.py --record`, a fake Mac rule, then the other two |

The recording is kept with the code. It is what travels from the Mac to the cloud: an AI that opens the repository on Linux has what it needs to try the interface, without asking anyone for anything.

### From another project, over MCP

A project doesn't need to know about this folder: it asks. On a machine, once for every project:

```bash
claude mcp add --scope user duppel -- python3 <path to this repository>/method/mcp_server.py
```

Then tell a session, in any project: "Use Düppel to test this app."

| Tool | Role |
|---|---|
| `guide` | Where to start, whether the app is a good fit, and each section of this text |
| `plan` | Before a change: instant in the web, or a rebuild |
| `together` | Several agents working together: who does what, pull the others' work, push your own |
| `pending` | Changes not yet in the app, web or rebuild, and the person's go-ahead |
| `install` | Copy Düppel into the project, place its skill there and declare it in its `.mcp.json`. A cloud session, which only has that project, then has it too |
| `compare` | Before and after a change, with images of the differences |
| `screenshots` | Retake the website's screenshots, described once |
| `drive` | Take the controls of the app, with pointer and keyboard |
| `window` | Open the test page on the person's machine, every branch at the same address; or write the interface out as files, for a link |
| `symbols` | On a Mac, draw the system icons the interface asks for, and keep them with the app |
| `fake_mac`, `interface`, `mac_side` | Run the test and return its output, or its mutation run |
| `tour`, `inconsistencies`, `configure` | See every screen; bring together what is said or drawn in two ways; say what an app is still missing |

Each tool runs the program of `method/` that bears its name (`drive`, `drive.py`). The tools and the programs had French names until 31 December 2026 (`prevoir`, `piloter.py`…): the former tools are still listed and still answer, with the same arguments under their former names too (`method/former-names.json`), and each former program is still there, as a file that runs the new one. The folder itself was called `methode/` until then: every former path in it (`methode/serveur_mcp.py`, `methode/fake_mac.py`…) still runs the program it named.

Running `install` again updates the copy, without overwriting a file changed in the project.

`guide` and `install` first state the version served: the commit of the clone the server runs from and, if its repository can be reached, how far behind `main` it is, with the command that catches up. The clone is read, never updated, by the server. Offline, or from a project's copy, they say this is unchecked. The check starts at launch, on the side: the server answers at once, and waits for it at most `VERSION_WAIT` seconds (`method/mcp_server.py`).

### Suggesting an improvement

A fault in Düppel, a case it doesn't cover or a step that takes too long is fixed in its repository, `gildasfremont/duppel`, not in a project's copy: the next update wouldn't carry the fix. Open an *issue* on that repository, with:

- the command you ran and its output;
- the result you expected;
- the version, which the `guide` tool and a project's `COPY.json` file give.

Describe the case on the example app or on a made-up object: the *issue* is public, and no name, screen or data from a project belongs there. An agent asks the person before opening one on their behalf.

## Using it for another app

`method/` doesn't change. The app provides the rest:

| To provide | Example |
|---|---|
| A manifest: how to launch the hidden app, where its files are, its layers, its window shapes, the files that get compiled (`scope`) | `example/contract/app.json` |
| The contract, the checks | `contract.json`, `checks.json` |
| The effect of each action, in short | `rules.js` |
| Made-up data | `example/data/tasks.json` |
| If needed, the simulations and the data sets for filling in forms | `example/contract/outside.json`, `outside-rules.js` |
| A core that answers three functions: read, run, start fresh | `example/Sources/Coeur/Taches.swift` |
| An interface that goes through a single file to talk to the core | `example/interface/pont.js`, to copy |

### Setting up, the first time and after an update

```bash
python3 method/configure.py example/contract/app.json
```

The tool reads the manifest as it is, even if missing, and says setting by setting what is in place (✓), what remains to do (→) and what is a choice (·), with the section to read. You adjust, run it again, until nothing is left to do.

It knows neither what was done before, nor from which version. So an app connected long ago gets the same list as a newcomer, minus what it already has. To update it, ask a session in its project: "update yourself to the latest Düppel". It takes the latest version (`guide` says how far behind it is, `installer` renews the project's copy), then calls `configurer`.

**A change to Düppel that asks something of apps is added to `method/configure.py`**, as one more setting, in the same commit. Never an instruction written for a single app: the next one wouldn't see it.

The tool reads, it tries nothing: that the real app answers is proved afterwards, by `cote_mac`, `interface` and `piloter`.

### The core and its single passage

For a core in Swift, the `methode/pont` package provides the passage, the window and the bench. For a core written some other way, it must speak the same language on its input and output, described at the top of `Banc.swift`.

### A core built with Tauri

A Tauri 2 app is tested on both sides: `cote_mac` queries its real core, hidden, and `interface.py` tests its pages in front of the fake Mac, with no hand-written link adapter.

The same test also runs on Linux, with WebKitGTK, to check the core without a Mac: in the cloud, `xvfb-run -a python3 method/mac_side.py <app.json>`, once the app is built (`libwebkit2gtk-4.1-dev`, through apt). A GTK window has no traffic lights and its minimum size can't be read back: these measurements are taken from the recording, and the output says so; only a Mac judges them. A first recording taken on Linux leaves them empty; until the pass on a Mac, the manifest provides them (`"window": {"trafficLights": […], "minSize": […]}`), and the interface test says which one is missing. This doesn't make the app a Linux app: it only gets compiled there.

The app launched by `cote_mac` must carry its pages inside it. An app whose `tauri.conf.json` has a development URL (`devUrl`) goes and fetches it when built with `cargo build`: build it with `--features tauri/custom-protocol`, as `tauri build` does.

The app adds the `methode/pont-tauri` plugin, as in `example/tauri/`:

- `.plugin(duppel::banc(…))`, which receives what it needs to go back to the starting data;
- `duppel::noter(…)` around `generate_handler![…]`, to know what its pages ask for;
- `.visible(!duppel::essai())` and `.focused(!duppel::essai())` on every window it creates. Launched without `--banc`, the app sees no effect from any of this.

A page that shows its own window (`getCurrentWindow().show()`) or takes focus asks in vain during the test: the bench refuses those requests from pages (`core:window:deny-show`, `deny-set-focus`), their promise is rejected and the window stays hidden. The core isn't held back: a command that shows a window from Rust shows it, and that is an M5 fault.

The plugin follows the app's Tauri version, from 2.11 to 2.13 (tried): adding it doesn't change the version.

A core that finishes an action after returning it (it hands it to a separate thread, a timer) is read too early: the test sees it from one pass to the next, as an M3 fault that keeps coming back without any change to the app. The starting data can avoid this (a stopped timer); otherwise, the command must answer once the effect is done.

Its manifest has `"tauri": true`. Each object and each action of the contract is then a command of the same name, in Rust style: `task.openDetached` is `task_open_detached`. When a name doesn't follow this rule, the manifest says so: `"tauri": {"tasks": "list_tasks"}`. A command rejects by returning the error code as its error (`Err("not-found")`).

In the interface test, the page has no Tauri: the method puts in its place what Tauri puts there (`method/link-tauri.js`), which the `@tauri-apps/api` library calls, as does a page that does without it. An object's command reads it, any other runs the action, and a rejection rejects the promise with its code. Listening to the event named after an object's command (`listen("tasks", …)`) means watching it: the event arrives on every change, as the core emits it (`app.emit("tasks", …)`). A command the contract doesn't know goes out under its name, and that is an R3 fault. Tauri's plugins (`plugin:log|log`, `plugin:window|is_maximized`…) aren't the app's core but the system: the page answers them itself, like a hidden window that doesn't move ("no" to a question, nothing to a request, its single window when it looks for the others). The entry page is served in its place in the interface, as Tauri serves it: what it loads next to itself is found there.

The request comes in through the Tauri function that receives the pages' requests (`on_message`): same commands, same arguments, same permissions. `places` (a window that the app assembles from several pages) isn't available for Tauri.

### A core built with Electron

The Mac side also works with an Electron app: `cote_mac` queries its real core, hidden. The same test runs on Linux, to check the core without a Mac: `xvfb-run -a python3 method/mac_side.py <app.json>`, once Electron is installed (`npm install` in the app's folder). Electron doesn't say where a window's traffic lights are: on a Mac, the bench measures them on the real window (`feux.m`, compiled on the first test with Apple's tools); on Linux, or without those tools, they are taken from the recording, and the output says so.

The app adds the `methode/pont-electron` module, as in `example/electron/`:

- `duppel.banc({neuf})`, before its first `ipcMain.handle`, with what it needs to go back to the starting data; the bench thus keeps hold of each handler, and notes along the way what the pages ask for;
- `show: !duppel.essai()` on every window it creates, and `if (!duppel.essai())` in front of every `show()` it calls itself (a window created hidden, shown on `ready-to-show`). Launched without `--banc`, the app sees no effect from any of this.

During the test, the bench holds back whatever would come onto the screen: a window the core shows or brings to the front (`show()`, `focus()`…), a system dialog (`dialog`), a URL or a file opened in another app (`shell`). None of it takes effect, and it is an M5 fault, with what asked for it. A dialog held back never answers: the action waiting for it goes no further. An app written as ES modules (`import`) takes the bench the same way: `import duppel from "…/pont-electron/index.js"`, and the call to `banc` before any `ipcMain`.

Its manifest has `"electron": true`. Each object and each action of the contract is then a channel of the same name (`ipcMain.handle("task.openDetached", …)`), which receives the contract's arguments as a single object. When a channel has another name, the manifest says so: `"electron": {"tasks": "list-tasks"}`. A channel that takes its arguments one by one names them, in order: `"electron": {"reglage.changer": {"channel": "save-setting", "args": ["cle", "valeur"]}}`. A channel rejects by throwing an error whose message is the error code (`throw new Error("not-found")`). A channel with no answer (`ipcMain.on`, which the page calls with `ipcRenderer.send`) is an action like any other.

Channels that a library puts between the page and the app, rather than the core (the `electron-log` log, `__ELECTRON_LOG__`), are named in `"horsCoeur"`: neither the core test nor the interface test judges them, and, in the interface, nothing answers them.

The request comes in through the handler the app gave to `ipcMain.handle`, with the main page as sender: same channel, same arguments, same checks. `places` isn't available for Electron.

The interface is tested in Chromium, Electron's engine, with no hand-written link adapter: the same manifest is enough.

```bash
python3 method/interface.py example/electron/app.json
```

The app's preload (`preload.js`, next to the manifest; otherwise `"preload": "<path>"`, a `.mjs` for example) runs as is at the top of each page, before it, as in Electron. What it imports runs with it, as ES modules (`import`, `export`) or as CommonJS (`require`): its neighbouring files and the packages in its `node_modules`, found the way Node finds them (`method/preload.py`). What it asks of `electron` talks to the fake Mac (`method/link-electron.js`):

- `contextBridge.exposeInMainWorld` puts its object on the page, frozen, as Electron does;
- `ipcRenderer.invoke(channel, args)` becomes a read if the channel is an object of the contract, an action otherwise, under the name the manifest gives. A rejection rejects the promise with an error carrying Electron's message: `Error invoking remote method 'task.delete': Error: not-found`;
- `ipcRenderer.on(channel, f)` watches the object of the same name: `f(event, value)` on every change, never on subscription.

A channel that isn't in the contract goes out under its name, and is judged an R3 fault. The page has no Node: a Node module (`fs`, `path`, `node:…`) loads, and the first thing the preload uses from it throws a fault that names it, `duppel : le preload se sert de fs.readFileSync, de Node, que la page n'a pas`; the rest of the preload runs. A `require` with a computed name, or a file that can't be found, also throws its fault. Other apps stay in WebKit, the engine of their web views.

The security rule the page declares (`Content-Security-Policy`) doesn't apply in the test: it would refuse what the test puts into the page (the font, the materials). So a page that runs into it by itself doesn't show it here.

This imitated link has been compared with real Electron, on two preloads: the example app's, and a preload written as ES modules that imports a neighbouring file and three npm packages, as CommonJS and as modules. The same page sees the same thing in both, rejections and changes included.

### An app that already has its own link

An existing app often has its own passage to the core, under a name other than `mac` and with messages of a different shape. It keeps it: its manifest declares it, and the interface test adapts to it without changing anything in the page.

- **`lien.nom`**: the link's name in `webkit.messageHandlers`.
- **`lien.traduction`**: a small file that converts the app's messages into the method's shape, and the answers the other way (`window.LIEN`, described at the top of `method/fake-mac.js`). It is used only by the test. What goes to the Mac is judged after conversion: a message the adapter can't read is an R3 fault.
- **`served`**: the paths the app serves to its interface itself, such as images it generates (`/thumbnails/`). The test answers them with a neutral image, a grey square, except for system symbols ("System symbols"). A missing file outside these paths is still an R4 fault, reported by its path, once per scene; the mutation run plants one on purpose.

The example has a version built this way, `example/other-link/`: the same interface, a bridge of a different shape, an image served by the app. It passes the test through its manifest alone:

```bash
python3 method/interface.py example/other-link/app.json
```

The Mac side doesn't read this adapter: the app's bench receives and reports messages in the method's shape (`Banc.swift`).

### System symbols

macOS gives apps a library of icons, SF Symbols. A web page has no access to it: it asks the app, which draws them and serves them to it. Without an app, the test page used to show only a grey square for them. The manifest declares them:

```json
"symbols": {"path": "/img/sf-", "folder": "symboles", "size": 26, "weight": "regular"}
```

- **`path`**: the start of their URL. The symbol's name follows: `/img/sf-mic`, or `/img/sf-mic.png`.
- **`folder`**: where they are kept, to commit with the app.
- **`size`, `weight`**: the size and weight the app asks the system for. Without them, 26 points and `regular`.

Then, on a Mac:

```bash
python3 method/symbols.py <app.json>
```

macOS itself draws every symbol named by the interface, the core and the fake Mac, without building or showing anything. An ordinary word that happens to be a symbol name gets drawn too: it does no harm. Once the folder is committed, the test page shows the real symbols everywhere, including in the cloud and in the export from `window.py`.

A symbol added later:

- **on a Mac**, is drawn as soon as the page asks for it, and joins the folder. If macOS doesn't know the name, it is an R4 fault;
- **on Linux**, shows as an empty dotted frame, and `interface` names it at the end of the test. You then need to run `symboles` again on a Mac.

These drawings belong to Apple, which restricts their use to the interfaces of apps for its systems: keep them with the app, don't use them elsewhere. Other images the app generates (logos, thumbnails, photos) stay grey squares.

### Mac materials

An interface can have translucent surfaces: frosted glass, or Liquid Glass. Düppel shows them as the app shows them in its window, in the test page and in all its images. There are two cases, depending on the app.

**It asks macOS for the material**, in CSS: `-apple-visual-effect: -apple-system-blur-material`. For this, it has to turn on, in Swift, a private Apple setting (`_setUseSystemAppearance:` on its `WKWebView`); according to those who have documented it, the App Store rejects it. The manifest says so:

```json
"materials": "macos"
```

Düppel then applies each material's recipe, measured on the real thing: five frosted glasses (`-apple-system-blur-material`, and `-ultra-thin`, `-thin`, `-thick`, `-chrome`) and four Liquid Glass (`-apple-system-glass-material`, and `-clear`, `-subdued`, `-media-controls`), in light and dark. Without that line, it shows nothing in their place: macOS wouldn't show anything either.

**It writes its own blur**, with `backdrop-filter`. Nothing to declare: Düppel shows what WebKit makes of it, even in Chrome. The two browsers differ on two points, which it corrects: a `backdrop-filter` that contains `url()` draws nothing in WebKit, and the old `-webkit-backdrop-filter` spelling still works there.

Worth knowing for the app: in WebKit, Liquid Glass fills the element's whole layer, out to the end of its shadow, its outline and any children that stick out. So a glass box with a `box-shadow` has a second glass frame around it. Düppel shows it; frosted glass doesn't have this defect.

**On a Mac, images take their materials from macOS itself.** `screenshots.py`, `drive.py` and `likeness.py` have each material drawn by a real `WKWebView`, with Apple's setting, in a window placed beneath the desktop picture: nothing shows, and neither the screen nor the keyboard is taken. It receives what lies behind the material and, for Liquid Glass, what surrounds it. Elsewhere, or if macOS can't (screen asleep or locked, screen recording refused, setting gone, no answer within 30 s), the whole image follows the recipes, and the tool says why. `compare.py` keeps to the recipes, on purpose: an image to be compared with another must depend neither on the machine nor on its screen.

Limits:

- in a test page opened in Safari, Liquid Glass has neither its distortion at the edge nor its adaptation to the background, because Safari can't reproduce them. Chrome shows them, and so do Düppel's images;
- in dark mode, the Liquid Glass recipes stray further from the real thing than in light mode; drawn by macOS, it is as close to the real thing in both themes. On a large glass box in the example app, it isn't yet closer than the recipe ("Evidence");
- drawn by macOS, a material costs about half a second per image and per material, on a busy Mac;
- a page that doesn't state its `color-scheme` stays light in a real `WKWebView` without Apple's setting, but turns dark in the test WebKit when the theme is dark;
- the material that a native view places behind the page, letting the desktop show through, isn't visible. Photographed on its own, the window has only a fixed tint there: the app can give it as its page's background outside the Mac;
- the colour macOS gives to text placed on a material (`-apple-system-vibrancy-…`) isn't reproduced: the browser console says so;
- in a window made of several web views, Düppel shows the views placed beneath through a material, as macOS does (checked);
- the material's name must be readable in the interface's files: `-apple-visual-effect`, as is.

### The system font

`system-ui` and `-apple-system` give San Francisco on a Mac, and another font elsewhere. The one on Linux machines is 5 to 25% wider, depending on size and weight (measured with DejaVu Sans): a text that fitted in the app overflowed in the test, and the other way round.

Nothing to declare:

- **on a Mac**, the test page shows the real one. It has the same widths as in the app; Chrome, which doesn't know `-apple-system`, gets `system-ui` instead;
- **elsewhere**, Düppel takes Apple's font from `prive/police-apple.woff2`, if it is there. macOS tightens or loosens its text depending on the size; the font has been given that adjustment, which nothing would apply outside a Mac;
- **without that file, and in an exported page**, a substitute, `method/font.woff2`: the glyphs of Inter, a very close free font, at the same widths, tracking included.

`ui-monospace`, the monospaced version (SF Mono), has its substitute outside a Mac, exports included: `method/font-mono.woff2`, the glyphs of JetBrains Mono, a free font (its licence is next to it, `method/font-mono-licence.txt`), at the width of SF Mono, weight by weight. In a monospaced font, every character has the same width, proportional to the size: each character is centred within SF Mono's width, without changing its design.

Fields, buttons and menus that the app doesn't style take, outside a Mac, the size of the Mac's: the system font at 11 points, buttons with no top or bottom padding, single-line fields with 2 points above and below. These rules have no weight and are placed at the top of the page: the app's slightest rule on a control wins, and a control it styles doesn't change. Against real macOS, they remove 76% of the size difference in Linux WebKit and 43% in Chrome (measured on 31 December 2026). They are still drawn by the browser, flat, without the Mac's relief; a menu is still taller than the real one in Linux WebKit (25 points instead of 18).

Apple's licence allows San Francisco for mocking up an app meant for its systems, and forbids redistributing it: it isn't provided here. The licence of the substitute, Inter's, is next to it: `method/font-licence.txt`.

Limits:

- both have Latin letters, accents included, and punctuation. The rest (Cyrillic, Greek, Arabic, Chinese…) keeps the machine's font;
- the italic is the same font, slanted;
- `ui-rounded` and `ui-serif` aren't replaced;
- Chrome knows neither `ui-monospace`, `ui-rounded` nor `ui-serif`, even on a Mac.

### An app that already has its own fake Mac

It keeps it as well. Its manifest names it, and `method/fake-mac.js` isn't used:

- **`fakeMac`**: its files, in order. The last one, the adapter, gives `window.FAUX_MAC` what the tools ask of it: `recus` (the requests received, in the method's shape), `poser(objet, champ, valeur)`, and if there are layers, `ouverts()` and `fermer()`. A nested page loads the same files: without a `FAUX_MAC` of its own, the adapter does nothing there. For `drive.py`, `monde` (or, if it is stored differently, `lire`) and `faire` are used as well.
- **`window`**: `trafficLights` and `minSize`, if the recording doesn't have them.
- **`contract`, `checks`, `rules`, `launch`** become optional. Without them, `fake_mac.py` and `mac_side.py` don't apply, and requests to the Mac aren't judged (R3): the app has its own tests for that. The tool says so.

To connect it to the real app (`--real`), the manifest adds `launch`, and the method grafts the connection onto this fake Mac, which stays in place. If its objects and actions don't have the contract's names, or if there is no contract, the adapter adds:

- **`objets()`**: the names of the objects to read, as the app understands them. Without a contract, it is required;
- **`accorder(vrai)`**: stores the values received in the fake Mac, `{name: value}`, then refreshes the page;
- **`simuler(action, args)`**: plays the action in front of the fake Mac, when the app doesn't know it or no longer answers;
- in message handling, an action goes through `demander(action, args)`, and an object read with a key through `lireAuVrai(objet, params)`, as long as `vrai` isn't null.

A fake Mac of a common shape does without this adapter: the manifest describes its shape, and the method writes the adapter itself. This is the case of a world **stored by page**, `{page: {object: value}}`. The manifest adds **`pages`**, and the fake Mac only needs:

- `monde`, stored that way, and `page`, the page being shown, if it keeps it separately;
- `faire(action, args)`, which returns `{valeur}` or `{erreur: {code}}`;
- `recevoir(m)`, which goes through `faire` for each action, whatever the shape of its messages (`{action, num, …}` for example).

`pages.names` says under which name the real app serves an object: `page/object` (the default) or `object`. `pages.shown` names the real app's object that says which page is shown, or its field (`screen.view`). Without it, the fake Mac would believe the starting page was still shown: once the app has stopped, the first click that leads back to it would change nothing. The method reports this when the fake Mac has a `page`. An action goes to the real app first, then the message is replayed in front of the fake Mac, whose `faire` returns what the app answered: the answer, and the page it reports, keep the app's shape. An object read with a key stays the recording's. `example/per-page/` is one of these, without a single line of adapter.

An app that serves an object only on some screens rejects it on the others with the code `ailleurs`: the object is then neither shown nor reported as simulated.

A recording made without `mac_side.py` often has no `paths`. To bring the real app to a scene all the same, the manifest provides them, in the app's action names: `"paths": {"calendar": [{"action": "screen.go", "args": {"view": "calendar"}}]}`, or the name of the file that holds them. At each start, the connection resets, then plays the scene's path; the recording's path, if there is one, comes first. A scene with no path, neither in the recording nor in the manifest, starts from the app's starting state, and `drive.py` says so.

**Without a contract, actions that act outside the app are stated in the manifest**, `outside`: `{action: what it does for real}`. They then stay simulated, like those `outside` marks in the contract, unless asked "for real", and the page says so. With neither `outside` nor `sandbox`, every action goes to the real app, email and microphone included: `window.py` and `drive.py` warn about it, without blocking. With a contract, `outside` doesn't apply: `outside` is what marks them.

`visiter`, `comparer`, `interface`, `piloter` and `fenetre` then work on it. `example/contract/app-own-fake.json` is the shortest version; `app-own-fake-connected.json` adds `launch` and an action outside the app, the help; `example/per-page/app.json` is an app whose fake Mac is stored by page, with messages of a different shape.

An order that avoids building everything before seeing anything: one object and one action first; the contract, the Mac side, the recording; then the fake Mac rule and the interface test; then the other objects.

## Limits

**What stays with the Mac, and these tools don't check:**

- the window itself: moving it, resizing it with the mouse, actually entering full screen;
- the system menus, the Dock, notifications, menu bar shortcuts;
- the permissions macOS asks for (location, files, accessibility);
- any action that takes over the screen, such as opening the browser. The contract marks it `outside`, with the reason, and it is counted as untested.

**What the interface test can't tell:**

- whether the interface is beautiful, clear, or well written; it says that it holds up;
- whether a click does *the right thing*: it checks that it does something, and that the request is in the contract;
- keyboard, drag and drop, double-click, right-click: `drive.py` plays them, with a session watching;
- the list a `<select>` opens, drawn by the system;
- a nested page from another origin: the browser won't let anyone read inside it, so it isn't tested;
- in a window that the Swift code assembles, page placement between two recorded sizes, or after an action that leads to a state no scene shows: the nearest one is used and reported as unchecked; a view in the window that isn't a web view (a native toolbar) isn't rebuilt;
- the differences between WebKit on Linux and on the Mac. The system font has a substitute with the same widths, to within about 1% ("The system font"); a text fitted to the pixel can still fit on one side and overflow on the other.

**What the comparison can't tell:**

- whether a difference is the right one: that is for the session to judge, then the person;
- a change that needs several clicks in a row, or a click in a window shape other than the first: the comparison plays one click at a time, two controls per kind, and the same control in two scenes at most. Going further is done with `drive.py`;
- the Mac side: a change to the core only shows here through a new recording.

**Out of sight of the inconsistency search:**

- a single badly drawn screen, or an inconsistency in a place no scene of the recording shows;
- a sentence of the interface that the core provides: it passes for data;
- two different words for the same thing ("Supprimer", "Effacer": Delete, Erase);
- the space between two blocks, and the look in a shape or theme other than the first ones.

**Out of sight of the tour:**

- a screen that isn't a scene of the recording: a tab, a menu or a sheet that has to be opened with a click;
- a sentence the core wrote in the recording's language: changing the language only changes the interface's words.

**Out of reach of the screenshots:**

- the material macOS draws outside the page: the transparency of a native sidebar over the desktop, the window's shadow, a system menu;
- an empty date field (`<input type="date">`): the browser shows today's date there, and the image changes every day;
- images the app serves itself: grey squares, except system symbols and those `served` provides;
- `around` doesn't look inside a nested page.

**What can mislead:**

- the fake Mac is checked only for actions that have a check, and for the sequences of actions that lead to a scene. Another sequence can stray from the real thing without anything saying so;
- a simulation reacts as it was written, not as the real service would; the day the core exists, its real rejections correct the outcomes;
- an object read with a key keeps the recording's value, even if an action should have changed it;
- two buttons of the same kind are tried, not all of them, and the depth of clicks is limited by the manifest.

## Evidence

Measured on the to-do app, on a Linux cloud machine (4 cores), on 31 December 2026, on the version published that day; the Mac column is older, from 30 and 31 December, on a single Mac (M1, 8 GB), when the example was smaller (46 checks, 11 scenes):

| Test | Linux, version of 31 December | Mac, previous version |
|---|---|---|
| The real core, app hidden | | 46 checks without a fault, 20 actions out of 21 (the last one opens the browser) |
| The fake Mac | 53 checks out of 53, the 12 scenes replayed identically, in 1 second | The same 46 checks, the 11 scenes replayed identically |
| The interface in front of the fake Mac | 662 clicks without a fault, 12 scenes, 5 window shapes, in 181 seconds | 585 clicks without a fault, in 259 seconds |
| The breaks planted on purpose (`--mutate`) | All 9 caught | All caught |

Only one real app has been connected to the test page. Neither an interface written in React nor the test page in Safari on a Mac has been tried.

Mac materials have been compared with a real, photographed `WKWebView`. The mean difference (ΔE2000: 0, identical) ranges from 1.0 to 2.3 for frosted glass; for Liquid Glass, it is about 2 in light mode and 3.8 in dark mode, and goes up to 11 at the edge.
