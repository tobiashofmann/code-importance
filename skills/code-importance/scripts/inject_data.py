#!/usr/bin/env python3
"""Put a change-impact model (from coverage_to_model.py) into the template or into an existing Impact artboard.

  inject_data.py model.json templates/Impact.dc.html out/project/Impact.dc.html
"""
import json, re, sys

def inject(model, tpl):
    """Return the template text with the model's data and number of tests filled in."""
    data = json.dumps(model["packages"], ensure_ascii=False)
    # escape every "<": "</script" would close the <script> early, and "<!--" followed by
    # "<script" would make the parser skip the real </script>. < is the same in JSON and JS.
    data = data.replace("<", "\\u003c")
    marker = "/*@@COVERAGE_DATA@@*/\n    return [];"
    if marker in tpl:
        out = tpl.replace(marker, "return " + data + ";", 1)
    else:
        # an artboard that already holds data: swap only its getData() body, keep everything else
        i = tpl.find("  getData() {")
        j = tpl.find("\n  }\n", i)
        if i < 0 or j < 0:
            raise ValueError("No getData() method found in the template")
        out = tpl[:i] + "  getData() {\n    return " + data + ";\n  }\n" + tpl[j + len("\n  }\n"):]
    out = out.replace("/*@@TESTS@@*/240", str(int(model["tests"])), 1)
    out = re.sub(r'("tests":\{"editor":"int","default":)\d+', lambda m: m.group(1) + str(int(model["tests"])), out, count=1)
    return out

def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    model = json.load(open(sys.argv[1], encoding="utf-8"))
    tpl = open(sys.argv[2], encoding="utf-8").read()
    try:
        out = inject(model, tpl)
    except ValueError as e:
        sys.exit("%s: %s" % (e, sys.argv[2]))
    open(sys.argv[3], "w", encoding="utf-8").write(out)
    print("written: %s (%d tests, %d top-level packages)" % (sys.argv[3], model["tests"], len(model["packages"])))

if __name__ == "__main__":
    main()
