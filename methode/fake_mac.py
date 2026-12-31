#!/usr/bin/env python3
"""Does the fake Mac deserve to be believed? The checks played on the real app, replayed against it: the same action must
return the same thing, change the same objects, and give them the same value. No Mac or interface needed, on Linux as elsewhere.

    python3 methode/fake_mac.py <app.json>
    python3 methode/fake_mac.py <app.json> --mutate    without an action's rule, the check of that action must fail

  F1. each check returns and changes the same thing as on the real Mac, values included;
  F2. the fake Mac's world, after each check, still follows the contract (fields and types);
  F3. several actions in a row lead where they lead on the real Mac: each scene, replayed from the start, is the recorded one;
  F4. each outcome of a simulated action ("simulations" in the manifest) goes all the way, within the contract, and can't be
      mistaken for any other: a failure that looks like a success is no use."""
import json, sys

import browser as navigateur
from manifest import ecarts_objet, options

JOUER = """({ releve, checks, sans }) => {
  const valeurs = (v, m) => Array.isArray(v) ? v.map((x) => valeurs(x, m))
    : v && typeof v === 'object' ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, valeurs(x, m)]))
    : typeof v === 'string' && v[0] === '$' ? v.slice(1).split('.').reduce((d, c) => d[c], m) : v;
  const copie = (v) => JSON.parse(JSON.stringify(v));
  // The order of fields doesn't matter; the order of a list does.
  const range = (v) => Array.isArray(v) ? v.map(range) : v && typeof v === 'object' ? Object.keys(v).sort().map((k) => [k, range(v[k])]) : v;
  const dit = (v) => JSON.stringify(range(v));
  const REGLES = window.RULES ?? window.REGLES;
  const chemins = Object.keys(releve.scenes).map((lieu) => {
    const f = new FauxMac(releve, REGLES, lieu);
    return { lieu, ecarts: Object.keys(f.monde).filter((o) => dit(f.monde[o]) !== dit(f.rejoue[o])) };
  });
  return { chemins, joues: checks.map((e) => {
    try {
      const f = new FauxMac(releve, REGLES, e.scene);
      const avant = copie(f.monde);
      if (sans) f.regles = Object.fromEntries(Object.entries(REGLES).filter(([a]) => a !== e.action));
      const r = f.faire(e.action, valeurs(e.args || {}, avant));
      return { returns: r.erreur ? 'error ' + r.erreur.code : 'done', monde: copie(f.monde),
               changes: Object.keys(f.monde).filter((o) => dit(f.monde[o]) !== dit(avant[o])).sort() };
    } catch (x) { return { returns: 'failed ' + x.message, changes: [], monde: {} }; }
  }) };
}"""

# Each outcome of each simulated action, from the start: right after being asked, then taken to its end.
SIMULER = """({ releve, epreuve }) => {
  const copie = (v) => JSON.parse(JSON.stringify(v)), REGLES = window.RULES ?? window.REGLES;
  return Object.entries(SIMULATIONS.actions).flatMap(([action, s]) => Object.keys(s.outcomes).map((issue) => {
    try {
      const f = new FauxMac(releve, REGLES, releve.start);
      for (const a of s.before || []) { f.faire(a.action, a.args); f.finir(); }
      const avant = copie(f.monde);
      f.choisir(action, epreuve ? Object.keys(s.outcomes)[0] : issue);
      const sans = f.sansRegle.length, r = f.faire(action, copie(s.args || {})), aussitot = copie(f.monde);
      f.finir();
      const change = (m) => Object.keys(m).filter((o) => JSON.stringify(m[o]) !== JSON.stringify(avant[o]));
      return { action, issue, refus: r.erreur ? r.erreur.code : null, sansRegle: f.sansRegle.length > sans, mondes: [aussitot, copie(f.monde)],
               change: [...new Set([...change(aussitot), ...change(f.monde)])] };
    } catch (x) { return { action, issue, erreur: x.message }; }
  }));
}"""


def juger_simulations(f, dites, epreuve):
    """F4. Returns the number of faults."""
    fautes, effets = 0, {}
    for d in dites:
        c, mal = f.contrat["actions"][d["action"]], []
        if d.get("erreur"):
            mal.append(d["erreur"])
        else:
            if d["sansRegle"]:
                mal.append("no rule plays it")
            if d["refus"] and d["refus"] not in c.get("errors", []):
                mal.append(f"error {d['refus']}, which the contract doesn't announce")
            mal += [f"changes {o}, which the contract doesn't announce" for o in d["change"] if o not in c["changes"]]
            mal += sorted({x for m in d["mondes"] for o, v in m.items() for x in ecarts_objet(f.contrat, o, v)})
            memes = effets.setdefault(d["action"], {})
            effet = json.dumps([d["refus"], d["mondes"]], sort_keys=True)
            if effet in memes:
                mal.append(f"same effect as \"{memes[effet]}\"")
            memes.setdefault(effet, d["issue"])
        fautes += bool(mal)
        if not epreuve:
            print(f"{'✗ F4' if mal else '✓'} {d['action']}, \"{d['issue']}\": " + ("; ".join(mal) if mal else f"error {d['refus']}" if d["refus"] else "simulated all the way"))
    if epreuve and (attendues := len(dites) - len(effets)):
        print(f"{'✓' if fautes == attendues else '✗'} F4: {fautes} outcomes made identical on purpose are caught out of {attendues}")
        return fautes != attendues
    return 0 if epreuve else fautes


def main():
    f, _, opt = options(__doc__)
    f.contrat_exige("fake_mac")
    releve = f.releve_lu()
    navigateur.assurer()
    from playwright.sync_api import sync_playwright
    essais, epreuve = f.essais["checks"], "--mutate" in opt
    with sync_playwright() as p:
        nav = navigateur.ouvrir(p)
        page = nav.new_page()
        page.add_script_tag(path=__file__.replace("fake_mac.py", "fake-mac.js"))
        page.add_script_tag(content=f.regles_lues().decode())
        dits = page.evaluate(JOUER, {"releve": releve, "checks": essais, "sans": epreuve})
        joues, simulees = dits["joues"], page.evaluate(SIMULER, {"releve": releve, "epreuve": epreuve})
        nav.close()
    if len(releve["after"]) != len(essais):
        sys.exit("✗ the recording and the checks don't have the same number of checks: record again, on a Mac")
    bons = 0
    for e, r, apres in zip(essais, joues, releve["after"]):
        voulu = (e.get("returns", "done"), e["changes"])
        autres = [o for o, v in apres.items() if r["monde"].get(o) != v]
        juste = (r["returns"], r["changes"]) == voulu and not autres
        mal = [x for o, v in r["monde"].items() for x in ecarts_objet(f.contrat, o, v)]
        ou = f"{e['action']} ({e['scene']})"
        if epreuve:
            # A check that expects no effect also passes without a rule: it proves nothing, and isn't judged here.
            muet = voulu == ("done", [])
            bons += muet or not juste
            print(f"{'·' if muet else '✗' if juste else '✓'} {ou}: " + ("expects no effect" if muet else "the removed rule goes unnoticed" if juste else "the removed rule is caught"))
            continue
        bons += juste and not mal
        print(f"{'✓' if juste else '✗ F1'} {ou}" + ("" if juste else f": {r['returns']}, changes {r['changes']}; the real Mac: {voulu[0]}, {voulu[1]}" + (f"; different value: {', '.join(autres)}" if autres else "")))
        for x in mal:
            print(f"✗ F2 {ou}: {x}")
    egares = [] if epreuve else [c for c in dits["chemins"] if c["ecarts"]]
    for c in egares:
        print(f"✗ F3 the scene \"{c['lieu']}\", replayed, differs from the real one: {', '.join(c['ecarts'])}")
    if not epreuve:
        print(f"{len(dits['chemins']) - len(egares)} scenes out of {len(dits['chemins'])} replay identically")
    ratees = juger_simulations(f, simulees, epreuve)
    if x := [f"{a} ({c['outside']})" for a, c in f.contrat["actions"].items() if c.get("outside") and a not in f.simulations["actions"]]:
        print(f"  no effect off the Mac, and no simulation: {', '.join(x)}")
    print(f"{bons} checks out of {len(essais)}" + (": mutation run" if epreuve else ": the fake Mac does as the real one"))
    sys.exit(0 if bons == len(essais) and not egares and not ratees else 1)


if __name__ == "__main__":
    main()
