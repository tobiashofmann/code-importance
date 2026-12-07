#!/usr/bin/env python3
"""Build the change-impact screen as one self-contained HTML file that works locally.

The result opens straight from disk (file://), offline, in any current browser: no server,
no canvas, no design-system files. The local runtime and the SAP Horizon styles are inlined.

  build_site.py model.json out/change-impact.html
  build_site.py model.json out/change-impact.html --title "my-project"
  build_site.py model.json out/change-impact.html --template project/Impact.dc.html   (an edited canvas artboard)
"""
import argparse, importlib.util, json, os, pathlib, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)

def load_inject():
    # loaded by path: `python3 -I` leaves the script folder off sys.path;
    # no __pycache__ in the installed skill folder
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("inject_data", os.path.join(HERE, "inject_data.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.inject

def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()

def inline_safe(text):
    return text.replace("</", "<\\/")      # an inlined script must not close its own tag

def replace_once(pattern, repl, text, what, flags=0):
    out, n = re.subn(pattern, repl, text, count=1, flags=flags)
    if n != 1:
        sys.exit("Template not as expected: %s not found" % what)
    return out

def standalone(html, title=None):
    css = read(os.path.join(SKILL, "assets", "local-runtime.css"))
    js = read(os.path.join(SKILL, "assets", "local-runtime.js"))

    # 1. drop the canvas runtime and the design-system files
    html = re.sub(r'[ \t]*<script[^>]*\ssrc="(?:\./)?(?:support\.js|ds/[^"]*)"[^>]*>\s*</script>[ \t]*\n?', "", html)
    html = re.sub(r'[ \t]*<link[^>]*\shref="(?:\./)?ds/[^"]*"[^>]*>[ \t]*\n?', "", html)

    # 2. the canvas markup becomes an inert <template>; the runtime renders it into #dc-root
    #    (before step 4, so that no text of the inlined runtime can be matched here)
    html = replace_once(r"<x-dc>", lambda m: '<template id="dc-template"><x-dc>', html, "<x-dc>")
    html = replace_once(r"</x-dc>", lambda m: '</x-dc></template>\n<div id="dc-root"></div>', html, "</x-dc>")

    # 3. the logic becomes a classic script that hands its class to the runtime
    html = replace_once(r'<script type="text/x-dc" data-dc-script', lambda m: "<script data-dc-script", html, "logic <script>")
    start = html.find("<script data-dc-script")
    end = html.find("</script>", start)
    if end < 0:
        sys.exit("Template not as expected: logic <script> is not closed")
    html = html[:end] + "\nwindow.DCComponent = Component;\n" + html[end:]

    # 4. inline the local runtime and styles
    head = ('<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            '<style>\n' + inline_safe(css) + '\n</style>\n'
            '<script>\n' + inline_safe(js) + '\n</script>\n</head>')
    html = replace_once(r"</head>", lambda m: head, html, "</head>")
    if title:
        safe = title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        html = re.sub(r"<title>(.*?)</title>", lambda m: "<title>%s – %s</title>" % (m.group(1), safe), html, count=1)
    return html

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", help="model.json from coverage_to_model.py")
    ap.add_argument("out", help="HTML file to write")
    ap.add_argument("--template", default=os.path.join(SKILL, "templates", "Impact.dc.html"),
                    help="template or existing canvas artboard (default: the skill's template)")
    ap.add_argument("--title", help="project name, added to the page title")
    a = ap.parse_args()

    model = json.load(open(a.model, encoding="utf-8"))
    try:
        html = load_inject()(model, read(a.template))
    except ValueError as e:
        sys.exit("%s: %s" % (e, a.template))
    html = standalone(html, a.title)

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(html)
    print("written: %s (%d tests, %d top-level packages)" % (os.path.abspath(a.out), model["tests"], len(model["packages"])))
    print("open:    " + pathlib.Path(a.out).resolve().as_uri())

if __name__ == "__main__":
    main()
