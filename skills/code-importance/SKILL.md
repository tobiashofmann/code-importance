---
name: code-importance
description: Turns code-coverage reports (lcov, Cobertura, JaCoCo) from JavaScript, TypeScript, Java or ABAP projects into a change-impact screen, a self-contained HTML page that works locally (optionally also on a Design canvas), that shows how many tests run through each package, class and method, so it is clear where a change has a large effect. Use when someone wants to see the change risk or importance of code objects.
---

# Code importance

This skill turns a project's coverage data into one interactive screen: **Change impact**.

**The result of every run is a local HTML file** that the person can open by double-click: one self-contained file, no server, no network, no canvas needed. A Design canvas is an optional extra (step 5), never a replacement for the local file.

The screen answers one question: how many tests run through a package, class, method or code line, and therefore how large is the effect of a change there? The colour scale runs from red (very high impact) through orange, yellow and light blue to blue (very low impact).

The screen is a finished template in `templates/Impact.dc.html`. You only supply the data. Do not change its layout, colours or logic unless the person asks for it.

## Files of this skill

Paths are relative to this skill's folder.

- `scripts/coverage_to_model.py`: reads lcov, Cobertura XML and JaCoCo XML and writes the data model as JSON.
- `scripts/abap_per_test.py`: exact per-test counts for off-stack ABAP (abaplint transpiler, ABAP Unit on Node.js); writes the data model directly.
- `scripts/build_site.py`: builds the local HTML file from the data model (step 3).
- `scripts/inject_data.py`: puts the data model into the template or into an existing Impact artboard on a canvas (step 5).
- `templates/Impact.dc.html`: the change-impact screen, the single source for both outputs.
- `assets/local-runtime.js`, `assets/local-runtime.css`: render the template in a plain browser, with SAP Horizon colours and look-alikes of the SAP Fiori components. `build_site.py` inlines them.

On a Design canvas the template uses the **SAP Fiori Design System**, which must then be installed on the canvas (step 5). The local file does not need it.

## Step 1: Get the coverage data and the number of tests

Ask for the files if you don't have them yet. If you have the project, run the tests yourself. Per language:

| Language | Coverage file | How it is produced | Number of tests |
| --- | --- | --- | --- |
| JavaScript / TypeScript | `coverage/lcov.info` | Jest: `--coverage --coverageReporters=lcov`; Vitest: `--coverage.reporter=lcov`; nyc / c8: `--reporter=lcov` | `jest --json` (`numTotalTests`) or a JUnit reporter (`jest-junit`) |
| Java | `target/site/jacoco/jacoco.xml` (Maven) or `build/reports/jacoco/test/jacocoTestReport.xml` (Gradle); Cobertura XML also works | `mvn test jacoco:report` or `gradle test jacocoTestReport` | Surefire / Gradle JUnit XML: `--junit 'target/surefire-reports/*.xml'` |
| ABAP | Cobertura or JaCoCo XML from an ABAP Unit run with coverage (e.g. ABAP Unit runners in CI/CD pipelines, ADT export) | ABAP Unit with coverage measurement | JUnit XML of the ABAP Unit run, or the count from the run |

**ABAP package hierarchy:** coverage files only know a class's direct package. For parent and sub-packages you need a mapping package → parent package as JSON, e.g. `{"ZSD_ORDER_API": "ZSD_ORDER"}`. You get it from table `TDEVC` (fields `DEVCLASS`, `PARENTCL`) or from the person. Pass it with `--package-map`.

**Exact numbers (recommended):** the impact is the number of *distinct* tests that run through an object. Only coverage per test or per test class (one coverage file each) gives this exactly. Pass such files with `--per-test 'path/*.info'`. Without them, the number of affected tests is estimated from hit counts, and loops count several times.

**Off-stack ABAP (abaplint transpiler, ABAP Unit on Node.js):** use `scripts/abap_per_test.py` instead of steps 1 and 2. It runs every test method alone and counts, per ABAP method, the distinct tests that call it, so the numbers are exact. The lcov of such projects is not usable for this: c8 maps the transpiled JavaScript back to the ABAP lines, but uncalled methods often show 1 hit and method names are lost. Signs of such a project: `abap_transpile.json`, an `output/index.mjs` runner, npm scripts that call `abap_transpile`.

```bash
npm run abap:transpile          # or the project's test script, so output/ is current
python3 -I scripts/abap_per_test.py --src src --runner output/index.mjs --lcov coverage/lcov.info --package <ABAP package> > model.json
```

- `--lcov` is optional and only fills the line hits of the code view (an lcov mapped to the `.abap` files, e.g. from `c8 --reporter=lcov`). Without it, executable lines show their method's test count.
- `--package` names the top-level package (default: the project folder's name). Sub-folders of `--src` become sub-packages.
- It covers global classes and their local classes; test classes, interfaces, CDS views, programs and function groups are not shown. A test that fails when run alone is named in `notes`.
- It writes a temporary runner next to `--runner` and removes it again. Then continue with step 3.

## Step 2: Convert into the data model

```bash
python3 -I scripts/coverage_to_model.py --tests 240 --src . coverage/lcov.info > model.json
python3 -I scripts/coverage_to_model.py --junit 'target/surefire-reports/*.xml' --src src/main/java target/site/jacoco/jacoco.xml > model.json
python3 -I scripts/coverage_to_model.py --tests 180 --package-map abap_packages.json abap_coverage.xml > model.json
python3 -I scripts/coverage_to_model.py --per-test 'coverage/per-test/*.info' --src . > model.json
```

- `--src` points to the source root, so the code view shows real code instead of "line N".
- Several reports, e.g. frontend and backend, can simply be listed one after another.
- The script writes notes on data quality into `notes`. **Pass every note on to the person**, especially these:
  - **JaCoCo and many ABAP exports** only report covered yes/no. Covered lines are then counted as if every test ran through them, so every covered object shows as very high impact. Real gradations need per-test coverage.
  - **Without per-test coverage**, the number of affected tests is estimated from hit counts.

Data model (this is what the template expects):

```json
{ "tests": 240, "notes": ["…"], "packages": [
  { "pkg": "ZSD_ORDER", "classes": [], "packages": [
    { "pkg": "ZSD_ORDER_API", "packages": [], "classes": [
      { "name": "ZCL_SD_ORDER_API", "methods": [
        { "name": "CREATE_ORDER", "rt": 228,
          "lines": [["METHOD create_order.", null, 20], ["  DATA(lo) = …", 240, 21]] } ] } ] } ] } ] }
```

The fields mean:

- `tests`: number of all tests.
- `rt`: distinct tests that reach the method.
- `lines`: `[code, hits or null for not executable, line number]`.

## Step 3: Build the local HTML file (always)

```bash
python3 -I scripts/build_site.py model.json change-impact/index.html --title "<project name>"
```

- Write the file into the person's project root as `change-impact/index.html`, unless they name another path. Not into `coverage/`, `target/` or `build/`: test runs and `clean` tasks empty those folders.
- The script prints the absolute path and a `file://` link. The file contains everything (data, logic, styles), works offline and can be passed on as a single file.
- If the person has an edited canvas artboard and wants it locally, pass it with `--template path/to/Impact.dc.html`.

## Step 4: Report the result

Give the absolute path of the HTML file and how to open it (double-click, or `open <path>` on macOS, `xdg-open <path>` on Linux, `start <path>` on Windows). Add a short summary: number of packages, classes and methods, number of tests, the objects with very high impact, and the notes from `notes`.

Do not finish a run without this file. If building it fails, fix the cause or say clearly that there is no local result.

## Step 5 (optional): Put it on a Design canvas

Only when the person asks for a canvas, or a canvas with the screen already exists. The local file from step 3 is delivered anyway.

```bash
python3 -I scripts/inject_data.py model.json templates/Impact.dc.html out/project/Impact.dc.html
```

If the screen already exists on a canvas, read its `project/Impact.dc.html` and pass it instead of the template. The script then only replaces the body of `getData()` and the default number of tests. Every other change made to the artboard is kept.

Follow the instructions of the **Design** artifact type; they arrive when you read or create the canvas. For this skill also:

1. **Existing canvas with the screen:** run `inject_data.py` with the existing file, then send only `project/Impact.dc.html`, not the index file.
2. **New canvas:** create it from the Design type, with the project name as title. Then:
   - **Install the design system:** use `list` (type "Design System") to find the *SAP Fiori Design System* and install it into the folder `project/ds/sapfiori/`, following the Design type's rules. The template points at this folder and at the global name `SAPFioriDesignSystem_c3afa4`. If the design system is not available, say so and ask how to continue. Without it the shell bar, tabs, cards and switches are missing.
   - **`project/canvas.json`:** one entry in `boards`: `Impact.dc.html` with x 0, y 0, w 1440, h 1400, title "Change impact", `"expand": "fill"` and `"is_interactive": true`. Also `order` `["Impact.dc.html"]` and `launch` `{"view":"focused","file":"Impact.dc.html"}`.
   - **Send** the index and `Impact.dc.html` together.
3. Then add the canvas link to the result from step 4. Don't check the canvas as well unless the person asks.

If the session has no Design type, skip this step: the local file is the result.

## What the screen shows (for explaining)

- **Impact** = distinct tests that run through an object ÷ all tests. Red (very high) ≥ 90%, orange (high) 60–89%, yellow (medium) 30–59%, light blue (low) 10–29%, blue (very low) < 10%.
- **Class and package:** at least as many tests as their most-run method.
- **Tabs:**
  - Packages: drill-down from top-level packages to the code. Each level has a header with the impact, a warning message and key figures.
  - Classes: all packages with their classes.
  - Methods: all classes with their methods.
  - Matrix: packages and classes as cards on a grid, with sub-packages inset and one shade darker. Methods are shown as a grid with frames.
- **Controls:** filter by impact level (multi-select), sort "largest impact first", switch for percentages and levels.
- **Important when explaining:** blue only means that a change hardly breaks any tests. Untested code is blue too. The screen says nothing about test quality.
