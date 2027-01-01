"""An Electron app's preload, and everything it takes in (the neighbouring files, the node_modules packages, as modules or
as CommonJS), bundled into a single script the page runs first, as Electron runs it before the page. Nothing is translated by
hand: `import` and `export` become calls to a small loader, files are found as Node finds them (extension, `type` of the
neighbouring package.json, `exports` and its conditions, `main`). What runs:

- `electron`: what link-electron.js imitates of it (contextBridge, ipcRenderer);
- a Node module (fs, path, node:…): it loads, and the first thing used from it raises a fault that names it
  ("duppel: the preload uses fs.readFileSync, from Node…"), since the page doesn't have Node;
- a file not found: a fault with its name, at the moment the preload asks for it, as in Node.

    bundle(path) -> bytes          the script, which expects window.LIEN_ELECTRON (link-electron.js) before it
"""
import json, os, re

# Node's modules: the page doesn't have them.
NODE = set("""assert assert/strict async_hooks buffer child_process cluster console constants crypto dgram diagnostics_channel dns
dns/promises domain events fs fs/promises http http2 https inspector module net os path path/posix path/win32 perf_hooks process
punycode querystring readline readline/promises repl stream stream/consumers stream/promises stream/web string_decoder sys
timers timers/promises tls trace_events tty url util util/types v8 vm wasi worker_threads zlib""".split())
EXTENSIONS = ("", ".js", ".mjs", ".cjs", ".json")
WORD = re.compile(r"[\w$]")
REGEX_AFTER = set("(,=:[!&|?{};+-*%<>~^") | {""}
REGEX_WORDS = {"return", "typeof", "case", "do", "else", "in", "of", "new", "delete", "void", "throw", "yield", "await", "instanceof"}


def mask(s):
    """The text, with comments and the contents of strings, templates and regular expressions replaced by blanks (line breaks
    stay): what looks like an import in them isn't one."""
    m, n = list(s), len(s)

    def blank(a, b):
        for k in range(a, b):
            if m[k] != "\n":
                m[k] = " "

    def code(i, brace):
        before, depth = "", 0
        while i < n:
            c = s[i]
            if c == "/" and s.startswith("//", i):
                j = s.find("\n", i)
                j = n if j < 0 else j
                blank(i, j); i = j; continue
            if c == "/" and s.startswith("/*", i):
                j = s.find("*/", i + 2)
                j = n if j < 0 else j + 2
                blank(i, j); i = j; continue
            if c in "\"'":
                j = i + 1
                while j < n and s[j] != c and s[j] != "\n":
                    j += 2 if s[j] == "\\" else 1
                blank(i + 1, j); i = j + 1; before = "x"; continue
            if c == "`":
                j = i + 1
                while j < n and s[j] != "`":
                    if s[j] == "\\":
                        j += 2
                    elif s.startswith("${", j):
                        j = code(j + 2, True)
                    else:
                        j += 1
                blank(i + 1, j); i = j + 1; before = "x"; continue
            if c == "/" and (before in REGEX_AFTER or before in REGEX_WORDS):
                j, in_class = i + 1, False
                while j < n and s[j] != "\n" and (in_class or s[j] != "/"):
                    if s[j] == "\\":
                        j += 1
                    elif s[j] == "[":
                        in_class = True
                    elif s[j] == "]":
                        in_class = False
                    j += 1
                blank(i + 1, j); i = j + 1
                while i < n and WORD.match(s[i]):
                    i += 1
                before = "x"; continue
            if brace:
                if c == "{":
                    depth += 1
                elif c == "}":
                    if depth == 0:
                        return i + 1
                    depth -= 1
            if WORD.match(c):
                j = i
                while j < n and WORD.match(s[j]):
                    j += 1
                before = s[i:j]; i = j; continue
            if not c.isspace():
                before = c
            i += 1
        return i

    code(0, False)
    return "".join(m)


def string_at(s, m, i):
    """The string that starts at i (its quote), and the index after it."""
    j = m.index(s[i], i + 1)
    return json.loads('"' + s[i + 1:j].replace('"', '\\"') + '"') if s[i] == "'" else json.loads(s[i:j + 1]), j + 1


def pattern_bindings(t):
    """The names a destructuring pattern binds: {a, b: c, d = 1, ...e} → a, c, d, e."""
    t = re.sub(r"=[^,}\]]*", "", t)
    t = re.sub(r"[\w$]+\s*:", "", t)
    return re.findall(r"[A-Za-z_$][\w$]*", t)


def declared_names(m, i):
    """The names of a const/let/var declaration that starts at i, right after the keyword."""
    names, depth, start, n = [], 0, True, len(m)
    while i < n:
        c = m[i]
        if start and not c.isspace():
            if c in "{[":
                f = {"{": "}", "[": "]"}[c]
                p, j = 0, i
                while j < n:
                    p += m[j] == c
                    p -= m[j] == f
                    j += 1
                    if p == 0:
                        break
                names += pattern_bindings(m[i + 1:j - 1]); i = j
            else:
                word = re.match(r"[\w$]+", m[i:])
                if word:
                    names.append(word.group()); i += word.end()
            start = False; continue
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif depth == 0 and c == ",":
            start = True
        elif depth == 0 and (c == ";" or (c == "\n" and ends_statement(m, i))):
            break
        i += 1
    return names


def ends_statement(m, i):
    """A line break that ends the statement: neither the line nor the next one continues it."""
    a = m[:i].rstrip()[-1:]
    b = m[i:].lstrip()[:1]
    return a not in tuple(",=+-*/%&|^!?:(<>[{.") and b not in tuple(".,?:+-*/%&|^=)]}`") + ("",)


def import_clause(t):
    """`a`, `{ b, c as d }`, `* as e`, together: [(imported name or "*", local name)]."""
    l, t = [], t.strip()
    default = re.match(r"([A-Za-z_$][\w$]*)\s*(,|$)", t)
    if default:
        l.append(("default", default.group(1))); t = t[default.end():].strip()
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


def to_commonjs(s):
    """A module (import, export) rewritten for the loader: its imports move to the top, as Node evaluates them first; its
    exports become accessors on `exports`, which follow the value. Returns (code, [modules asked for])."""
    m = mask(s)
    edits, head, exported, asked = [], [], [], []
    k = [0]

    def ask_for(spec):
        asked.append(spec); k[0] += 1
        v = f"__i{k[0]}"
        head.append(f"const {v} = __ns(require({json.dumps(spec)}));")
        return v

    def replace(a, b, by=""):
        edits.append((a, b, by + "\n" * s[a:b].count("\n")))

    for x in re.finditer(r"(?<![\w$.])import\b", m):
        i, after = x.start(), m[x.end():].lstrip()
        meta = re.compile(r"\s*\.\s*meta\b").match(m, x.end())
        if meta:
            replace(i, meta.end(), "__meta"); continue
        if after.startswith("("):
            replace(i, x.end(), "__importer"); continue
        y = re.compile(r"import\s*(?:([\w$\s{},*]*?)\s*from\s*)?(?=[\"'])").match(m, i)
        if not y:
            continue
        spec, j = string_at(s, m, y.end())
        z = re.compile(r"\s*(?:with|assert)\s*\{[^}]*\}").match(m, j)
        j = z.end() if z else j
        j += m[j:j + 1] == ";"
        v = ask_for(spec)
        for name, local in import_clause(y.group(1) or ""):
            head.append(f"const {local} = {v if name == '*' else v + '[' + json.dumps(name) + ']'};")
        replace(i, j)

    for x in re.finditer(r"(?<![\w$.])export\b", m):
        i, j = x.start(), x.end()
        d = re.compile(r"\s+default\b\s*").match(m, j)
        if d:
            y = re.compile(r"(?:async\s+)?function\s*\*?\s*([\w$]+)|class\s+([\w$]+)").match(m, d.end())
            if y:
                exported.append(("default", y.group(1) or y.group(2)))
                replace(i, d.end())
            else:
                exported.append(("default", "__defaut"))
                replace(i, d.end(), "const __defaut = ")
            continue
        y = re.compile(r"\s+(?:(?:async\s+)?function\s*\*?\s*([\w$]+)|class\s+([\w$]+)|(const|let|var)\s)").match(m, j)
        if y:
            names = [y.group(1) or y.group(2)] if not y.group(3) else declared_names(m, y.end())
            exported += [(n, n) for n in names]
            replace(i, j); continue
        y = re.compile(r"\s*\*\s*(?:as\s+([\w$]+)\s*)?from\s*(?=[\"'])").match(m, j)
        z = None if y else re.compile(r"\s*\{([^}]*)\}\s*(from\s*(?=[\"']))?").match(m, j)
        if y or z:
            end = (y or z).end()
            items = [(e[-1], e[0]) for e in (re.split(r"\s+as\s+", e.strip()) for e in (z.group(1) if z else "").split(",")) if e[0]]
            if y or z.group(2):
                spec, end = string_at(s, m, end)
                v = ask_for(spec)
                if y and y.group(1):
                    exported.append((y.group(1), v))
                elif y:
                    head.append(f"__tout(exports, {v});")
                else:
                    exported += [(outside.strip("\"'"), f"{v}[{json.dumps(inside)}]") for outside, inside in items]
            else:
                exported += [(outside.strip("\"'"), inside) for outside, inside in items]
            end += m[end:end + 1] == ";"
            replace(i, end)

    out, last = [], 0
    for a, b, by in sorted(edits):
        out += [s[last:a], by]; last = b
    out.append(s[last:])
    accessors = ", ".join(f"{json.dumps(n)}: () => {v}" for n, v in exported)
    return f'"use strict"; __exporter(exports, {{{accessors}}}); ' + " ".join(head) + " " + "".join(out), asked


def required(s):
    """The `require("…")` calls with a literal string in a CommonJS file."""
    m = mask(s)
    l = []
    for x in re.finditer(r"(?<![\w$.])require\s*\(\s*(?=[\"'])", m):
        spec, j = string_at(s, m, x.end())
        if m[j:].lstrip().startswith(")"):
            l.append(spec)
    return l


def package_of(d):
    try:
        with open(os.path.join(d, "package.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def is_module(path):
    """As Node does: .mjs, .cjs, or the `type` of the nearest package.json."""
    if path.endswith(".mjs"):
        return True
    if path.endswith((".cjs", ".json")):
        return False
    d = os.path.dirname(path)
    while True:
        p = package_of(d)
        if p is not None:
            return p.get("type") == "module"
        if os.path.dirname(d) == d:
            return False
        d = os.path.dirname(d)


def resolve_file(c):
    for e in EXTENSIONS:
        if os.path.isfile(c + e):
            return c + e
    if os.path.isdir(c):
        p = package_of(c) or {}
        if isinstance(p.get("main"), str):
            f = resolve_file(os.path.join(c, p["main"]))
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


def par_exports(exp, subpath, conds):
    """The file an `exports` table gives for a subpath (".", "./x")."""
    if not isinstance(exp, dict) or not any(k.startswith(".") for k in exp):
        exp = {".": exp}
    if subpath in exp:
        return condition(exp[subpath], conds)
    for k, v in exp.items():
        if "*" in k:
            a, b = k.split("*", 1)
            if subpath.startswith(a) and subpath.endswith(b) and len(subpath) >= len(a) + len(b):
                r = condition(v, conds)
                return r.replace("*", subpath[len(a):len(subpath) - len(b)]) if r else None
    return None


def find(spec, origin, module):
    """The file an import or a require finds, as Node does, or None."""
    if spec.startswith(("./", "../", "/")) or spec in (".", ".."):
        return resolve_file(os.path.normpath(os.path.join(os.path.dirname(origin), spec)))
    pieces = spec.split("/")
    name = "/".join(pieces[:2] if spec.startswith("@") else pieces[:1])
    subpath = "." + spec[len(name):]
    conds = {"node", "import" if module else "require"}
    d = os.path.dirname(origin)
    while True:
        root = os.path.join(d, "node_modules", name)
        if os.path.isdir(root):
            p = package_of(root) or {}
            if "exports" in p:
                r = par_exports(p["exports"], subpath, conds)
                return resolve_file(os.path.join(root, r)) if r else None
            return resolve_file(root if subpath == "." else os.path.join(root, subpath))
        if os.path.dirname(d) == d:
            return None
        d = os.path.dirname(d)


LOADER = r"""(() => {
  const E = window.LIEN_ELECTRON, cache = {};
  // What a Node module would give: nothing, and the first thing used from it says so.
  const node = (chemin, racine) => new Proxy(function () {}, {
    get: (_, k) => k === "__esModule" ? racine : k === "default" && racine ? node(chemin) : typeof k === "symbol" || k === "then" ? undefined : node(`${chemin}.${k}`),
    apply() { throw new Error(`duppel: the preload uses ${chemin}, from Node, which the page doesn't have: Electron only gives it with sandbox: false, and the interface test only runs the page`); },
    construct() { throw new Error(`duppel: the preload uses new ${chemin}(), from Node, which the page doesn't have`); },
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
      if (t === undefined) throw new Error(`duppel: ${chemin} asks for require("${spec}"), a computed name the test doesn't follow; write it out in full`);
      throw new Error(`duppel: ${chemin} asks for "${spec}", not found (Cannot find module '${spec}')`);
    };
    const dossier = chemin.slice(0, chemin.lastIndexOf("/"));
    const meta = { url: "file://" + chemin, filename: chemin, dirname: dossier, resolve: (s) => s };
    f.call(module ? undefined : m.exports, m, m.exports, require, E.process, dossier, chemin, window, meta, (s) => Promise.resolve().then(() => __ns(require(s))), __ns, __exporter, __tout);
    return m.exports;
  };
"""


def bundle(entry):
    """The preload and what it takes in, as one script."""
    ids, modules, file = {}, [], [os.path.abspath(entry)]
    ids[file[0]] = 0
    while file:
        path = file.pop(0)
        with open(path, encoding="utf-8") as f:
            s = f.read()
        module = is_module(path)
        if path.endswith(".json"):
            code, asked = "module.exports = " + s + ";", []
        elif module:
            code, asked = to_commonjs(s)
        else:
            code, asked = s, required(s)
        table = {}
        for spec in asked:
            bare = spec[5:] if spec.startswith("node:") else spec
            if spec == "electron":
                table[spec] = "electron"
            elif bare == "process":
                table[spec] = "process"
            elif bare in NODE or spec.startswith("node:"):
                table[spec] = ["node", bare.replace("/", ".")]
            else:
                f = find(spec, path, module)
                if not f:
                    table[spec] = None
                    continue
                f = os.path.abspath(f)
                if f not in ids:
                    ids[f] = len(ids); file.append(f)
                table[spec] = ids[f]
        modules.append((ids[path], path, code, table, module))
    body = ",\n".join(
        f"[function (module, exports, require, process, __dirname, __filename, global, __meta, __importer, __ns, __exporter, __tout) {{{code}\n}}, "
        f"{json.dumps(path)}, {json.dumps(table)}, {json.dumps(module)}]"
        for _, path, code, table, module in sorted(modules))
    return (LOADER + "  const MODULES = [\n" + body + "\n];\n  charger(0);\n})();\n").encode()


# The former name, for a copy edited before that still calls it.
assembler = bundle
