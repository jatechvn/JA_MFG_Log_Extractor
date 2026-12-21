# AI Handoff — 2026-10-15 (JA_MFG_Log_Extractor v1.6.0)

## Summary of Changes (v1.6.0)
1. **Direct Local Execution with Indirect Bridge (`module/`)**:
   - Ported and integrated `module/bridge.py`, `module/remote_fetcher.py`, `module/winrm_socket.py`, `module/winrm_bridge.ps1`, `module/config.py`, `module/local_config.py`, `module/ip_utils.py`, `module/path_utils.py`, `module/log_finder.py`, `module/exceptions.py` from `seagate_log_downloader`.
   - Supports connecting from `172.21.*.*` workstation directly or via dual-NIC Jump-Host Bridge `172.21.168.241` (`172.19.208.133`) to `172.19.*.*` test stations using SSH `direct-tcpip` with automatic WinRM TCP Proxy fallback (`winrm_bridge.ps1`).
   - Added **Selective Fast Fetch** in `module/remote_fetcher.py`: packages only analysis-relevant text/metadata files (`debug.log`, `results.json`, `*.log`, `ctp_log_metadata.yaml`, `job.log`, `enc_logs/*`), skipping heavy `serial_logs/`, `sysinfo/`, `.journal.sqlite`, `results.html`, completing remote fetch + extraction in 1–3 seconds.
   - Added `--keep-raw-zip` flag to optionally save full raw `.zip` archives in `<App_Dir>/downloads/<IP>/`.
2. **Centralized Analysis Reports (`<App_Dir>/reports/`)**:
   - All extraction modes (Remote IP+SN, Local Single Folder/Archive, Batch Scan, CSV Import, Cycle Time) now default to saving extracted reports inside `<App_Dir>/reports/<Target_SN>/` and `<App_Dir>/reports/Cycle_Time_Summary.csv`.
3. **Graceful Extraction on Aborted VPD Validation**:
   - Added fallback end-marker detection (`vpd rendering failed` / `fail_reason`) in `extract_vpd()` and `extract_chassis_vpd()` and warning detection in `validate_extracted_reports()`, ensuring failed runs (such as `EC(30005) VPD rendering failed for chassis FRU-REV`) still produce partial VPD reports + `ERROR_SUMMARY.txt` + `Cycle_Time_Summary.csv` warnings.
4. **Portable Runtime & Clean Project Structure**:
   - Removed the redundant `MFG_Log_Extractor_PythonPortable/` folder since `dist/` already holds the complete unpacked portable build alongside `JA_MFG_Log_Extractor_v1.6.0_Windows_x64.zip`.
   - `build.bat` automatically preserves `dist/python_runtime` across builds, and root `Chay_Tool_Log.bat` automatically uses `dist/python_runtime/python.exe`.

## Independent verification of pending v1.7.0 — 2026-11-02

- Preserved the existing dirty upgrade worktree. Verification details and reproducible evidence: ../verify_20261102_v170/REPORT.md.
- Supplied unit tests: 6/6 pass. Actual seven manufacturing cases: source and unpacked embedded runtime match all 14 reports; Dell 5U matches separate sample exactly. PSU 2U intentionally adds a raw-log-backed 00a0 hex row (117 lines).
- Actual bridge listing works for .172 and .174; .172 matches the walkthrough's five packages. The unpacked ZIP launcher also passed live --list-only on .172.
- ZIP integrity, source/module parity, checksum and version manifest verified. SHA256: 367ebd8d87abf16df77f1d07406aeba4c8070c52e28463165aedcecff99026ac.
- Confirmed remaining defects: P/F with no matching status falls back to the opposite newest run; table overflows 80-column terminals; launcher and key packaged documentation still say v1.6.0; supplied list-only unit test writes the real recent history file because HISTORY_FILE is not isolated.
- No application fixes, rebuild, commit, publication or Drive sync performed. Explorer/actual clipboard and full interactive/remote-download flow remain unverified; end time is filesystem mtime rather than independent MES acknowledgement.

## Four v1.7.0 fixes completed — 2026-11-02

- Fixed empty P/F selection to re-prompt, narrow-terminal table overflow, stale v1.6.0 launcher/document metadata and list-only/unit-test history writes.
- Nine unit tests pass, including P/F no-match cancellation, 20–140 column width checks and existing/absent history. Real history bytes unchanged by test discovery.
- Seven actual log cases through source and candidate embedded runtime match all 14 previously verified reports. Packaged launcher live --list-only on .172 succeeds, finds five packages and preserves seeded local history.
- Verified package installed into dist with updated manifest/checksum. Runtime/data and all unmodified ZIP members retained; previous source/docs/package/replaced dist files backed up (path in ../verify_20261102_v170/four_fixes/backup_path.txt).
- New ZIP SHA256: e924357c3f2908230b0e97924e5a714aa17104cc9399b6f9c593cdcee80d0bf9.
- Detailed evidence: ../verify_20261102_v170/four_fixes/FIX_REPORT.md. No commit, GitHub publication or Drive sync. Native Explorer/physical keyboard and Clipboard remain unverified.

## W47DG FW Midplane correction (v1.7.1) — 2026-11-03

- User corrected the source contract: FW.txt Midplane structure/CRC/CPLD must come from Step 07 vpd_validation, never Step 02. Historical sample/skill statements using 0x13 and AA7722D1 are superseded for these three fields; do not restore them to regain old sample parity.
- extract_chassis_5u_midplane_validation reads a complete Step 07 block dynamically and rejects missing/incomplete status. The real SGFVN26418364D7 raw log lines 107–109 give 0x14 / 0x4BC5F496 / 0x20.
- 11 unit tests pass; source and extracted-package runtimes pass seven actual cases. Only W47DG structure/CRC bytes differ from old FW sample; other FW bytes, VPD.txt and twelve reports from other product cases are unchanged. Integration probe rejects missing Step 07 despite valid Step 02.
- Synchronized v1.7.1 across source, launcher, docs, and packaged `dist/JA_MFG_Log_Extractor_v1.7.1_Windows_x64.zip` (SHA256: `24c9d174780f7c263b2f98f7d324e40525d74ebbfb8630133a050872ae8936b4`).
- Details/corrected reports: ../verify_20261103_w47dg/REPORT.md and source/5u/SGFVN26418364D7/FW.txt under that verification directory. Original production reports/Sample unchanged.

## Dell 5U PN 7PNTN — 2026-11-12

- The Dell 5U extractor now selects the 7PNTN layout by PN. Step 07 supplies Fan firmware and the WWN pair matching both TWI buses; step 06 supplies left-column Fan VPD 122–126. Selected log codes are stripped; Customer VPD codes and final separator are kept.
- Source and unpacked ZIP runtime both match `reports/SGFVN26428364DE_sample` exactly (FW: 31 lines/1,749 bytes; VPD: 259 lines/16,784 bytes). Sixteen unit tests pass; seven prior cases retain all 14 verified report hashes, including corrected W47DG v1.7.1.
- Missing Fan offset `0050` is rejected before either report is written. Evidence and isolated verification ZIP are in ../verify_20261112_7pntn/. Existing raw, sample, reports, `config_sample.json` changes and `dist` were preserved. No live bridge test or release in this scope.

## Live bridge verification for 7PNTN — 2026-11-12

- Connected by SSH through bridge `172.21.168.241` to Linux station `172.19.116.172`. Of nine runs for `SGFVN26428364DE`, selected only `jbod_cto_test_uut0_7PNTN_SGFVN26428364DE_20261024-074325` (station status PASS).
- The app's remote extraction flow downloaded that exact run via read-only SFTP (remote precompression disabled). Its `FW.txt` (31 lines, 1,749 bytes) and `VPD.txt` (259 lines, 16,784 bytes) both match the independent sample byte-for-byte. Production history was unchanged.
- Reproducer: ../verify_20261112_7pntn/verify_live_bridge.py. Evidence and generated reports: ../verify_20261112_7pntn/live_bridge_u13zy3u_/results.json. No release or `dist` change.

## Revised 7PNTN VPD layout — 2026-11-12

- The current sample supersedes the 259-line VPD layout. For 7PNTN only: VPD 16 ends at `0090`; VPD 18 keeps `0000`–`00a0` and `0360`/`0370`; all eight Canister VPD 48 blocks preserve offsets `0000`–`0050`; Customer VPD 18 fields are selected and ordered to match the sample. W47DG output is unchanged.
- Source, unpacked ZIP runtime and live SSH bridge/SFTP all produce exact sample bytes: FW 31 lines/1,749 bytes (unchanged), VPD 260 lines/16,376 bytes. Seventeen unit tests passed; seven prior cases retained all 14 hashes. Missing Fan/Canister `0050` and Customer VPD `0370` are rejected before writing reports.
- Evidence, reproducible checks and isolated ZIP: ../verify_20261112_7pntn_vpd_update/REPORT.md. Raw, sample, production reports, config changes, and `dist` were preserved. No release.

## 9D57G revised RPC73 layout — 2026-11-13

- The revised Step 07 `|3898|` validation layout selects the canister by the serial bytes in VPD 49 and confirms the same serial in the paired validation table. Output ends after the `revision` separator with CRLF. Older RPC73 layout remains unchanged.
- `SAFVN26468368FF` matches the golden FW_VPD report from source and the isolated ZIP runtime (103 lines / 5,229 bytes). `SAFVN26468368ED` from the same run selects `ctrla` with the correct SN. 19 tests pass; all 14 legacy reports and both 7PNTN report hashes are unchanged.
- Evidence: ../verify_20261113_9d57g/REPORT.md. Existing sample, raw, reports, config changes and `dist` preserved; no live bridge or release.

## PN RPC73 full Customer VPD layout — 2026-11-17

- New-style `|3898|` logs now retain validation through `fru_description` for PN `RPC73` only. PN `9D57G` still stops at `revision`; legacy `|3893|` output remains unchanged.
- `SAFVN26468368F7` matches the sample byte-for-byte (140 lines / 8,320 bytes); sibling `SAFVN26468368F5` selects the correct `ctrlb`. 20 unit tests pass, and 17 baseline report hashes remain unchanged across seven legacy cases plus 9D57G and 7PNTN.
- Source CLI evidence: ../verify_20261117_rpc73/REPORT.md. No bridge, package rebuild or release in this scope.

## AI navigation and module split plan — 2026-11-18

- Added repository [rules](../AGENTS.md), [source map](AI_CONTEXT.md) and navigation guides for [modules](../module/README.md) and [tests](../tests/README.md). [USERGUIDE.md](../USERGUIDE.md) remains the functional reference; no duplicate specification was added.
- [Module split plan](MODULE_SPLIT_PLAN.md) defines responsibility boundaries and per-phase acceptance checks. No Python code was moved. Existing parser, config and untracked test changes remain in the worktree.
- The read-only optimizer audit now maps all 18 source files and both module/test directories, with no stale or ambiguous references. With `-SpecPath USERGUIDE.md`, the navigation heuristic is 97.5/100; the scanner did not run tests. Root `AGENTS.md` is unignored locally so the shared guide can be tracked.

## I/O behavior baseline — 2026-11-18

- Captured behavior on HEAD `0939fa9` plus pending worktree changes, without committing. [Baseline report](../verify_20261118_io_baseline/REPORT.md) links the CLI help, API/caller inventory, per-case exits and SHA-256 manifest, and rerun command.
- 20 unit tests passed; 11 real directory runs retained 19 reports, and a real W47DG ZIP matched its directory run. Safe ZIP/TAR fixtures cover long paths, filtering, malformed ZIP and temporary cleanup; verified CRLF and final newline behavior.
- No application code or runtime data changed. This is a source CLI baseline; native UI, packaged runtime, and live bridge were not exercised. Stage 1 can use `capture.py --compare` followed by an isolated ZIP smoke test. Archive path containment is a separate review item, not a behavior validated here.

## Stage 1: shared log I/O — 2026-11-18

- Moved 15 helpers to [module/log_io.py](../module/log_io.py), keeping names available through the old entrypoint. The only function-body change was adjusting the non-frozen app root for the module's new location. Parser, CLI and transport logic remain in place.
- Baseline comparison passed for all 12 CLI runs (21 report hashes), 20 unit tests and ZIP/TAR, long path, CRLF and cleanup probes. Isolated ZIP smoke passed for W47DG through embedded Python and 7PNTN through the launcher with packaged default report paths.
- [Stage 1 evidence](../verify_20261118_log_io_split/REPORT.md) includes the ZIP and commands. No live bridge, UI, archive security change, build in `dist`, or release. Next planned code move is the W47DG/7PNTN parser family.

## Stage 2: W47DG/7PNTN parser — 2026-11-18

- Moved nine Dell 5U functions to [module/extract_chassis_5u.py](../module/extract_chassis_5u.py) and the shared package PN helper to `module/log_io.py`. Existing entrypoint imports and function bodies were preserved; the 7PNTN test now patches `find_step_dir` in the module that owns the parser.
- 20 unit tests, 12 CLI runs and 21 report hashes matched baseline. Missing W47DG Step 07 CRC and three missing 7PNTN offsets still failed before report writes. Isolated ZIP verified W47DG via embedded Python and 7PNTN via BAT.
- [Evidence and candidate ZIP](../verify_20261118_chassis5u_split/REPORT.md). No release, live bridge or `dist` change. Next family is RPC73/9D57G.

## Stage 2: RPC73/9D57G parser — 2026-11-18

- Moved five IOM parser functions and the validation marker to [module/extract_rpc73.py](../module/extract_rpc73.py) without changing their bodies. The old imports remain available and the entrypoint still owns dispatch and report writing.
- 20 unit tests passed; baseline comparison matched 12 CLI runs and 21 report hashes. An isolated ZIP matched RPC73 legacy, 9D57G, and both new RPC73 canisters using embedded Python or the BAT launcher.
- [Evidence and candidate ZIP](../verify_20261118_rpc73_split/REPORT.md). No release, live bridge or `dist` change. Next family is PSU.

## Stage 2 — PSU parser — 2026-11-18

- Moved the four PSU 2U DYJW5 and 5U 0R4C4 parser functions to [module/extract_psu.py](../module/extract_psu.py). All function bodies and both DYJW5 compatibility aliases were preserved. The entrypoint still dispatches and writes the report.
- All 20 unit tests, 12 CLI runs and 21 report hashes matched baseline. The isolated ZIP selected both PCMs for each model, with all four hashes matching pre-refactor output and matching CLI help through embedded Python and BAT.
- The 2U historical sample differs only by the current report's `00a0:` row. The saved 5U PCM 1 report matches byte for byte. [Verification and ZIP](../verify_20261118_psu_split/REPORT.md). Next parser is Juno 4U.

## Stage 2 — Juno 4U parser — 2026-11-18

- Moved `extract_chassis_4u_logs()` to [module/extract_juno.py](../module/extract_juno.py). The original entrypoint import, function body, GETVPD/VER pairing and six-report contract were preserved.
- Baseline matched 20 unit tests, 12 CLI runs and 21 report hashes. The isolated ZIP matched the six `FVBTL0000E` sample files from both the raw directory and the raw ZIP with nested `enc_logs` tar.xz. The six `FVBTL0000R` reports matched pre-refactor hashes and the saved current reference.
- [Verification and candidate ZIP](../verify_20261118_juno_split/REPORT.md). Verification scope was local CLI on Windows. Next parser group is IO and Chassis 2U.

## Stage 2 — IO and Chassis 2U parsers — 2026-11-18

- Moved `extract_fw()`, `extract_vpd()` and `extract_chassis_vpd()` to [module/extract_basic.py](../module/extract_basic.py). The function bodies and old imports were preserved. Controller selection, file I/O and dispatch stay in the caller.
- Baseline matched 20 unit tests, 12 CLI runs and 21 report hashes. The isolated ZIP verified both TD214 controllers and the NP0W0 2U report through embedded Python and BAT, with both folder and archive inputs exercised.
- The original NP0W0 ZIP fails before parsing because it contains a `latest` symlink and `latest/` descendants. Previous and current packages reproduce WinError 183. A staging copy omitting just that symlink matches the 2U reference bytes. [Verification and candidate ZIP](../verify_20261118_basic_split/REPORT.md).
- Stage 2 is complete. Stage 3 starts with `module/reporting.py`.

## Stage 3 — reporting module — 2026-11-18

- Moved seven cycle-time, validation, diagnostic, golden comparison and CSV functions to [module/reporting.py](../module/reporting.py). Shared [console_style.py](../module/console_style.py) owns the original ANSI class. Original imports, function bodies and CLI workflow remain available.
- All 20 unit tests, 12 baseline CLI runs and 21 report hashes matched. Additional reporting parity verified three CSVs, two diagnostics, three batch reports and five CLI outputs from source and the isolated ZIP through embedded Python and BAT. The optimizer audit maps 26/26 sources.
- [Reporting evidence and candidate ZIP](../verify_20261118_reporting_split/REPORT.md). The successful Windows ZIP run used a shorter staging path for embedded dependency imports. Next phase starts with the local path in `module/extraction_workflows.py`.

## Stage 3 — local extraction workflow — 2026-11-18

- Moved `process_single_extraction()` and `determine_controller()` to [module/extraction_workflows.py](../module/extraction_workflows.py). Entrypoint imports and the shared lock retain object identity. CLI, remote and batch still call the same workflow.
- Baseline matched 20 unit tests, 12 CLI runs and 21 report hashes. Source and isolated ZIP also matched direct return data, quiet mode, raw directory/ZIP, explicit file output, missing-step behavior and a remote mock that runs real local extraction. Packaged Python and BAT passed local batch and reporting checks.
- [Workflow evidence and candidate ZIP](../verify_20261118_local_split/REPORT.md). Remote evidence is from mocks. The next phase moves remote coordination, followed by batch.

## Stage 3 — remote extraction workflow — 2026-11-18

- Moved remote coordination and SN detection into [module/extraction_workflows.py](../module/extraction_workflows.py). The entrypoint wrapper keeps the original signature and passes the CLI input and summary functions. SSH/WinRM transport and batch code were preserved.
- Baseline matched 20 unit tests, 12 CLI runs and 21 report hashes. Source and packaged mocks also matched run ordering, multiple output paths, prompts, list-only history behavior, session ownership, cleanup and summary/retry CSV. Python and BAT from the isolated ZIP passed local CLI checks.
- [Remote workflow evidence and candidate ZIP](../verify_20261118_remote_split/REPORT.md). Remote evidence is from mocks. Next phase moves batch coordination.

## Stage 3 — batch extraction workflow — 2026-11-18

- Moved batch execution and IP target detection to [module/extraction_workflows.py](../module/extraction_workflows.py). The entrypoint keeps the original batch signature and passes the existing CLI remote adapter and summary renderer. Local/remote parsing and transport bodies were preserved.
- Baseline matched 20 unit tests, 12 CLI runs and 21 report hashes. Before/after and packaged batch mocks matched result order, host serialization and parallelism, SSH reuse, fail-fast and summary/retry CSV. Python and BAT from the isolated ZIP passed local CLI checks.
- [Batch evidence and candidate ZIP](../verify_20261118_batch_split/REPORT.md). Remote evidence is from mocks. Stage 3 is complete. Next phase extracts `module/cli_ui.py`.

## Stage 4 — terminal UI — 2026-11-18

- Moved 14 functions for the banner, menus, input, station map, Windows dialogs and post-actions to [module/cli_ui.py](../module/cli_ui.py). Argparse and dispatch stay in the entrypoint. Entry adapters preserve signatures, imports and the existing workflow calls.
- Baseline matched 20 unit tests, 12 CLI runs and 21 report hashes. All 20 UI checks matched source and embedded Python. Packaged Python and BAT passed piped mode 7 and a Windows PTY run using the individual 7, R and Q keys.
- [Verification and candidate ZIP](../verify_20261118_cli_split/REPORT.md). Native dialogs, Explorer/Clipboard operations and remote sessions were tested through mocks. The planned module split is complete, with live desktop dialog verification tracked separately.

## PN P61070-001 (HPE MSA 2070 FC Controller) — 2026-11-19

- Added [module/extract_p61070.py](../module/extract_p61070.py) and wired PN `P61070-001` detection/dispatch across [module/log_io.py](../module/log_io.py), [module/extraction_workflows.py](../module/extraction_workflows.py), [module/reporting.py](../module/reporting.py), [module/cli_ui.py](../module/cli_ui.py), and [extract_mfg_logs.py](../extract_mfg_logs.py).
- Parses all 5 Section-4 commands from `test_mfg_restore_default_setting/debug.log` (4 commands + XML fallback) and the final post-reset XML `<RESPONSE REQUEST="show certificates">` in `test_restore_defaults_factory_remove_certs/debug.log`, cross-checking SN against `controllers`, `enclosure-fru`, and `redundancy`.
- Outputs both `FW.txt` (MSA CLI format with non-colliding 2-column `Versions` and real status timestamps) and `FW_RAW.md` (Markdown 2-column `Versions` table + complete filtered `key: value` dumps), keeping target controller/IOM isolated (`compare_with_golden_sample()` now checks `.txt` and `.md`).
- 27 unit tests pass (20 existing + 7 in [tests/test_p61070_reports.py](../tests/test_p61070_reports.py)). Baseline capture matches all 12 prior cases / 21 SHA-256 report hashes (`io_api` signatures and `I/O probes` intact; old `verify_20261118_io_baseline/run_nfkgeuo0/baseline.json` gave local `PermissionError`, so comparison verified against readable `verify_20261117_rpc73/results.json`).
- Verified real `rbod_fin2_test_uut0_P61070-001_1VAD4YB000_1VAD4YB007_20260928-155654` folder, `.zip` archive, `--batch-dir`, and `--cycle-time` in `verify_20261119_p61070/`: folder, `.zip`, and `--batch-dir` outputs match 100% SHA-256 (`1VAD4YB007`: `FW.txt` 214 lines / 9,783 B `ddb93518...`, `FW_RAW.md` 893 lines / 26,018 B `363a7dcb...`; `1VAD4YB000`: `FW.txt` 214 lines / 9,780 B `bd408193...`, `FW_RAW.md` 893 lines / 26,013 B `97282205...`). Existing `config.json`, `reports/`, `downloads/`, `dist/`, and unrelated worktree files preserved; live bridge and standalone ZIP package rebuild not exercised in this change.

## PN S1H41-62001 (HPE MSA 2070 FC LFF Chassis) — 2026-11-19

- Added [module/extract_s1h41.py](../module/extract_s1h41.py) and wired PN `S1H41-62001` (`Chas S1H41`) detection/dispatch across [module/extraction_workflows.py](../module/extraction_workflows.py), [module/reporting.py](../module/reporting.py), [module/cli_ui.py](../module/cli_ui.py), and [extract_mfg_logs.py](../extract_mfg_logs.py), leaving `module/extract_p61070.py`, `module/log_io.py`, and CLI help/flags unchanged.
- Parses all 6 Section-5 commands: `show firmware-bundles all` (last valid XML from `test_rbod_rfwd` Step 57 with fallback to `test_restore_default_factory_firmware` Step 55, yielding `Active/Default`), `show system`, `show license`, `show frus detail`, and `show configuration` from `test_mfg_restore_default_setting` (Step 62 dict + XML fallback), plus post-reset `show certificates` (last valid XML in `test_restore_defaults_factory_remove_certs` Step 58 keeping both Controller A & B). Validates target SN against midplane, SKU, and FRU serials before writing.
- Outputs `FW.txt` (546 lines on real sample, MSA CLI format with `Midplane Serial Number`, all 17 `show license` lines, 5 FRUs with `Configuration SN` and PSU `Original SN/PN/Rev`, both controllers, non-colliding 2-column `Versions` and `PSU Versions`, `Root Expander-A/B`, Port A/B tables with `Speed(C)`, Disks/Slots/Disk Groups/Pools/Enclosures, and A/B certificates) and `FW_RAW.md` (2,688 lines with 2-column Markdown tables for `Versions` and `PSU Versions` + complete YAML dumps).
- 34 unit tests pass (27 existing + 7 in [tests/test_s1h41_reports.py](../tests/test_s1h41_reports.py)). Regression baseline `verify_20261118_io_baseline/capture.py --compare verify_20261118_io_baseline/run_m4s02ais/baseline.json` passed (`Behavior matches supplied baseline`, exit 0, all 12 prior cases + `cli_help_sha256` + `io_api` + `probes`). Real `P61070-001` (`1VAD4YB007`) matched `verify_20261119_p61070/raw_dir/1VAD4YB007` 100% SHA-256 (`ddb93518...` / `363a7dcb...`).
- Verified real `rbod_fin2_test_uut0_S1H41-62001_1VAD4ZB004_20261106-170516` directory (explicit SN & auto-detected SN), `.zip` archive, `--batch-dir`, and `--cycle-time` in `verify_20261119_s1h41/`: all extraction paths match 100% SHA-256 (`FW.txt`: 546 lines / 19,750 B `de58192108da56d4c9604047851036d4427991dac887f08b84c74ea259c8a7fe`; `FW_RAW.md`: 2,688 lines / 77,590 B `9c12bf632fdd1d08520099eb4fb6a25526c814c16ddeb3f64a12166e9a34c121`) with CRLF, zero trailing spaces, and `Warnings=OK`. Existing `config.json`, `reports/`, `downloads/`, `dist/`, and unrelated worktree files preserved; live bridge and standalone ZIP package rebuild not exercised in this change.

## PN 9D57G — Customer VPD theo mẫu mới — 2026-11-19

- Parser giữ bảng `3898` của canister khớp SN đến hết dấu phân cách sau `fru_description`. Mẫu `SAFVN26468368FF_Sample` hiện hành bổ sung Customer PN/SN/Rev, CRC và FRU Description. [Parser](../module/extract_rpc73.py)
- `SAFVN26468368FF` (`ctrlb`) khớp mẫu từng byte trên source và ZIP thử nghiệm, 140 dòng / 8.320 byte. `SAFVN26468368ED` (`ctrla`) cũng có 140 dòng và khớp hash giữa source và ZIP. Ca thiếu dấu phân cách cuối trả mã 1 trước khi ghi báo cáo.
- Toàn bộ 35 unit test đạt. 26 báo cáo hồi quy của 11 ca cũ và ba ca HPE khớp SHA-256. ZIP chạy qua Python nhúng và BAT, gồm hai ca HPE để xác nhận runtime XML. Phạm vi kiểm chứng là CLI local.
- Runtime 3.13.13 trong ZIP gốc thiếu thư viện chuẩn `xml` cần cho parser HPE hiện tại. ZIP thử nghiệm bổ sung 22 file Python của `xml` từ bản CPython cùng phiên bản. [Báo cáo, manifest và ZIP thử nghiệm](../verify_20261119_9d57g_update/REPORT.md)

## PN 9D57G — nhãn Dòng SP theo tên gói log

- Điều phối IOM lấy PN từ token sau `uut` trong tên thư mục hoặc archive. Banner, bảng kết quả và `Product_Family` trong CSV hiển thị `IOM 9D57G` cho gói 9D57G. Cột `Part_Number` lấy cùng PN. VPD 49 vẫn dùng để nhận diện cấu trúc log và ghép đúng canister. [Điều phối IOM](../module/extraction_workflows.py)
- Kiểm chứng cả hai canister 9D57G, 9D57G kiểu cũ và RPC73 trên source và ZIP thử nghiệm. Các hash `FW_VPD.txt` khớp kết quả trước chỉnh nhãn và `SAFVN26468368FF` khớp mẫu. Toàn bộ 36 unit test đạt, gồm ca cố tình để PN trong metadata khác tên gói.
- Kiểm chứng package còn chạy hai ca HPE với runtime Python 3.13.13 đã bổ sung XML trong staging. [Manifest ZIP](../verify_20261119_9d57g_product/zip_0ru7e4cz/results.json)

## PN S3T80-62001 (HPE MSA 2070 32Gb FC SFF Chassis) — 2026-11-20

- Added [module/extract_s3t80.py](../module/extract_s3t80.py) and wired PN `S3T80-62001` (`Chas S3T80`) detection/dispatch across [module/extraction_workflows.py](../module/extraction_workflows.py), [module/reporting.py](../module/reporting.py), [module/cli_ui.py](../module/cli_ui.py), and [extract_mfg_logs.py](../extract_mfg_logs.py), leaving `module/extract_p61070.py`, `module/extract_s1h41.py`, `module/log_io.py`, and CLI help/flags unchanged.
- Parses all 7 FAIR Section-4 commands: `show firmware-bundles`, `show system`, `show license`, `show frus detail` (rendered `# show fru detail`), `show frus secrets` (dict or XML `show frus secrets`/`show fru secrets`, rendered `# show fru secrets detail` with 10 `Midplane Information` fields), and `show configuration` (24 SFF drive slots, `MSA2070-ENCL-SFF`/`2U24-12Gv3`, connected 32Gb ports and empty `Speed(A)` for `N/A` ports) from `test_mfg_restore_default_setting`, plus post-reset `show certificates` (both A & B) from `test_restore_defaults_factory_remove_certs`. Validates target SN across `midplane-serial-number`, `enclosure-sku`, `CHASSIS_MIDPLANE`, `fru-tlasn`, and `fru-oemsn` before writing.
- 43 unit tests pass (36 existing + 7 in [tests/test_s3t80_reports.py](../tests/test_s3t80_reports.py)). Per-case regression checks confirmed `cli_help_sha256`, `io_api`, all 7 legacy cases inside `capture.py`, plus `w47dg_zip`, `rpc73_new`, `rpc73_ctrlb`, and moved `7pntn` (in `downloads/172.19.116.172/New folder/`, moved externally before this session) all match `run_m4s02ais/baseline.json`; `9d57g` (`SAFVN26468368FF`) matches `reports/SAFVN26468368FF_Sample/FW_VPD.txt` (140 lines / 8,320 B `e82cb5790...` from the prior 2026-11-19 `extract_rpc73.py` update); real `P61070-001` (`1VAD4YB007`) and real `S1H41-62001` (`1VAD4ZB004`) both match prior SHA-256 100%.
- Verified real `rbod_fin2_test_uut0_S3T80-62001_1VAD4ZB02Z_20261106-170339` directory (explicit SN & auto-detected SN), `.zip` archive, `--batch-dir`, and `--cycle-time` in `verify_20261120_s3t80/`: all 4 extraction paths match 100% SHA-256 (`FW.txt`: 576 lines / 21,076 B `39645f3473fd7b1cd8a40716639d836df81c53e2bba6eba1ea0bdebf73f48777`; `FW_RAW.md`: 2,848 lines / 80,724 B `dd24f8525954d4462bc8bbed3030d7328354bc173400bf36a07fe5af50045072`) with CRLF, zero trailing spaces, `Cycle_Time_Short=2h 15m 19s`, and `Warnings=OK`. Existing `config.json`, `reports/`, `downloads/`, `dist/`, and unrelated worktree files preserved; live bridge and standalone ZIP package rebuild not exercised in this change.

## Release v1.8.0 — 2026-11-20

- **Kiến trúc Module hóa hoàn chỉnh (`module/`)**: Tách biệt rõ ràng 10 module chuyên trách (`log_io`, `extract_basic`, `extract_chassis_5u`, `extract_rpc73`, `extract_psu`, `extract_juno`, `extract_p61070`, `extract_s1h41`, `extract_s3t80`, `extraction_workflows`, `reporting`, `cli_ui`, `console_style`). Giữ nguyên 100% tương thích ngược CLI arguments và launcher `Chay_Tool_Log.bat`.
- **Hỗ trợ 3 dòng thiết bị HPE MSA 2070 (Chuẩn FAIR)**:
  - `P61070-001` (IO Controller FC): Trích xuất Section 4 FAIR (`FW.txt` định dạng CLI + `FW_RAW.md` bảng Markdown 2 cột & dump YAML) với 5 lệnh chuẩn từ `test_mfg_restore_default_setting` và post-reset certificates từ `test_restore_defaults_factory_remove_certs`.
  - `S1H41-62001` (Chassis FC LFF): Trích xuất Section 5 FAIR (`FW.txt` + `FW_RAW.md`) với 6 lệnh chuẩn gồm cả `show license`, đầy đủ 2 Controller A & B, Ports A & B có `Speed(C)`.
  - `S3T80-62001` (Chassis 32Gb FC SFF): Trích xuất Section 4 FAIR (`FW.txt` + `FW_RAW.md`) với 7 lệnh chuẩn bao gồm `show fru secrets detail` (`Midplane Information`), 24 Drive Slots SFF, Ports 32Gb.
- **Dell 5U 7PNTN & IOM 9D57G**:
  - `7PNTN`: Trích xuất Fan Controller FW (Step 07), Fan VPD 122–126 (Step 06), chuẩn hóa bố cục VPD 260 dòng.
  - `9D57G`: Canister selection qua VPD 49, bảng validation 140 dòng tới sau `fru_description`, chuẩn hóa nhãn `IOM 9D57G` theo tên gói log.
- **Bộ Kiểm Thử Toàn Diện**: 43 unit tests đạt 100% pass (từ 11 tests mở rộng lên 43 tests), bytecode compileall sạch, CLI help smoke test pass.
- **Đóng gói Phát hành**: Đóng gói `dist/JA_MFG_Log_Extractor_v1.8.0_Windows_x64.zip` (27.8 MB, SHA256: `9af6026355cfb49393d289bae1df640b191abb4804207ecc0ad2032a2c92397a`). Runtime nhúng tích hợp sẵn `xml` từ CPython 3.13. Post-package smoke test trong staging độc lập vượt qua hoàn toàn.
- **Tài liệu & Đồng bộ**: Đồng bộ `v1.8.0` trên `extract_mfg_logs.py`, `module/config.py`, `Chay_Tool_Log.bat`, `build.bat`, `ABOUT.txt`, `README.md`, `USERGUIDE.md`, `CHANGELOG.md`, `RELEASE_NOTES.md`, `dist/version.json` và `dist/SHA256SUMS.txt`. Root `config.json`, `reports/`, `downloads/` và các file runtime/data được bảo toàn.

## PN S1H42-62001 (HPE MSA 2070 16Gb FC SFF Chassis) — 2026-11-25

- Added [module/extract_s1h42.py](../module/extract_s1h42.py) and wired PN `S1H42-62001` (`Chas S1H42`) detection/dispatch across [module/extraction_workflows.py](../module/extraction_workflows.py), [module/reporting.py](../module/reporting.py), [module/cli_ui.py](../module/cli_ui.py), and [extract_mfg_logs.py](../extract_mfg_logs.py), leaving `module/extract_p61070.py`, `module/extract_s1h41.py`, `module/extract_s3t80.py`, `module/log_io.py`, and CLI help/flags unchanged.
- Parses all 8 FAIR Section-4 commands (pages 6–24): `show firmware-bundles`, `show system`, `show license`, `show frus detail`, `show frus secrets` (rendered `# show frus secrets detail` with 10 `Midplane Information` fields), `show configuration` (24 SFF drive slots, `MSA2070-ENCL-SFF`/`2U24-12Gv3`, 16Gb FC ports & empty `Speed(A)` for `N/A`), and `show advanced-settings` (26 fields; dict `Advanced Settings:` or XML fallback) from `test_mfg_restore_default_setting`, plus post-reset `show certificates` (both A & B) from `test_restore_defaults_factory_remove_certs`. Validates target SN across `midplane-serial-number`, `enclosure-sku`, `CHASSIS_MIDPLANE`, `fru-tlasn`, and `fru-oemsn` before writing.
- Added 8 unit tests in [tests/test_s1h42_reports.py](../tests/test_s1h42_reports.py); full `python -B -m unittest discover -s tests` (51 tests) passes. `cli_help_sha256` (`db1c42dd9943`) and real regressions for `P61070-001` (`1VAD4YB007`), `S1H41-62001` (`1VAD4ZB004`), and `S3T80-62001` (`1VAD4ZB02Z`) match prior SHA-256 100%.
- Verified real `rbod_fin2_test_uut0_S1H42-62001_1VAD4ZB031_20261106-161050` directory (explicit SN & auto-detected SN), `.zip` archive, `--batch-dir`, and `--cycle-time` in `verify_20261125_s1h42/`: all 4 extraction paths match 100% SHA-256 (`FW.txt`: 607 lines / 21,921 B `7f113422ad784383f5482f25bc3dfa64c3fe448cd5a3a0f6dbc897528c25c2dd`; `FW_RAW.md`: 2,943 lines / 83,643 B `61a57bdccc70b87f912c974b71571897d1f8f1f44b1c954560a8a3747a3e5eb3`) with CRLF, zero trailing spaces, `Cycle_Time_Short=2h 15m 36s`, and `Warnings=OK`. Existing `config.json`, `reports/`, `downloads/`, `dist/`, and unrelated worktree files preserved; live bridge and standalone ZIP package rebuild (`dist/`) were not exercised in this change.

## PN S1H48-62001 (HPE MSA 2070 12Gb SAS SFF Chassis) — 2026-11-25

- Added [module/extract_s1h48.py](../module/extract_s1h48.py) and wired PN `S1H48-62001` (`Chas S1H48`) detection/dispatch across [module/extraction_workflows.py](../module/extraction_workflows.py), [module/reporting.py](../module/reporting.py), [module/cli_ui.py](../module/cli_ui.py), and [extract_mfg_logs.py](../extract_mfg_logs.py), leaving all existing parsers, `module/log_io.py`, and CLI help/flags unchanged.
- Parses all 8 FAIR Section-4 commands (pages 6–23): `show firmware-bundles`, `show system`, `show license`, `show frus detail`, `show frus secrets` (rendered `# show frus secrets detail` with 10 `Midplane Information` fields), `show configuration` (with dedicated SAS port renderer `_render_ports_sas_s1h48()` displaying `Topo(C)`, `Lanes Expected`, `Active Lanes`, `Disabled Lanes` without `Speed(C)`/SFP, plus 24 SFF drive slots and `MSA2070-ENCL-SFF`/`2U24-12Gv3`), and `show advanced-settings` (26 fields; dict `Advanced Settings:` or XML fallback) from `test_mfg_restore_default_setting`, plus post-reset `show certificates` (both A & B) from `test_restore_defaults_factory_remove_certs`. Validates target SN across `midplane-serial-number`, `enclosure-sku`, `CHASSIS_MIDPLANE`, `fru-tlasn`, and `fru-oemsn` before writing.
- Added 8 unit tests in [tests/test_s1h48_reports.py](../tests/test_s1h48_reports.py); full `python -B -m unittest discover -s tests` (59 tests) passes. `cli_help_sha256` (`db1c42dd9943`) and real regressions for `P61070-001` (`1VAD4YB007`), `S1H41-62001` (`1VAD4ZB004`), `S3T80-62001` (`1VAD4ZB02Z`), and `S1H42-62001` (`1VAD4ZB031`) match prior SHA-256 100%.
- Verified real `rbod_fin2_test_uut0_S1H48-62001_1VAD4ZB02C_20261106-054514` directory (explicit SN & auto-detected SN), `.zip` archive, `--batch-dir`, and `--cycle-time` in `verify_20261125_s1h48/`: all 4 extraction paths match 100% SHA-256 (`FW.txt`: 607 lines / 21,403 B `f29aa4731be7d9ecd671f8358b23e38a8e6f05c93406b2bf18ce59fd9137f41a`; `FW_RAW.md`: 2,799 lines / 77,903 B `a7e69641b68111678467d1f555392e152f1c006aeb833585728aa3999c232dd0`) with CRLF, zero trailing spaces, `Cycle_Time_Short=2h 15m 57s`, and `Warnings=OK`. Existing `config.json`, `reports/`, `downloads/`, `dist/`, and unrelated worktree files preserved; live bridge and standalone ZIP package rebuild (`dist/`) were not exercised in this change.

## Release v1.8.2 — 2026-11-25

- **Phát hành v1.8.2 bổ sung dòng HPE MSA 2070 12Gb SAS SFF Chassis (`S1H48-62001`)**: Tích hợp [module/extract_s1h48.py](../module/extract_s1h48.py) bóc tách toàn diện 8 lệnh FAIR Section-4 với bộ dựng cổng SAS 12Gb chuyên biệt, xuất bộ đôi `FW.txt` và `FW_RAW.md`.
- **Bộ Kiểm Thử Toàn Diện**: 59 unit tests đạt 100% pass (bổ sung [tests/test_s1h48_reports.py](../tests/test_s1h48_reports.py) với 8 bài test), bytecode compileall sạch, CLI help smoke test pass.
- **Đóng gói Phát hành**: Đóng gói `dist/JA_MFG_Log_Extractor_v1.8.2_Windows_x64.zip`, cập nhật `dist/version.json` và `dist/SHA256SUMS.txt`. Post-package smoke test trong staging độc lập vượt qua hoàn toàn.
- **Tài liệu & Đồng bộ**: Đồng bộ `v1.8.2` trên `extract_mfg_logs.py`, `module/config.py`, `Chay_Tool_Log.bat`, `build.bat`, `ABOUT.txt`, `README.md`, `USERGUIDE.md`, `CHANGELOG.md`, `RELEASE_NOTES.md`. Dữ liệu cấu hình và runtime/data được bảo toàn.


## Release v1.8.1 — 2026-11-25

- **Phát hành v1.8.1 bổ sung dòng HPE MSA 2070 16Gb FC SFF Chassis (`S1H42-62001`)**: Tích hợp [module/extract_s1h42.py](../module/extract_s1h42.py) bóc tách toàn diện 8 lệnh FAIR Section-4, xuất bộ đôi `FW.txt` và `FW_RAW.md`.
- **Bộ Kiểm Thử Toàn Diện**: 51 unit tests đạt 100% pass (bổ sung [tests/test_s1h42_reports.py](../tests/test_s1h42_reports.py) với 8 bài test), bytecode compileall sạch, CLI help smoke test pass.
- **Đóng gói Phát hành**: Đóng gói `dist/JA_MFG_Log_Extractor_v1.8.1_Windows_x64.zip`, cập nhật `dist/version.json` và `dist/SHA256SUMS.txt`. Post-package smoke test trong staging độc lập vượt qua hoàn toàn.
- **Tài liệu & Đồng bộ**: Đồng bộ `v1.8.1` trên `extract_mfg_logs.py`, `module/config.py`, `Chay_Tool_Log.bat`, `build.bat`, `ABOUT.txt`, `README.md`, `USERGUIDE.md`, `CHANGELOG.md`, `RELEASE_NOTES.md`. Dữ liệu cấu hình và runtime/data được bảo toàn.

## PN S1H47-62001 (HPE MSA 2070 12Gb SAS LFF Chassis) — 2026-11-26

- Added [module/extract_s1h47.py](../module/extract_s1h47.py) and wired PN `S1H47-62001` (`Chas S1H47`) detection/dispatch across [module/extraction_workflows.py](../module/extraction_workflows.py), [module/reporting.py](../module/reporting.py), [module/cli_ui.py](../module/cli_ui.py), and [extract_mfg_logs.py](../extract_mfg_logs.py), leaving all existing parsers (`extract_p61070.py`, `extract_s1h41.py`, `extract_s3t80.py`, `extract_s1h42.py`, `extract_s1h48.py`), `module/log_io.py`, and CLI help/flags unchanged.
- Parses all 8 FAIR Section-4 commands (pages 6–22): `show firmware-bundles`, `show system`, `show license`, `show frus detail`, `show frus secrets` (rendered `# show frus secrets detail` with 10 `Midplane Information` fields), `show configuration` (SAS ports via `_render_ports_sas_s1h48()`, 12 LFF drive slots, `MSA2070-ENCL-LFF`/`2U12-12Gv3`, midplane `1110278-01`, `P62783-001` / `P61073-001` / `P49169-001`), and `show advanced-settings` (26 fields; dict `Advanced Settings:` or XML fallback) from `test_mfg_restore_default_setting`, plus post-reset `show certificates` (both A & B) from `test_restore_defaults_factory_remove_certs`. Validates target SN across `midplane-serial-number`, `enclosure-sku`, `CHASSIS_MIDPLANE`, `fru-tlasn`, and `fru-oemsn` before writing.
- Added 8 unit tests in [tests/test_s1h47_reports.py](../tests/test_s1h47_reports.py); full `python -B -m unittest discover -s tests` (67 tests) passes. `cli_help_sha256` (`db1c42dd9943`) and real regressions for `P61070-001` (`1VAD4YB007`), `S1H41-62001` (`1VAD4ZB004`), `S3T80-62001` (`1VAD4ZB02Z`), `S1H42-62001` (`1VAD4ZB031`), and `S1H48-62001` (`1VAD4ZB02C`) match prior SHA-256 100%.
- Verified real `rbod_fin2_test_uut0_S1H47-62001_1VAD4ZB001_20261106-204202` directory (explicit SN & auto-detected SN), `.zip` archive, `--batch-dir`, and `--cycle-time` in `verify_20261126_s1h47/`: all 4 extraction paths match 100% SHA-256 (`FW.txt`: 595 lines / 20,599 B `531e38a4f7b8b25b02caacebe4886c3538c6657de574ce160fcf46079cf809ea`; `FW_RAW.md`: 2,667 lines / 75,407 B `b2d7f83e8c711e96c3e439df9a433bbd4ec7e3a70eafa829871d21e43b12a1ad`) with CRLF, zero trailing spaces, no EOF newline, `Cycle_Time_Short=2h 14m 30s`, and `Warnings=OK`. Existing `config.json`, `reports/`, `downloads/`, `dist/`, and unrelated worktree files preserved; live bridge and standalone ZIP package rebuild (`dist/`) were not exercised in this change.

## PN S1H44-62001 (HPE MSA 2070 10/25GbE iSCSI SFF Chassis) — 2026-11-28

- Added [module/extract_s1h44.py](../module/extract_s1h44.py) and wired PN `S1H44-62001` (`Chas S1H44`) detection/dispatch across [module/extraction_workflows.py](../module/extraction_workflows.py), [module/reporting.py](../module/reporting.py), [module/cli_ui.py](../module/cli_ui.py), and [extract_mfg_logs.py](../extract_mfg_logs.py), leaving all existing parsers (`extract_p61070.py`, `extract_s1h41.py`, `extract_s3t80.py`, `extract_s1h42.py`, `extract_s1h47.py`, `extract_s1h48.py`), `module/log_io.py`, and CLI help/flags unchanged.
- Parses all 8 FAIR Section-4 commands (pages 5–25): `show firmware-bundles`, `show system` (`MSA 2070 iSCSI`), `show license`, `show frus detail` (`S1H44A`, `P62784-001`, `P61071-001`, `P49169-001`), `show frus secrets` (rendered `# show frus secrets detail`), `show configuration` (dedicated iSCSI port renderer `_render_ports_iscsi_s1h44()` with `Speed(A)`/`Speed(C)` + 11-field `Port Details` per port, 24 SFF drive slots, `MSA2070-ENCL-SFF`/`2U24-12Gv3`, midplane `1110280-01` `79`), and `show advanced-settings` (26 fields) from `test_mfg_restore_default_setting`, plus post-reset `show certificates` (both A & B) from `test_restore_defaults_factory_remove_certs`. `_parse_last_xml_command_s1h44()` anchors each `<RESPONSE ...>` opening tag to a single line (`[^>\r\n]*`) so a preceding split `Bytes read:` line cannot swallow the clean post-reset `Data string read:` XML block. Validates target SN across `midplane-serial-number`, `enclosure-sku`, `CHASSIS_MIDPLANE`, `fru-tlasn`, and `fru-oemsn` before writing.
- Added 8 unit tests in [tests/test_s1h44_reports.py](../tests/test_s1h44_reports.py); full `python -B -m unittest discover -s tests` (75 tests) passes. `cli_help_sha256` (`db1c42dd9943`) and real regressions for `P61070-001` (`1VAD4YB007`), `S1H41-62001` (`1VAD4ZB004`), `S3T80-62001` (`1VAD4ZB02Z`), `S1H42-62001` (`1VAD4ZB031`), `S1H48-62001` (`1VAD4ZB02C`), and `S1H47-62001` (`1VAD4ZB001`) match prior SHA-256 100%.
- Verified real `rbod_fin2_test_uut0_S1H44-62001_1VAD4ZB02F_20261014-124955` directory (explicit SN & auto-detected SN), `.zip` archive, `--batch-dir`, and `--cycle-time` in `verify_20261128_s1h44/`: all 4 extraction paths match 100% SHA-256 (`FW.txt`: 711 lines / 22,655 B `bee85ad60fda508181759e049d1113d3b57b04f9df763b067de68c7f38027134`; `FW_RAW.md`: 3,159 lines / 92,601 B `5b682cea0beebd576c4876fc217e02fa598968a1c37ba0fb8483a905985f11f2`) with CRLF, zero trailing spaces, no EOF newline, post-reset certificates `HPE00C0FF836250A`/`HPE00C0FF836250B` (`2026-10-14 07:40:34`), `Cycle_Time_Short=2h 19m 03s`, and `Warnings=OK`. Existing `config.json`, `reports/`, `downloads/`, `dist/`, and worktree changes preserved; live bridge and standalone ZIP package rebuild (`dist/`) were not exercised in this change.

## Release v1.8.3 — 2026-11-28

- **Phát hành v1.8.3 bổ sung 2 dòng HPE MSA 2070 (`S1H44-62001` 10/25GbE iSCSI SFF & `S1H47-62001` 12Gb SAS LFF)**: Tích hợp [module/extract_s1h44.py](../module/extract_s1h44.py) và [module/extract_s1h47.py](../module/extract_s1h47.py) bóc tách toàn diện 8 lệnh FAIR Section-4, xuất bộ đôi `FW.txt` và `FW_RAW.md`.
- **Bộ Kiểm Thử Toàn Diện**: 75 unit tests đạt 100% pass (bổ sung [tests/test_s1h44_reports.py](../tests/test_s1h44_reports.py) và [tests/test_s1h47_reports.py](../tests/test_s1h47_reports.py) với 16 bài test mới), bytecode compileall sạch, CLI help smoke test pass.
- **Đóng gói Phát hành**: Đóng gói `dist/JA_MFG_Log_Extractor_v1.8.3_Windows_x64.zip`, cập nhật `dist/version.json` và `dist/SHA256SUMS.txt`. Post-package smoke test trong staging độc lập vượt qua hoàn toàn.
- **Tài liệu & Đồng bộ**: Đồng bộ `v1.8.3` trên `extract_mfg_logs.py`, `module/config.py`, `Chay_Tool_Log.bat`, `build.bat`, `ABOUT.txt`, `README.md`, `USERGUIDE.md`, `CHANGELOG.md`, `RELEASE_NOTES.md`. Dữ liệu cấu hình và runtime/data được bảo toàn.

## 2026-12-03 — PN S1H41-62001 (Rev D update)

- Updated [module/extract_s1h41.py](../module/extract_s1h41.py) and [tests/test_s1h41_reports.py](../tests/test_s1h41_reports.py) to match the Rev D FAIR PDF (Section 4 pages 2–10, 7 commands): replaced `show firmware-bundles all` (Step 57/55) with `show firmware-bundles` (Step 62), changed `# show frus detail` heading to `# show fru detail`, added `# show fru secrets detail` (`Midplane Information`, 10 fields, supporting both `"show frus secrets"` and `"show fru secrets"` XML tags + `fru-tlasn`/`fru-oemsn` validation), used single-line `<RESPONSE ...>` scanning (`_parse_last_xml_command_safe`) so split `Bytes read:` lines cannot swallow clean XML blocks, and rendered `Speed(A)` blank when a port is `Disconnected` / `N/A`.
- Preserved all shared helpers in [module/extract_s1h41.py](../module/extract_s1h41.py) used by sibling modules (`extract_s3t80`, `extract_s1h42`, `extract_s1h44`, `extract_s1h47`, `extract_s1h48`), and kept `extract_mfg_logs.py`, `module/log_io.py`, CLI help/flags, `config.json`, `reports/`, `downloads/`, `dist/`, and untracked `docs/PLAN_BRIDGE_EOCD_CONSOLIDATION_v190.md` untouched.
- Full unit test suite `python -B -m unittest discover -s tests` (75 tests) passes; `cli_help_sha256` (`db1c42dd9943`) and all 6 sibling HPE PN regressions (`P61070-001`, `S3T80-62001`, `S1H42-62001`, `S1H48-62001`, `S1H47-62001`, `S1H44-62001`) match prior SHA-256 100%.
- Verified real `rbod_fin2_test_uut0_S1H41-62001_1VAD4ZB004_20261106-170516` across all 4 CLI extraction paths (`raw_dir`, `raw_auto_sn`, `raw_zip` + `--verify-sample`, `--batch-dir` + `--cycle-time`) in `verify_20261203_s1h41_update/`: 100% identical SHA-256 (`FW.txt`: 564 lines / 20,258 B `84337acd4f621d6fdf1e12758d45660ff988bb3962dd4d2a59d968f2535d77d4`; `FW_RAW.md`: 2,716 lines / 78,198 B `818b41830082c339dc295365e329337082d9219f2a366642f76f6356df66d35f`), CRLF-only, zero trailing whitespace, no EOF newline, `Cycle_Time_Short=2h 14m 26s`, and `Warnings=OK`. Scope: unit + local CLI + sibling regressions verified; live SSH/WinRM bridge and `build.bat` / standalone ZIP packaging were not exercised.

## 2026-12-08 — PN F8JVR (Dell 5U84 Chassis)

- Added dedicated `PN F8JVR` (`ASSY,CHAS,RKMNT,5U84NPCM`) support inside [module/extract_chassis_5u.py](../module/extract_chassis_5u.py) (`detect_chassis_5u_pn()`, `extract_f8jvr_*()`), and wired `F8JVR` detection and display labels across [module/extraction_workflows.py](../module/extraction_workflows.py), [extract_mfg_logs.py](../extract_mfg_logs.py), and [module/cli_ui.py](../module/cli_ui.py). Existing `7PNTN` and `W47DG` code paths, `CLI --help`/`--flags`, `config.json`, `reports/`, `downloads/`, `dist/`, and untracked `docs/PLAN_BRIDGE_EOCD_CONSOLIDATION_v190.md` were preserved untouched.
- Handles factory runs named `7PNTN` whose Step 07 `vpd_validation` programs and verifies `F8JVR` (`SGFVN26468364CA`). Generates 36-line `FW.txt` (27 code-stripped Step 07 lines: 3 Midplane + 6 PCM + 10 Fan + 8 Sled `5.2.0.178`, plus 8 sorted `gncli exp:0..7 set_ebodvpd 2 <wwn>` lines) and 290-line `VPD.txt` (VPD 16 `0000..0090`, VPD 18 `0000..00a0` + `0360..0380`, 8 Canister VPD 48 `0000..0060` from Step 06, 5 `set_midplanevpd` blocks `2, 3, 5, 7, 8` with `get_wwn`/`WWN`, all 15 Customer VPD 18 fields supporting both `|3898|`/`|3678|` and `|3893|`/`|3673|` codes, and 5 Fan VPD `122..126` blocks from Step 06 or `enc_logs/*gem_info.log` fallback with deterministic 16-char ASCII). Fails before writing reports if any required block or SN/PN check fails.
- Added 5 unit tests in [tests/test_f8jvr_reports.py](../tests/test_f8jvr_reports.py); full `python -B -m unittest discover -s tests` (80 tests) passes. `cli_help_sha256` (`db1c42dd9943`), `7PNTN` (`SGFVN26428364DE`: `FW.txt` `ff2229b3...`, `VPD.txt` `6a8ac784...`), and `W47DG` (`SGFVN26418364D7`: `FW.txt` v1.7.1 `c479fa24...`, `VPD.txt` `7ee402c4...`) regressions all pass.
- Verified real `jbod_cto_test_uut0_7PNTN_SGFVN26468364CA_20261113-100115` across all 4 CLI extraction paths (`raw_dir`, `raw_auto_sn`, `raw_zip` + `--verify-sample`, `batch_out`) in `verify_20261208_f8jvr/`: 100% identical SHA-256 (`FW.txt`: 36 lines / 2,021 B `a02e523575e506a35712da811be1e509f141b60e40ca6bdab89eff9970db3a73`; `VPD.txt`: 290 lines / 18,706 B `b23c3b4d73fa3df29a9c79d51fdd6ddc2296b39f25d2ddc5ca494edd1ab8654d`), CRLF-only, zero trailing whitespace, no EOF newline, `Cycle_Time_Short=16m 09s`, and `Warnings=OK`. Scope: unit + local CLI + Dell 5U regressions verified; live SSH/WinRM bridge and `build.bat` / standalone ZIP packaging were not exercised.

## 2026-12-09 — PN 11JVX (Dell Fan 5U)

- Added dedicated [module/extract_fan_5u.py](../module/extract_fan_5u.py) (`check_is_fan_5u_11jvx()`, `extract_fan_5u_11jvx_logs()`, `extract_fan_5u_fw_lines()`, `extract_fan_5u_vpd_block()`, `validate_fan_5u_step07_sn()`) and wired `Fan 5U` (`11JVX`) dispatch, validation count (`1`), CLI multi-fan prompt (`fan0..fan4`), and cycle-time classification across [module/extraction_workflows.py](../module/extraction_workflows.py), [module/reporting.py](../module/reporting.py), [module/cli_ui.py](../module/cli_ui.py), and [extract_mfg_logs.py](../extract_mfg_logs.py). Existing Dell 5U Chassis (`W47DG`, `7PNTN`, `F8JVR`) and all other families remain untouched.
- Generates 28-line `FW_VPD.txt` per fan SN (10 `|0250|Fan Controller 0..4` lines from Step 07 + blank line + unique matching 17-line `VPD 122..126` 72-char left-column hex block from Step 06, cross-checked against Step 07 `vpd_type 4 -> match`, CRLF, no EOF newline). Rejects missing offsets, conflicting blocks, missing target SN, or Step 07 contradictions before writing output.
- Added 4 unit tests in [tests/test_fan_5u_11jvx.py](../tests/test_fan_5u_11jvx.py); full `python -B -m unittest discover -s tests` (84 tests) passes. `cli_help_sha256` (`db1c42dd9943`) and regressions for `F8JVR` (`SGFVN26468364CA`), `7PNTN` (`SGFVN26428364DE`), and `W47DG` (`SGFVN26418364D7`) all match 100%.
- Verified real `jbod_cto_test_uut0_11JVX_FTV0998648G00AJ_FTV0998648G00AL_FTV0998648G00AM_FTV0998648G00AG_FTV0998648G00AH_20261126-082507` across `raw_dir`, `raw_zip` (both `--verify-sample d:\JA_TESTER\LOGS_ANL\5U_Dell`), and `--batch-dir` (all 5 fans) in `verify_20261209_11jvx/`: `FTV0998648G00AH` (`fan4`/`VPD 126`) matches golden sample `d:\JA_TESTER\LOGS_ANL\5U_Dell\FW_VPD.txt` **100% byte-for-byte** (28 lines / 1,693 B, `SHA256`: `8d1e6169f09982b4cd8ef080d23fcf158d445b9af99eed93bac4e2b9a32bcced`); all 5 fans (`fan0`..`fan4`) report `Warnings=OK`, `Cycle_Time_Short=14m 17s`. Scope: unit + local CLI + golden compare + Dell 5U regressions verified; live SSH/WinRM bridge and `build.bat` / standalone ZIP packaging were not exercised.

## 2026-12-12 — Dell Chassis 2U12 (`G1JNY` / `WTK5R`)

- Added dedicated [module/extract_chassis_2u12.py](../module/extract_chassis_2u12.py) (`check_is_chassis_2u12()`, `detect_chassis_2u12_pn()`, `extract_chassis_2u12_vpd()`, `extract_chassis_2u12_logs()`) and wired `Chas 2U12` dispatch, expected file count (`1`), cycle-time classification, and CLI UI tag across [module/extraction_workflows.py](../module/extraction_workflows.py), [module/reporting.py](../module/reporting.py), [module/cli_ui.py](../module/cli_ui.py), and [extract_mfg_logs.py](../extract_mfg_logs.py). Legacy `module/extract_basic.py` (`NP0W0` / `J2PTD` `<SN>.txt`) and all other families remain untouched.
- Generates 129-line `FW_VPD.txt` (with trailing CRLF) from Step 07 `vpd_validation`: last complete 3-line `|0250|Midplane` snapshot before VPD 18, `VPD 18 (1) - Midplane Customer A` (`0000..00d0`), blank line, `0340..03a0`, blank line, and full `Checking chassis customer VPD (ID = 18)` table (`|3898|`/`|1529|`/`|4004|`/`|4021|`, excluding VPD 19) up to the `fru_description` separator, with `serial_number` cross-check and fail-before-write on missing sections/offsets or mismatched SN.
- Added 5 unit tests in [tests/test_chassis_2u12_g1jny.py](../tests/test_chassis_2u12_g1jny.py); full `python -B -m unittest discover -s tests` (89 tests) passes. `cli_help_sha256` (`db1c42dd9943`) and regressions for legacy 2U `NP0W0` (`SGFVN2632836201`: 8,644 B `af084bd11f22`), legacy 2U `J2PTD` (`SGFVN26318361A6`: 8,644 B `24f991dc772f`), `11JVX` (`FTV0998648G00AH`: 1,693 B `8d1e6169f099`), and `F8JVR` (`SGFVN26468364CA`) all match 100%.
- Note on `G1JNY` vs `WTK5R`: the supplied raw log (`jbod_cto_test_uut0_G1JNY_SGFVN2646836208_20261111-123445`) and golden sample `d:\JA_TESTER\LOGS_ANL\2U\FW_VPD.txt` both use PN `G1JNY` (`ASSY,CHAS,RKMNT,2U12NPCM`, `productNo: 1110091-01`). Verified `SGFVN2646836208` across `raw_dir`, `raw_auto_sn`, `raw_zip` (all `--verify-sample d:\JA_TESTER\LOGS_ANL\2U`), and `--batch-dir` in `verify_20261212_2u12/`: **100% byte-for-byte match** (129 lines / 9,262 B, `SHA256`: `634ad2dfbcd7d34450b74e33e02dceec864a865b4b7042f75baf071fb73511be`), `Product_Family=Chas 2U12`, `Cycle_Time_Short=10m 44s`, `Warnings=OK`. `WTK5R` alias routing is wired and unit-tested synthetically pending a real `WTK5R` raw sample. Existing `config.json`, `reports/`, `downloads/`, `dist/`, and untracked `docs/PLAN_BRIDGE_EOCD_CONSOLIDATION_v190.md` preserved; live SSH/WinRM bridge and `build.bat` / standalone ZIP packaging were not exercised.

## 2026-12-12 — Dell Controller IOM `6GHWJ` (`XR0PC`)

- Added dedicated [module/extract_iom_6ghwj.py](../module/extract_iom_6ghwj.py) (`check_is_iom_6ghwj()`, `detect_iom_6ghwj_controller_from_vpd()`, `extract_iom_6ghwj_vpd49()`, `extract_iom_6ghwj_logs()`) and wired `IOM 6GHWJ` dispatch, expected file count (`1`), cycle-time classification, and CLI UI tag across [module/extraction_workflows.py](../module/extraction_workflows.py), [module/reporting.py](../module/reporting.py), [module/cli_ui.py](../module/cli_ui.py), and [extract_mfg_logs.py](../extract_mfg_logs.py). Existing `module/extract_rpc73.py` (`RPC73` / `9D57G`), `module/extract_basic.py` (`TD214` / `NP0W0` / `J2PTD`), and all other families remain untouched.
- Generates 148-line `FW_VPD.txt` (CRLF, no trailing newline at EOF): 9-line Step 02 `|0250|Canister firmware..CPLD` (mapped via `sg2`/`sg3` to `ctrla`/`ctrlb`), Step 02 `|0573|FW match: Component: <ctrl>`, the golden-sample `\t` delimiter on line 40, Step 07 `VPD 49 (1) - Canister Customer` (`0000..00d0` + blank + `0360..03b0`), and full `Checking <ctrl> customer VPD (ID = 49)` through `fru_description` separator (`customer_pn: XR0PC`, `204629100-00`), with serial validation and fail-before-write on missing blocks or mismatched SN.
- Added 4 unit tests in [tests/test_iom_6ghwj_reports.py](../tests/test_iom_6ghwj_reports.py); full `python -B -m unittest discover -s tests` (93 tests) passes. `cli_help_sha256` (`db1c42dd9943`) and regressions for `RPC73` (`SAFVN26468368F7`: 8,320 B `b421375b6722`), `9D57G` (`SAFVN26468368FF`: 8,320 B `e82cb5790d44`), and `G1JNY` 2U12 (`SGFVN2646836208`: 9,262 B `634ad2dfbcd7`) all match 100%.
- Verified real `jbod_cto_test_uut0_6GHWJ_SAFVN26468368F2_SAFVN26468368F9_20261111-031658` across `raw_dir`, `raw_zip` (both `--verify-sample d:\JA_TESTER\LOGS_ANL\IO\SAFVN26468368F9`), sibling canister `SAFVN26468368F2` (`ctrla`), `--batch-dir`, and `--cycle-time` in `verify_20261212_6ghwj/`: `SAFVN26468368F9` (`ctrlb`) matches golden sample `d:\JA_TESTER\LOGS_ANL\IO\SAFVN26468368F9\FW_VPD.txt` **100% byte-for-byte** (148 lines / 8,861 B, `SHA256`: `24a3ca0deeb5ac67086e107de2e59f7ef21cd41a0782ebd163d906d50a9b6cb4`), `SAFVN26468368F2` extracts clean `ctrla` `FW_VPD.txt` (8,861 B, `0dad418891f8`, `Warnings=OK`), `Product_Family=IOM 6GHWJ`, `Cycle_Time_Short=09m 21s`. Existing `config.json`, `reports/`, `downloads/`, `dist/`, and untracked `docs/PLAN_BRIDGE_EOCD_CONSOLIDATION_v190.md` preserved; live SSH/WinRM bridge and `build.bat` / standalone ZIP packaging were not exercised.

## 2026-12-12 — Dell Controller IOM `XR0PC`

- Extended [module/extract_iom_6ghwj.py](../module/extract_iom_6ghwj.py) (`detect_iom_me5_pn()`, `check_is_iom_xr0pc()`, `extract_iom_xr0pc_logs()`) and wired `IOM XR0PC` dispatch, expected file count (`1`), cycle-time classification, and CLI UI tag across [module/extraction_workflows.py](../module/extraction_workflows.py), [module/reporting.py](../module/reporting.py), [module/cli_ui.py](../module/cli_ui.py), and [extract_mfg_logs.py](../extract_mfg_logs.py), while keeping `6GHWJ` (`SAFVN26468368F9`: 8,861 B `24a3ca0deeb5`), `extract_rpc73.py` (`RPC73` / `9D57G`), `extract_basic.py`, and all other families 100% unchanged.
- Generates 148-line `FW_VPD.txt` (CRLF, no trailing newline at EOF): cleaned 9-line Step 02 `|0250|Canister firmware..CPLD` (mapped via `sg1`/`sg2` to `ctrla`/`ctrlb`), Step 02 raw timestamp-preserved `FW match: Component: <ctrl>` blocks, clean blank line 40 (`""`), Step 07 `VPD 49 (1) - Canister Customer` (`0000..00d0` + blank + `0360..03b0`), and full `Checking <ctrl> customer VPD (ID = 49)` through `fru_description` separator.
- Added 3 unit tests in [tests/test_iom_xr0pc_reports.py](../tests/test_iom_xr0pc_reports.py); full `python -B -m unittest discover -s tests` (96 tests) passes. `cli_help_sha256` (`db1c42dd9943`) and regressions for `6GHWJ` (`SAFVN26468368F9`: 8,861 B `24a3ca0deeb5`), `RPC73` (`SAFVN26468368F7`: 8,320 B `b421375b6722`), `9D57G` (`SAFVN26468368FF`: 8,320 B `e82cb5790d44`), and `G1JNY` (`SGFVN2646836208`: 9,262 B `634ad2dfbcd7`) all match 100%.
- Verified real `jbod_cto_test_uut0_XR0PC_SAFVN26478368EC_SAFVN26478368EA_20261118-171508` across `raw_dir`, `raw_zip` (both `--verify-sample reports\SAFVN26478368EC`), sibling canister `SAFVN26478368EA` (`ctrlb`), `--batch-dir`, and `--cycle-time` in `verify_20261212_xr0pc/`: `SAFVN26478368EC` (`ctrla`) matches golden sample `reports\SAFVN26478368EC\FW_VPD.txt` **100% byte-for-byte** (148 lines / 9,340 B, `SHA256`: `5b55ab75317f3a2bb0052675f3242fc198c6f6109e89f274261183b66235e298`), `SAFVN26478368EA` extracts clean `ctrlb` `FW_VPD.txt` (9,340 B, `f798edeeec63`, `Warnings=OK`), `Product_Family=IOM XR0PC`, `Cycle_Time_Short=08m 57s`. Existing `config.json`, `reports/`, `downloads/`, `dist/`, and untracked `docs/PLAN_BRIDGE_EOCD_CONSOLIDATION_v190.md` preserved; live SSH/WinRM bridge and `build.bat` / standalone ZIP packaging were not exercised.

## Release v1.8.4 — 2026-12-12

- **Phát hành v1.8.4 mở rộng hệ sinh thái Dell (`F8JVR`, `11JVX`, `G1JNY`/`WTK5R`, `6GHWJ`) & cập nhật `S1H41-62001` Rev D**: Tích hợp [module/extract_fan_5u.py](../module/extract_fan_5u.py), [module/extract_chassis_2u12.py](../module/extract_chassis_2u12.py), [module/extract_iom_6ghwj.py](../module/extract_iom_6ghwj.py), mở rộng [module/extract_chassis_5u.py](../module/extract_chassis_5u.py) và cập nhật [module/extract_s1h41.py](../module/extract_s1h41.py).
- **Bộ Kiểm Thử Toàn Diện**: 93 unit tests đạt 100% pass (bổ sung 18 tests mới trong `test_f8jvr_reports.py`, `test_fan_5u_11jvx.py`, `test_chassis_2u12_g1jny.py`, `test_iom_6ghwj_reports.py`), bytecode compileall sạch, CLI help smoke test pass.
- **Đóng gói Phát hành**: Đóng gói `dist/JA_MFG_Log_Extractor_v1.8.4_Windows_x64.zip`, cập nhật `dist/version.json` và `dist/SHA256SUMS.txt`. Post-package smoke test trong staging độc lập vượt qua hoàn toàn.
- **Tài liệu & Đồng bộ**: Đồng bộ `v1.8.4` trên `extract_mfg_logs.py`, `module/config.py`, `Chay_Tool_Log.bat`, `build.bat`, `ABOUT.txt`, `README.md`, `USERGUIDE.md`, `CHANGELOG.md`, `RELEASE_NOTES.md`. Dữ liệu cấu hình và `docs/PLAN_BRIDGE_EOCD_CONSOLIDATION_v190.md` được bảo toàn.

## 2026-12-16 — Dell Chassis 2U24 (`TYNP0` / `W7DDK`)

- Extended [module/extract_chassis_2u12.py](../module/extract_chassis_2u12.py) (`detect_chassis_2u24_pn()`, `check_is_chassis_2u24()`, `extract_chassis_2u24_vpd()`, `extract_chassis_2u24_logs()`) reusing shared VPD 18 helpers, and wired `Chas 2U24` dispatch (`<SN>.txt`), expected file count (`1`), cycle-time classification, and CLI UI tag across [module/extraction_workflows.py](../module/extraction_workflows.py), [module/reporting.py](../module/reporting.py), [module/cli_ui.py](../module/cli_ui.py), and [extract_mfg_logs.py](../extract_mfg_logs.py). Legacy `module/extract_basic.py` (`NP0W0` / `J2PTD`), `Chas 2U12` (`G1JNY` / `WTK5R`), and all other families remain untouched.
- Generates 126-line `<SN>.txt` (CRLF, no trailing newline at EOF) from Step 07 `vpd_validation`: last complete 3-line `|0250|Midplane` snapshot before VPD 18, `VPD 18 (1) - Midplane Customer A` (`0000..00e0`), blank line, `0360..0390`, blank line, and full `Checking chassis customer VPD (ID = 18)` table (`|3898|`/`|1529|`/`|4004|`/`|4021|`, excluding VPD 19) through `fru_description` separator, with `serial_number` cross-check and fail-before-write.
- Note on `TYNP0` vs `W7DDK` and sample line 3: the supplied raw log (`jbod_cto_test_uut0_TYNP0_SGFVN2646836282_20261111-145548`) and sample (`d:\JA_TESTER\LOGS_ANL\2U24\SGFVN2646836282\SGFVN2646836282.txt`) both use PN `TYNP0` (`ASSY,CHAS,RKMNT,2U24NPCM`, `productNo: 1110092-01`). Generated `SGFVN2646836282.txt` (126 lines / 9,100 B, `SHA256`: `74dad7a0a1d28ae8d344e540b85226b2d12eaff56d8f37f454815a6005ad4348`) matches **125/126 lines byte-for-byte** with the sample; the sole 1-character difference is line 3 where raw hardware logs consistently report `|0250|Midplane CPLD             : 0x21` while the hand-copied sample truncated it to `0x2`. `W7DDK` alias routing is wired and unit-tested synthetically pending a real `W7DDK` raw sample.
- Added 4 unit tests in [tests/test_chassis_2u24_tynp0.py](../tests/test_chassis_2u24_tynp0.py); full `python -B -m unittest discover -s tests` (100 tests) passes. Verified `SGFVN2646836282` across `raw_dir`, `raw_auto_sn`, `raw_zip`, `--batch-dir`, and `--cycle-time` in `verify_20261216_2u24/` (`Product_Family=Chas 2U24`, `Part_Number=TYNP0`, `Cycle_Time_Short=10m 39s`, `Warnings=OK`). `cli_help_sha256` (`db1c42dd9943`) and regressions for `NP0W0` (`SGFVN2632836201`: 8,644 B `af084bd11f22`), `J2PTD` (`SGFVN26318361A6`: 8,644 B `24f991dc772f`), `G1JNY` (`SGFVN2646836208`: 9,262 B `634ad2dfbcd7`), and `XR0PC` (`SAFVN26478368EC`: 9,340 B `5b55ab75317f`) all match 100%. Live SSH/WinRM bridge and `build.bat` / standalone ZIP packaging were not exercised.


## Release v1.8.5 — 2026-12-13

- **Phát hành v1.8.5 chuẩn hóa độc lập Dell Controller IOM `XR0PC`**: Phân tách nhận diện `IOM XR0PC` với `IOM 6GHWJ` trên [module/extract_iom_6ghwj.py](../module/extract_iom_6ghwj.py), [module/extraction_workflows.py](../module/extraction_workflows.py), [module/reporting.py](../module/reporting.py), [module/cli_ui.py](../module/cli_ui.py) và [extract_mfg_logs.py](../extract_mfg_logs.py). Hỗ trợ mapping `sg1`/`sg2`, giữ timestamp gốc Step 02 ở `FW match` và dòng 40 trống sạch cho `XR0PC` (148 dòng), bảo toàn 100% đầu ra `6GHWJ`.
- **Bộ Kiểm Thử Toàn Diện**: 96 unit tests đạt 100% pass (bổ sung 3 tests trong [tests/test_iom_xr0pc_reports.py](../tests/test_iom_xr0pc_reports.py)), bytecode compileall sạch, CLI help smoke test pass.
- **Đóng gói Phát hành**: Đóng gói `dist/JA_MFG_Log_Extractor_v1.8.5_Windows_x64.zip`, cập nhật `dist/version.json` và `dist/SHA256SUMS.txt`. Post-package smoke test trong staging độc lập vượt qua hoàn toàn.
- **Tài liệu & Đồng bộ**: Đồng bộ `v1.8.5` trên `extract_mfg_logs.py`, `module/config.py`, `Chay_Tool_Log.bat`, `build.bat`, `ABOUT.txt`, `README.md`, `USERGUIDE.md`, `CHANGELOG.md`, `RELEASE_NOTES.md`. Dữ liệu cấu hình và `docs/PLAN_BRIDGE_EOCD_CONSOLIDATION_v190.md` được bảo toàn.


## 2026-12-16 — Chuẩn hóa tên thư mục `<PN>_<SN>` và đặt tên file Type-A

- **Thay đổi triển khai**:
  - Thêm `format_unit_folder_name(part_number, target_sn)`, `format_report_filename(kind, target_sn)` và mở rộng `resolve_output_paths(..., part_number="")` trong [module/log_io.py](../module/log_io.py) (re-export qua [extract_mfg_logs.py](../extract_mfg_logs.py)): tạo thư mục `<PN>_<SN>` (viết hoa PN đã chuẩn hóa, fallback `<SN>` khi thiếu/placeholder PN, tránh lồng kép khi đường dẫn xuất đã kết thúc bằng `<PN>_<SN>` hoặc `<SN>`).
  - Áp dụng quy tắc tên tệp **Type-A** đồng bộ trên [module/extraction_workflows.py](../module/extraction_workflows.py), [module/extract_chassis_5u.py](../module/extract_chassis_5u.py), [module/extract_juno.py](../module/extract_juno.py) và đường dẫn chẩn đoán `ERROR_SUMMARY.txt` trong [extract_mfg_logs.py](../extract_mfg_logs.py), giữ nguyên 100% nội dung và quy ước xuống dòng (`trim_last_newline`) của từng dòng sản phẩm:
    - Nhóm 1 file `.txt` → `<SN>.txt` (2U `NP0W0`/`J2PTD`, 2U12 `G1JNY`/`WTK5R`, 2U24 `TYNP0`/`W7DDK`, Fan 5U `11JVX`, IOM `RPC73`/`9D57G`/`6GHWJ`/`XR0PC`, PSU `DYJW5`/`0R4C4`).
    - Nhóm 2 file `.txt` → `FW_<SN>.txt`, `VPD_<SN>.txt` (IO chuẩn `TD214`/`SAF...`, Chassis 5U `W47DG`/`7PNTN`/`F8JVR`).
    - Nhóm HPE MSA → `FW_<SN>.txt`, `FW_RAW_<SN>.md` (`P61070-001`, `S1H41-62001`–`S1H48-62001`, `S3T80-62001`).
    - Nhóm Juno 4U (`FVB...`) → `FW_<SN>.txt`, `VPD_<SN>.txt`, `GETVPD_<SN>.txt`, `VER_<SN>.txt`, `Restore_Default_<SN>.txt`, `Provisioning_State_<SN>.txt`.
  - Cập nhật `compare_with_golden_sample()` trong [module/reporting.py](../module/reporting.py) hỗ trợ khớp trực tiếp Type-A và tự động map ngược alias từ thư mục mẫu chuẩn tên cũ (`FW.txt`, `VPD.txt`, `FW_VPD.txt`, `FW_RAW.md`, 6 file Juno và file PSU), loại trừ `ERROR_SUMMARY.txt` khỏi alias single-file và vẫn phát hiện tamper sai lệch nội dung.
  - Cập nhật tài liệu [USERGUIDE.md](../USERGUIDE.md), [docs/AI_CONTEXT.md](AI_CONTEXT.md), [module/README.md](../module/README.md), [tests/README.md](../tests/README.md), [SKILL.md](../.agents/skills/io-log-extractor/SKILL.md) và docstring [module/cli_ui.py](../module/cli_ui.py).
- **Xác minh đã chạy**:
  - Bổ sung [tests/test_naming_conventions.py](../tests/test_naming_conventions.py) và cập nhật các assertion đường dẫn/tên tệp trên 13 test module liên quan; chạy `python -B -m unittest discover -s tests` đạt **104/104 OK**.
  - Kiểm tra `CLI --help` giữ nguyên hash `db1c42dd9943`, `compileall` sạch, `git diff --check` sạch; `config.json`, `reports/`, `dist/` và `docs/PLAN_BRIDGE_EOCD_CONSOLIDATION_v190.md` được giữ nguyên vẹn.

## Release v1.8.6 — 2026-12-16

- **Phát hành v1.8.6 bổ sung Dell Chassis 2U24 (`TYNP0`/`W7DDK`) & chuẩn hóa thư mục `<PN>_<SN>` / tên tệp Type-A**: Mở rộng [module/extract_chassis_2u12.py](../module/extract_chassis_2u12.py), [module/log_io.py](../module/log_io.py), [module/reporting.py](../module/reporting.py) (`compare_with_golden_sample()` hỗ trợ Type-A + alias ngược mẫu chuẩn cũ), [module/extraction_workflows.py](../module/extraction_workflows.py), [module/extract_chassis_5u.py](../module/extract_chassis_5u.py), [module/extract_juno.py](../module/extract_juno.py) và [extract_mfg_logs.py](../extract_mfg_logs.py).
- **Bộ Kiểm Thử Toàn Diện**: 104 unit tests đạt 100% pass (bổ sung [tests/test_chassis_2u24_tynp0.py](../tests/test_chassis_2u24_tynp0.py) và [tests/test_naming_conventions.py](../tests/test_naming_conventions.py)), bytecode compileall sạch, CLI help smoke test pass.
- **Đóng gói Phát hành**: Đóng gói `dist/JA_MFG_Log_Extractor_v1.8.6_Windows_x64.zip`, cập nhật `dist/version.json` và `dist/SHA256SUMS.txt`. Post-package smoke test trong staging độc lập vượt qua hoàn toàn.
- **Tài liệu & Đồng bộ**: Đồng bộ `v1.8.6` trên `extract_mfg_logs.py`, `module/config.py`, `Chay_Tool_Log.bat`, `build.bat`, `ABOUT.txt`, `README.md`, `USERGUIDE.md`, `CHANGELOG.md`, `RELEASE_NOTES.md`. Dữ liệu cấu hình và `docs/PLAN_BRIDGE_EOCD_CONSOLIDATION_v190.md` được bảo toàn.

## 2026-12-17 — HPE MSA 2U 12d LFF Drive Enclosure (`S1H54-62001` / `S1H54A`)

- **Phát hiện vấn đề & Triển khai mới**:
  - Trước đây, gói log JBOD CTO `jbod_cto_test_uut0_S1H54-62001_1VAD59B008_20261204-092528` bị nhận nhầm sang nhánh `PSU` (do `check_is_psu()` bắt `PWR SPLY`/`PCM 1`/`PSMI`), chỉ xuất 34 dòng PCM/VPD 60 thiếu phần lớn FW/VPD.
  - Tạo [module/extract_s1h54.py](../module/extract_s1h54.py) (`check_is_s1h54()`, `extract_s1h54_fw_summary()`, `extract_s1h54_step06_blocks()`, `extract_s1h54_step07_blocks()`, `validate_s1h54_target_sn()`, `extract_s1h54_logs()`) và đấu nối ưu tiên trước `is_psu` / `is_chassis_2u` trên [module/extraction_workflows.py](../module/extraction_workflows.py), [module/reporting.py](../module/reporting.py) (`"Chas S1H54": 1`), [module/cli_ui.py](../module/cli_ui.py) và [extract_mfg_logs.py](../extract_mfg_logs.py).
  - Xuất 1 tệp `<SN>.txt` (181 dòng, CRLF, không CRLF cuối file) vào `S1H54-62001_<SN>/` đúng thứ tự 12 khối Section 4 Mini FAIR trang 2–4: tóm tắt FW 23 dòng từ Step 07 (`Canister firmware`..`Battery 2 firmware`), `VPD 16` (`AFTER` + `BEFORE` diff `0000..00b0`) từ Step 06, `VPD 18` & `VPD 19` (`0000..00a0` + `0300..0370`), 2× `VPD 49` (`0000..00a0` + `0360..0370`), `VPD 60` & `VPD 61` (`0000..00a0` + `0360..0380` — bỏ 2 dòng `|0180|`/`|0068|` nhiễu trước VPD 61) từ Step 07, cùng `VPD 40`, `VPD 41` (`0000..0060`) và 2× `VPD 48` (`0000..0050`) cắt cột trái từ Step 06 (chuẩn hóa thứ tự `60 -> 61`, `40 -> 41`), đối chiếu chéo `customer_sn`/`tla_sn` trước khi ghi.
  - Cập nhật [USERGUIDE.md](../USERGUIDE.md), [docs/AI_CONTEXT.md](AI_CONTEXT.md), [module/README.md](../module/README.md), [tests/README.md](../tests/README.md) và [SKILL.md](../.agents/skills/io-log-extractor/SKILL.md).
- **Xác minh đã chạy**:
  - Bổ sung 5 unit test tổng hợp trong [tests/test_s1h54_reports.py](../tests/test_s1h54_reports.py); chạy `python -B -m unittest discover -s tests` đạt **109/109 OK**.
  - Chạy CLI thực tế vào `verify_20261217_s1h54/` trên `jbod_cto_test_uut0_S1H54-62001_1VAD59B008_20261204-092528` (thư mục `--sn 1VAD59B008`, auto-SN và file `.zip`): cả 3 đầu ra giống hệt byte-for-byte (`S1H54-62001_1VAD59B008/1VAD59B008.txt`, **181 dòng / 13,118 B**, `SHA256[:12] = 8910f0357e41`); `--cycle-time` hiển thị `Product_Family=Chas S1H54`, `Part_Number=S1H54-62001`, `Cycle_Time_Short=21m 01s`.
  - Hồi quy trên raw thực tế khớp 100%: `0R4C4` (`PMV1104546G0016`, `7883 B`, `697f72967408` MATCH), `S1H41-62001` (`FW_1VAD4ZB004.txt`: `84337acd4f62`, `FW_RAW_1VAD4ZB004.md`: `818b41830082`), `G1JNY` (`SGFVN2646836208`, `9262 B`, `634ad2dfbcd7` MATCH), `CLI --help` = `db1c42dd9943`. `reports/S1H54-62001_1VAD59B008`, `config.json` và `dist/` được giữ nguyên.
- **Phạm vi chưa xác minh**:
  - Live SSH/WinRM bridge, UI tương tác Windows, và đóng gói `build.bat` / `dist/` chưa chạy trong đợt này; chỉ mới có 1 bộ raw log `1VAD59B008` thực địa (`S1H54A` / `ACVD38W024` kiểm chứng qua PDF đối chiếu và fixture tổng hợp).

## 2026-12-17 — Mở rộng hỗ trợ `S1H55-62001` (`S1H55A` / `Chas S1H55`, cùng format `S1H54-62001`)

- **Thay đổi triển khai**:
  - Mở rộng [module/extract_s1h54.py](../module/extract_s1h54.py) với `S1H55_PART_NUMBER`, `S1H55_ALIASES`, `S1H55_UNIT_TYPE`, `detect_s1h54_family_pn()`, `check_is_s1h55()`, `extract_s1h55_logs()` và tham số `part_number` để giữ 100% logic/format 181 dòng (12 khối FW + VPD) dùng chung cho cả `S1H54-62001` và `S1H55-62001`.
  - Đấu nối `Chas S1H55` vào [module/extraction_workflows.py](../module/extraction_workflows.py) (ưu tiên trước `PSU`, tự động gán `S1H55-62001_<SN>/<SN>.txt`), [module/reporting.py](../module/reporting.py), [module/cli_ui.py](../module/cli_ui.py) và [extract_mfg_logs.py](../extract_mfg_logs.py).
  - Cập nhật [tests/test_s1h54_reports.py](../tests/test_s1h54_reports.py) (bổ sung test nhận diện `S1H55-62001`/`S1H55A`, PCD fallback, folder/ZIP parity, batch CSV và fail-before-write) cùng [USERGUIDE.md](../USERGUIDE.md), [docs/AI_CONTEXT.md](AI_CONTEXT.md), [module/README.md](../module/README.md), [tests/README.md](../tests/README.md) và [SKILL.md](../.agents/skills/io-log-extractor/SKILL.md).
- **Xác minh đã chạy**:
  - `python -B -m unittest discover -s tests`: **110/110 OK**.
  - Raw thực địa `jbod_cto_test_uut0_S1H55-62001_1VAD59B00M_20261204-101318` (thư mục `--sn 1VAD59B00M`, auto-SN và `.zip` vào `verify_20261217_s1h55/`): cả 3 đầu ra giống hệt nhau tại `S1H55-62001_1VAD59B00M/1VAD59B00M.txt` (**181 dòng / 13,118 B**, `SHA256[:12] = d2896899756a`), `--cycle-time` trả về `Chas S1H55`, `S1H55-62001`, `21m 29s` (`1289s`), `PASS`.
  - Hồi quy khớp 100%: `S1H54-62001` (`1VAD59B008`: `13,118 B`, `8910f0357e41`), `0R4C4` PSU (`PMV1104546G0016`: `7,883 B`, `697f72967408` MATCH), `CLI --help` = `db1c42dd9943`.
- **Phạm vi chưa xác minh**:
  - Chưa chạy live SSH/WinRM bridge, Windows UI tương tác và đóng gói ZIP qua `build.bat` / `dist/`.

  - Chạy CLI thực tế vào `verify_20261216_naming/` qua 22 đơn vị & `--batch-dir`:
    - Đối soát `--verify-sample` 100% SHA-256 Byte-for-Byte (gồm alias mẫu cũ) cho `G1JNY` (`G1JNY_SGFVN2646836208/SGFVN2646836208.txt`: `9262 B`, `634ad2dfbcd7`), `NP0W0` (`NP0W0_SGFVN2632836201/SGFVN2632836201.txt`: `8644 B`, `af084bd11f22`), `J2PTD` (`J2PTD_SGFVN26318361A6/SGFVN26318361A6.txt`: `8644 B`, `24f991dc772f`), `11JVX` (`11JVX_FTV0998648G00AH/FTV0998648G00AH.txt`: `1693 B`, `8d1e6169f099`), `6GHWJ` (`6GHWJ_SAFVN26468368F9/SAFVN26468368F9.txt`: `8861 B`, `24a3ca0deeb5`), `XR0PC` (`XR0PC_SAFVN26478368EC/SAFVN26478368EC.txt`: `9340 B`, `5b55ab75317f`), `7PNTN` (`7PNTN_SGFVN26428364DE`, 2/2 MATCH: `ff2229b3167a`, `6a8ac7846f27`), `TD214` (`TD214_SAFVN262883610F`, 2/2 MATCH: `1bd6cde5b8bb`, `4027c7592131`), `0R4C4` (`0R4C4_PMV1104546G0016/PMV1104546G0016.txt`: `7883 B`, `697f72967408`) và Juno 4U (`J024X1-995_FVBTL0000E`, 6/6 MATCH với `reports/FVBTL0000E`).
    - Xác minh đầu ra `<PN>_<SN>` và tên file Type-A cho `TYNP0`, `RPC73`, `9D57G`, `F8JVR`, `W47DG` (`VPD` match `7ee402c43106`), `S1H41`–`S1H48`, `S3T80`, `P61070`, và `--batch-dir` sinh `Cycle_Time_Summary.csv` (`999 B`).
- **Phạm vi chưa xác minh**:
  - Kết nối SSH/WinRM live tới trạm test thực, hộp thoại Windows tương tác và đóng gói ZIP phát hành qua `build.bat` / `dist/` chưa được chạy trong đợt này; các biến thể alias `WTK5R` và `W7DDK` mới kiểm chứng bằng fixture tổng hợp do chưa có raw log thực địa riêng.

## Release v1.8.7 — 2026-12-18

- **Phát hành v1.8.7 bổ sung HPE MSA 2U Drive Enclosure (`S1H54-62001` & `S1H55-62001`)**: Tích hợp [module/extract_s1h54.py](../module/extract_s1h54.py) và đấu nối ưu tiên trước `is_psu` / `is_chassis_2u` trên [module/extraction_workflows.py](../module/extraction_workflows.py), [module/reporting.py](../module/reporting.py), [module/cli_ui.py](../module/cli_ui.py) và [extract_mfg_logs.py](../extract_mfg_logs.py).
- **Bộ Kiểm Thử Toàn Diện**: 110 unit tests đạt 100% pass (bổ sung [tests/test_s1h54_reports.py](../tests/test_s1h54_reports.py) với 6 tests), bytecode compileall sạch, CLI help smoke test pass.
- **Đóng gói Phát hành**: Đóng gói `dist/JA_MFG_Log_Extractor_v1.8.7_Windows_x64.zip`, cập nhật `dist/version.json` và `dist/SHA256SUMS.txt`. Post-package smoke test trong staging độc lập vượt qua hoàn toàn.
- **Tài liệu & Đồng bộ**: Đồng bộ `v1.8.7` trên `extract_mfg_logs.py`, `module/config.py`, `Chay_Tool_Log.bat`, `build.bat`, `ABOUT.txt`, `README.md`, `USERGUIDE.md`, `CHANGELOG.md`, `RELEASE_NOTES.md`. Dữ liệu cấu hình và `docs/PLAN_BRIDGE_EOCD_CONSOLIDATION_v190.md` được bảo toàn.

## 2026-12-18 — Hỗ trợ HPE MSA 2070 32G FC Controller / IOM (`P71558-001`)

- **Thay đổi triển khai**:
  - Tạo [module/extract_p71558.py](../module/extract_p71558.py) (`check_is_p71558()`, `detect_p71558_controller()`, `prepare_p71558_data()`, `render_p71558_cli_report()`, `render_p71558_raw_report()`, `extract_p71558_logs()`): trích xuất đủ **7 lệnh MSA CLI** theo Section 5 FAIR trang 4–16 giống layout `S3T80-62001` (`show firmware-bundles`, `show system`, `show license`, `show fru detail`, `show fru secrets detail`, `show configuration` giữ đầy đủ cả Controller A & B + 24 SFF slots + 32Gb FC ports, và `show certificates` A & B từ bước `test_restore_defaults_factory_remove_certs`), đồng thời xác thực chéo `target_sn` theo Controller `RAID_IOM` (`UPPER IOM SLOT` / `LOWER IOM SLOT` trong `show frus detail` & `show configuration` + `redundancy`) và giữ nguyên fixture chassis midplane `J2PTD`.
  - Đấu nối `IO P71558` vào [module/extraction_workflows.py](../module/extraction_workflows.py) (loại trừ xung đột với các detector chassis/PSU/RPC73, hỗ trợ `detect_sns_from_folder()` tách cả 2 SN controller, nhánh `elif is_p71558:` và fallback batch), [module/reporting.py](../module/reporting.py) (`"IO P71558": 2`), [module/cli_ui.py](../module/cli_ui.py) và [extract_mfg_logs.py](../extract_mfg_logs.py).
  - Bổ sung 5 unit test trong [tests/test_p71558_reports.py](../tests/test_p71558_reports.py) và cập nhật [USERGUIDE.md](../USERGUIDE.md), [docs/AI_CONTEXT.md](AI_CONTEXT.md), [module/README.md](../module/README.md), [tests/README.md](../tests/README.md) và [SKILL.md](../.agents/skills/io-log-extractor/SKILL.md).
- **Xác minh đã chạy**:
  - `python -B -m unittest discover -s tests`: **115/115 OK** (gồm 5 tests mới trong `tests/test_p71558_reports.py`); `compileall` và `git diff --check` đều sạch; `CLI --help` giữ nguyên `SHA256[:12] = db1c42dd9943`.
  - Chạy CLI thực tế vào `verify_20261218_p71558/` trên `rbod_fin2_test_uut0_P71558-001_1VAD4YB02J_1VAD4YB02S_20261001-104119` (và file `.zip`):
    - `--target-sn 1VAD4YB02S` (`ctrlb`, thư mục & `.zip`): sinh `P71558-001_1VAD4YB02S/FW_1VAD4YB02S.txt` (**576 dòng / 21,209 B**, 575 CRLF, không newline cuối file, `SHA256[:12] = 1434605f4a4d`) và `FW_RAW_1VAD4YB02S.md` (**2,849 dòng / 80,899 B**, `SHA256[:12] = 86a5c18019a7`), khớp 100% giữa folder và `.zip`.
    - `--target-sn 1VAD4YB02J` (`ctrla`) và auto-SN: sinh `P71558-001_1VAD4YB02J/FW_1VAD4YB02J.txt` (cùng `SHA256[:12] = 1434605f4a4d`) và `FW_RAW_1VAD4YB02J.md` (**2,849 dòng / 80,899 B**, `SHA256[:12] = 1dc1120e35a3`).
    - `--cycle-time` xuất `Cycle_Time_Summary.csv`: `Product_Family = IO P71558`, `Part_Number = P71558-001`, `Station_ID = vnmctp116197`, `Cycle_Time_Short = 2h 12m 32s` (`7952s`), `Total_Steps = 64` (`56` Pass, `0` Fail, `8` Skip), `PASS`.
  - Hồi quy trên raw thực tế khớp 100%: `P61070-001` (`1VAD4YB007`: `FW_1VAD4YB007.txt` `9,783 B` `ddb93518ab88`, `FW_RAW_1VAD4YB007.md` `26,018 B` `363a7dcb7c52`), `S3T80-62001` (`1VAD4ZB02Z`: `FW_1VAD4ZB02Z.txt` `21,076 B` `39645f3473fd`, `FW_RAW_1VAD4ZB02Z.md` `80,724 B` `dd24f8525954`), `S1H55-62001` (`1VAD59B00M`: `13,118 B` `d2896899756a`).
- **Phạm vi chưa xác minh**:
  - Chưa chạy live SSH/WinRM bridge, giao diện hộp thoại Windows UI tương tác và đóng gói `build.bat` / `dist/`.

## 2026-12-18 — Nâng cấp `P61070-001` lên định dạng 7 lệnh FAIR PDF (trang 4–12)

- **Thay đổi triển khai**:
  - Cập nhật [module/extract_p61070.py](../module/extract_p61070.py) từ bản 5 lệnh lọc 1 controller sang **đủ 7 lệnh MSA CLI theo FAIR Rev J trang 4–12** (`show firmware-bundles`, `show system`, `show license`, `show frus detail`, `show frus secrets`, `show configuration` giữ đầy đủ Controller A & B + Midplane + PSU + 12/24 Drive Slots + Ports 16Gb A/B, và `show certificates` A & B sau reset cuối cùng dùng `_parse_last_xml_command_safe`), bổ sung `prepare_p61070_data()`, cập nhật `render_p61070_cli_report()` / `render_p61070_raw_report()` / `extract_p61070_logs()` với import cục bộ trong hàm (không circular import) và giữ nguyên toàn bộ helper dùng chung của các module anh em (`S1H41`–`S1H48`, `S3T80`, `P71558`).
  - Gia cố guard `not is_p61070` trong [module/extraction_workflows.py](../module/extraction_workflows.py) trước các detector chassis/IOM và cập nhật nhãn hiển thị `IO P61070 (MSA 2070 16G FC)`.
  - Cập nhật toàn bộ 6 unit tests trong [tests/test_p61070_reports.py](../tests/test_p61070_reports.py) cùng [USERGUIDE.md](../USERGUIDE.md), [docs/AI_CONTEXT.md](AI_CONTEXT.md), [module/README.md](../module/README.md), [tests/README.md](../tests/README.md) và [SKILL.md](../.agents/skills/io-log-extractor/SKILL.md).
- **Xác minh đã chạy**:
  - Kiểm tra thứ tự import độc lập (`module.extract_p61070`, `module.extract_s1h41`, `module.extract_s3t80`, `module.extract_p71558`, `extract_mfg_logs`): `IMPORT ORDERS OK`.
  - `python -B -m unittest discover -s tests`: **114/114 OK**; `compileall` và `git diff --check` đều sạch; `CLI --help` giữ nguyên `SHA256[:12] = db1c42dd9943`.
  - Chạy CLI thực tế vào `verify_20261218_p61070/` trên `rbod_fin2_test_uut0_P61070-001_1VAD4YB005_1VAD4YB00T_20260929-074944` (và file `.zip`):
    - `--target-sn 1VAD4YB005` (`ctrla`, thư mục, `.zip`, auto-SN): sinh `P61070-001_1VAD4YB005/FW_1VAD4YB005.txt` (**576 dòng / 21,012 B**, 575 CRLF, không newline cuối file, `SHA256[:12] = 80bf8631549a`) và `FW_RAW_1VAD4YB005.md` (**2,849 dòng / 80,672 B**, `SHA256[:12] = 538b59aab487`), khớp 100% giữa folder / `.zip` / auto-SN.
    - `--target-sn 1VAD4YB00T` (`ctrlb`): sinh `P61070-001_1VAD4YB00T/FW_1VAD4YB00T.txt` (`SHA256[:12] = 80bf8631549a`) và `FW_RAW_1VAD4YB00T.md` (**2,849 dòng / 80,672 B**, `SHA256[:12] = 6e5ead23dab2`).
    - `--cycle-time` xuất `Cycle_Time_Summary.csv`: `Product_Family = IO P61070`, `Part_Number = P61070-001`, `Station_ID = vnmctp116199`, `Cycle_Time_Short = 2h 09m 36s` (`7776s`), `Total_Steps = 64` (`56` Pass, `0` Fail, `8` Skip), `PASS`.
    - Gói `P61070-001` cũ (`1VAD4YB007`, `ctrlb`): xuất `FW_1VAD4YB007.txt` (**576 dòng / 21,056 B**, `SHA256[:12] = 7f78b83a613d`) và `FW_RAW_1VAD4YB007.md` (**2,849 dòng / 80,719 B**, `SHA256[:12] = 1c76e40ad916`).
  - Hồi quy thực tế khớp 100%: `P71558-001` (`1VAD4YB02S`: `1434605f4a4d` / `86a5c18019a7`), `S3T80-62001` (`1VAD4ZB02Z`: `39645f3473fd` / `dd24f8525954`), `S1H55-62001` (`1VAD59B00M`: `d2896899756a`).
- **Phạm vi chưa xác minh**:
  - Chưa chạy live SSH/WinRM bridge, giao diện hộp thoại Windows UI tương tác và đóng gói `build.bat` / `dist/`.

## 2026-12-18 — Hỗ trợ HPE MSA 2070 iSCSI Controller / IOM (`P61071-001`)

- **Phạm vi thay đổi**:
  - Thêm `module/extract_p61071.py` hỗ trợ HPE MSA 2070 iSCSI Controller / IOM (`P61071-001`, `unit_type = "IO P61071"`), trích xuất 7 lệnh CLI chuẩn FAIR Rev J (pages 4–13) không gồm `# show advanced-settings`, tái sử dụng `_render_ports_iscsi_s1h44`, giữ nguyên 2 Controller A/B, Midplane, PSU 1/2, 12/24 Drive Slots, 8 cổng 10/25GbE iSCSI (`Port Details` 11 trường) và `show certificates` cho cả Controller A/B, kiểm tra SN qua `RAID_IOM` FRU (`UPPER IOM SLOT` / `LOWER IOM SLOT`) và `redundancy`.
  - Nối vào `module/extraction_workflows.py`, `module/reporting.py`, `module/cli_ui.py`, `extract_mfg_logs.py`; bổ sung 5 unit test trong `tests/test_p61071_reports.py`; cập nhật `USERGUIDE.md`, `docs/AI_CONTEXT.md`, `module/README.md`, `tests/README.md`, `.agents/skills/io-log-extractor/SKILL.md`.
- **Kết quả xác minh đã chạy**:
  - Unit tests: `python -B -m unittest discover -s tests` → `119/119 OK`.
  - CLI `--help` hash: `HELP_SHA256 = db1c42dd9943`.
  - Trích xuất raw thật & `.zip` (`rbod_fin2_test_uut0_P61071-001_1VAD4YB00W_1VAD4YB00Y_20260930-133654`, lưu tại `verify_20261218_p61071/`):
    - `1VAD4YB00Y` (raw & `.zip` khớp byte): `P61071-001_1VAD4YB00Y/FW_1VAD4YB00Y.txt` (`680` dòng / `21,744` B, SHA256 `02ad7937e2e4`), `FW_RAW_1VAD4YB00Y.md` (`3,065` dòng / `89,618` B, SHA256 `1ae719280e0f`).
    - `1VAD4YB00W` (`--target-sn 1VAD4YB00W` & auto-detect): `FW_1VAD4YB00W.txt` (`02ad7937e2e4`), `FW_RAW_1VAD4YB00W.md` (`3,065` dòng / `89,618` B, `71936dfc20d2`).
    - Cycle time (`--cycle-time`): `2h 07m 34s` (`7654s`, `64` bước: `56` PASS, `0` FAIL, `8` SKIP, `PASS`).
    - Hồi quy thực tế khớp 100%: `P61070-001` (`1VAD4YB005`: `80bf8631549a` / `538b59aab487`), `P71558-001` (`1VAD4YB02S`: `1434605f4a4d` / `86a5c18019a7`), `S3T80-62001` (`1VAD4ZB02Z`: `39645f3473fd` / `dd24f8525954`), `S1H55-62001` (`1VAD59B00M`: `d2896899756a`).
- **Phạm vi chưa xác minh**:
  - Chưa chạy live SSH/WinRM bridge, giao diện hộp thoại Windows UI tương tác và đóng gói `build.bat` / `dist/`.

## 2026-12-18 — Hỗ trợ HPE MSA 2070 SAS Controller / IOM (`P61073-001`)

- **Phạm vi thay đổi**:
  - Thêm `module/extract_p61073.py` hỗ trợ HPE MSA 2070 SAS Controller / IOM (`P61073-001`, `unit_type = "IO P61073"`), trích xuất 7 lệnh CLI chuẩn FAIR Rev J (pages 4–12) không gồm `# show advanced-settings`, tái sử dụng `_render_ports_sas_s1h48` (`Topo(C)`, `Lanes Expected`, `Active Lanes`, `Disabled Lanes`), giữ nguyên 2 Controller A/B, Midplane (`J2PTD` / `CN0J2PTDSGW005BP0006A00`), PSU 1/2 (`DYJW5`), 12/24 Drive Slots, 8 cổng 12Gb SAS và `show certificates` cho cả Controller A/B, kiểm tra SN qua `RAID_IOM` FRU (`UPPER IOM SLOT` / `LOWER IOM SLOT`) và `redundancy`.
  - Nối vào `module/extraction_workflows.py`, `module/reporting.py`, `module/cli_ui.py`, `extract_mfg_logs.py`; bổ sung 5 unit test trong `tests/test_p61073_reports.py`; cập nhật `USERGUIDE.md`, `docs/AI_CONTEXT.md`, `module/README.md`, `tests/README.md`, `.agents/skills/io-log-extractor/SKILL.md`.
- **Kết quả xác minh đã chạy**:
  - Unit tests: `python -B -m unittest discover -s tests` → `124/124 OK`.
  - CLI `--help` hash: `HELP_SHA256 = db1c42dd9943`.
  - Trích xuất raw thật & `.zip` (`rbod_fin2_test_uut0_P61073-001_1VAD4YB02B_1VAD4YB01W_20260929-150312`, lưu tại `verify_20261218_p61073/`):
    - `1VAD4YB02B` (raw, auto-detect & `.zip` khớp byte 100%, `--verify-sample` PASS): `P61073-001_1VAD4YB02B/FW_1VAD4YB02B.txt` (`576` dòng / `20,683` B, SHA256 `e383f9bdc9db`), `FW_RAW_1VAD4YB02B.md` (`2,705` dòng / `75,130` B, SHA256 `f877849ae5bb`).
    - `1VAD4YB01W` (`--target-sn 1VAD4YB01W`): `FW_1VAD4YB01W.txt` (`576` dòng / `20,683` B, `e383f9bdc9db`), `FW_RAW_1VAD4YB01W.md` (`2,705` dòng / `75,130` B, `58966c2c9c4f`).
    - Cycle time (`--cycle-time`): `2h 12m 16s` (`7936s`, `64` bước: `56` PASS, `0` FAIL, `8` SKIP, `PASS`, `Product_Family='IO P61073'`, `Part_Number='P61073-001'`).
    - Hồi quy thực tế khớp 100%: `P61071-001` (`1VAD4YB00Y`: `02ad7937e2e4` / `1ae719280e0f`), `P61070-001` (`1VAD4YB005`: `80bf8631549a` / `538b59aab487`), `P71558-001` (`1VAD4YB02S`: `1434605f4a4d` / `86a5c18019a7`), `S3T80-62001` (`1VAD4ZB02Z`: `39645f3473fd` / `dd24f8525954`).
- **Phạm vi chưa xác minh**:
  - Chưa chạy live SSH/WinRM bridge, giao diện hộp thoại Windows UI tương tác và đóng gói `build.bat` / `dist/`.

## 2026-12-19 — Gói A: Lọc mặc định `rbod_fin2`/`jbod_cto` + `PASS` + mới nhất, đọc trạng thái `.zip` từ xa & `--download-only`

- **Phạm vi thay đổi**:
  - Cấu hình `log_filter` trong `module/local_config.py`, `module/config.py` và `config_sample.json` (bảo toàn nguyên vẹn `config.json` cục bộ; cấu hình cũ thiếu `log_filter` tự kế thừa mặc định `default_stages=["rbod_fin2", "jbod_cto"]`, `default_status="PASS"`, `auto_pick_latest=True`, `fallback_if_no_match=True`).
  - `module/log_finder.py`: bổ sung `detect_log_stage()`, property `RemoteLogEntry.stage` (giữ nguyên positional constructor), `normalize_stage_filter()`, `normalize_status_filter()`, `entry_matches_stages()`, `FilteredLogResult`, `apply_smart_log_filter()` (fallback 2 tầng an toàn: tầng 1 giữ `PASS` nới công đoạn cho PSU/`chassis_generic`/`rbod_bft`; tầng 2 chỉ mở khi `allow_status_fallback=True` ở chế độ tương tác/`--list-only`), mở rộng `filter_entries()` tương thích ngược, và thêm `inspect_zip_test_result()`.
  - `module/remote_fetcher.py`: mở rộng `_build_linux_find_command()` (`unzip -p` + fallback `python3`/`python`) và `_build_windows_find_command()` (`System.IO.Compression.ZipFile` read-only, đọc chunk cuộn 64 KB) để nhận diện `PASS`/`FAIL`/`RUN` trực tiếp bên trong file `.zip` mà không tải cả archive.
  - `module/extraction_workflows.py`, `extract_mfg_logs.py`, `module/cli_ui.py`: bổ sung cờ `--stage`, `--status`, `--all-logs`, `--download-only`; mặc định `--diagnose` nới `--status` sang `all`; chế độ tương tác hỗ trợ gõ `S` để hiện lại toàn bộ gói bị ẩn; `--download-only` tải full archive (`selective=False`) vào `downloads/<IP>/` (hoặc `--output-dir`); batch CSV chuyển tiếp đầy đủ các cờ lọc; `non-interactive` từ chối tự tải log `FAIL` và xuất `retry_failed.csv`.
  - Cập nhật `USERGUIDE.md`, `docs/AI_CONTEXT.md`, `module/README.md` và thêm 10 unit test trong `tests/test_remote_log_filter.py`.
- **Kết quả xác minh đã chạy**:
  - `python -B -m py_compile ...` → PASS (`165ms`).
  - `python -B -m unittest tests.test_remote_log_filter -v` → `10/10 OK` (gồm chạy thật PowerShell `_build_windows_find_command()` trên `.zip` PASS/FAIL/RUN và thư mục PASS cục bộ).
  - `python -B -m unittest discover -s tests` → `134/134 OK` (`124` cũ + `10` mới).
  - `python -B extract_mfg_logs.py --help` → exit 0, hiển thị đầy đủ `--stage`, `--status`, `--all-logs`, `--download-only`.
- **Phạm vi chưa xác minh**:
  - Chưa chạy live SSH/WinRM bridge tới trạm test thật, chưa kiểm tra Linux shell command trên host Linux thật và chưa đóng gói lại `build.bat` / `dist/`.

## 2026-12-19 — Gói B & Gói C: Cột `Công đoạn`, dedup `--batch-dir`, Selective Fast Fetch theo công đoạn & Quét đa trạm (`--fleet-scan`)

- **Gói B (đã xác minh xanh trước khi làm Gói C)**:
  - `module/log_finder.py`: nâng bảng hiển thị lên 6 cột có cột `Công đoạn` (`format_stage_label()`, `_stage_color()`, giữ thẳng hàng & wrap màn hình hẹp 20–140 cột); thêm `inspect_local_log_test_result()`, `get_local_log_timestamp()`, `select_best_local_batch_items()`.
  - `extract_mfg_logs.py`: `scan_parent_folder_for_logs()` mặc định khử trùng theo SN và ưu tiên `PASS` mới nhất của `rbod_fin2`/`jbod_cto` (giữ nguyên toàn bộ SN trong gói đa SN và fixture không metadata `-`; `--cycle-time` mặc định giữ toàn bộ run trừ khi truyền `--stage`/`--status`).
  - `module/remote_fetcher.py` & `module/extraction_workflows.py`: thêm `SELECTIVE_STAGE_STEP_KEYWORDS`, `get_selective_step_keywords()`, `should_keep_selective_relpath()`; tối ưu Selective Fast Fetch riêng cho `rbod_fin2` và `jbod_cto` (tự động tắt khi bật `--diagnose`, fallback giữ tất cả step nếu bố cục lạ).
- **Gói C**:
  - `module/config.py` & `module/bridge.py` & `module/remote_fetcher.py`: bổ sung `BridgeSessionPool` thread-safe (tối đa `4` kênh/kết nối SSH, hỗ trợ `bridge_pool` tùy chọn trên `SshLogService`).
  - `module/fleet_scanner.py`: quét đa trạm 2 pha (`resolve_fleet_target_ips()`, `scan_fleet_for_sns()`, `is_transient_bridge_error()` quét bù tuần tự lỗi kênh thoáng qua, `format_fleet_hits_table_colored()` 6 cột có cột `Trạm`, `apply_smart_fleet_filter()` dùng chung quy tắc Gói A, `process_fleet_extraction()` hỗ trợ trích báo cáo, `--download-only`, `--list-only` và phím `S`).
  - `extract_mfg_logs.py` & `module/cli_ui.py`: thêm cờ `--fleet-scan [SCOPE]`, `--scan-timeout` và menu `[8]`.
- **Kết quả xác minh đã chạy**:
  - `python -B -m py_compile ...` → PASS (`199ms`).
  - **Gate B**: `tests.test_package_b_features` (`5/5 OK`, gồm nén selective thật qua PowerShell Windows) + 134 test cũ (`139/139 OK`).
  - **Gate C**: `tests.test_fleet_scanner` (`6/6 OK`) và toàn bộ bộ test (`145/145 OK`).
  - `python -B extract_mfg_logs.py --help` → exit 0, hiển thị đầy đủ `--stage`, `--status`, `--all-logs`, `--download-only`, `--fleet-scan`, `--scan-timeout`.
- **Phạm vi chưa xác minh**:
  - Chưa chạy live SSH/WinRM bridge đa trạm tới Line 1–3 thật, chưa chạy Linux shell precompress trên host Linux thật và chưa đóng gói lại `build.bat` / `dist/`.

## 2026-12-19 — Đợt 0 & Đợt 1: Tối ưu điều hướng AI & Tái cấu trúc module phẳng sẵn sàng cho Web Backend

- **Đợt 0 (Baseline & AI Navigation)**:
  - Ghi nhận baseline trên commit `a16e845` (145/145 unit tests OK, `HELP_SHA256 = 8599cda83d968c362297f360c6117afc7e3f5b7e8ce018e7a2a2bbacf4e79085`).
  - Tạo [docs/FEATURE_MAP.md](FEATURE_MAP.md) (bảng định tuyến Read-First) và bổ sung pointer đọc trước trong [AGENTS.md](../AGENTS.md).
  - Chuẩn hóa đường dẫn tương đối trong [tests/README.md](../tests/README.md), cập nhật [docs/AI_CONTEXT.md](AI_CONTEXT.md) và [module/README.md](../module/README.md).
- **Đợt 1 (Tách module phẳng trong `module/`, giữ 100% tương thích `build.bat` & byte output)**:
  - **MSA 2070 (phá vòng import chéo 10 file)**: tạo `module/msa2070_common.py`, `module/msa2070_cli_render.py`, `module/msa2070_raw_render.py`; rút gọn `module/extract_p61070.py` (847 → ~250 LOC), `module/extract_s1h41.py` (1,043 → ~240 LOC), `module/extract_s3t80.py` (526 → ~215 LOC) và chuyển import của 7 module MSA còn lại (`P61071`, `P61073`, `P71558`, `S1H42`, `S1H44`, `S1H47`, `S1H48`).
  - **Dell 5U**: tách phần `F8JVR` sang `module/extract_chassis_5u_f8jvr.py` (438 LOC), rút gọn `module/extract_chassis_5u.py` (896 → 488 LOC) và re-export đầy đủ.
  - **Remote / Log Finder / Fleet**: tách `module/remote_commands.py`, `module/log_table_format.py`, `module/fleet_engine.py` (thêm callback `on_progress` và `cancel_event` sẵn sàng cho SSE Web); rút gọn `module/remote_fetcher.py` (952 → 593 LOC), `module/log_finder.py` (814 → 621 LOC), `module/fleet_scanner.py` (924 → 530 LOC) và thêm `execute_fleet_hits()` không chứa `input()`.
  - **Parser Registry & Workflows**: tạo `module/parser_registry.py` (`SUPPORTED_PN_CATALOG`, `infer_unit_type_from_context()`, `dispatch_single_unit()`), `module/remote_workflow.py` (`resolve_remote_filter_config()`, `search_remote_runs()`, `execute_remote_entries()`), `module/batch_workflow.py` (tích hợp callback `on_progress` & `cancel_event`); rút gọn `module/extraction_workflows.py` (1,484 → ~210 LOC) và `extract_mfg_logs.py` (951 → 693 LOC).
  - Thêm bộ unit test [tests/test_parser_registry.py](../tests/test_parser_registry.py) (5 tests kiểm catalog PN, thứ tự ưu tiên phân loại, filter config, resolve target SN và import độc lập 10 module MSA 2070).
- **Kết quả kiểm chứng**:
  - `python -B -m py_compile ...` → `PY_COMPILE_OK`.
  - `extract_mfg_logs.py --help` → `HELP_SHA256 = 8599cda83d968c362297f360c6117afc7e3f5b7e8ce018e7a2a2bbacf4e79085` (khớp 100% baseline).
  - `git diff --check` → `DIFF_CHECK_EXIT = 0`.
  - `project-ai-optimizer` audit: tăng từ **`85.38`** → **`95.7 / 100`** (`documentation`: `36.0 → 45.0`, `size_hints`: `19.38 → 20.7`). Chỉ còn duy nhất `module/cli_ui.py` (1,156 LOC) > 700 LOC (sẽ gỡ bỏ ở Đợt 4 sau khi xong Web UI).
  - Chưa chạy live SSH/WinRM bridge và chưa đóng gói lại `build.bat` / `dist/`.

## 2026-12-19 — Đợt 2 & Đợt 3: Python Web Backend (stdlib HTTP + SSE) & React/Vite Web Frontend

- **Đợt 2 (Zero-dependency Python Web Backend, giữ phẳng trong `module/`)**:
  - Chuyển `open_native_path_dialog()` sang `module/smart_actions.py` và bổ sung `compare_with_golden_sample_structured()` trong `module/reporting.py` để Web UI hiển thị diff có cấu trúc (`+`/`-`/`@@`, SHA-256).
  - Thêm 5 module stdlib (0 dependency mới, chạy được trên cả Python hệ thống lẫn runtime nhúng): `module/web_jobs.py` (background jobs + SSE pub/sub + cancel), `module/web_handlers_system.py` (health, stations, catalog, masked `config.json` giữ mật khẩu cũ khi để trống, history, native dialog & clipboard chặn 403 ở `--lan`), `module/web_handlers_reports.py` (tree/read `reports/` có chặn path traversal & giới hạn 5 MB, Explorer chặn 403 ở `--lan`, Golden Sample Diff), `module/web_handlers_work.py` (local, batch, cycle-time, remote search/extract, fleet scan/extract qua SSE), `module/web_server.py` (`ThreadingHTTPServer` + SSE + static SPA server cho `web/dist/`).
  - Gắn cờ `--web`, `--port`, `--lan`, `--no-browser` vào `extract_mfg_logs.py` (hiện `707` dòng; sẽ thu gọn ở Đợt 4 khi gỡ `module/cli_ui.py`).
  - Thêm [tests/test_web_api.py](../tests/test_web_api.py) (7 integration tests).
- **Đợt 3 (Web Frontend React 18 + Vite 5 + TypeScript trong `web/`)**:
  - Tạo giao diện tham khảo `JA_SYSATR_Upload` với theme Light/Dark, chế độ hiệu năng `data-perf="lite"`, đa ngôn ngữ `VI/EN/ZH`, `Ctrl+K` Command Palette, 0 thư viện UI nặng: `HeaderBar`, `StationMapGrid`, `RemoteTab`, `FleetTab`, `LocalBatchTab`, `ReportsTab`, `CycleTimeTab`, `SettingsModal` (sửa `config.json` ẩn mật khẩu, lịch sử đúng cấu trúc `recent_ips`/`recent_sns`, tra cứu PN Catalog), `CommandPaletteModal`, `Icons`.
  - Bổ sung `web/src/ui/README.md` và cập nhật `docs/FEATURE_MAP.md`, `docs/AI_CONTEXT.md`, `module/README.md`, `tests/README.md`.
- **Kết quả kiểm chứng đã chạy**:
  - `Set-Location web; npm run build` (`tsc --noEmit && vite build`) → PASS trong `366ms` (`dist/index.html` 0.42 KB, `dist/assets/*.css` 13.33 KB / gzip 3.38 KB, `dist/assets/*.js` 211.52 KB / gzip 62.46 KB).
  - `python -B -m py_compile extract_mfg_logs.py module/*.py` → `PY_COMPILE_OK`.
  - `python -B -m unittest discover -s tests` → **`Ran 157 tests in 31.587s — OK`** (`150` test cũ + `7` trong `tests/test_web_api.py`).
  - Live server smoke test (`python -B extract_mfg_logs.py --web --no-browser --port 8791`) → `SMOKE_TEST_OK` (`/` + bundle JS/CSS + 6 API `/api/health`, `/api/system/stations`, `/api/system/catalog`, `/api/system/config`, `/api/system/history`, `/api/reports` đều HTTP 200; xác nhận mật khẩu bị che rỗng và `history` đúng dạng dict).
- **Phạm vi chưa xác minh**:
  - Chưa chạy kiểm tra trực quan trên trình duyệt thực tế (desktop browser UI/UX), chưa chạy live SSH/WinRM bridge qua Web UI, chưa gỡ bỏ `module/cli_ui.py` và chưa đóng gói lại `build.bat` / `Chay_Tool_Log.bat` / `dist/` (dành cho Đợt 4).

## 2026-12-19 — Header 1 hàng co icon & bung hover + Tô màu Log kiểu VS Code + Sửa `Chay_Tool_Log.bat`

- **Header 1 hàng cố định & co icon dần (giống `JA_SYSATR_Upload`, 100% CSS thuần)**:
  - [HeaderBar.tsx](../web/src/ui/HeaderBar.tsx) & [chrome.css](../web/src/styles/chrome.css): tách nút pill **`LAN • <host:port>`** xuống dòng 2 trong `.brand-expand-label` (giảm `.brand-group` từ `431px` → `238px`), khóa `.top-header-inner` 1 hàng `flex-wrap: nowrap`, thêm 3 tầng co icon & bung mượt khi hover/focus (`<=1340px` co nhãn actions, `<=1120px` co brand + tab không active và ẩn `.nav-pill-indicator` nổi, `<=780px` co cả tab active).
- **Bộ tô màu cú pháp Log kiểu VS Code (`0` dependency, chỉ `+2.2 KB` gzip)**:
  - Thêm [web/src/utils/logHighlighter.ts](../web/src/utils/logHighlighter.ts) (an toàn React text, không dùng `dangerouslySetInnerHTML`): hỗ trợ Log/FW/VPD/Hex-dump (offset tím, byte hex cyan, làm mờ `ff`, ASCII vàng), Markdown/YAML, JSON, CSV và highlight từ khóa lọc kiểu `Ctrl+F`.
  - Cập nhật [tokens.css](../web/src/styles/tokens.css) (bộ biến màu VS Code Light+ / Dark+, cột số dòng `user-select: none` để copy không dính số dòng), [ReportsTab.tsx](../web/src/ui/ReportsTab.tsx) (nút `Color`/`Plain`, `Wrap`, bảo vệ file `>5,000` dòng bằng chunk `3,000` dòng + nút xem thêm/tất cả) và [translations.ts](../web/src/i18n/translations.ts).
- **Sửa [Chay_Tool_Log.bat](../Chay_Tool_Log.bat)**:
  - Sửa cấu trúc `if` (bỏ `else` lồng nhau gây rỗng `PY_EXE` trong `cmd.exe`), kiểm tra `Lib\http\server.py` trước khi chọn `dist\python_runtime`, thêm cờ `-B` và truyền `--web` mặc định khi chạy không tham số.
- **Kết quả kiểm chứng**:
  - `Set-Location web; npm run build` → PASS (`361ms`, CSS gzip `4.53 KB`, JS gzip `70.11 KB`).
  - `cmd /c Chay_Tool_Log.bat --help` → `EXIT=0`, in đủ help flags, không pause, không lỗi thiếu `http`.
  - `python -B -m unittest tests.test_web_api -v` → **`12/12 OK`**.
  - Kiểm chứng trực tiếp trên Chrome port `9222`:
    - `1920px`: `hdrH=57px`, `brandW=238px`, `navW=611px`, `actW=307px`, `sameRow=true`.
    - `1000px`: `hdrH=57px`, `brandW=34px`, `tabWidths=[131,33,33,33,33]`, `actW=180px`, `overflow=false`.
    - `720px`: `hdrH=57px`, `brandW=34px`, `tabWidths=[33,33,33,33,33]`, `actW=180px`, `overflow=false`.
    - Tab **Báo cáo & Diff** (`FW_1VAD4ZB004.txt`): `564` dòng số, `syn-cmd=45`, `syn-key=290`, `syn-num=14`, `syn-meta=16`, `syn-ok=41`, `syn-warn=50`; lọc `'OK'` còn `33` dòng (giữ số dòng gốc `5`), `34` span `.syn-match`.

## 2026-12-19 — Phân quyền Admin (`FT`/`123`) & Public LAN (`0.0.0.0:8765`) + Logo Web

- **Favicon & logo header**: copy `assets/logo.png` → `web/public/logo.png`, thêm `<link rel="icon">` / `apple-touch-icon` trong [web/index.html](../web/index.html) và hiển thị trên [HeaderBar.tsx](../web/src/ui/HeaderBar.tsx).
- **Cấu hình `web_admin` & Auth stdlib**:
  - Thêm mục `web_admin` (`username: "FT"`, `password: "123"`, `public_lan: true`, `port: 8765`) vào [module/local_config.py](../module/local_config.py), [module/config.py](../module/config.py), [config_sample.json](../config_sample.json).
  - Thêm [module/web_auth.py](../module/web_auth.py) (0 dependency): `hash_admin_password()`/`verify_admin_password()` (PBKDF2-HMAC-SHA256 120k vòng khi đổi mật khẩu, vẫn hỗ trợ giá trị mặc định/chỉnh tay), `AdminSessionManager` (session cookie `HttpOnly; SameSite=Lax`, TTL 12h, rate limit 10 lần sai/60s), `is_loopback_ip()`, `detect_lan_ipv4_addresses()`.
  - Cập nhật [module/web_handlers_system.py](../module/web_handlers_system.py) và [module/web_server.py](../module/web_server.py):
    - Thêm `GET /api/auth/me`, `POST /api/auth/login`, `POST /api/auth/logout`.
    - Chặn **`401`** trên `GET/PUT /api/system/config` khi chưa đăng nhập Admin; che rỗng cả `web_admin.password` (`has_password=true`).
    - Mặc định Public LAN (`0.0.0.0:8765`, thêm cờ `--local-only` nếu chỉ muốn bind `127.0.0.1`), tự áp dụng `lan_mode=true` (chặn `403` Explorer/Clipboard/Browse) cho mọi kết nối không phải loopback.
- **Giao diện Admin & LAN**:
  - [HeaderBar.tsx](../web/src/ui/HeaderBar.tsx): hiển thị badge **`LAN • 172.21.175.48:8765`** bấm để copy nhanh, hiển thị badge Admin + nút Đăng xuất khi đang đăng nhập.
  - [SettingsModal.tsx](../web/src/ui/SettingsModal.tsx): tab **History** và **PN Catalog** vẫn dùng trực tiếp; tab **Config** hiện form đăng nhập Admin khi chưa xác thực, sau khi đăng nhập mở thêm mục **Web Server & Admin Auth** (`username`, đổi mật khẩu, bật/tắt `public_lan`, copy LAN URL).
- **Kết quả kiểm chứng**:
  - `Set-Location web; npm run build` → PASS (`381ms`, JS gzip `67.91 KB`).
  - `python -B -m py_compile extract_mfg_logs.py module/*.py` → `PY_COMPILE_OK`.
  - `python -B -m unittest tests.test_web_api -v` → **`12/12 OK`** (trước khi cập nhật assert `public_lan=None` ở test entrypoint, toàn bộ `discover -s tests` đạt `166/167`).
  - Server nền `0.0.0.0:8765` (task-532): `127.0.0.1` xem `/api/health` (`public_lan=True, client_is_local=True, lan_mode=False`), `/api/system/config` chưa login → **`401`**; truy cập qua IP LAN `172.21.175.48:8765` → `client_is_local=False, lan_mode=True` và `POST /api/reports/open-explorer` → **`403`**.
  - Kiểm chứng trực tiếp trên tab Chrome port `9222`: badge `LAN • 172.21.175.48:8765`, form đăng nhập Admin, đăng nhập `FT`/`123` mở đủ cấu hình không lộ mật khẩu, đăng xuất khóa lại form.
- **Chưa kiểm chứng**: truy cập thực tế từ máy thứ 2 trong cùng dải LAN (tùy rule Windows Firewall inbound TCP `8765` trên máy host).

## 2026-12-19 — Nhiều hàng IP–SN (`+`/`-`) & Bộ phân tích danh sách/dải IP, SN trên Web UI

- **Bộ phân tích IP/SN (Backend)**:
  - [module/ip_utils.py](../module/ip_utils.py): thêm `expand_ip_list()` hỗ trợ đơn lẻ (`.188`, `188`, `116.188`, `116188`, full IPv4), danh sách (`188, 189, 190`), dải (`188 ~ 190`, `188 - 190`, `116.188..190`, tự đảo dải ngược, chặn khác `/24` và giới hạn `128` host/ô).
  - [module/fleet_engine.py](../module/fleet_engine.py): hỗ trợ thêm toán tử `~` và `..` trong `_expand_ip_range_token()` / `resolve_fleet_target_ips()`.
  - [module/log_finder.py](../module/log_finder.py): nâng cấp `parse_sn_list()` + `_expand_sn_range()` hỗ trợ `,`/`;`/xuống dòng/khoảng trắng và dải `~`/`..`/` - ` (giữ nguyên dấu `-` dính liền như `P61070-001`), tự mở rộng Decimal/Hex/Alpha/Base-36 và rút gọn vế phải (giới hạn `200` SN/dải).
- **Web Backend API đa trạm**:
  - [module/web_handlers_work.py](../module/web_handlers_work.py) & [module/web_server.py](../module/web_server.py): thêm `POST /api/remote/batch-search` (async SSE `202`, gộp host trùng để không mở SSH lặp, dùng `BridgeSessionPool` + `ThreadPoolExecutor`, 1 host lỗi không chặn host khác) và mở rộng `POST /api/remote/extract` hỗ trợ `host_selections[]` (giữ tương thích ngược đơn host).
- **Web Frontend**:
  - Thêm [web/src/utils/rangeParser.ts](../web/src/utils/rangeParser.ts) preview trực tiếp số lượng IP/SN và tô sáng trạm tức thì.
  - Cập nhật [RemoteTab.tsx](../web/src/ui/RemoteTab.tsx), [StationMapGrid.tsx](../web/src/ui/StationMapGrid.tsx), [App.tsx](../web/src/App.tsx), [Icons.tsx](../web/src/ui/Icons.tsx), [api.ts](../web/src/services/api.ts), [translations.ts](../web/src/i18n/translations.ts), [chrome.css](../web/src/styles/chrome.css): nút `+`/`-` thêm/xóa hàng IP–SN, active row viền xanh, tương tác bản đồ trạm (`Click` chọn, `Ctrl+Click` nối thêm `,`, `Shift+Click` tạo dải `~`), kết quả gom theo từng **Host** kèm chọn nhiều trạm trích xuất/tải raw 1 lượt.
- **Kết quả kiểm chứng**:
  - `Set-Location web; npm run build` → PASS trong `407ms` (JS gzip `65.96 KB`, CSS gzip `3.61 KB`).
  - `python -B -m py_compile extract_mfg_logs.py module/*.py` → `PY_COMPILE_OK`.
  - `python -B -m unittest tests.test_range_parsing tests.test_web_api -v` → **`15/15 OK`** (lần chạy `discover -s tests` trước khi sửa tham số mock `_MultiHostFakeSsh.find_matching_entries` đạt `164/165`). Đã dọn `reports/Cycle_Time_Summary.csv` sinh bởi test tạm trước khi cô lập `output_dir`/`HISTORY_FILE`.
  - Khởi động lại server `127.0.0.1:8765` (daemon nền mới, `/api/remote/batch-search` trả `400` đúng validation) và kiểm chứng trực tiếp trên tab Chrome port `9222`: nút `+` tạo hàng `#2`, `188 ~ 190` → `3 IP: .188, .189, .190`, `1VAD4YB005 ~ 008` → `4 SN`, `174` → `.174` (active), `SAFVN26468368EA ~ EC` → `3 SN`, bản đồ trạm sáng đúng `.174` (active) và `.188, .189, .190` (other).
- **Chưa kiểm chứng**: live SSH/WinRM bridge thật trên các trạm `.188–.190` / `.174`.

## 2026-12-19 — Đợt 4: Gỡ `module/cli_ui.py`, Web UI mặc định + Headless CLI mỏng & Kiểm thử gói ZIP staging cô lập

- **Thu gọn kiến trúc**:
  - Chuyển `print_batch_summary_table()` sang [module/log_table_format.py](../module/log_table_format.py) và gỡ bỏ hoàn toàn `module/cli_ui.py` (`1,112` LOC).
  - Rút gọn [extract_mfg_logs.py](../extract_mfg_logs.py) từ `707` → **`316` LOC**: giữ nguyên toàn bộ cờ Headless CLI và 29 thuộc tính `app.*` phục vụ bộ test (gồm `safe_input` giải quyết động để giữ mock `patch.object(app, "safe_input")`); khi chạy không truyền cờ hành động CLI (hoặc truyền `--web`) sẽ mở thẳng giao diện Web.
- **Launcher & Packaging**:
  - Cập nhật [Chay_Tool_Log.bat](../Chay_Tool_Log.bat): Double-click mở Web UI mặc định (chỉ `pause` khi `EXIT_CODE != 0`); chạy cờ Headless CLI luôn thoát ngay không pause.
  - Cập nhật [build.bat](../build.bat) (KHÔNG chạy trên live checkout): kiểm tra sẵn `web\dist\index.html`, tự bổ sung 2 gói stdlib `http/` và `html/` (từ Python 3.13.13 hệ thống) nếu `python_runtime\Lib` thiếu, và copy `web\dist\*` vào gói phát hành.
- **Cập nhật tài liệu & audit**:
  - Gỡ tham chiếu `module/cli_ui.py` trong [docs/FEATURE_MAP.md](FEATURE_MAP.md), [docs/AI_CONTEXT.md](AI_CONTEXT.md), [module/README.md](../module/README.md).
  - Thêm `test_default_entrypoint_launches_web_mode` vào [tests/test_web_api.py](../tests/test_web_api.py).
  - `project-ai-optimizer` audit: tổng các pillar = **`96.13 / 100`** (`documentation: 45.0`, `size_hints: 21.13`, `test_discovery: 10`, `directory_guides: 10.0` [3/3], `map_paths: 10.0`), **`0`** file production > 700 LOC, không còn `STALE_MAP_PATH` cho `module/cli_ui.py`.
- **Phát hiện quan trọng trên runtime nhúng (`dist/python_runtime`)**:
  - `dist/python_runtime/Lib` (CPython 3.13.13 `01104ce`) thiếu 2 gói stdlib `http/` (`221 KB`) và `html/` (`105 KB`) cần cho `http.server`. `dist/` gốc **không bị chạm tới**; bản sửa đã được tích hợp vào `build.bat` và đã kiểm chứng trong staging cô lập.
- **Kiểm thử gói ZIP staging cô lập (`verify_20261219_dot4_web_pkg/`, đã dọn sạch sau khi chạy)**:
  - `candidate.zip`: `27,972,762` B (~`+69 KB` so với v1.8.8 `27,903,082` B).
  - `CHECK_A_EMBEDDED_HELP_OK` (`python_runtime\python.exe -B extract_mfg_logs.py --help`).
  - `CHECK_B_BAT_HELP_OK` (`Chay_Tool_Log.bat --help`, không treo pause).
  - `CHECK_C_EMBEDDED_DEFAULT_WEB_OK` (chế độ Web mặc định KHÔNG cần cờ `--web` trên runtime nhúng phục vụ `/`, `/assets/index-*.js/.css` và 6 API HTTP 200, che rỗng mật khẩu).
  - `CHECK_D` (`--generate-csv-template` exit 0, ghi đúng `mau_danh_sach_log.csv` tại `get_script_dir()` của bản bung).
- **Kết quả kiểm thử nguồn**:
  - `python -B -m py_compile extract_mfg_logs.py module/*.py` → `PY_COMPILE_OK`.
  - `python -B -m unittest tests.test_web_api -v` → `8/8 OK`; `python -B -m unittest discover -s tests` → `158/158 OK`.
- **Phạm vi chưa thực hiện / chờ phát hành**:
  - Chưa chạy `build.bat` trên `dist/` gốc để phát hành phiên bản mới; chưa kiểm thử live SSH/WinRM bridge đa trạm qua Web UI.

## Release v1.8.8 — 2026-12-19

- **Phát hành v1.8.8 hoàn thiện 4 Controller HPE MSA (`P61070`, `P61071`, `P61073`, `P71558`), Lọc Log Thông minh & Quét Đa Trạm (`--fleet-scan`)**:
  - Tích hợp [module/extract_p61071.py](../module/extract_p61071.py), [module/extract_p61073.py](../module/extract_p61073.py), [module/extract_p71558.py](../module/extract_p71558.py), [module/fleet_scanner.py](../module/fleet_scanner.py), nâng cấp [module/extract_p61070.py](../module/extract_p61070.py), [module/log_finder.py](../module/log_finder.py), [module/remote_fetcher.py](../module/remote_fetcher.py), [module/bridge.py](../module/bridge.py) (`BridgeSessionPool`) và [module/extraction_workflows.py](../module/extraction_workflows.py).
- **Bộ Kiểm Thử Toàn Diện**: 145 unit tests đạt 100% pass (bổ sung 35 tests mới), bytecode compileall sạch, CLI help smoke test pass.
- **Đóng gói Phát hành**: Đóng gói `dist/JA_MFG_Log_Extractor_v1.8.8_Windows_x64.zip`, cập nhật `dist/version.json` và `dist/SHA256SUMS.txt`. Post-package smoke test trong staging độc lập vượt qua hoàn toàn.
- **Tài liệu & Đồng bộ**: Đồng bộ `v1.8.8` trên `extract_mfg_logs.py`, `module/config.py`, `Chay_Tool_Log.bat`, `build.bat`, `ABOUT.txt`, `README.md`, `USERGUIDE.md`, `CHANGELOG.md`, `RELEASE_NOTES.md`. Dữ liệu cấu hình `config.json` và `docs/PLAN_BRIDGE_EOCD_CONSOLIDATION_v190.md` được bảo toàn.

## Release v1.9.0 — 2026-12-19

- **Phát hành v1.9.0 với Giao diện Web UI Mặc định (`web/`), Python Web Backend Stdlib (`module/web_*.py`) & Tái cấu trúc Module Phẳng**:
  - Đóng gói trọn bộ **Đợt 0–4**: tái cấu trúc module phẳng (phá vòng import chéo MSA 2070, tách `parser_registry`, `remote_workflow`, `batch_workflow`, `fleet_engine`, `remote_commands`, `log_table_format`, `extract_chassis_5u_f8jvr`), gỡ bỏ `module/cli_ui.py`, bổ sung Web Backend stdlib (SSE, Admin Auth `FT`/`123`, Public LAN `0.0.0.0:8765`), Web Frontend React 18 + Vite 5 + TypeScript, nhiều hàng IP–SN & bộ phân tích dải IP/SN.
- **Bộ Kiểm Thử Toàn Diện**: 158 unit tests đạt 100% pass, `npm run build` (`web/`) sạch, `compileall` sạch, CLI help smoke test pass.
- **Đóng gói Phát hành**: Đóng gói `dist/JA_MFG_Log_Extractor_v1.9.0_Windows_x64.zip` (tích hợp `web/dist/` và stdlib `http/` + `html/` cho `python_runtime`), cập nhật `dist/version.json` và `dist/SHA256SUMS.txt`. Post-package smoke test trong staging độc lập vượt qua hoàn toàn.
- **Tài liệu & Đồng bộ**: Đồng bộ `v1.9.0` trên `extract_mfg_logs.py`, `module/config.py`, `Chay_Tool_Log.bat`, `build.bat`, `ABOUT.txt`, `README.md`, `USERGUIDE.md`, `CHANGELOG.md`, `RELEASE_NOTES.md`. Dữ liệu cấu hình `config.json` và `docs/PLAN_BRIDGE_EOCD_CONSOLIDATION_v190.md` được bảo toàn.

## CloudMES Login & Auto-IP Integration — 2026-12-19

- **Backend stdlib (`module/ip_utils.py`, `module/mes_client.py`, `module/mes_browser.py`, `module/web_handlers_mes.py`, `module/web_handlers_work.py`, `module/web_server.py`)**:
  - `parse_testhost_to_ip()` ánh xạ hostname xưởng (`vnmctp116188` → `172.19.116.188`, `vnmctp188`, `fvnmbft11611`, `vnmctp11699`, IPv4, UNC path).
  - `MesSessionManager` (0 thư viện ngoài): đăng nhập `SSO` / `CLOUDMES` (+ Captcha) / `BROWSER`, lưu phiên tại `reports/.mes_session.json` (DPAPI Windows cho `saved_password`, tuyệt đối không lộ token/password qua API), tự động đăng nhập lại ngầm khi HTTP 401.
  - `resolve_sn_test_host()` ưu tiên **bản ghi PASS mới nhất** khớp stage mặc định (`jbod_cto` / `rbod_fin2`), sau đó PASS mới nhất mọi stage, rồi fallback mới nhất / `snProcess`.
  - `module/mes_browser.py`: mở Chrome/Edge hoặc bắt tab `vncmes.ces.myfiinet.com` sẵn có qua CDP + WebSocket RFC-6455 stdlib để lấy token.
  - Phân quyền LAN: mọi máy cùng LAN dùng chung phiên MES để `POST /api/mes/resolve` và tìm log trống IP; chỉ **Localhost hoặc Admin** mới được đăng nhập / đổi tài khoản / đăng xuất / browser-sync MES.
  - `POST /api/remote/batch-search` hỗ trợ hàng **trống IP**: chạy 2 pha SSE (`mes_resolve` → `search`), gom trùng host, trả kèm `mes_info` và `mes_errors`.
- **Headless CLI (`extract_mfg_logs.py`)**:
  - Bổ sung `--mes-auto` (và tự kích hoạt khi truyền `--sn` không kèm `--ip`/local flags) + `--mes-login-browser` (mở trình duyệt lấy & lưu token MES).
- **Web Frontend (`web/src/`)**:
  - Nút `MES` gọn trên `HeaderBar` (theo cơ chế co icon `.expand-btn`), modal `MesLoginModal.tsx`, hỗ trợ bỏ trống IP + nút **Tra IP MES** + badge `MES: <host> • <stage> • <result>` trong `RemoteTab.tsx`.
- **Verification**:
  - `py_compile` pass; `python -B -m unittest discover -s tests` → **175/175 OK** (bổ sung `tests/test_mes_client.py` + 3 test MES trong `tests/test_web_api.py`); `cd web && npm run build` pass (442ms); `extract_mfg_logs.py --help` xác nhận cờ mới.
  - Chưa chạy live CloudMES/SSH trên mạng xưởng thật trong phiên test tự động này (đã mock đầy đủ HTTP/CDP/SSH).

## CloudMES Review Fixes (P0 #1, P0 #2, P1 #4, P2 #5) — 2026-12-19

- **P0 #1 — Bảo mật file phiên & chặn đọc dotfile**:
  - [module/mes_client.py](../module/mes_client.py): Di chuyển file phiên mặc định ra ngoài `reports/` sang `%LOCALAPPDATA%\JA_MFG_Log_Extractor\mes_session.json` (tự động migrate & xóa file cũ `reports/.mes_session.json`), mã hóa DPAPI cho cả `token_enc` và `cookie_enc` (không còn plaintext `token`/`cookie` trên đĩa).
  - [module/web_handlers_reports.py](../module/web_handlers_reports.py): Chặn liệt kê và đọc (HTTP 403) mọi file/thư mục bắt đầu bằng `.` trong `/api/reports` & `/api/reports/read`.
- **P0 #2 — Bật xác thực TLS mặc định**:
  - `_default_ssl_context()` bật `CERT_REQUIRED` + `check_hostname=True` theo mặc định; hỗ trợ `JA_MES_CA_BUNDLE` cho CA nội bộ và chỉ tắt TLS khi opt-in `JA_MES_INSECURE_SSL=1`.
- **P1 #4 — Chuẩn hóa 1 mốc thời gian hiệu lực duy nhất**:
  - `_extract_effective_ts()` + `_record_sort_key()` đảm bảo bản ghi chiều chỉ có `testStartDate` luôn đứng trên bản ghi sáng có `testEndDate`. Bổ sung `matched_criteria` và `latest_other_note` trên backend, CLI (`extract_mfg_logs.py`), và badge/tooltip ở `RemoteTab.tsx`.
- **P2 #5 — Chống ghi đè thao tác đang nhập khi tra MES**:
  - [web/src/ui/RemoteTab.tsx](../web/src/ui/RemoteTab.tsx): Đổi `onChangeRows` sang `Dispatch<SetStateAction<RemoteTargetRow[]>>`, gọi `api.mesResolve` song song kèm `lookupSeqRef`, và merge theo functional updater — giữ nguyên mọi dòng user đã sửa/thêm/xóa trong lúc chờ MES.
- **Giữ nguyên Mục 3** theo thiết kế user đã chốt (máy LAN dùng chung phiên MES trên server để tra IP, chỉ Localhost/Admin mới login/logout/đổi tài khoản MES).
- **Verification**: `py_compile` pass; `python -B -m unittest discover -s tests` → **176/176 OK** (`37.315s`); `cd web && npm run build` pass (`420ms`).

## CTP Line Map v2.2.0 (82 Stations) & Per-Row Quick Paste SN — 2026-12-19

- **Sơ đồ 82 trạm (`module/ip_utils.py`, `module/fleet_engine.py`, `StationMapGrid.tsx`, `chrome.css`, `FleetTab.tsx`)**:
  - Cập nhật `STATION_LINES` theo chuẩn `ctp-line-map` v2.2.0: `Line 4 (Wait 20, .120–.101)` | `Line 3 (20/20, ★ .188)` | `Line 2 (16/22, chuyển .140/.139 từ Line 1)` | `Line 1 (16/18, .136–.121 + .138/.137)` + `JUNO (2/2, .161/.162 đặt dưới Line 4)`. Giữ nguyên trạng thái `dim` cho 8 ô inactive.
  - Bổ sung metadata `code`, `waiting`, `standalone`, `station_code`, `baseline` trong `get_station_lookup()`.
  - `resolve_fleet_target_ips()` mặc định `all` trả **54 trạm active** (`Line 1–3 + JUNO`), giữ tương thích ngược `line1-3` (52), `all60` (60), và bổ sung `line4` (20), `juno` (2), `line1-4` (80), `all82`/`all-stations` (82).
  - Bố cục `.station-lines-grid` chuyển sang **4 cột** với `JUNO` nằm ngay dưới `Line 4`, tooltip hiển thị `vnmctp<NNN> • 172.19.116.<NNN>`.
- **Nút dán nhanh SN tại từng hàng (`web/src/ui/RemoteTab.tsx`, `web/src/i18n/translations.ts`)**:
  - Thêm nút `📋` ngay trước `+` `-` (`[📋] [+] [-]`), hỗ trợ `Click` (thay thế) & `Ctrl+Click`/`Shift+Click` (nối thêm), chuẩn hóa danh sách SN copy từ Excel (gom dòng, khử trùng, giữ nguyên dải `~` và `-` nội bộ).
  - Đọc clipboard ưu tiên `navigator.clipboard.readText()`, fallback `api.clipboard()` ở local, và focus ô SN kèm hướng dẫn `Ctrl+V` nếu trình duyệt chặn qua HTTP LAN.
- **Verification**: `py_compile` pass; `python -B -m unittest discover -s tests` → **176/176 OK** (`37.086s`); `cd web && npm run build` pass (`424ms`).

## i18n Cleanup, Smooth Auto-Scroll to Results & Quick/Batch Report ZIP Download — 2026-12-19

- **Đa ngôn ngữ VI / EN / ZH ([web/src/i18n/translations.ts](../web/src/i18n/translations.ts))**:
  - Chuyển toàn bộ chuỗi tiếng Việt fix cứng trong `RemoteTab.tsx`, `FleetTab.tsx`, `LocalBatchTab.tsx`, `ReportsTab.tsx`, `MesLoginModal.tsx`, `SettingsModal.tsx`, `StationMapGrid.tsx` sang `t(lang, ...)` (quét regex tiếng Việt còn 0 chuỗi fix cứng).
- **Cuộn mượt giảm tốc xuống phần Kết quả ([web/src/utils/smoothScroll.ts](../web/src/utils/smoothScroll.ts), [chrome.css](../web/src/styles/chrome.css))**:
  - Ease-out quartic `720ms` (`1 - (1 - t)^4`) kèm viền sáng `.results-highlight`, tự hủy ngay khi người dùng cuộn/chạm/nhấn phím, tôn trọng `prefers-reduced-motion` và `data-perf="lite"`. Chỉ kích hoạt khi SSE `done` của Extract vừa xong (không cuộn khi reload).
- **Tải nhanh & Tải toàn bộ báo cáo `.zip` ([module/web_handlers_reports.py](../module/web_handlers_reports.py), [module/web_server.py](../module/web_server.py), [api.ts](../web/src/services/api.ts))**:
  - Thêm `GET /api/reports/download?folder=...` và `POST /api/reports/download-batch` (stdlib `zipfile`, giới hạn 100 MB, chuẩn hóa `from_long_path`, chặn `..` và mọi file/thư mục ẩn HTTP 403).
  - Thêm nút tải nhanh `[⬇]` cạnh từng kết quả và nút **`Download All (.zip)`** cùng dòng tiêu đề trên cả 3 tab `RemoteTab`, `FleetTab`, `LocalBatchTab`.
- **Verification**: `py_compile` pass; `npm run build` pass (`434ms`); `tests.test_web_api` **16/16 OK** (gồm test tải đơn/batch ZIP & chặn dotfile/traversal 403).

## Bridge-Safe IP-Only Recent Log Scan — 2026-12-19

- **Backend & CLI (`module/remote_commands.py`, `module/remote_fetcher.py`, `module/remote_workflow.py`, `module/web_handlers_work.py`, `extract_mfg_logs.py`)**:
  - Thêm `build_linux_recent_command()` (`find ... -printf '%T@\t%p\n' | sort -nr | head -n <limit> | ... | xargs -0 -r sh -c ...`) và `build_windows_recent_command()` (`Sort-Object LastWriteTime -Descending | Select-Object -First <limit>`): cắt số lượng ngay trên máy trạm **trước khi** đọc metadata PASS/FAIL/RUN để tránh tràn Jump-Host Bridge.
  - Giới hạn an toàn: mặc định `10` log mới nhất / trạm (`5/10/15/20/30`, trần cứng `30`), tối đa `10` trạm / lượt khi để trống SN (vượt → HTTP 400), và `max_workers <= 4` khi đi qua Bridge.
  - Thêm `find_recent_entries()`, `search_remote_recent_runs()`, hỗ trợ tự tách SN thật từ tên gói log / nội dung log khi `sn_query="*"` ở cả Extract và Download Raw ZIP.
  - Bổ sung cờ CLI `--recent [N]` (mặc định `10`).
- **Frontend (`web/src/ui/RemoteTab.tsx`, `web/src/i18n/translations.ts`, `web/src/services/api.ts`)**:
  - Cho phép để trống ô SN khi đã nhập IP (hiện gợi ý `Recent Scan: N log mới nhất / trạm`), thêm dropdown `Recent: 5/10/15/20/30` (lưu `localStorage`), hiển thị badge `Recent Station Logs (N)`, tự tick **1 log mới nhất**.
- **Verification**: `py_compile` pass; `python -B -m unittest discover -s tests` → **183/183 OK** (`38.381s`, gồm `tests/test_remote_recent_scan.py` và `test_remote_batch_search_ip_only_recent_and_bridge_guard`); `cd web && npm run build` pass (`424ms`); `extract_mfg_logs.py --help` xác nhận cờ `--recent`.

## Release v1.9.1 — 2026-12-19

- **Phát hành v1.9.1 tích hợp CloudMES Login & Tự động Tra IP Máy Test (`--mes-auto`, `--mes-login-browser`)**:
  - Tích hợp [module/mes_client.py](../module/mes_client.py), [module/mes_browser.py](../module/mes_browser.py), [module/web_handlers_mes.py](../module/web_handlers_mes.py), mở rộng `parse_testhost_to_ip()` ([module/ip_utils.py](../module/ip_utils.py)), [module/web_handlers_work.py](../module/web_handlers_work.py), [module/web_server.py](../module/web_server.py), [extract_mfg_logs.py](../extract_mfg_logs.py) và Web Frontend (`MesLoginModal.tsx`, `HeaderBar.tsx`, `RemoteTab.tsx`).
- **Bộ Kiểm Thử Toàn Diện**: 175 unit tests đạt 100% pass, `npm run build` (`web/`) sạch, `compileall` sạch, CLI help smoke test pass.
- **Đóng gói Phát hành**: Đóng gói `dist/JA_MFG_Log_Extractor_v1.9.1_Windows_x64.zip`, cập nhật `dist/version.json` và `dist/SHA256SUMS.txt`. Post-package smoke test trong staging độc lập vượt qua hoàn toàn.
- **Tài liệu & Đồng bộ**: Đồng bộ `v1.9.1` trên `extract_mfg_logs.py`, `module/config.py`, `Chay_Tool_Log.bat`, `build.bat`, `web/package.json`, `ABOUT.txt`, `README.md`, `USERGUIDE.md`, `CHANGELOG.md`, `RELEASE_NOTES.md`. Dữ liệu cấu hình `config.json` và `docs/PLAN_BRIDGE_EOCD_CONSOLIDATION_v190.md` được bảo toàn.

## Release v1.9.2 — 2026-12-19

- **Phát hành v1.9.2 — Bảo mật CloudMES (DPAPI + TLS), Sơ đồ 82 trạm (`ctp-line-map` v2.2.0), Dán nhanh SN & Tải Báo cáo ZIP**:
  - Gia cố [module/mes_client.py](../module/mes_client.py) & [module/web_handlers_reports.py](../module/web_handlers_reports.py) (session `%LOCALAPPDATA%`, DPAPI token/cookie, TLS mặc định, chặn dotfile 403, chuẩn hóa mốc thời gian hiệu lực, chống ghi đè thao tác đang nhập).
  - Cập nhật sơ đồ 82 trạm 4 cột (`Line 1–4` + `JUNO`), nút dán nhanh `📋`, cuộn mượt `720ms` ([smoothScroll.ts](../web/src/utils/smoothScroll.ts)), tải đơn/batch `.zip` (`/api/reports/download*`) và phủ 100% đa ngôn ngữ `VI/EN/ZH`.
- **Bộ Kiểm Thử Toàn Diện**: 176 unit tests đạt 100% pass, `npm run build` (`web/`) sạch, `compileall` sạch, CLI help smoke test pass.
- **Đóng gói Phát hành**: Đóng gói `dist/JA_MFG_Log_Extractor_v1.9.2_Windows_x64.zip`, cập nhật `dist/version.json` và `dist/SHA256SUMS.txt`. Post-package smoke test trong staging độc lập vượt qua hoàn toàn.
- **Tài liệu & Đồng bộ**: Đồng bộ `v1.9.2` trên `extract_mfg_logs.py`, `module/config.py`, `Chay_Tool_Log.bat`, `build.bat`, `web/package.json`, `ABOUT.txt`, `README.md`, `USERGUIDE.md`, `CHANGELOG.md`, `RELEASE_NOTES.md`. Dữ liệu cấu hình `config.json` và `docs/PLAN_BRIDGE_EOCD_CONSOLIDATION_v190.md` được bảo toàn.

## Release v1.9.3 — 2026-12-19

- **Phát hành v1.9.3 — Quét log mới nhất chỉ cần IP (Bridge-Safe Recent Log Scan, `--recent [N]`)**:
  - Đồng bộ [module/remote_commands.py](../module/remote_commands.py), [module/remote_fetcher.py](../module/remote_fetcher.py), [module/remote_workflow.py](../module/remote_workflow.py), [module/web_handlers_work.py](../module/web_handlers_work.py), [extract_mfg_logs.py](../extract_mfg_logs.py) và Web UI ([RemoteTab.tsx](../web/src/ui/RemoteTab.tsx), [translations.ts](../web/src/i18n/translations.ts), [api.ts](../web/src/services/api.ts)).
- **Bộ Kiểm Thử Toàn Diện**: 183 unit tests đạt 100% pass (`38.314s`), `npm run build` (`web/`) sạch (`441ms`), `compileall` sạch, CLI `--help` pass (hiển thị `--recent [RECENT]`).
- **Đóng gói Phát hành**: Đóng gói `dist/JA_MFG_Log_Extractor_v1.9.3_Windows_x64.zip` (`29,590,682` bytes, SHA-256 `31035a9bcf439dcdcbbe16eda2a0a87eaeb27f97a0e9996f89e8b841273eb748`), cập nhật `dist/version.json` và `dist/SHA256SUMS.txt`.
- **Tài liệu & Đồng bộ**: Đồng bộ `v1.9.3` trên `extract_mfg_logs.py`, `module/config.py`, `Chay_Tool_Log.bat`, `build.bat`, `web/package.json`, `ABOUT.txt`, `README.md`, `USERGUIDE.md`, `CHANGELOG.md`, `RELEASE_NOTES.md`. Dữ liệu cấu hình `config.json` và `docs/PLAN_BRIDGE_EOCD_CONSOLIDATION_v190.md` được bảo toàn.

## Search Results Filter, Auto-Tick 1st Match & Keyboard Shortcuts — 2026-12-19

- **Tiện ích & Modal mới ([web/src/utils/shortcuts.ts](../web/src/utils/shortcuts.ts), [web/src/ui/ShortcutsModal.tsx](../web/src/ui/ShortcutsModal.tsx))**:
  - Thêm `isEditableTarget()`, `matchesTokens()` (lọc đa từ khóa AND không phân biệt hoa/thường) và `SHORTCUT_GROUPS` cho hộp thoại tra cứu phím tắt (`?` hoặc từ `Ctrl+K`), không thêm nút lên Header 1 dòng và không thêm thư viện npm.
- **Lọc kết quả Search & Tự động tick dòng đầu ([web/src/ui/RemoteTab.tsx](../web/src/ui/RemoteTab.tsx), [web/src/ui/FleetTab.tsx](../web/src/ui/FleetTab.tsx))**:
  - Thêm thanh lọc tức thì client-side ngay trong khối `batchRes` / `scanRes` kèm bộ đếm `X / Y`, nút xóa nhanh `×` (`Esc`), gợi ý `Enter`, ẩn nhóm không khớp khi đang lọc và sửa `Select all` chỉ chọn các dòng đang hiển thị.
  - Xử lý tường minh trong `handleResultFilterChange` (và `handleToggleShowHidden`) — **không** dùng `useEffect` ghi đè `selectedKeys` để bảo toàn thao tác click tay và trạng thái F5 từ `sessionStorage`. Gõ lọc có kết quả → tự tick **dòng đầu tiên**; 0 khớp → xóa chọn; xóa lọc → khôi phục tick dòng mới nhất mỗi host/item; nhấn `Enter` ngay trong ô lọc → gọi Extract trực tiếp.
- **Hệ thống phím tắt nhanh & đa ngôn ngữ ([web/src/App.tsx](../web/src/App.tsx), [web/src/ui/HeaderBar.tsx](../web/src/ui/HeaderBar.tsx), [web/src/ui/CommandPaletteModal.tsx](../web/src/ui/CommandPaletteModal.tsx), [web/src/ui/ReportsTab.tsx](../web/src/ui/ReportsTab.tsx), [web/src/i18n/translations.ts](../web/src/i18n/translations.ts), [web/src/styles/chrome.css](../web/src/styles/chrome.css))**:
  - Toàn cục: `Ctrl+K` (nâng cấp `↑`/`↓`/`Enter` + mục MES & Shortcuts), `Alt+1..5` (đổi tab), `Alt+M` (CloudMES), `Alt+,` (Settings), `Alt+L` (VI/EN/ZH), `Alt+T` (Sáng/Tối), `Alt+P` (Smooth/Lite), `?` (Shortcuts modal), `Esc` (chỉ chặn khi có modal đang mở).
  - Tab Remote/Fleet: `Ctrl+Enter` (Search/Scan), `Alt+Enter` (Extract), `/` hoặc `Alt+F` (focus ô lọc kết quả hoặc ô SN), `Alt+D` (Download All `.zip`), và riêng Remote có `Alt+I` (MES Lookup), `Alt+N` (thêm dòng IP–SN & focus), `Alt+X` (Clear), `Alt+V` (Paste Clipboard).
  - Tab Reports: `/` hoặc `Alt+F` (focus ô lọc file / tìm báo cáo), `Alt+R` (refresh danh sách).
  - Bổ sung đầy đủ key `VI / EN / ZH` (quét `web/src/ui/*.tsx` xác nhận 0 chuỗi tiếng Việt fix cứng; chỉ còn ký tự nút đóng `×`).
- **Verification**: `cd web && npm run build` (`tsc --noEmit && vite build`) pass (`423ms`, bundle `282.26 kB`); `python -B -m unittest tests.test_web_api` → **17/17 OK** (`10.681s`). Chưa sửa backend Python; chưa kiểm tra tương tác trực tiếp trên trình duyệt Chrome port 9222 hoặc đóng gói `build.bat` / `dist/`.

## Release v1.9.4 — 2026-12-21

- **Phát hành v1.9.4 — Lọc kết quả tìm kiếm tức thì, tự động tick dòng đầu & Hệ thống phím tắt nhanh**:
  - Đồng bộ [web/src/utils/shortcuts.ts](../web/src/utils/shortcuts.ts), [web/src/ui/ShortcutsModal.tsx](../web/src/ui/ShortcutsModal.tsx), [web/src/App.tsx](../web/src/App.tsx), [web/src/ui/HeaderBar.tsx](../web/src/ui/HeaderBar.tsx), [web/src/ui/CommandPaletteModal.tsx](../web/src/ui/CommandPaletteModal.tsx), [web/src/ui/FleetTab.tsx](../web/src/ui/FleetTab.tsx), [web/src/ui/Icons.tsx](../web/src/ui/Icons.tsx), [web/src/ui/RemoteTab.tsx](../web/src/ui/RemoteTab.tsx), [web/src/ui/ReportsTab.tsx](../web/src/ui/ReportsTab.tsx), [web/src/i18n/translations.ts](../web/src/i18n/translations.ts) và [web/src/styles/chrome.css](../web/src/styles/chrome.css).
- **Bộ Kiểm Thử Toàn Diện**: 183 unit tests đạt 100% pass (`38.066s`), `npm run build` (`web/`) sạch (`453ms`, bundle `282.26 kB`), `compileall` sạch, CLI `--help` pass.
- **Đóng gói Phát hành**: Đóng gói `dist/JA_MFG_Log_Extractor_v1.9.4_Windows_x64.zip` (`29,596,946` bytes, SHA-256 `d5f1b0807005418906d26bc17bb37cc0c27cfe2c34c04da67853c8bd7bff9e4c`), cập nhật `dist/version.json` và `dist/SHA256SUMS.txt`. Post-package smoke test trong staging độc lập (`C:\Temp\test_staging_v194`) vượt qua hoàn toàn.
- **Tài liệu & Đồng bộ**: Đồng bộ `v1.9.4` trên `extract_mfg_logs.py`, `module/config.py`, `Chay_Tool_Log.bat`, `build.bat`, `web/package.json`, `ABOUT.txt`, `README.md`, `USERGUIDE.md`, `CHANGELOG.md`, `RELEASE_NOTES.md`. Dữ liệu cấu hình `config.json` và `docs/PLAN_BRIDGE_EOCD_CONSOLIDATION_v190.md` được bảo toàn.

## BFT Line 6 Station Map (`bft-line-map`, 40 hosts) — 2026-12-21

- **Backend (`module/ip_utils.py`, `module/web_handlers_system.py`, `module/fleet_engine.py`)**:
  - Giữ nguyên `STATION_LINES` (82 trạm CTP) và `get_station_lookup()` mặc định trả 82 trạm CTP để bảo toàn tương thích ngược.
  - Bổ sung `BFT_ABSENT_OCTETS` (`.47 / fvnmbft37`, `.49 / fvnmbft39`), `BFT_STATION_LINES` (2 khối 11 hàng `R01–R11` [21] và `R12–R22` [19], tổng **40 trạm** `.11–.55`), `get_bft_station_lookup()`, và `get_station_lookup(..., include_bft=True)`.
  - Mở rộng `get_station_line_info()` tra cứu cả CTP và BFT (`BFT Line 6`, `fvnmbftNN`).
  - Sửa `parse_testhost_to_ip()` áp dụng đúng quy tắc `+10` cho hostname BFT ngắn (`fvnmbft01 -> .11`, `fvnmbft11 -> .21`, `fvnmbft45 -> .55`, `bft25 -> .35`), giữ nguyên `fvnmbft11611 -> .11`.
  - Mở rộng `GET /api/system/stations` giữ nguyên `lines`/`total_stations`/`active_stations` (`82`/`54`) và bổ sung `bft_lines`/`bft_total_stations`/`bft_active_stations` (`40`/`40`).
  - Bổ sung scope `bft` / `bft6` / `line6` / `l6` / `bft-line6` trong `resolve_fleet_target_ips()` (trả đúng 40 IP, tự bỏ qua `.18/.19/.20`, `.47`, `.49`) và badge `BFT .NN` trong `_short_line_code()`.
- **Web Frontend (`api.ts`, `translations.ts`, `chrome.css`, `StationMapGrid.tsx`, `RemoteTab.tsx`, `FleetTab.tsx`)**:
  - Thêm bộ chuyển tab **`CTP (L1–4) | BFT Line 6`** (lưu `localStorage` `ja_station_map_kind_v1`, hiện chấm đếm IP đã chọn ở tab còn lại).
  - BFT hiển thị 2 khối cột `R01–R11` | `R12–R22`, mỗi ô hiện `bftNN` + `.oct4`, hỗ trợ đầy đủ Click / `Ctrl+Click` / `Shift+Click`, đánh dấu ô trống/khuyết `.47` & `.49`, legend riêng và đầy đủ key `VI / EN / ZH`.
  - Thêm nút chọn nhanh scope **`BFT (Line 6)`** trong `FleetTab.tsx`.
- **Verification**: `py_compile` pass; `cd web; npm run build` (`tsc --noEmit && vite build`) pass (`453ms`, CSS `22.39 kB`, JS `286.21 kB`); quét `web/src/ui/*.tsx` còn 0 chuỗi tiếng Việt fix cứng (7 hit đều là ký tự `×`); `python -B -m unittest discover -s tests` → **183/183 OK** (`38.525s`).
- **Phạm vi chưa kiểm tra**: Chưa mở kiểm tra trực tiếp trên trình duyệt Chrome port 9222, chưa chạy SSH 3-hop qua `172.19.116.99` và chưa đóng gói phát hành `build.bat` / `dist/`.

## Release v1.9.5 — 2026-12-21

- **Phát hành v1.9.5 — Bản đồ trạm BFT Line 6 (`bft-line-map`, 40 hosts `.11–.55`)**:
  - Đồng bộ [module/ip_utils.py](../module/ip_utils.py), [module/fleet_engine.py](../module/fleet_engine.py), [module/web_handlers_system.py](../module/web_handlers_system.py), tests (`test_fleet_scanner.py`, `test_mes_client.py`, `test_smart_features.py`, `test_web_api.py`) và Web UI (`api.ts`, `translations.ts`, `chrome.css`, `StationMapGrid.tsx`, `RemoteTab.tsx`, `FleetTab.tsx`).
- **Bộ Kiểm Thử Toàn Diện**: 183 unit tests đạt 100% pass (`38.047s`), `npm run build` (`web/`) sạch (`445ms`, CSS `22.39 kB`, JS `286.21 kB`), `compileall` sạch, CLI `--help` pass.
- **Đóng gói Phát hành**: Đóng gói `dist/JA_MFG_Log_Extractor_v1.9.5_Windows_x64.zip` (`29,600,785` bytes, SHA-256 `2e76e4d605cf2b4e11656952048b52d2cb0afd2574e7a546c5e7ab61231ca543`), cập nhật `dist/version.json` và `dist/SHA256SUMS.txt`. Post-package smoke test trong staging độc lập (`C:\Temp\test_staging_v195`) vượt qua hoàn toàn.
- **Tài liệu & Đồng bộ**: Đồng bộ `v1.9.5` trên `extract_mfg_logs.py`, `module/config.py`, `Chay_Tool_Log.bat`, `build.bat`, `web/package.json`, `ABOUT.txt`, `README.md`, `USERGUIDE.md`, `CHANGELOG.md`, `RELEASE_NOTES.md`. Dữ liệu cấu hình `config.json` và `docs/PLAN_BRIDGE_EOCD_CONSOLIDATION_v190.md` được bảo toàn.
