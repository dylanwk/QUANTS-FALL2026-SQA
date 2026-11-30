# SliKube SQA report

## Baseline

The starter archive was unpacked and its 94 files were accounted for. All Python source files compiled with Python 3.13.13, with three existing regex escape warnings in `parser.py`. The dependency install could not resolve packages in the setup environment, so the CLI and parser tests stopped at missing imports. The assignment baseline will use Python 3.11 and `yq` v4 as described in the [setup instructions](README.md#local-setup).

Record the tested commit, dependency and `yq` versions, and the result of each test module after running the baseline.

## Fuzzing

List the ten methods, input generation and expected behavior, seeds, case counts, and confirmed bugs. Include the command and link the fuzz log and screenshot.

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

## Lessons learned and contributions

### Lessons learned

**Forensics evidence has to be checked, not assumed.** Our first forensics log looked fine at a glance, but it ended in the middle of the scan. The program had crashed after 22 of 76 files, so the log never showed the scan finishing. We only noticed because we checked for the final "scan finished" event. Now we know to treat a log that doesn't show a clean finish as a failed run.

**Adding logging should not change what the program does.** To prove ours didn't, we ran the scanner with and without the logging and compared the output files byte for byte. They were identical. Doing that gave us more confidence than just eyeballing our results.

**Logs can leak what you are trying to protect.** The scanner exists to find hard coded passwords, so logging the values it finds would have copied those secrets into a new file. So we logged only key names and counts.

**Debug code can be a bug.** The crash we fixed came from a leftover `print` statement. The function already had a safe `.get()` check, but the debug line above it skipped that check.

### Contributions

- **Aubrey Foote:** Found and fixed the `KeyError` crash in `parser.show_line_for_paths` that stopped the scanner partway through. Re ran the forensics demo to capture a complete log and screenshots. Verified that the logging leaves the scanner's output unchanged. Wrote the forensics section of this report.
