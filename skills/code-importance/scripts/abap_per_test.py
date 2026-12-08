#!/usr/bin/env python3
"""Exact per-test impact for off-stack ABAP (abaplint transpiler + ABAP Unit on Node.js).

Runs every ABAP Unit test method on its own with V8 coverage and counts, per ABAP method,
the distinct tests that call it. Writes the data model of the change-impact screen (JSON).

Why: in an lcov report that c8 maps back to the ABAP sources, line hits are smeared (methods
no test calls often show 1) and function names are lost, so the usual converter can only
estimate. The raw V8 function counts of the transpiled JavaScript are exact, and the
transpiler names each function after its ABAP method.

  abap_per_test.py --src src --runner output/index.mjs > model.json
  abap_per_test.py --src src --runner output/index.mjs --lcov coverage/lcov.info --package ZMY_PKG > model.json

Prerequisite: the code is transpiled (the runner, by default output/index.mjs, and the
*.clas.mjs files exist), e.g. `npm run abap:transpile` or the project's test script.
--lcov (optional): an lcov.info whose SF paths point to the .abap files (c8 with source maps);
it only fills the line hits of the code view. Without it, executable lines of a method show
the method's test count.

Covered: global classes (*.clas.abap) and their local classes (*.clas.locals_imp.abap).
Not covered: test classes, programs, function groups, interfaces, CDS (no own JS functions).
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile, urllib.parse

LIST_MARK = "CODE_IMPORTANCE_TESTS:"

WRAPPER = r"""
function getData() {
  const all = __ciGetDataAll();
  if (process.env.CI_LIST_TESTS) {
    const names = [];
    for (const st of all) for (const m of st.methods || []) {
      const name = typeof m === "string" ? m : m.name;
      if (!(m && m.skip)) names.push(st.localClass + "." + name);
    }
    process.stdout.write("\n" + %s + JSON.stringify(names) + "\n");
    process.exit(0);
  }
  const want = process.env.CI_ONE_TEST;
  return all.map((st) => ({ ...st, methods: (st.methods || []).filter((m) =>
    st.localClass + "." + (typeof m === "string" ? m : m.name) === want) }))
    .filter((st) => st.methods.length > 0);
}
""" % json.dumps(LIST_MARK)


def make_runner(runner):
    src = open(runner, encoding="utf-8").read()
    if not re.search(r"\bfunction getData\(\)", src):
        raise SystemExit("No 'function getData()' in %s: is this the ABAP Unit runner of the transpiler?" % runner)
    src = re.sub(r"\bfunction getData\(\)", "function __ciGetDataAll()", src, count=1) + WRAPPER
    fd, path = tempfile.mkstemp(prefix="_ci_one_", suffix=".mjs", dir=os.path.dirname(os.path.abspath(runner)))
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(src)
    return path


def run_node(node, script, env, timeout):
    return subprocess.run([node, script], cwd=os.getcwd(), env={**os.environ, **env},
                          capture_output=True, text=True, timeout=timeout)


def failed(proc):
    if proc.returncode != 0:
        return True
    m = re.search(r"ABAP_UNIT_JSON_BEGIN\s*(.*?)\s*ABAP_UNIT_JSON_END", proc.stdout, re.S)  # patched runners
    if m:
        try:
            return any(r.get("status") == "FAILED" for r in json.loads(m.group(1)))
        except ValueError:
            pass
    return False


def js_names(abap_name):
    n = abap_name.lower().replace("~", "$")
    names = {n, "#" + n}
    if n == "constructor":
        names.add("constructor_")
    return names


def abap_files(src):
    for root, _dirs, files in os.walk(src):
        for f in sorted(files):
            if f.endswith(".clas.abap") or f.endswith(".clas.locals_imp.abap"):
                yield os.path.join(root, f)


def mjs_name(abap_path):
    b = os.path.basename(abap_path).lower()
    return b.replace(".clas.locals_imp.abap", ".clas.locals.mjs").replace(".clas.abap", ".clas.mjs")


def read_lcov(path):
    hits, cur = {}, None
    for line in open(path, encoding="utf-8", errors="replace"):
        line = line.strip()
        if line.startswith("SF:"):
            cur = os.path.normcase(os.path.abspath(line[3:]))
            hits.setdefault(cur, {})
        elif line.startswith("DA:") and cur:
            n, h = line[3:].split(",")[:2]
            hits[cur][int(n)] = int(h)
    return hits


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default="src", help="folder with the abapGit sources (default: src)")
    ap.add_argument("--runner", default="output/index.mjs", help="ABAP Unit runner of the transpiler (default: output/index.mjs)")
    ap.add_argument("--lcov", help="optional lcov.info mapped to the .abap files, for the line hits of the code view")
    ap.add_argument("--package", help="name of the top-level package (default: the project folder's name in upper case)")
    ap.add_argument("--node", default=shutil.which("node") or "node", help="node executable")
    ap.add_argument("--timeout", type=int, default=300, help="seconds per test (default: 300)")
    a = ap.parse_args()

    if not os.path.isfile(a.runner):
        raise SystemExit("Runner %s not found: transpile first (e.g. npm run abap:transpile)." % a.runner)
    if not os.path.isdir(a.src):
        raise SystemExit("Source folder %s not found." % a.src)

    runner = make_runner(a.runner)
    work = tempfile.mkdtemp(prefix="ci_v8_")
    reached, broken = {}, []
    try:
        proc = run_node(a.node, runner, {"CI_LIST_TESTS": "1"}, a.timeout)
        m = re.search(re.escape(LIST_MARK) + r"(\[.*\])", proc.stdout)
        if not m:
            raise SystemExit("Could not list the tests:\n" + (proc.stdout + proc.stderr)[-2000:])
        tests = json.loads(m.group(1))
        for i, test in enumerate(tests, 1):
            print("[%d/%d] %s" % (i, len(tests), test), file=sys.stderr)
            cov = os.path.join(work, str(i))
            os.makedirs(cov)
            proc = run_node(a.node, runner, {"CI_ONE_TEST": test, "NODE_V8_COVERAGE": cov}, a.timeout)
            if failed(proc):
                broken.append(test)
            for f in os.listdir(cov):
                data = json.load(open(os.path.join(cov, f), encoding="utf-8"))
                for script in data.get("result", []):
                    base = urllib.parse.unquote(script.get("url", "")).rsplit("/", 1)[-1].lower()
                    if not base.endswith(".mjs") or ".testclasses." in base:
                        continue
                    for fn in script.get("functions", []):
                        if fn.get("functionName") and fn["ranges"] and fn["ranges"][0]["count"] > 0:
                            reached.setdefault((base, fn["functionName"]), set()).add(test)
    finally:
        os.remove(runner)
        shutil.rmtree(work, ignore_errors=True)

    hits = read_lcov(a.lcov) if a.lcov else {}
    src_root = os.path.abspath(a.src)
    packages = {}  # sub-folder ("" = top level) -> {class name: [methods]}
    for path in abap_files(a.src):
        mjs = mjs_name(path)
        owner = os.path.basename(path).split(".")[0].upper()
        file_hits = hits.get(os.path.normcase(os.path.abspath(path)), {})
        rel = os.path.relpath(os.path.dirname(os.path.abspath(path)), src_root)
        classes = packages.setdefault("" if rel == "." else rel, {})
        cls = meth = None
        for n, code in enumerate(open(path, encoding="utf-8", errors="replace").read().split("\n"), 1):
            ci = re.match(r"\s*CLASS\s+(\S+)\s+IMPLEMENTATION", code, re.I)
            if ci:
                cls = ci.group(1).upper()
                continue
            mi = re.match(r"\s*METHOD\s+([^\s.]+)[^.]*\.", code, re.I)
            if mi and cls:
                users = set()
                for js in js_names(mi.group(1)):
                    users |= reached.get((mjs, js), set())
                name = owner if cls == owner else owner + " / " + cls
                meth = {"name": mi.group(1).upper(), "rt": len(users), "lines": []}
                classes.setdefault(name, []).append(meth)
            if meth is not None:
                executable = not re.match(r"\s*(\"|\*|$)", code) and not re.match(r"\s*(METHOD|ENDMETHOD)\b", code, re.I)
                h = None
                if executable:
                    h = 0 if meth["rt"] == 0 else file_hits.get(n, meth["rt"] if not file_hits else None)
                meth["lines"].append([code, h, n])
                if re.match(r"\s*ENDMETHOD\s*\.", code, re.I):
                    meth = None

    def as_classes(d):
        return [{"name": c, "methods": ms} for c, ms in sorted(d.items()) if ms]

    top = a.package or os.path.basename(os.getcwd()).upper()
    root = {"pkg": top, "classes": as_classes(packages.pop("", {})), "packages": []}
    for folder, d in sorted(packages.items()):
        if as_classes(d):
            root["packages"].append({"pkg": folder.replace(os.sep, "/").upper(), "classes": as_classes(d), "packages": []})

    notes = ["Exact: each of the %d ABAP Unit tests was run alone; 'affected tests' per method is the number of "
             "distinct tests that call it (V8 function coverage of the transpiled code)." % len(tests),
             "Only classes are measured; interfaces, CDS views, programs and function groups are not shown."]
    notes.append("Line hits in the code view come from %s and are approximate." % os.path.basename(a.lcov) if a.lcov
                 else "Without --lcov, executable lines show their method's test count, not real line hits.")
    if broken:
        notes.append("%d test(s) failed when run alone: %s. Their coverage still counts." % (len(broken), ", ".join(broken)))
    json.dump({"tests": len(tests), "notes": notes, "packages": [root]}, sys.stdout, indent=1)
    print(file=sys.stderr)
    print("%d tests, %d method(s) measured%s" % (len(tests), sum(len(m) for d in [root] + root["packages"] for c in d["classes"] for m in [c["methods"]]),
          ("; failed alone: " + ", ".join(broken)) if broken else ""), file=sys.stderr)


if __name__ == "__main__":
    main()
