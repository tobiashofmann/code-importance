# code-importance

An agent skill that turns code-coverage reports into a **change-impact screen**. For every package, class and method it shows how many tests run through it, so you can see where a change has a large effect before you make it.

It works with coverage reports from JavaScript, TypeScript, Java and ABAP projects. The result is **a single HTML file that works locally**: open it with a double-click. It needs no server and no network connection, and you can pass it on as one file. The screen follows the SAP Fiori (Horizon) look.

## Install

```bash
npx skills add tobiashofmann/code-importance
```

Options:

```bash
npx skills add tobiashofmann/code-importance -g               # install for your user, not just this project
npx skills add tobiashofmann/code-importance -a claude-code   # install for one agent only
```

Then ask your agent something like *"Show me the change impact of this project"* or *"Which classes are risky to change?"*.

## Update

```bash
npx skills update code-importance        # update the skill in this project
npx skills update code-importance -g     # update a global (user-level) install
```

`npx skills list` shows the skills installed in this project; `npx skills list -g` shows global ones.

## What it does

1. **Collects coverage data.** The agent uses your coverage file, or runs the tests itself if it has the project.
2. **Converts it into a data model.** `scripts/coverage_to_model.py` reads lcov, Cobertura XML and JaCoCo XML.
3. **Builds the local site.** `scripts/build_site.py` writes one self-contained HTML file, by default `change-impact/index.html` in your project. It stays out of `coverage/` and `target/`, because test runs and `clean` tasks empty those folders.
4. **Reports the result.** You get the path of the file and a short summary: counts, objects with very high impact, and notes on data quality.

Optionally, the agent can also put the screen on a Design canvas (`scripts/inject_data.py`). The local file is created in any case.

To build the file yourself without an agent:

```bash
python3 -I skills/code-importance/scripts/coverage_to_model.py --tests 240 --src . coverage/lcov.info > model.json
python3 -I skills/code-importance/scripts/build_site.py model.json change-impact/index.html --title "my-project"
```

### Supported inputs

| Language | Coverage file | Number of tests from |
| --- | --- | --- |
| JavaScript / TypeScript | `lcov.info` (Jest, Vitest, nyc, c8) | `--tests N` or JUnit XML |
| Java | JaCoCo XML or Cobertura XML (Maven, Gradle) | Surefire / Gradle JUnit XML |
| ABAP | Cobertura or JaCoCo XML from an ABAP Unit run | JUnit XML or `--tests N` |

For ABAP package hierarchies, pass a parent-package mapping (from table `TDEVC`) with `--package-map`.

**Off-stack ABAP** (abaplint transpiler, ABAP Unit on Node.js): `scripts/abap_per_test.py` runs every test method alone and counts, per ABAP method, the distinct tests that call it. The numbers are exact, and no coverage export is needed:

```bash
python3 -I skills/code-importance/scripts/abap_per_test.py --src src --runner output/index.mjs --package ZMY_PKG > model.json
```

It needs Node.js and transpiled code (`output/`). An lcov mapped to the `.abap` files can be passed with `--lcov` for the line hits of the code view.

## How to read the screen

**Impact** is the number of distinct tests that run through an object, divided by the number of all tests:

| Level | Share of tests |
| --- | --- |
| 🔴 Very high | ≥ 90 % |
| 🟠 High | 60–89 % |
| 🟡 Medium | 30–59 % |
| 🔵 Low (light blue) | 10–29 % |
| 🔵 Very low (blue) | < 10 % |

The screen has four tabs:

- **Packages** lets you drill down from the top-level packages to the code lines.
- **Classes** lists all packages with their classes.
- **Methods** lists all classes with their methods.
- **Matrix** shows packages and classes as a grid of cards.

You can filter by impact level and sort by largest impact.

Keep in mind:

- **Blue does not mean safe.** It only means that few tests would notice a change. Untested code is blue too, and the screen says nothing about how good the tests are.
- **Exact numbers need per-test coverage**, which means one coverage file per test or test class, passed with `--per-test`. Without it, the number of affected tests is estimated from hit counts.
- **JaCoCo and many ABAP exports** only record whether a line was covered, not how often. Every covered object then shows as very high impact until per-test coverage is used.

## Requirements

- Python 3 (standard library only)
- Only for `abap_per_test.py`: Node.js and an ABAP project transpiled with the abaplint transpiler
- A current browser to open the result (tested in Chrome)
- Only for the optional canvas output: a Design canvas with the SAP Fiori Design System installed under `project/ds/sapfiori/`

## Layout

```text
skills/code-importance/
  SKILL.md                      # instructions for the agent
  scripts/coverage_to_model.py  # coverage report → data model (JSON)
  scripts/abap_per_test.py      # off-stack ABAP: exact per-test counts → data model (JSON)
  scripts/build_site.py         # data model → local, self-contained HTML file
  scripts/inject_data.py        # data model → screen on a Design canvas (optional)
  templates/Impact.dc.html      # the change-impact screen (single source for both outputs)
  assets/local-runtime.js       # renders the template in a plain browser
  assets/local-runtime.css      # SAP Horizon colours and component styles
```

## License

[Apache 2.0](LICENSE)
