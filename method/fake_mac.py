#!/usr/bin/env python3
"""Does the fake Mac deserve to be believed? The checks played on the real app, replayed against it: the same action must
return the same thing, change the same objects, and give them the same value. No Mac or interface needed, on Linux as elsewhere.

    python3 method/fake_mac.py <app.json>
    python3 method/fake_mac.py <app.json> --mutate    without an action's rule, the check of that action must fail

  F1. each check returns and changes the same thing as on the real Mac, values included;
  F2. the fake Mac's world, after each check, still follows the contract (fields and types);
  F3. several actions in a row lead where they lead on the real Mac: each scene, replayed from the start, is the recorded one;
  F4. each outcome of a simulated action ("simulations" in the manifest) goes all the way, within the contract, and can't be
      mistaken for any other: a failure that looks like a success is no use."""
import json, sys

import browser
from manifest import object_differences, options

PLAY = """({ recording, checks, without }) => {
  const values = (v, m) => Array.isArray(v) ? v.map((x) => values(x, m))
    : v && typeof v === 'object' ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, values(x, m)]))
    : typeof v === 'string' && v[0] === '$' ? v.slice(1).split('.').reduce((d, c) => d[c], m) : v;
  const copy = (v) => JSON.parse(JSON.stringify(v));
  // The order of fields doesn't matter; the order of a list does.
  const sorted = (v) => Array.isArray(v) ? v.map(sorted) : v && typeof v === 'object' ? Object.keys(v).sort().map((k) => [k, sorted(v[k])]) : v;
  const said = (v) => JSON.stringify(sorted(v));
  const RULES = window.RULES ?? window.REGLES;
  const scenes = Object.keys(recording.scenes).map((scene) => {
    const f = new FauxMac(recording, RULES, scene);
    return { scene, gaps: Object.keys(f.monde).filter((o) => said(f.monde[o]) !== said(f.rejoue[o])) };
  });
  return { scenes, played: checks.map((e) => {
    try {
      const f = new FauxMac(recording, RULES, e.scene);
      const before = copy(f.monde);
      if (without) f.regles = Object.fromEntries(Object.entries(RULES).filter(([a]) => a !== e.action));
      const r = f.faire(e.action, values(e.args || {}, before));
      return { returns: r.erreur ? 'error ' + r.erreur.code : 'done', world: copy(f.monde),
               changes: Object.keys(f.monde).filter((o) => said(f.monde[o]) !== said(before[o])).sort() };
    } catch (x) { return { returns: 'failed ' + x.message, changes: [], world: {} }; }
  }) };
}"""

# Each outcome of each simulated action, from the start: right after being asked, then taken to its end.
SIMULATE = """({ recording, mutate }) => {
  const copy = (v) => JSON.parse(JSON.stringify(v)), RULES = window.RULES ?? window.REGLES;
  return Object.entries(SIMULATIONS.actions).flatMap(([action, s]) => Object.keys(s.outcomes).map((outcome) => {
    try {
      const f = new FauxMac(recording, RULES, recording.start);
      for (const a of s.before || []) { f.faire(a.action, a.args); f.finir(); }
      const before = copy(f.monde);
      f.choisir(action, mutate ? Object.keys(s.outcomes)[0] : outcome);
      const unruled = f.sansRegle.length, r = f.faire(action, copy(s.args || {})), asked = copy(f.monde);
      f.finir();
      const changed = (m) => Object.keys(m).filter((o) => JSON.stringify(m[o]) !== JSON.stringify(before[o]));
      return { action, outcome, error: r.erreur ? r.erreur.code : null, unruled: f.sansRegle.length > unruled, worlds: [asked, copy(f.monde)],
               changes: [...new Set([...changed(asked), ...changed(f.monde)])] };
    } catch (x) { return { action, outcome, failed: x.message }; }
  }));
}"""


def judge_simulations(f, results, mutate):
    """F4. Returns the number of faults."""
    faults, effects = 0, {}
    for d in results:
        c, wrong = f.contract["actions"][d["action"]], []
        if d.get("failed"):
            wrong.append(d["failed"])
        else:
            if d["unruled"]:
                wrong.append("no rule plays it")
            if d["error"] and d["error"] not in c.get("errors", []):
                wrong.append(f"error {d['error']}, which the contract doesn't announce")
            wrong += [f"changes {o}, which the contract doesn't announce" for o in d["changes"] if o not in c["changes"]]
            wrong += sorted({x for m in d["worlds"] for o, v in m.items() for x in object_differences(f.contract, o, v)})
            same = effects.setdefault(d["action"], {})
            effect = json.dumps([d["error"], d["worlds"]], sort_keys=True)
            if effect in same:
                wrong.append(f"same effect as \"{same[effect]}\"")
            same.setdefault(effect, d["outcome"])
        faults += bool(wrong)
        if not mutate:
            print(f"{'✗ F4' if wrong else '✓'} {d['action']}, \"{d['outcome']}\": " + ("; ".join(wrong) if wrong else f"error {d['error']}" if d["error"] else "simulated all the way"))
    if mutate and (expected := len(results) - len(effects)):
        print(f"{'✓' if faults == expected else '✗'} F4: {faults} outcomes made identical on purpose are caught out of {expected}")
        return faults != expected
    return 0 if mutate else faults


def main():
    f, _, opt = options(__doc__)
    f.require_contract("fake_mac")
    recording = f.read_recording()
    browser.ensure()
    from playwright.sync_api import sync_playwright
    checks, mutate = f.checks["checks"], "--mutate" in opt
    with sync_playwright() as p:
        b = browser.launch(p)
        page = b.new_page()
        page.add_script_tag(path=__file__.replace("fake_mac.py", "fake-mac.js"))
        page.add_script_tag(content=f.rules_source().decode())
        played = page.evaluate(PLAY, {"recording": recording, "checks": checks, "without": mutate})
        simulated = page.evaluate(SIMULATE, {"recording": recording, "mutate": mutate})
        b.close()
    if len(recording["after"]) != len(checks):
        sys.exit("✗ the recording and the checks don't have the same number of checks: record again, on a Mac")
    good = 0
    for e, r, after in zip(checks, played["played"], recording["after"]):
        wanted = (e.get("returns", "done"), e["changes"])
        others = [o for o, v in after.items() if r["world"].get(o) != v]
        right = (r["returns"], r["changes"]) == wanted and not others
        wrong = [x for o, v in r["world"].items() for x in object_differences(f.contract, o, v)]
        where = f"{e['action']} ({e['scene']})"
        if mutate:
            # A check that expects no effect also passes without a rule: it proves nothing, and isn't judged here.
            silent = wanted == ("done", [])
            good += silent or not right
            print(f"{'·' if silent else '✗' if right else '✓'} {where}: " + ("expects no effect" if silent else "the removed rule goes unnoticed" if right else "the removed rule is caught"))
            continue
        good += right and not wrong
        print(f"{'✓' if right else '✗ F1'} {where}" + ("" if right else f": {r['returns']}, changes {r['changes']}; the real Mac: {wanted[0]}, {wanted[1]}" + (f"; different value: {', '.join(others)}" if others else "")))
        for x in wrong:
            print(f"✗ F2 {where}: {x}")
    astray = [] if mutate else [c for c in played["scenes"] if c["gaps"]]
    for c in astray:
        print(f"✗ F3 the scene \"{c['scene']}\", replayed, differs from the real one: {', '.join(c['gaps'])}")
    if not mutate:
        print(f"{len(played['scenes']) - len(astray)} scenes out of {len(played['scenes'])} replay identically")
    failed = judge_simulations(f, simulated, mutate)
    if x := [f"{a} ({c['outside']})" for a, c in f.contract["actions"].items() if c.get("outside") and a not in f.simulations["actions"]]:
        print(f"  no effect off the Mac, and no simulation: {', '.join(x)}")
    print(f"{good} checks out of {len(checks)}" + (": mutation run" if mutate else ": the fake Mac does as the real one"))
    sys.exit(0 if good == len(checks) and not astray and not failed else 1)


if __name__ == "__main__":
    main()
