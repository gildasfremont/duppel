---
name: web-or-rebuild
description: Before changing a Mac app whose interface is a web page, know and say whether the note is settled right away in the web or needs a rebuild. To follow as soon as a person comments on the app ("that's not right", "move this", "add…", "why is it slow"), before touching any file, and before starting a build.
---

<!-- Source: the Düppel repository, method/skill/SKILL.md. Put into the project by `install`, so the session finds it on its own. Direction: down; an edit is suggested to the Düppel repository. -->

# Web or rebuild

The person looks at their app and comments. A web edit shows at once; a rebuild makes them wait and can take their app away from them. They don't prepare for it the same way: they need to know which one is coming **before** the change.

## At each note

1. **Turn the note into needs**: what data the screen must show, what action it must ask for, which files will change. Read the interface and the contract if needed; don't write anything yet.
2. **Classify**: Düppel's `plan` tool, all the notes of the message in a single call. A piece of data or an action missing from the contract is still named, under the name it would have (`tasks.pinned`): that is what makes the difference. Without the tool: `python3 <the copy>/method/plan.py <app.json> "<note> => <needs, files>"`.
3. **Announce it at once**: a message to the person, one line per note, written right after `plan` and before any other tool. The tool returns it ready. The final report doesn't replace it: they would have waited without knowing. Then act:

| Verdict | Next |
|---|---|
| Instant | Do it, without waiting for an answer. List it with `pending`, `webOnly`, as long as the app doesn't have it |
| Rebuild | Don't build. List it with the `pending` tool: it joins the others in the bar of the test page |
| Both | Do the web part first and show it in front of the fake Mac, saying that it is simulated. The rest is listed with `pending` |
| Unknown | Read the core's code, then announce. Don't bet on "instant" |

The announcement only gives a duration if it was measured. The tool returns it when the manifest carries it.

## Pitfalls

- **A name already in the contract isn't enough.** A new value (a fourth priority), a calculation, a sort done by the core, a rejection rule: that is the core, so a rebuild.
- **A need of the core isn't hidden in the web.** Data kept by the page alone (`localStorage`, a variable) disappears or contradicts the app. It only suits a state that belongs to the screen: a filter, a collapsed panel. Otherwise, say it is a rebuild.
- **Found out along the way.** If work announced as "instant" needs the core, stop, say so, and let the person choose: the web part alone, or the rebuild.
- **Seeing it in the test page isn't seeing it in the app.** The tool says how the open app picks up the change; if it answers "unknown", say so as it is.

## Show the web part first

The fake Mac can simulate before the core knows how: add the field to the contract, optional (`"boolean?"`), or the action, then its effect in the rules file. The interface must cope with the field being missing. Don't touch the recording or add a check: they wait for the real core. Show it with `drive` or `window`, and say which part is simulated. This interface doesn't go into the app before the rebuild. If the action leaves the app (sending, signing in, the microphone), declare it in the simulations rather than in the contract, with its failures: guide("Simulating the outside world").

## The pending list

The person reads the pending changes in the bar of the test page ("Update · 3") and gives their go there. The conversation doesn't list them again.

- **List** each change that isn't in the app yet, as soon as it is announced (`pending`, op `add`), in one sentence in their own words: the effect they will see, short, without technical terms ("Pin a task", not "add the pinned field"). `notWritten` as long as the code doesn't exist, then `written`. `webOnly` for a web edit that has nothing to rebuild; if the app bundles its interface (`scope.inApp`: `rebuild`), it needs the Mac like the others. An icon marks those that go through the Mac.
- **Wait for the go.** Page served by `window.py` on this machine: run `python3 <the copy>/method/pending.py <app.json> --wait` (`tools/duppel`, or `outils/duppel` in a project set up before) in the background; it ends when they press "Update". Page opened through a link: remake it with `window` and publish it again when the list changes; the button there gives a message to paste into the conversation, to record with the `go` op.
- **Never give yourself the go.** It covers the changes they saw; those listed after wait for their own. If their code is already written, it would go along: say so before building.
- **In the app**: op `done`, once the build has succeeded; with nothing to rebuild, once the app has been reloaded or relaunched.

## Before building

- Have the person's consent, given for this particular rebuild. A rebuild they have just asked for themselves counts as consent.
- Group them: a single rebuild for all the notes waiting for one. The core's code can be written in advance.
- `plan` with `since` (the commit from before the work) reads again the files actually changed, and says whether a rebuild slipped in without being announced.
