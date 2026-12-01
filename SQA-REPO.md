# SliKube SQA report

## Completion status

| Assignment activity | Status |
| --- | --- |
| Unpack the starter project | Complete. All 94 starter files were accounted for. |
| Publish the repository and list the team | Complete. The public `QUANTS-FALL2026-SQA` repository includes the team name and all four members in [README.md](README.md). |
| Fuzz ten methods and report bugs | Complete. `fuzz.py` runs in GitHub Actions, and the findings and reproduction steps are recorded below. |
| Instrument ten methods for forensics | Complete. The fixture scan logged events from all ten methods. |
| Integrate continuous integration | Complete. The workflow passed on a pull request and on the first push to `main` after merging it. |
| Team spreadsheet and Canvas submission | Team to confirm the names and emails in the course spreadsheet and submit the public repository URL in Canvas. |

## Baseline

The extracted starter compiled with Python 3.13.13 and emitted three regex escape warnings in `parser.py`. Initial dependency resolution blocked execution in the setup environment. After installing the dependencies, we reran each starter suite at commit `3bc0161` using Python 3.13.13 and `yq` v4.54.3. Run each module from the repository root with `python -m unittest MODULE` after following the [README setup instructions](README.md#local-setup).

| Starter suite | Local result | Notes |
| --- | --- | --- |
| `TEST_PARSING` | 23 tests, all passed | Uses the bundled YAML fixtures. |
| `TEST_GRAPH` | 27 tests, 27 errors | References YAML fixtures at absolute paths on the original author's machine. |
| `TEST_SCANNING` | 115 tests, 36 errors | Errors include missing fixtures and a mismatch between the expected and returned tuple length. |
| `TEST_INTEGRATION` | 10 tests, 10 errors | Uses the original author's fixture directory. With no files there, the scanner raises the empty-directory error described below. |

On GitHub, the same commit passed the parser suite on Ubuntu 24.04 with Python 3.11.18 and `yq` v4.54.3. The run installed `jschema-to-python` 1.2.3, `numpy` 2.4.6, `pandas` 2.3.3, `ruamel.yaml` 0.18.17, `sarif-om` 1.0.4, and `typer` 0.29.3. The full installed version list is in `environment.txt` in the [CI evidence artifact](https://github.com/dylanwk/QUANTS-FALL2026-SQA/actions/runs/46514716954/artifacts/15425955107).

## Fuzzing

[`fuzz.py`](fuzz.py) uses random seed `6710` and generates 400 cases per method for 4,000 calls. The generators build nested lists and dictionaries, including some 5,000-level inputs, and mutate synthetic YAML in temporary files. They also supply scalar values, an empty directory, and missing or blank paths. The harness tracks uncaught exceptions and stores the first example for each combination of method, exception type, and message. The expected behaviors below describe what each target does on ordinary inputs. The harness checks for exceptions during execution.

| Method | Input and expected behavior | Cases that raised an exception |
| --- | --- | ---: |
| `parser.keyMiner` | Search generated structures for `secret` and return its path when present. | 21 |
| `parser.getKeyRecursively` | Collect keys and their nesting depths from generated structures. | 21 |
| `parser.getValuesRecursively` | Iterate over values in generated structures. | 23 |
| `parser.getValsFromKey` | Collect values for the `kind` key in generated mappings. | 25 |
| `parser.getSingleDict4MultiDocs` | Combine generated lists of YAML documents into a single mapping. | 74 |
| `parser.find_json_path_keys` | Derive paths for keys in generated structures. | 83 |
| `parser.loadMultiYAML` | Read documents from mutated YAML and handle parse errors. | 17 |
| `scanner.checkIfValidSecret` | Classify generated values using the scanner's secret rules. | 0 |
| `scanner.scanForSecrets` | Return matches by key for generated mappings. | 21 |
| `scanner.runScanner` | Handle directories with no YAML files and report an empty scan or a clear input error. | 400 |

The run recorded 685 cases that raised an exception and 14 distinct exception signatures. We reproduced these bugs with small inputs:

| Finding | Reproduction and observed result |
| --- | --- |
| Empty scan crashes on return | Pass an existing empty directory to `scanner.runScanner`. It raises `UnboundLocalError` because `sarif_json` is assigned inside the loop over files. |
| An empty YAML sequence crashes merging | Load an `[]` document and pass the returned documents to `parser.getSingleDict4MultiDocs`. It indexes the empty sequence and raises `IndexError`. |
| Duplicate non-string keys crash merging | Load two YAML documents that both have the key `true` and pass them to `parser.getSingleDict4MultiDocs`. It tries to append a string suffix to the boolean key and raises `TypeError`. |
| Non-string YAML keys crash path construction | Load a YAML mapping such as `null: sample`. YAML parsing succeeds, then `parser.find_json_path_keys` passes the key to a string regex and raises `TypeError`, which also escapes `parser.loadMultiYAML`. |

The CSV also records `RecursionError` from deliberately deep inputs. Those cases show a depth limit in the recursive helpers, and the distinct signatures count methods and exception messages that may share a cause.

### How to reproduce

Activate the environment described in the README, then run from the repository root. The temporary directory keeps newly generated evidence out of the checkout.

```bash
repo_dir=$PWD
fuzz_dir=$(mktemp -d)
(cd "$fuzz_dir" && python "$repo_dir/fuzz.py" | tee fuzz-output.txt)
```

The command writes `fuzz-output.txt` and `fuzz-crashes.csv` in `$fuzz_dir`. GitHub Actions also runs `fuzz.py` automatically. [Fuzz output](fuzz-output.txt) · [Exception CSV](fuzz-crashes.csv) · [Fuzz step on `main`](https://github.com/dylanwk/QUANTS-FALL2026-SQA/actions/runs/46514716954/job/142187103464#step:7:1) · [Screenshot](evidence/fuzz-run.png)

## Forensics

### What we did

Forensics means recording enough about each run to reconstruct afterwards what the program did, with what inputs and with what result. We added Python `logging` to 10 methods. All of them use one shared logger in [`myLogger.py`](myLogger.py), which writes to `forensics.log`. Each line has the same structure:

```
<timestamp with time zone> | <level> | <module>.<function> | <event details>
```

`INFO` records normal events. `WARNING` records security findings and YAML files that fail to parse.

### The 10 instrumented methods

| # | Method | What it logs |
|---|---|---|
| 1 | `scanner.runScanner` | Scan start and finish, the number of files found and analyzed, and each file skipped as invalid or not a manifest |
| 2 | `scanner.getYAMLFiles` | The directory scanned, whether it exists, and how many YAML files were found |
| 3 | `scanner.scanSingleManifest` | Each manifest being scanned and whether it is a valid Kubernetes file |
| 4 | `scanner.scanForSecrets` | Whether hard-coded secrets were found and the **names** of the keys that hold them (never the values) |
| 5 | `scanner.scanForOverPrivileges` | The number of privileged containers in each file |
| 6 | `scanner.scanForHTTP` | The number of insecure HTTP uses in each file |
| 7 | `parser.checkIfValidK8SYaml` | Whether each file is a valid Kubernetes manifest |
| 8 | `parser.checkParseError` | Whether each file parsed successfully |
| 9 | `parser.loadMultiYAML` | Each file read, the number of YAML documents loaded, and the type of any parse error |
| 10 | `graphtaint.mineSecretGraph` | The number of secret keys, matching Helm templates and valid taints for each file |

### Keeping sensitive data out of the logs

The scanner's job is to find secrets, so the logs must not repeat them. Every log call records counts, file paths, key names or error types. None of them records a configuration value. [This screenshot](evidence/forensics-no-secrets.png) shows the `scanForSecrets` warnings listing keys such as `postgresql-password` without their values.

### How to reproduce

From the repository root, with the dependencies installed and `yq` v4 on `PATH`:

```bash
rm -f forensics.log
python main.py TEST_ARTIFACTS > evidence/scan-output.txt 2>&1; echo "exit code: $?"
grep "scan finished" forensics.log
cut -d'|' -f3 forensics.log | sort | uniq -c
```

### Results

- The run exits with code 0. It finds 76 YAML files in `TEST_ARTIFACTS/` and fully analyzes 56. The other 20 are skipped as invalid YAML or files that are not Kubernetes manifests.
- The log has 7,420 events, and all 10 methods appear in it.
- **Behavior is unchanged.** We ran the scanner on `TEST_ARTIFACTS/` with and without the logging. The `slikube_results.csv` and `SLIKUBE.sarif` outputs were byte-for-byte identical, so the logging only records what happens and changes no result.

### Bug found while capturing evidence

The first forensics run crashed after 22 of the 76 files with `KeyError: '2'` in `parser.show_line_for_paths`. A debug `print` read `key_jsonpath_mapping[key]` before the function's own `.get(key)` safety check. `find_json_path_keys` deliberately skips numeric YAML keys, so a key like `'2'` is never in the mapping, and the `print` raised the error. The crash was already in the starter code; checking out the commit before the logging was added reproduces it. We changed the `print` to use `.get(key)`. The scan now completes, and the log ends with `status=scan finished | files=76 | analyzed=56`.

### Evidence

- [`evidence/forensics-log.txt`](evidence/forensics-log.txt): the complete forensics log
- [`evidence/scan-output.txt`](evidence/scan-output.txt): the scanner's console output for the same run
- [`evidence/forensics-run.png`](evidence/forensics-run.png): the run with exit code 0, the "scan finished" event and the per-method event counts
- [`evidence/forensics-log.png`](evidence/forensics-log.png): the log format
- [`evidence/forensics-no-secrets.png`](evidence/forensics-no-secrets.png): secret findings logged by key name only

## Continuous integration

The [SliKube CI workflow](.github/workflows/python.build.yml) runs on pull requests into `main`, pushes to `main`, and manual dispatches. It uses Ubuntu 24.04, Python 3.11, [`requirements.txt`](requirements.txt), and Mike Farah's `yq` v4.54.3.

- `python -m unittest TEST_PARSING` runs the 23 portable parser tests. The other starter suites have known baseline errors, including references to fixtures on the original author's machine.
- `python fuzz.py` exercises ten methods and writes its exception CSV. The fuzzer reports exceptions raised by its targets as findings. A failure to execute the harness fails the CI step.
- `python main.py TEST_ARTIFACTS` scans a temporary copy of the bundled fixtures. CI checks that the scan produced both output files, that the log records a completed scan with analyzed manifests, and that all ten instrumented methods logged events.

Open a run in the repository's [Actions tab](https://github.com/dylanwk/QUANTS-FALL2026-SQA/actions/workflows/python.build.yml) to reproduce the check results or rerun the workflow. The `slikube-ci-evidence` artifact includes the installed versions, test output, fuzz output and CSV, and forensic logs available from that run. A failed check still allows the remaining checks with installed dependencies to run and upload their evidence.

The first GitHub-hosted run passed on Python 3.11.18. All 23 parser tests passed, the fuzzer ran 4,000 cases and recorded 14 distinct exception signatures, and the scanner analyzed 56 of 76 fixture files. The forensic log included 7,420 events from all ten instrumented methods. [Workflow run](https://github.com/dylanwk/QUANTS-FALL2026-SQA/actions/runs/46509124849) · [Job log](https://github.com/dylanwk/QUANTS-FALL2026-SQA/actions/runs/46509124849/job/142167363742) · [Committed log excerpt](evidence/ci-run.txt) · [Screenshot](evidence/ci-run.png)

After PR #2 merged, the push to `main` at `3bc0161` passed the parser tests, fuzzing, forensic verification, and artifact upload. [Passing `main` run](https://github.com/dylanwk/QUANTS-FALL2026-SQA/actions/runs/46514716954) · [Evidence artifact](https://github.com/dylanwk/QUANTS-FALL2026-SQA/actions/runs/46514716954/artifacts/15425955107)

## Lessons learned

Seeded fuzzing made the failure counts repeatable, and small inputs helped us identify which exceptions shared a cause.
Checking the final forensic event exposed an early scanner crash, and comparing the CSV and SARIF outputs verified that adding logs preserved scan results.
Running CI on a clean GitHub runner showed why tests need bundled fixtures and why the workflow should record dependency versions with each run.

## Team contributions

Each teammate can add two or three sentences under their name covering what they did, how they checked it, and one takeaway. Include a link to a commit, run, or evidence file when available.

### Nicholas Jebeles

I wrote the code fuzz.py that fuzzes 10 methods with 400 seeded cases each. I then uploaded the fuzzing results. I also added the logging calls and myLogger.py for the forensics methods. I checked the fuzzer by running it twice with the same seed and confirming identical results, and the CI run found the same 14 crashes. My main takeaway was that most crashes came from the assumption that YAML keys are always strings and that valid YAML with a null key was enough to crash the scanner.

### Dylan Walker

I set up and organized the projects GitHub repository and implemented a GitHub Actions CI workflow to automatically run parser tests, fuzzing, and forensic checks. Validated the configuration and confirmed all checks passed successfully on the main branch. Through this process, I gained a better understanding of how automated testing and continuous integration improve software reliability. Complete CI run -> https://github.com/dylanwk/QUANTS-FALL2026-SQA/actions/runs/46514716954

### Aubrey Foote

Found and fixed the `KeyError` crash in `parser.show_line_for_paths` that stopped the scanner partway through. Re ran the forensics demo to capture a complete log and screenshots. Verified that the logging leaves the scanner's output unchanged. Wrote the forensics section of this report.

> Add any detail or takeaway you want to include about the forensic checks or the scanner fix.

### Josh Daniel

I set up the environment and ran the baseline tests on the starter code. At commit 3bc0161, with Python 3.13.13 and yq v4.54.3, I ran all four starter suites. TEST_PARSING passed all 23 tests. TEST_GRAPH (27 errors), TEST_SCANNING (36 errors out of 115) and TEST_INTEGRATION (10 errors) failed mainly because they look for fixture files at absolute paths on the original author's machine. I also confirmed that the parser suite passed on the clean GitHub runner (Ubuntu 24.04, Python 3.11.18). That's why CI runs only TEST_PARSING from the starter suites. My takeaway is that tests are only as portable as their fixtures: a suite that depends on one person's file paths stops telling you anything once the code moves.
