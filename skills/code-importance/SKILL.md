---
name: code-importance
description: Turns code-coverage reports (lcov, Cobertura, JaCoCo) from JavaScript, TypeScript, Java or ABAP projects into a change-impact screen on a Design canvas that shows how many tests run through each package, class and method, so it is clear where a change has a large effect. Use when someone wants to see the change risk or importance of code objects.
---

# Code importance

This skill turns a project's coverage data into one interactive screen on a Design canvas: **Change impact** (`Impact.dc.html`).

The screen answers one question: how many tests run through a package, class, method or code line, and therefore how large is the effect of a change there? The colour scale runs from red (very high impact) through orange, yellow and light blue to blue (very low impact).

The screen is a finished template in `templates/Impact.dc.html`. You only supply the data. Do not change its layout, colours or logic unless the person asks for it.

## Files of this skill

- `scripts/coverage_to_model.py`: reads lcov, Cobertura XML and JaCoCo XML and writes the data model as JSON.
- `scripts/inject_data.py`: puts the data model into the template or into an existing Impact artboard.
- `templates/Impact.dc.html`: the change-impact screen.

The template uses the **SAP Fiori Design System**: the shell bar, tabs, cards, buttons and switches come from it. The design system must therefore be installed on the canvas, in the folder `project/ds/sapfiori/`. See step 4.

## Step 1: Get the coverage data and the number of tests

Ask for the files if you don't have them yet. If you have the project, run the tests yourself. Per language:

| Language | Coverage file | How it is produced | Number of tests |
| --- | --- | --- | --- |
| JavaScript / TypeScript | `coverage/lcov.info` | Jest: `--coverage --coverageReporters=lcov`; Vitest: `--coverage.reporter=lcov`; nyc / c8: `--reporter=lcov` | `jest --json` (`numTotalTests`) or a JUnit reporter (`jest-junit`) |
| Java | `target/site/jacoco/jacoco.xml` (Maven) or `build/reports/jacoco/test/jacocoTestReport.xml` (Gradle); Cobertura XML also works | `mvn test jacoco:report` or `gradle test jacocoTestReport` | Surefire / Gradle JUnit XML: `--junit 'target/surefire-reports/*.xml'` |
| ABAP | Cobertura or JaCoCo XML from an ABAP Unit run with coverage (e.g. ABAP Unit runners in CI/CD pipelines, ADT export) | ABAP Unit with coverage measurement | JUnit XML of the ABAP Unit run, or the count from the run |

**ABAP package hierarchy:** coverage files only know a class's direct package. For parent and sub-packages you need a mapping package → parent package as JSON, e.g. `{"ZSD_ORDER_API": "ZSD_ORDER"}`. You get it from table `TDEVC` (fields `DEVCLASS`, `PARENTCL`) or from the person. Pass it with `--package-map`.

**Exact numbers (recommended):** the impact is the number of *distinct* tests that run through an object. Only coverage per test or per test class (one coverage file each) gives this exactly. Pass such files with `--per-test 'path/*.info'`. Without them, the number of affected tests is estimated from hit counts, and loops count several times.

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

## Step 3: Insert the data

```bash
python3 -I scripts/inject_data.py model.json templates/Impact.dc.html out/project/Impact.dc.html
```

If the screen already exists on a canvas, read its `project/Impact.dc.html` and pass it instead of the template. The script then only replaces the body of `getData()` and the default number of tests. Every other change made to the artboard is kept.

## Step 4: Put it on the Design canvas

Follow the instructions of the **Design** artifact type; they arrive when you read or create the canvas. For this skill also:

1. **Existing canvas with the screen:** run step 3 with the existing file, then send only `project/Impact.dc.html`, not the index file.
2. **New canvas:** create it from the Design type, with the project name as title. Then:
   - **Install the design system:** use `list` (type "Design System") to find the *SAP Fiori Design System* and install it into the folder `project/ds/sapfiori/`, following the Design type's rules. The template points at this folder and at the global name `SAPFioriDesignSystem_c3afa4`. If the design system is not available, say so and ask how to continue. Without it the shell bar, tabs, cards and switches are missing.
   - **`project/canvas.json`:** one entry in `boards`: `Impact.dc.html` with x 0, y 0, w 1440, h 1400, title "Change impact", `"expand": "fill"` and `"is_interactive": true`. Also `order` `["Impact.dc.html"]` and `launch` `{"view":"focused","file":"Impact.dc.html"}`.
   - **Send** the index and `Impact.dc.html` together.
3. Then give only the link and a short summary: number of packages, classes and methods, number of tests, the objects with very high impact, and the notes from `notes`. Don't check the canvas as well unless the person asks.

If the session has no Design type, write the file anyway and say that it is meant for a Design canvas.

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
