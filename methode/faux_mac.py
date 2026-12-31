#!/usr/bin/env python3
"""Le faux Mac mérite-t-il qu'on le croie ? Les essais joués sur la vraie application, rejoués contre lui : la même action doit
rendre la même chose, changer les mêmes objets, et leur donner la même valeur. Sans Mac ni interface, sous Linux comme ailleurs.

    python3 methode/faux_mac.py <app.json>
    python3 methode/faux_mac.py <app.json> --epreuve    sans la règle d'une action, l'essai de cette action doit échouer

  F1. chaque essai rend et change la même chose que sur le vrai Mac, valeurs comprises ;
  F2. le monde du faux Mac, après chaque essai, respecte encore le contrat (champs et types) ;
  F3. plusieurs actions de suite mènent où elles mènent sur le vrai Mac : chaque lieu, rejoué depuis le départ, est celui du relevé ;
  F4. chaque issue d'une action simulée (« simulations » de la fiche) va jusqu'au bout, dans les limites du contrat, et ne se
      confond avec aucune autre : un échec qui ressemble à une réussite ne sert à rien."""
import json, sys

import navigateur
from fiche import ecarts_objet, options

JOUER = """({ releve, essais, sans }) => {
  const valeurs = (v, m) => Array.isArray(v) ? v.map((x) => valeurs(x, m))
    : v && typeof v === 'object' ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, valeurs(x, m)]))
    : typeof v === 'string' && v[0] === '$' ? v.slice(1).split('.').reduce((d, c) => d[c], m) : v;
  const copie = (v) => JSON.parse(JSON.stringify(v));
  // L'ordre des champs ne compte pas ; celui d'une liste, si.
  const range = (v) => Array.isArray(v) ? v.map(range) : v && typeof v === 'object' ? Object.keys(v).sort().map((k) => [k, range(v[k])]) : v;
  const dit = (v) => JSON.stringify(range(v));
  const chemins = Object.keys(releve.lieux).map((lieu) => {
    const f = new FauxMac(releve, REGLES, lieu);
    return { lieu, ecarts: Object.keys(f.monde).filter((o) => dit(f.monde[o]) !== dit(f.rejoue[o])) };
  });
  return { chemins, joues: essais.map((e) => {
    try {
      const f = new FauxMac(releve, REGLES, e.lieu);
      const avant = copie(f.monde);
      if (sans) f.regles = Object.fromEntries(Object.entries(REGLES).filter(([a]) => a !== e.action));
      const r = f.faire(e.action, valeurs(e.args || {}, avant));
      return { rend: r.erreur ? 'refus ' + r.erreur.code : 'fait', monde: copie(f.monde),
               change: Object.keys(f.monde).filter((o) => dit(f.monde[o]) !== dit(avant[o])).sort() };
    } catch (x) { return { rend: 'erreur ' + x.message, change: [], monde: {} }; }
  }) };
}"""

# Chaque issue de chaque action simulée, depuis le départ : aussitôt demandée, puis menée à sa fin.
SIMULER = """({ releve, epreuve }) => {
  const copie = (v) => JSON.parse(JSON.stringify(v));
  return Object.entries(SIMULATIONS.actions).flatMap(([action, s]) => Object.keys(s.issues).map((issue) => {
    try {
      const f = new FauxMac(releve, REGLES, releve.depart);
      for (const a of s.avant || []) { f.faire(a.action, a.args); f.finir(); }
      const avant = copie(f.monde);
      f.choisir(action, epreuve ? Object.keys(s.issues)[0] : issue);
      const sans = f.sansRegle.length, r = f.faire(action, copie(s.args || {})), aussitot = copie(f.monde);
      f.finir();
      const change = (m) => Object.keys(m).filter((o) => JSON.stringify(m[o]) !== JSON.stringify(avant[o]));
      return { action, issue, refus: r.erreur ? r.erreur.code : null, sansRegle: f.sansRegle.length > sans, mondes: [aussitot, copie(f.monde)],
               change: [...new Set([...change(aussitot), ...change(f.monde)])] };
    } catch (x) { return { action, issue, erreur: x.message }; }
  }));
}"""


def juger_simulations(f, dites, epreuve):
    """F4. Rend le nombre de fautes."""
    fautes, effets = 0, {}
    for d in dites:
        c, mal = f.contrat["actions"][d["action"]], []
        if d.get("erreur"):
            mal.append(d["erreur"])
        else:
            if d["sansRegle"]:
                mal.append("aucune règle ne la joue")
            if d["refus"] and d["refus"] not in c.get("refus", []):
                mal.append(f"refus {d['refus']}, que le contrat n'annonce pas")
            mal += [f"change {o}, que le contrat n'annonce pas" for o in d["change"] if o not in c["change"]]
            mal += sorted({x for m in d["mondes"] for o, v in m.items() for x in ecarts_objet(f.contrat, o, v)})
            memes = effets.setdefault(d["action"], {})
            effet = json.dumps([d["refus"], d["mondes"]], sort_keys=True)
            if effet in memes:
                mal.append(f"même effet que « {memes[effet]} »")
            memes.setdefault(effet, d["issue"])
        fautes += bool(mal)
        if not epreuve:
            print(f"{'✗ F4' if mal else '✓'} {d['action']}, « {d['issue']} » : " + (" ; ".join(mal) if mal else f"refus {d['refus']}" if d["refus"] else "simulée jusqu'au bout"))
    if epreuve and (attendues := len(dites) - len(effets)):
        print(f"{'✓' if fautes == attendues else '✗'} F4 : {fautes} issues confondues exprès sont vues sur {attendues}")
        return fautes != attendues
    return 0 if epreuve else fautes


def main():
    f, _, opt = options(__doc__)
    f.contrat_exige("faux_mac")
    releve = f.releve_lu()
    navigateur.assurer()
    from playwright.sync_api import sync_playwright
    essais, epreuve = f.essais["essais"], "--epreuve" in opt
    with sync_playwright() as p:
        nav = navigateur.ouvrir(p)
        page = nav.new_page()
        page.add_script_tag(path=__file__.replace("faux_mac.py", "faux-mac.js"))
        page.add_script_tag(content=f.regles_lues().decode())
        dits = page.evaluate(JOUER, {"releve": releve, "essais": essais, "sans": epreuve})
        joues, simulees = dits["joues"], page.evaluate(SIMULER, {"releve": releve, "epreuve": epreuve})
        nav.close()
    if len(releve["apres"]) != len(essais):
        sys.exit("✗ le relevé et les essais n'ont pas le même nombre d'essais : relever de nouveau, sur un Mac")
    bons = 0
    for e, r, apres in zip(essais, joues, releve["apres"]):
        voulu = (e.get("rend", "fait"), e["change"])
        autres = [o for o, v in apres.items() if r["monde"].get(o) != v]
        juste = (r["rend"], r["change"]) == voulu and not autres
        mal = [x for o, v in r["monde"].items() for x in ecarts_objet(f.contrat, o, v)]
        ou = f"{e['action']} ({e['lieu']})"
        if epreuve:
            # Un essai qui n'attend aucun effet passe aussi sans règle : il ne prouve rien, et n'est pas jugé ici.
            muet = voulu == ("fait", [])
            bons += muet or not juste
            print(f"{'·' if muet else '✗' if juste else '✓'} {ou} : " + ("n'attend aucun effet" if muet else "la règle retirée ne se voit pas" if juste else "la règle retirée se voit"))
            continue
        bons += juste and not mal
        print(f"{'✓' if juste else '✗ F1'} {ou}" + ("" if juste else f" : {r['rend']}, change {r['change']} ; le vrai Mac : {voulu[0]}, {voulu[1]}" + (f" ; valeur différente : {', '.join(autres)}" if autres else "")))
        for x in mal:
            print(f"✗ F2 {ou} : {x}")
    egares = [] if epreuve else [c for c in dits["chemins"] if c["ecarts"]]
    for c in egares:
        print(f"✗ F3 le lieu « {c['lieu']} », rejoué, diffère du vrai : {', '.join(c['ecarts'])}")
    if not epreuve:
        print(f"{len(dits['chemins']) - len(egares)} lieux sur {len(dits['chemins'])} se rejouent à l'identique")
    ratees = juger_simulations(f, simulees, epreuve)
    if x := [f"{a} ({c['mac']})" for a, c in f.contrat["actions"].items() if c.get("mac") and a not in f.simulations["actions"]]:
        print(f"  sans effet hors du Mac, et sans simulation : {', '.join(x)}")
    print(f"{bons} essais sur {len(essais)}" + (" : épreuve" if epreuve else " : le faux Mac fait comme le vrai"))
    sys.exit(0 if bons == len(essais) and not egares and not ratees else 1)


if __name__ == "__main__":
    main()
