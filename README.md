# code-importance

An agent skill that turns code-coverage reports into a **change-impact screen**. For every package, class and method it shows how many tests run through it, so you can see where a change has a large effect before you make it.

It works with coverage reports from JavaScript, TypeScript, Java and ABAP projects. The screen is built for a Design canvas and uses the SAP Fiori Design System.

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

## What it does

1. **Collects coverage data.** The agent uses your coverage file, or runs the tests itself if it has the project.
2. **Converts it into a data model.** `scripts/coverage_to_model.py` reads lcov, Cobertura XML and JaCoCo XML.
3. **Fills the screen.** `scripts/inject_data.py` writes the data into `templates/Impact.dc.html`, or into a screen that already exists on a canvas. Any other changes made to that screen are kept.
4. **Publishes it** to a Design canvas, then gives you a short summary: counts, objects with very high impact, and notes on data quality.

### Supported inputs

| Language | Coverage file | Number of tests from |
| --- | --- | --- |
| JavaScript / TypeScript | `lcov.info` (Jest, Vitest, nyc, c8) | `--tests N` or JUnit XML |
| Java | JaCoCo XML or Cobertura XML (Maven, Gradle) | Surefire / Gradle JUnit XML |
| ABAP | Cobertura or JaCoCo XML from an ABAP Unit run | JUnit XML or `--tests N` |

For ABAP package hierarchies, pass a parent-package mapping (from table `TDEVC`) with `--package-map`.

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
- A Design canvas with the SAP Fiori Design System installed under `project/ds/sapfiori/`. Without a canvas, the agent still writes the HTML file.

## Layout

```text
skills/code-importance/
  SKILL.md                      # instructions for the agent
  scripts/coverage_to_model.py  # coverage report → data model (JSON)
  scripts/inject_data.py        # data model → screen
  templates/Impact.dc.html      # the change-impact screen
```

## License

[Apache 2.0](LICENSE)
