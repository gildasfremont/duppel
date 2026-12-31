"""Le preload d'une app Electron, et tout ce qu'il prend (les fichiers voisins, les paquets de node_modules, en modules ou en
CommonJS), rassemblé en un seul script que la page joue en tête, comme Electron le joue avant elle. Rien n'est traduit à la main :
les `import` et `export` deviennent des appels à un petit chargeur, les fichiers se trouvent comme Node les trouve (extension,
`type` du package.json voisin, `exports` et ses conditions, `main`). Ce qui se joue :

- `electron` : ce que lien-electron.js en imite (contextBridge, ipcRenderer) ;
- un module de Node (fs, path, node:…) : il se charge, et la première chose qu'on en sert lève une faute qui le nomme
  (« duppel : le preload se sert de fs.readFileSync, de Node… »), puisque la page n'a pas Node ;
- un fichier introuvable : une faute à son nom, au moment où le preload le demande, comme dans Node.

    assembler(chemin) -> bytes     le script, qui attend window.LIEN_ELECTRON (lien-electron.js) devant lui
"""
import json, os, re

# Les modules de Node : la page ne les a pas.
NODE = set("""assert assert/strict async_hooks buffer child_process cluster console constants crypto dgram diagnostics_channel dns
dns/promises domain events fs fs/promises http http2 https inspector module net os path path/posix path/win32 perf_hooks process
punycode querystring readline readline/promises repl stream stream/consumers stream/promises stream/web string_decoder sys
timers timers/promises tls trace_events tty url util util/types v8 vm wasi worker_threads zlib""".split())
EXTENSIONS = ("", ".js", ".mjs", ".cjs", ".json")
MOT = re.compile(r"[\w$]")
REGEX_APRES = set("(,=:[!&|?{};+-*%<>~^") | {""}
REGEX_MOTS = {"return", "typeof", "case", "do", "else", "in", "of", "new", "delete", "void", "throw", "yield", "await", "instanceof"}


def masquer(s):
    """Le texte, commentaires et contenus de chaînes, de gabarits et d'expressions régulières remplacés par des blancs (les sauts
    de ligne restent) : ce qui y ressemble à un import n'en est pas un."""
    m, n = list(s), len(s)

    def blanc(a, b):
        for k in range(a, b):
            if m[k] != "\n":
                m[k] = " "

    def code(i, accolade):
        avant, prof = "", 0
        while i < n:
            c = s[i]
            if c == "/" and s.startswith("//", i):
                j = s.find("\n", i)
                j = n if j < 0 else j
                blanc(i, j); i = j; continue
            if c == "/" and s.startswith("/*", i):
                j = s.find("*/", i + 2)
                j = n if j < 0 else j + 2
                blanc(i, j); i = j; continue
            if c in "\"'":
                j = i + 1
                while j < n and s[j] != c and s[j] != "\n":
                    j += 2 if s[j] == "\\" else 1
                blanc(i + 1, j); i = j + 1; avant = "x"; continue
            if c == "`":
                j = i + 1
                while j < n and s[j] != "`":
                    if s[j] == "\\":
                        j += 2
                    elif s.startswith("${", j):
                        j = code(j + 2, True)
                    else:
                        j += 1
                blanc(i + 1, j); i = j + 1; avant = "x"; continue
            if c == "/" and (avant in REGEX_APRES or avant in REGEX_MOTS):
                j, classe = i + 1, False
                while j < n and s[j] != "\n" and (classe or s[j] != "/"):
                    if s[j] == "\\":
                        j += 1
                    elif s[j] == "[":
                        classe = True
                    elif s[j] == "]":
                        classe = False
                    j += 1
                blanc(i + 1, j); i = j + 1
                while i < n and MOT.match(s[i]):
                    i += 1
                avant = "x"; continue
            if accolade:
                if c == "{":
                    prof += 1
                elif c == "}":
                    if prof == 0:
                        return i + 1
                    prof -= 1
            if MOT.match(c):
                j = i
                while j < n and MOT.match(s[j]):
                    j += 1
                avant = s[i:j]; i = j; continue
            if not c.isspace():
                avant = c
            i += 1
        return i

    code(0, False)
    return "".join(m)


def chaine(s, m, i):
    """La chaîne qui commence à i (son guillemet), et l'indice qui la suit."""
    j = m.index(s[i], i + 1)
    return json.loads('"' + s[i + 1:j].replace('"', '\\"') + '"') if s[i] == "'" else json.loads(s[i:j + 1]), j + 1


def liaisons_motif(t):
    """Les noms qu'un motif de déstructuration lie : {a, b: c, d = 1, ...e} → a, c, d, e."""
    t = re.sub(r"=[^,}\]]*", "", t)
    t = re.sub(r"[\w$]+\s*:", "", t)
    return re.findall(r"[A-Za-z_$][\w$]*", t)


def noms_declares(m, i):
    """Les noms d'une déclaration const/let/var qui commence à i, juste après le mot."""
    noms, prof, debut, n = [], 0, True, len(m)
    while i < n:
        c = m[i]
        if debut and not c.isspace():
            if c in "{[":
                f = {"{": "}", "[": "]"}[c]
                p, j = 0, i
                while j < n:
                    p += m[j] == c
                    p -= m[j] == f
                    j += 1
                    if p == 0:
                        break
                noms += liaisons_motif(m[i + 1:j - 1]); i = j
            else:
                mot = re.match(r"[\w$]+", m[i:])
                if mot:
                    noms.append(mot.group()); i += mot.end()
            debut = False; continue
        if c in "([{":
            prof += 1
        elif c in ")]}":
            prof -= 1
        elif prof == 0 and c == ",":
            debut = True
        elif prof == 0 and (c == ";" or (c == "\n" and fin_de_ligne(m, i))):
            break
        i += 1
    return noms


def fin_de_ligne(m, i):
    """Un saut de ligne qui finit l'instruction : ni la ligne ni la suivante ne la continuent."""
    a = m[:i].rstrip()[-1:]
    b = m[i:].lstrip()[:1]
    return a not in tuple(",=+-*/%&|^!?:(<>[{.") and b not in tuple(".,?:+-*/%&|^=)]}`") + ("",)


def clause_import(t):
    """`a`, `{ b, c as d }`, `* as e`, ensemble : [(nom importé ou "*", nom local)]."""
    l, t = [], t.strip()
    defaut = re.match(r"([A-Za-z_$][\w$]*)\s*(,|$)", t)
    if defaut:
        l.append(("default", defaut.group(1))); t = t[defaut.end():].strip()
    ns = re.match(r"\*\s*as\s+([\w$]+)", t)
    if ns:
        l.append(("*", ns.group(1)))
    elif t.startswith("{"):
        for e in t.strip("{} \n").split(","):
            e = e.strip()
            if not e or e.startswith("type "):
                continue
            a = re.split(r"\s+as\s+", e)
            l.append((a[0].strip("\"'"), a[-1]))
    return l


def vers_commonjs(s):
    """Un module (import, export) récrit pour le chargeur : ses imports remontent en tête, comme Node les évalue d'abord ; ses
    exports deviennent des accesseurs sur `exports`, qui suivent la valeur. Rend (code, [modules demandés])."""
    m = masquer(s)
    edits, tete, exportes, demandes = [], [], [], []
    k = [0]

    def requerir(spec):
        demandes.append(spec); k[0] += 1
        v = f"__i{k[0]}"
        tete.append(f"const {v} = __ns(require({json.dumps(spec)}));")
        return v

    def remplacer(a, b, par=""):
        edits.append((a, b, par + "\n" * s[a:b].count("\n")))

    for x in re.finditer(r"(?<![\w$.])import\b", m):
        i, apres = x.start(), m[x.end():].lstrip()
        meta = re.compile(r"\s*\.\s*meta\b").match(m, x.end())
        if meta:
            remplacer(i, meta.end(), "__meta"); continue
        if apres.startswith("("):
            remplacer(i, x.end(), "__importer"); continue
        y = re.compile(r"import\s*(?:([\w$\s{},*]*?)\s*from\s*)?(?=[\"'])").match(m, i)
        if not y:
            continue
        spec, j = chaine(s, m, y.end())
        z = re.compile(r"\s*(?:with|assert)\s*\{[^}]*\}").match(m, j)
        j = z.end() if z else j
        j += m[j:j + 1] == ";"
        v = requerir(spec)
        for nom, local in clause_import(y.group(1) or ""):
            tete.append(f"const {local} = {v if nom == '*' else v + '[' + json.dumps(nom) + ']'};")
        remplacer(i, j)

    for x in re.finditer(r"(?<![\w$.])export\b", m):
        i, j = x.start(), x.end()
        d = re.compile(r"\s+default\b\s*").match(m, j)
        if d:
            y = re.compile(r"(?:async\s+)?function\s*\*?\s*([\w$]+)|class\s+([\w$]+)").match(m, d.end())
            if y:
                exportes.append(("default", y.group(1) or y.group(2)))
                remplacer(i, d.end())
            else:
                exportes.append(("default", "__defaut"))
                remplacer(i, d.end(), "const __defaut = ")
            continue
        y = re.compile(r"\s+(?:(?:async\s+)?function\s*\*?\s*([\w$]+)|class\s+([\w$]+)|(const|let|var)\s)").match(m, j)
        if y:
            noms = [y.group(1) or y.group(2)] if not y.group(3) else noms_declares(m, y.end())
            exportes += [(n, n) for n in noms]
            remplacer(i, j); continue
        y = re.compile(r"\s*\*\s*(?:as\s+([\w$]+)\s*)?from\s*(?=[\"'])").match(m, j)
        z = None if y else re.compile(r"\s*\{([^}]*)\}\s*(from\s*(?=[\"']))?").match(m, j)
        if y or z:
            fin = (y or z).end()
            liste = [(e[-1], e[0]) for e in (re.split(r"\s+as\s+", e.strip()) for e in (z.group(1) if z else "").split(",")) if e[0]]
            if y or z.group(2):
                spec, fin = chaine(s, m, fin)
                v = requerir(spec)
                if y and y.group(1):
                    exportes.append((y.group(1), v))
                elif y:
                    tete.append(f"__tout(exports, {v});")
                else:
                    exportes += [(dehors.strip("\"'"), f"{v}[{json.dumps(dedans)}]") for dehors, dedans in liste]
            else:
                exportes += [(dehors.strip("\"'"), dedans) for dehors, dedans in liste]
            fin += m[fin:fin + 1] == ";"
            remplacer(i, fin)

    out, dernier = [], 0
    for a, b, par in sorted(edits):
        out += [s[dernier:a], par]; dernier = b
    out.append(s[dernier:])
    accesseurs = ", ".join(f"{json.dumps(n)}: () => {v}" for n, v in exportes)
    return f'"use strict"; __exporter(exports, {{{accesseurs}}}); ' + " ".join(tete) + " " + "".join(out), demandes


def requis(s):
    """Les `require("…")` à chaîne écrite d'un fichier CommonJS."""
    m = masquer(s)
    l = []
    for x in re.finditer(r"(?<![\w$.])require\s*\(\s*(?=[\"'])", m):
        spec, j = chaine(s, m, x.end())
        if m[j:].lstrip().startswith(")"):
            l.append(spec)
    return l


def paquet(d):
    try:
        with open(os.path.join(d, "package.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def est_module(chemin):
    """Comme Node : .mjs, .cjs, ou le `type` du package.json le plus proche."""
    if chemin.endswith(".mjs"):
        return True
    if chemin.endswith((".cjs", ".json")):
        return False
    d = os.path.dirname(chemin)
    while True:
        p = paquet(d)
        if p is not None:
            return p.get("type") == "module"
        if os.path.dirname(d) == d:
            return False
        d = os.path.dirname(d)


def fichier(c):
    for e in EXTENSIONS:
        if os.path.isfile(c + e):
            return c + e
    if os.path.isdir(c):
        p = paquet(c) or {}
        if isinstance(p.get("main"), str):
            f = fichier(os.path.join(c, p["main"]))
            if f:
                return f
        for e in EXTENSIONS[1:]:
            if os.path.isfile(os.path.join(c, "index" + e)):
                return os.path.join(c, "index" + e)
    return None


def condition(v, conds):
    if isinstance(v, str):
        return v
    if isinstance(v, list):
        return next((r for r in (condition(x, conds) for x in v) if r), None)
    if isinstance(v, dict):
        for k, x in v.items():
            if k in conds or k == "default":
                r = condition(x, conds)
                if r:
                    return r
    return None


def par_exports(exp, sous, conds):
    """Le fichier qu'une table `exports` donne pour un sous-chemin (".", "./x")."""
    if not isinstance(exp, dict) or not any(k.startswith(".") for k in exp):
        exp = {".": exp}
    if sous in exp:
        return condition(exp[sous], conds)
    for k, v in exp.items():
        if "*" in k:
            a, b = k.split("*", 1)
            if sous.startswith(a) and sous.endswith(b) and len(sous) >= len(a) + len(b):
                r = condition(v, conds)
                return r.replace("*", sous[len(a):len(sous) - len(b)]) if r else None
    return None


def trouver(spec, depuis, module):
    """Le fichier qu'un import ou un require trouve, comme Node, ou None."""
    if spec.startswith(("./", "../", "/")) or spec in (".", ".."):
        return fichier(os.path.normpath(os.path.join(os.path.dirname(depuis), spec)))
    morceaux = spec.split("/")
    nom = "/".join(morceaux[:2] if spec.startswith("@") else morceaux[:1])
    sous = "." + spec[len(nom):]
    conds = {"node", "import" if module else "require"}
    d = os.path.dirname(depuis)
    while True:
        racine = os.path.join(d, "node_modules", nom)
        if os.path.isdir(racine):
            p = paquet(racine) or {}
            if "exports" in p:
                r = par_exports(p["exports"], sous, conds)
                return fichier(os.path.join(racine, r)) if r else None
            return fichier(racine if sous == "." else os.path.join(racine, sous))
        if os.path.dirname(d) == d:
            return None
        d = os.path.dirname(d)


CHARGEUR = r"""(() => {
  const E = window.LIEN_ELECTRON, cache = {};
  // Ce qu'un module de Node rendrait : rien, et la première chose qu'on en sert le dit.
  const node = (chemin, racine) => new Proxy(function () {}, {
    get: (_, k) => k === "__esModule" ? racine : k === "default" && racine ? node(chemin) : typeof k === "symbol" || k === "then" ? undefined : node(`${chemin}.${k}`),
    apply() { throw new Error(`duppel : le preload se sert de ${chemin}, de Node, que la page n'a pas : Electron ne le lui donne qu'avec sandbox: false, et l'essai d'interface ne joue que la page`); },
    construct() { throw new Error(`duppel : le preload se sert de new ${chemin}(), de Node, que la page n'a pas`); },
  });
  const __ns = (m) => m && m.__esModule ? m : Object.assign(Object.create(null), m && (typeof m === "object" || typeof m === "function") ? m : {}, { default: m });
  const __exporter = (x, a) => { for (const k in a) Object.defineProperty(x, k, { get: a[k], enumerable: true }); };
  const __tout = (x, m) => { for (const k in m) if (k !== "default" && !(k in x)) Object.defineProperty(x, k, { get: () => m[k], enumerable: true }); };
  const charger = (id) => {
    if (cache[id]) return cache[id].exports;
    const [f, chemin, table, module] = MODULES[id];
    const m = cache[id] = { exports: {} };
    if (module) Object.defineProperty(m.exports, "__esModule", { value: true });
    const require = (spec) => {
      const t = table[spec];
      if (typeof t === "number") return charger(t);
      if (t === "electron") return E.require("electron");
      if (t === "process") return E.process;
      if (t && t[0] === "node") return node(t[1], true);
      if (t === undefined) throw new Error(`duppel : ${chemin} demande require(« ${spec} »), un nom calculé que l'essai ne suit pas ; l'écrire en toutes lettres`);
      throw new Error(`duppel : ${chemin} demande « ${spec} », introuvable (Cannot find module '${spec}')`);
    };
    const dossier = chemin.slice(0, chemin.lastIndexOf("/"));
    const meta = { url: "file://" + chemin, filename: chemin, dirname: dossier, resolve: (s) => s };
    f.call(module ? undefined : m.exports, m, m.exports, require, E.process, dossier, chemin, window, meta, (s) => Promise.resolve().then(() => __ns(require(s))), __ns, __exporter, __tout);
    return m.exports;
  };
"""


def assembler(entree):
    """Le preload et ce qu'il prend, en un script."""
    ids, modules, file = {}, [], [os.path.abspath(entree)]
    ids[file[0]] = 0
    while file:
        chemin = file.pop(0)
        with open(chemin, encoding="utf-8") as f:
            s = f.read()
        module = est_module(chemin)
        if chemin.endswith(".json"):
            code, demandes = "module.exports = " + s + ";", []
        elif module:
            code, demandes = vers_commonjs(s)
        else:
            code, demandes = s, requis(s)
        table = {}
        for spec in demandes:
            nu = spec[5:] if spec.startswith("node:") else spec
            if spec == "electron":
                table[spec] = "electron"
            elif nu == "process":
                table[spec] = "process"
            elif nu in NODE or spec.startswith("node:"):
                table[spec] = ["node", nu.replace("/", ".")]
            else:
                f = trouver(spec, chemin, module)
                if not f:
                    table[spec] = None
                    continue
                f = os.path.abspath(f)
                if f not in ids:
                    ids[f] = len(ids); file.append(f)
                table[spec] = ids[f]
        modules.append((ids[chemin], chemin, code, table, module))
    corps = ",\n".join(
        f"[function (module, exports, require, process, __dirname, __filename, global, __meta, __importer, __ns, __exporter, __tout) {{{code}\n}}, "
        f"{json.dumps(chemin)}, {json.dumps(table)}, {json.dumps(module)}]"
        for _, chemin, code, table, module in sorted(modules))
    return (CHARGEUR + "  const MODULES = [\n" + corps + "\n];\n  charger(0);\n})();\n").encode()
