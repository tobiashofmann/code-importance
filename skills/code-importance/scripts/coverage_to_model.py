#!/usr/bin/env python3
"""Convert code-coverage reports into the data model of the change-impact screen.

Supported inputs (auto-detected per file):
  * lcov            (lcov.info: JavaScript / TypeScript via Istanbul, nyc, c8, Jest, Vitest; also others)
  * Cobertura XML   (Java, JS/TS cobertura reporter, ABAP tools that export Cobertura)
  * JaCoCo XML      (Java, ABAP Unit runners that export JaCoCo)

Output: JSON  {"tests": N, "notes": [...], "packages": [ <package> ... ]}
  package = {"pkg": name, "classes": [<class>], "packages": [<package>]}
  class   = {"name": name, "methods": [<method>]}
  method  = {"name": name, "rt": tests_reaching, "lines": [[code, hits|null, line_no], ...]}

Usage examples:
  coverage_to_model.py --tests 240 --src . lcov.info > model.json
  coverage_to_model.py --junit 'reports/*.xml' --src src/main/java jacoco.xml > model.json
  coverage_to_model.py --tests 180 --package-map abap_packages.json cobertura.xml > model.json
  coverage_to_model.py --per-test 'coverage/per-test/*.info' --src . > model.json   (most exact)
"""
import argparse, glob, json, os, re, sys
import xml.etree.ElementTree as ET
from collections import defaultdict, OrderedDict

# ---------------------------------------------------------------- parsing
# A parsed unit is one class (or one source file) with methods and per-line hit counts.
# unit = {"pkg": "a/b/c" or ABAP package, "name": class name, "file": path or None,
#         "methods": [(name, start_line)], "lines": {line_no: hits}, "binary": bool}

def parse_lcov(path):
    units, cur, fnl = [], None, {}
    for raw in open(path, encoding="utf-8", errors="replace"):
        line = raw.strip()
        if line.startswith("SF:"):
            f = line[3:]
            # "key": files that differ only in extension (foo.ts, foo.tsx) must stay apart when merging
            cur = {"file": f, "key": f, "pkg": os.path.dirname(f).replace("\\", "/"),
                   "name": os.path.splitext(os.path.basename(f))[0],
                   "methods": [], "lines": {}, "binary": False}
            fnl = {}
        elif cur is None:
            continue
        elif line.startswith("FN:"):
            # FN:<start>,<name> (lcov 1.x, Istanbul) or FN:<start>,<end>,<name> (lcov 2.x)
            m = re.match(r"(\d+),(?:\d+,)?(.*)", line[3:])
            if m:
                cur["methods"].append((m.group(2), int(m.group(1))))
        elif line.startswith("FNL:"):
            # lcov 2.2+: FNL:<index>,<start>[,<end>] and FNA:<index>,<hits>,<name>
            parts = line[4:].split(",")
            if len(parts) >= 2:
                fnl[parts[0]] = int(parts[1])
        elif line.startswith("FNA:"):
            parts = line[4:].split(",", 2)
            if len(parts) == 3 and parts[0] in fnl:
                cur["methods"].append((parts[2], fnl[parts[0]]))
        elif line.startswith("DA:"):
            parts = line[3:].split(",")
            cur["lines"][int(parts[0])] = int(float(parts[1]))
        elif line == "end_of_record":
            units.append(cur); cur = None
    return units

def parse_cobertura(root):
    units = []
    for pkg in root.iter("package"):
        pname = pkg.get("name", "")
        for cls in pkg.iter("class"):
            u = {"file": cls.get("filename"), "pkg": pname,
                 "name": cls.get("name", "").split(".")[-1].split("/")[-1],
                 "methods": [], "lines": {}, "binary": False}
            for m in cls.iter("method"):
                nums = [int(l.get("number")) for l in m.iter("line")]
                if nums:
                    u["methods"].append((m.get("name"), min(nums)))
            for l in cls.iter("line"):
                u["lines"][int(l.get("number"))] = int(float(l.get("hits", "0")))
            units.append(u)
    return units

def parse_jacoco(root):
    # JaCoCo has no hit counts: a line is covered or not. Hits are filled in later (see --tests).
    units = []
    for pkg in root.iter("package"):
        pname = pkg.get("name", "")
        src_lines = {}
        for sf in pkg.findall("sourcefile"):
            src_lines[sf.get("name")] = {int(l.get("nr")): (1 if int(l.get("ci", "0")) > 0 else 0)
                                         for l in sf.findall("line") if int(l.get("mi", "0")) + int(l.get("ci", "0")) > 0}
        # inner and anonymous classes ($) belong to their outer class
        outers = OrderedDict()
        for cls in pkg.findall("class"):
            name = cls.get("name", "").split("/")[-1].split("$")[0]
            o = outers.setdefault(name, {"sfn": cls.get("sourcefilename"), "methods": []})
            # synthetic lambda methods lie inside other methods and would split them
            o["methods"] += [(m.get("name"), int(m.get("line"))) for m in cls.findall("method")
                             if m.get("line") and m.get("name") != "<clinit>"
                             and not m.get("name", "").startswith("lambda$")]
        # several top-level classes in one source file: each gets the lines from its
        # first method up to the line before the next class's first method
        starts_in_file = defaultdict(list)
        for o in outers.values():
            if o["methods"]:
                starts_in_file[o["sfn"]].append(min(l for _, l in o["methods"]))
        for name, o in outers.items():
            sfn, lines = o["sfn"], src_lines.get(o["sfn"], {})
            if o["methods"]:
                lo = min(l for _, l in o["methods"])
                later = [s for s in starts_in_file[sfn] if s > lo]
                hi = min(later) - 1 if later else float("inf")
                lines = {k: v for k, v in lines.items() if lo - 1 <= k < hi}
            elif starts_in_file[sfn]:
                lines = {}  # no methods of its own; the file's lines belong to the other classes
            units.append({"file": (pname + "/" + sfn) if sfn else None, "pkg": pname, "name": name,
                          "methods": o["methods"], "lines": lines, "binary": True})
    # the same package can appear in several groups of a multi-module report: merge
    merged = OrderedDict()
    for u in units:
        k = (u["pkg"], u["name"])
        if k in merged:
            merged[k]["methods"] += u["methods"]; merged[k]["lines"].update(u["lines"])
        else:
            merged[k] = u
    return list(merged.values())

def parse_any(path):
    head = open(path, encoding="utf-8", errors="replace").read(4096)
    # JaCoCo's root element is <report>; the DOCTYPE line is often missing in ABAP exports
    if re.search(r"<report[\s>]", head) or "<!DOCTYPE report" in head:
        return parse_jacoco(ET.parse(path).getroot())
    if "<coverage" in head:
        return parse_cobertura(ET.parse(path).getroot())
    if re.search(r"^(TN|SF):", head, re.M):
        return parse_lcov(path)
    raise SystemExit("Unknown format: %s (expected lcov, Cobertura or JaCoCo XML)" % path)

# ---------------------------------------------------------------- tests
def count_junit(patterns):
    n = 0
    for pat in patterns:
        for f in glob.glob(pat, recursive=True):
            try:
                root = ET.parse(f).getroot()
            except ET.ParseError:
                continue
            n += sum(1 for _ in root.iter("testcase"))
    return n

# ---------------------------------------------------------------- source
def read_source(unit, src_roots):
    f = unit.get("file")
    if not f:
        return None
    cands = [f] + [os.path.join(r, f) for r in src_roots]
    # Java/JaCoCo: package path + file name; also try stripping leading folders
    cands += [os.path.join(r, *f.split("/")[k:]) for r in src_roots for k in range(1, 4)]
    # Paths come from the report, which may not be trustworthy: only read files that
    # resolve (symlinks and ".." included) to a place inside a source root.
    allowed = [os.path.realpath(r) for r in (src_roots or ["."])]
    for c in cands:
        real = os.path.realpath(c)
        if not any(real == r or real.startswith(r.rstrip(os.sep) + os.sep) for r in allowed):
            continue
        if os.path.isfile(real):
            return open(real, encoding="utf-8", errors="replace").read().split("\n")
    return None

# ---------------------------------------------------------------- building the model
def split_methods(unit, src):
    """Assign every line to the method it belongs to (from method start to the next start)."""
    lines = unit["lines"]
    starts = sorted(set((l, n) for n, l in unit["methods"]), key=lambda x: x[0])
    if not starts:
        starts = [(min(lines) if lines else 1, "(file)")]
    out = []
    first_line = min([s for s, _ in starts] + ([min(lines)] if lines else []))
    if lines and min(lines) < starts[0][0]:
        starts = [(first_line, "(module level)")] + starts
    for ix, (start, name) in enumerate(starts):
        end = starts[ix + 1][0] - 1 if ix + 1 < len(starts) else max([start] + list(lines))
        body = []
        for ln in range(start, end + 1):
            code = src[ln - 1] if src and 0 < ln <= len(src) else None
            hits = lines.get(ln)
            if code is None and hits is None:
                continue
            if code is not None and hits is None and not code.strip():
                continue  # skip empty, non-executable lines
            body.append([(code if code is not None else "line %d" % ln).rstrip()[:160], hits, ln])
        # trim trailing non-executable lines (e.g. blank lines before the next method)
        while body and body[-1][1] is None and len(body) > 1 and not body[-1][0].strip():
            body.pop()
        if any(h is not None for _, h, _ in body):
            out.append({"name": name, "lines": body})
    return out

def package_tree(units_by_pkg, package_map, dotted=False):
    """Build the package hierarchy. ABAP: parent via package_map; paths: by '/' or '.' segments."""
    nodes = {}
    def node(name):
        if name not in nodes:
            nodes[name] = {"pkg": name, "classes": [], "packages": []}
        return nodes[name]
    roots = []
    if package_map:
        for pkg in units_by_pkg:
            node(pkg)
        changed = True
        while changed:  # make sure every ancestor named in the map exists
            changed = False
            for name in list(nodes):
                par = package_map.get(name)
                if par and par not in nodes:
                    node(par); changed = True
        for name, n in nodes.items():
            par = package_map.get(name)
            (nodes[par]["packages"] if par in nodes else roots).append(n)
    else:
        for pkg in units_by_pkg:
            parts = [p for p in re.split(r"[/.\\]", pkg) if p] or ["(root)"]
            for k in range(1, len(parts) + 1):
                name = "/".join(parts[:k])
                n = node(name)
                if k == 1:
                    if n not in roots: roots.append(n)
                else:
                    par = nodes["/".join(parts[:k - 1])]
                    if n not in par["packages"]: par["packages"].append(n)
            nodes["/".join(parts)]["key"] = pkg
    for n in nodes.values():
        key = n.get("key", n["pkg"])
        n["classes"] = units_by_pkg.get(key, [])
    # collapse chains like com -> shop -> order (no classes, one child) into one node "com.shop.order"
    def collapse(n):
        while not n["classes"] and len(n["packages"]) == 1:
            ch = n["packages"][0]
            n["pkg"] = ch["pkg"]; n["classes"] = ch["classes"]; n["packages"] = ch["packages"]
        for ch in n["packages"]:
            collapse(ch)
        return n
    roots = [collapse(r) for r in roots]
    def clean(n):
        name = n["pkg"].replace("/", ".") if dotted else n["pkg"]
        return {"pkg": name, "classes": n["classes"], "packages": [clean(c) for c in n["packages"]]}
    return [clean(r) for r in roots]

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reports", nargs="*", help="lcov.info / cobertura.xml / jacoco.xml")
    ap.add_argument("--tests", type=int, help="number of all tests")
    ap.add_argument("--junit", action="append", default=[], help="JUnit XML files (glob) used to count the tests")
    ap.add_argument("--src", action="append", default=[], help="source root(s), so the code of each line can be shown")
    ap.add_argument("--package-map", help="JSON {package: parent package} for ABAP package hierarchies")
    ap.add_argument("--per-test", action="append", default=[],
                    help="glob of coverage files, one per test or test class. Gives exact numbers of affected tests.")
    a = ap.parse_args()
    notes = []

    package_map = json.load(open(a.package_map)) if a.package_map else None
    per_test_files = sorted(f for pat in a.per_test for f in glob.glob(pat, recursive=True))

    # ---- collect units; with per-test files, hits = number of distinct tests covering a line
    if a.per_test and a.reports:
        sys.exit("Pass either report files or --per-test, not both: with --per-test the reports would be ignored.")
    if a.per_test and not per_test_files:
        sys.exit("--per-test matched no files: %s" % ", ".join(a.per_test))
    if per_test_files:
        merged = OrderedDict()
        for f in per_test_files:
            for u in parse_any(f):
                k = u.get("key") or (u["pkg"], u["name"])
                m = merged.setdefault(k, {**u, "lines": defaultdict(int), "methods": list(u["methods"])})
                m["methods"] = list(OrderedDict.fromkeys(m["methods"] + u["methods"]))
                for ln, h in u["lines"].items():
                    m["lines"][ln] += 1 if h > 0 else 0
        units = list(merged.values())
        tests = a.tests or len(per_test_files)
        notes.append("Per-test coverage: values are the number of distinct tests per line (exact).")
    else:
        units = [u for r in a.reports for u in parse_any(r)]
        tests = a.tests or (count_junit(a.junit) if a.junit else 0)
        if not tests:
            sys.exit("Number of tests missing: pass --tests N or --junit 'path/*.xml'.")
        if any(u["binary"] for u in units):
            notes.append("JaCoCo/ABAP only report covered yes/no: covered lines count as reached by all tests. For real numbers provide per-test coverage (--per-test).")
            for u in units:
                if u["binary"]:
                    u["lines"] = {k: (tests if v else 0) for k, v in u["lines"].items()}
        notes.append("Without per-test coverage, 'affected tests' are estimated from hit counts (loops count several times).")

    # ---- classes with methods and source lines
    by_pkg = defaultdict(list)
    missing_src = 0
    for u in units:
        src = read_source(u, a.src)
        if src is None: missing_src += 1
        methods = []
        for m in split_methods(u, src):
            exec_hits = [h for _, h, _ in m["lines"] if h is not None]
            entry = exec_hits[0] if exec_hits else 0
            methods.append({"name": m["name"], "rt": min(tests, entry), "lines": m["lines"]})
        if not methods:
            continue
        by_pkg[u["pkg"]].append({"name": u["name"], "methods": methods})
    if missing_src:
        notes.append("%d files without source code found (pass --src); they show 'line N' instead of code." % missing_src)

    dotted = all((u.get("file") or "").endswith(".java") or not u.get("file") for u in units)
    model = {"tests": tests, "notes": notes, "packages": package_tree(by_pkg, package_map, dotted)}
    json.dump(model, sys.stdout, ensure_ascii=False, indent=1)
    sys.stdout.write("\n")

if __name__ == "__main__":
    main()