# -*- coding: utf-8 -*-
"""Command builders, selective archive filters, and find-output parsers for SSH/WinRM stations."""

import base64
import posixpath
import re
import shlex
import uuid
from typing import Any, List, Optional, Sequence, Tuple

from .log_finder import RemoteLogEntry, detect_log_stage, extract_start_epoch_from_name
from .path_utils import normalize_remote_path

DEFAULT_RECENT_SCAN_LIMIT = 10
MAX_RECENT_SCAN_LIMIT = 30
MAX_IP_ONLY_HOSTS = 10
RECENT_SN_WILDCARD = "*"


def clamp_recent_limit(value: Any, default: int = DEFAULT_RECENT_SCAN_LIMIT) -> int:
    """Safely parse and clamp recent log scan limit to [1, MAX_RECENT_SCAN_LIMIT]."""
    if value is None or value == "":
        return max(1, min(MAX_RECENT_SCAN_LIMIT, int(default)))
    try:
        n = int(value)
    except (TypeError, ValueError):
        return max(1, min(MAX_RECENT_SCAN_LIMIT, int(default)))
    return max(1, min(MAX_RECENT_SCAN_LIMIT, n))


def _sanitize_stage_tokens(stages: Optional[Sequence[str]]) -> List[str]:
    if not stages:
        return []
    out: List[str] = []
    for raw in stages:
        tok = re.sub(r"[^A-Za-z0-9_-]", "", str(raw or "").strip().lower())
        if not tok or tok == "all":
            return []
        if tok not in out:
            out.append(tok)
    return out

SELECTIVE_SKIP_DIRS = {"serial_logs", "sysinfo", "connection_configs"}
SELECTIVE_SKIP_SUFFIXES = (".journal.sqlite", "results.html", "results.tap", ".pcap")

SELECTIVE_STAGE_STEP_KEYWORDS = {
    "rbod_fin2": (
        "test_mfg_restore_default_setting",
        "rbod_test_mfg_default",
        "test_restore_defaults_factory_remove_certs",
        "restore_default",
        "test_rbod_rfwd",
        "test_restore_default_factory_firmware",
        "check_and_load_fw_test",
        "vpd_validation",
        "write_vpd",
    ),
    "jbod_cto": (
        "check_and_load_fw_test",
        "write_vpd",
        "vpd_validation",
        "restore_default",
    ),
}


def get_selective_step_keywords(entry_name: str, diagnose: bool = False) -> Optional[Tuple[str, ...]]:
    """Return step directory keywords to keep for the detected stage; None keeps all steps."""
    if diagnose:
        return None
    stage = detect_log_stage(entry_name)
    return SELECTIVE_STAGE_STEP_KEYWORDS.get(stage)


def should_keep_selective_relpath(rel_path: str, step_keywords: Optional[Sequence[str]] = None) -> bool:
    """Decide whether a relative file path should be kept during Selective Fast Fetch."""
    norm = str(rel_path or "").replace("\\", "/").strip("/")
    if not norm:
        return False
    parts = [p for p in norm.split("/") if p]
    if any(p in SELECTIVE_SKIP_DIRS for p in parts[:-1]):
        return False
    if parts[-1].endswith(SELECTIVE_SKIP_SUFFIXES):
        return False
    if step_keywords:
        lower_parts = [p.lower() for p in parts]
        if "test-results" in lower_parts:
            tr_idx = lower_parts.index("test-results")
            # Direct files inside test-results/ are kept; step subdirs are filtered by keyword
            if tr_idx + 1 < len(lower_parts) - 1:
                step_dir = lower_parts[tr_idx + 1]
                if not any(kw in step_dir for kw in step_keywords):
                    return False
    return True


def build_linux_precompress_command(
    entry_name: str,
    remote_path: str,
    selective: bool = False,
    step_keywords: Optional[Sequence[str]] = None,
) -> Tuple[str, str, str]:
    """Return (remote_temp_zip, compress_cmd, cleanup_cmd) for Linux SSH hosts."""
    clean_name = re.sub(r"[^a-zA-Z0-9_\-\.]", "_", entry_name)
    rand_tag = uuid.uuid4().hex[:8]
    norm_remote_path = normalize_remote_path(remote_path)
    parent_dir = posixpath.dirname(norm_remote_path) or "/"
    base_dir = posixpath.basename(norm_remote_path)
    remote_temp_zip = f"/tmp/ja_mfg_{clean_name}_{rand_tag}.zip"
    q_parent = shlex.quote(parent_dir)
    q_zip = shlex.quote(remote_temp_zip)
    q_base = shlex.quote(base_dir)
    if selective:
        kw_repr = repr(tuple(k.lower() for k in step_keywords)) if step_keywords else "()"
        py_selective = (
            "import os,sys,zipfile; "
            "zf=zipfile.ZipFile(sys.argv[1],'w',zipfile.ZIP_DEFLATED); "
            "base=sys.argv[2]; "
            "skip={'serial_logs','sysinfo','connection_configs'}; "
            "suf=('.journal.sqlite','results.html','results.tap','.pcap'); "
            f"kws={kw_repr}; "
            "for r,dirs,files in os.walk(base):\n"
            "  dirs[:]=[d for d in dirs if d not in skip]\n"
            "  if kws and os.path.basename(r).lower()=='test-results':\n"
            "    matched=[d for d in dirs if any(k in d.lower() for k in kws)]\n"
            "    if matched: dirs[:]=matched\n"
            "  for f in files:\n"
            "    if not f.endswith(suf): zf.write(os.path.join(r,f))\n"
            "zf.close()"
        )
        q_py = shlex.quote(py_selective)
        if step_keywords:
            compress_cmd = (
                f"(cd {q_parent} && ("
                f"python3 -c {q_py} {q_zip} {q_base} 2>/dev/null || "
                f"python -c {q_py} {q_zip} {q_base} 2>/dev/null || "
                f"zip -rq {q_zip} {q_base} "
                f"-x '*/serial_logs/*' '*/sysinfo/*' '*/connection_configs/*' "
                f"'*/*.journal.sqlite' '*/results.html' '*/results.tap' '*.pcap'"
                f"))"
            )
        else:
            compress_cmd = (
                f"(cd {q_parent} && ("
                f"zip -rq {q_zip} {q_base} "
                f"-x '*/serial_logs/*' '*/sysinfo/*' '*/connection_configs/*' "
                f"'*/*.journal.sqlite' '*/results.html' '*/results.tap' '*.pcap' 2>/dev/null || "
                f"python3 -c {q_py} {q_zip} {q_base} 2>/dev/null || "
                f"python -c {q_py} {q_zip} {q_base}"
                f"))"
            )
    else:
        compress_cmd = (
            f"(cd {q_parent} && ("
            f"zip -rq {q_zip} {q_base} 2>/dev/null || "
            f"python3 -m zipfile -c {q_zip} {q_base} 2>/dev/null || "
            f"python -m zipfile -c {q_zip} {q_base}"
            f"))"
        )
    cleanup_cmd = f"rm -f {q_zip}"
    return remote_temp_zip, compress_cmd, cleanup_cmd


def build_windows_precompress_command(
    entry_name: str,
    remote_path: str,
    selective: bool = False,
    step_keywords: Optional[Sequence[str]] = None,
) -> Tuple[str, str, str]:
    """Return (remote_temp_zip, compress_cmd, cleanup_cmd) for Windows OpenSSH hosts."""
    clean_name = re.sub(r"[^a-zA-Z0-9_\-\.]", "_", entry_name)
    rand_tag = uuid.uuid4().hex[:8]
    norm_remote_path = normalize_remote_path(remote_path)
    win_path = norm_remote_path.replace("/", "\\").replace("'", "''")
    remote_temp_zip = f"$env:TEMP\\ja_mfg_{clean_name}_{rand_tag}.zip"
    if selective:
        step_filter_ps = ""
        if step_keywords:
            kw_pattern = "|".join(re.escape(k.lower()) for k in step_keywords)
            step_filter_ps = (
                f"$matchedTr = @{{}}; "
                f"Get-ChildItem -LiteralPath ('\\\\?\\' + $base) -Recurse -Directory -Force -ErrorAction SilentlyContinue | "
                f"Where-Object {{ $_.Name -ieq 'test-results' }} | ForEach-Object {{ "
                f"  $hasAny = @(Get-ChildItem -LiteralPath $_.FullName -Directory -Force -ErrorAction SilentlyContinue | "
                f"    Where-Object {{ $_.Name -imatch '{kw_pattern}' }}).Count -gt 0; "
                f"  $cleanTr = ($_.FullName -replace '^\\\\\\\\\\?\\\\','').ToLowerInvariant(); "
                f"  $matchedTr[$cleanTr] = $hasAny "
                f"}}; "
            )
            step_where_ps = (
                f"-and ($( "
                f"  $cf = ($_.FullName -replace '^\\\\\\\\\\?\\\\','').ToLowerInvariant(); "
                f"  $keepStep = $true; "
                f"  foreach ($trk in $matchedTr.Keys) {{ "
                f"    if ($matchedTr[$trk] -and $cf.StartsWith($trk + '\\')) {{ "
                f"      $rest = $cf.Substring($trk.Length + 1); "
                f"      $idxSlash = $rest.IndexOf('\\'); "
                f"      if ($idxSlash -gt 0) {{ "
                f"        $sd = $rest.Substring(0, $idxSlash); "
                f"        if ($sd -notmatch '{kw_pattern}') {{ $keepStep = $false }} "
                f"      }} "
                f"    }} "
                f"  }}; "
                f"  $keepStep "
                f")) "
            )
        else:
            step_where_ps = ""
        ps_script = (
            f"$ErrorActionPreference='Stop'; "
            f"Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem; "
            f"$z = Join-Path $env:TEMP 'ja_mfg_{clean_name}_{rand_tag}.zip'; "
            f"if (Test-Path -LiteralPath $z) {{ Remove-Item -LiteralPath $z -Force }}; "
            f"$base = [System.IO.Path]::GetFullPath('{win_path}'); "
            f"$parent = [System.IO.Path]::GetDirectoryName($base); "
            f"{step_filter_ps}"
            f"$arch = [System.IO.Compression.ZipFile]::Open($z, 'Create'); "
            f"try {{ "
            f"Get-ChildItem -LiteralPath ('\\\\?\\' + $base) -Recurse -File -Force | Where-Object {{ "
            f"$_.FullName -notmatch '\\\\(serial_logs|sysinfo|connection_configs)\\\\' -and "
            f"$_.Name -notmatch '(\\.journal\\.sqlite|results\\.html|results\\.tap|\\.pcap)$' "
            f"{step_where_ps}"
            f"}} | ForEach-Object {{ "
            f"$cleanFull = $_.FullName -replace '^\\\\\\\\\\?\\\\',''; "
            f"$rel = $cleanFull.Substring($parent.Length).TrimStart('\\').Replace('\\','/'); "
            f"[System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($arch, $_.FullName, $rel, 'Fastest') | Out-Null "
            f"}} "
            f"}} finally {{ $arch.Dispose() }}; "
            f"Write-Output $z"
        )
    else:
        ps_script = (
            f"$ErrorActionPreference='Stop'; "
            f"$z = Join-Path $env:TEMP 'ja_mfg_{clean_name}_{rand_tag}.zip'; "
            f"Compress-Archive -LiteralPath '{win_path}' -DestinationPath $z -Force; "
            f"Write-Output $z"
        )
    b64_compress = base64.b64encode(ps_script.encode("utf-16le")).decode("ascii")
    cleanup_ps = f"Remove-Item -LiteralPath (Join-Path $env:TEMP 'ja_mfg_{clean_name}_{rand_tag}.zip') -Force -ErrorAction SilentlyContinue"
    b64_cleanup = base64.b64encode(cleanup_ps.encode("utf-16le")).decode("ascii")
    compress_cmd = f"powershell -NoProfile -NonInteractive -EncodedCommand {b64_compress}"
    cleanup_cmd = f"powershell -NoProfile -NonInteractive -EncodedCommand {b64_cleanup}"
    return remote_temp_zip, compress_cmd, cleanup_cmd


_LINUX_INSPECT_ENTRIES_SH = (
    'for p in "$@"; do '
    'name=${p##*/}; '
    'if [ -d "$p" ]; then '
    '  tp="d"; '
    '  end_m=$(stat -c "%Y" "$p" "$p/$name.log" "$p/ctp_log_metadata.yaml" "$p/mesdetails.log" 2>/dev/null | sort -nr | head -n 1); '
    '  res="-"; '
    '  meta="$p/ctp_log_metadata.yaml"; '
    '  logf="$p/$name.log"; '
    '  if [ -f "$meta" ]; then '
    '    if grep -Eq "FAIL_CODE:|TEST_STATUS:[[:space:]]*(ERROR|STOPPED|FAIL)" "$meta" 2>/dev/null; then res="FAIL"; '
    '    elif grep -Eq "TEST_STATUS:[[:space:]]*COMPLETED" "$meta" 2>/dev/null; then res="PASS"; '
    '    elif grep -Eq "TEST_STATUS:[[:space:]]*RUNNING" "$meta" 2>/dev/null; then res="RUN"; fi; '
    '  fi; '
    '  if [ "$res" = "-" ] || [ "$res" = "RUN" ]; then '
    '    if [ -f "$logf" ]; then '
    '      tail_txt=$(tail -c 262144 "$logf" 2>/dev/null); '
    '      if printf "%s" "$tail_txt" | grep -Eq "Failure routine duration:|Script .* failed|FAIL_CODE|updated test FAIL"; then res="FAIL"; '
    '      elif printf "%s" "$tail_txt" | grep -Eq "Script .* passed|updated test PASS successfully|FIS .PUT. PASS"; then res="PASS"; fi; '
    '    fi; '
    '  fi; '
    'else '
    '  tp="f"; '
    '  end_m=$(stat -c "%Y" "$p" 2>/dev/null); '
    '  res="-"; '
    '  case "$name" in '
    '    *.zip|*.ZIP) '
    '      stem="${name%.*}"; '
    '      if command -v unzip >/dev/null 2>&1; then '
    '        meta_txt=$(unzip -p "$p" "*/ctp_log_metadata.yaml" "ctp_log_metadata.yaml" 2>/dev/null); '
    '        if [ -n "$meta_txt" ]; then '
    '          if printf "%s" "$meta_txt" | grep -Eq "FAIL_CODE:|TEST_STATUS:[[:space:]]*(ERROR|STOPPED|FAIL)"; then res="FAIL"; '
    '          elif printf "%s" "$meta_txt" | grep -Eq "TEST_STATUS:[[:space:]]*COMPLETED"; then res="PASS"; '
    '          elif printf "%s" "$meta_txt" | grep -Eq "TEST_STATUS:[[:space:]]*RUNNING"; then res="RUN"; fi; '
    '        fi; '
    '        if [ "$res" = "-" ] || [ "$res" = "RUN" ]; then '
    '          tail_txt=$(unzip -p "$p" "$stem/$stem.log" "$stem.log" 2>/dev/null | tail -c 262144); '
    '          if [ -n "$tail_txt" ]; then '
    '            if printf "%s" "$tail_txt" | grep -Eq "Failure routine duration:|Script .* failed|FAIL_CODE|updated test FAIL"; then res="FAIL"; '
    '            elif printf "%s" "$tail_txt" | grep -Eq "Script .* passed|updated test PASS successfully|FIS .PUT. PASS"; then res="PASS"; fi; '
    '          fi; '
    '        fi; '
    '      else '
    '        py_bin=$(command -v python3 2>/dev/null || command -v python 2>/dev/null); '
    '        if [ -n "$py_bin" ]; then '
    '          res=$("$py_bin" -c "import re,sys,zipfile; z=zipfile.ZipFile(sys.argv[1]); ns=z.namelist(); r=\'-\'; m=next((n for n in ns if n==\'ctp_log_metadata.yaml\' or n.endswith(\'/ctp_log_metadata.yaml\')),None); t=z.read(m).decode(\'utf-8\',\'ignore\') if m else \'\'; r=(\'FAIL\' if re.search(r\'FAIL_CODE:|TEST_STATUS:\\s*(ERROR|STOPPED|FAIL)\',t) else (\'PASS\' if re.search(r\'TEST_STATUS:\\s*COMPLETED\',t) else (\'RUN\' if re.search(r\'TEST_STATUS:\\s*RUNNING\',t) else \'-\'))); st=sys.argv[2]; l=next((n for n in ns if n in (st+\'/\'+st+\'.log\',st+\'.log\')),None); f=(z.open(l) if (r in (\'-\',\'RUN\') and l) else None); b=b\'\'; exec(\'while True:\\n c=f.read(65536)\\n if not c: break\\n b=(b+c)[-262144:]\') if f else None; f.close() if f else None; lt=b.decode(\'utf-8\',\'ignore\'); r=(\'FAIL\' if (r in (\'-\',\'RUN\') and re.search(r\'Failure routine duration:|Script .* failed|FAIL_CODE|updated test FAIL\',lt)) else (\'PASS\' if (r in (\'-\',\'RUN\') and re.search(r\'Script .* passed|updated test PASS successfully|FIS .PUT. PASS\',lt)) else r)); print(r)" "$p" "$stem" 2>/dev/null || echo "-"); '
    '        fi; '
    '      fi; '
    '      ;; '
    '  esac; '
    'fi; '
    'printf "%s\\t%s\\t%s\\t%s\\t%s\\n" "$name" "${end_m:-0}" "$tp" "$res" "$p"; '
    'done'
)


def build_linux_find_command(remote_base_path: str, serial_number: str) -> str:
    """Build single-shot POSIX find command reporting name, mtime, type, PASS/FAIL/RUN, and path."""
    args = [
        "find",
        remote_base_path,
        "-mindepth", "1",
        "-maxdepth", "1",
        "-iname", f"*{serial_number}*",
        "-exec", "sh", "-c", _LINUX_INSPECT_ENTRIES_SH, "_", "{}", "+",
    ]
    return " ".join(shlex.quote(arg) for arg in args)


def build_linux_recent_command(
    remote_base_path: str,
    limit: int = DEFAULT_RECENT_SCAN_LIMIT,
    stages: Optional[Sequence[str]] = None,
) -> str:
    """Build Bridge-safe POSIX command: sort by mtime DESC & head -n <limit> BEFORE inspecting metadata."""
    safe_limit = clamp_recent_limit(limit)
    stage_tokens = _sanitize_stage_tokens(stages)
    find_args = ["find", remote_base_path, "-mindepth", "1", "-maxdepth", "1"]
    if stage_tokens:
        find_args.append("(")
        for idx, tok in enumerate(stage_tokens):
            if idx > 0:
                find_args.append("-o")
            find_args.extend(["-iname", f"*{tok}*"])
        find_args.append(")")
    find_args.extend(["-printf", r"%T@\t%p\n"])
    find_cmd = " ".join(shlex.quote(a) for a in find_args)
    q_inspect = shlex.quote(_LINUX_INSPECT_ENTRIES_SH)
    # Only run metadata inspection on the top <safe_limit> newest paths
    return (
        f"({find_cmd} 2>/dev/null || true) | sort -nr | head -n {safe_limit} | "
        f"cut -f2- | tr '\\n' '\\0' | xargs -0 -r sh -c {q_inspect} _"
    )


def build_windows_recent_command(
    remote_base_path: str,
    limit: int = DEFAULT_RECENT_SCAN_LIMIT,
    stages: Optional[Sequence[str]] = None,
) -> str:
    """Build Bridge-safe PowerShell command: sort top-level entries DESC & Select -First <limit> BEFORE inspecting."""
    safe_limit = clamp_recent_limit(limit)
    stage_tokens = _sanitize_stage_tokens(stages)
    win_base = remote_base_path.replace("/", "\\").replace("'", "''")
    stage_filter_ps = ""
    if stage_tokens:
        stage_regex = "|".join(re.escape(t) for t in stage_tokens)
        stage_filter_ps = f"| Where-Object {{ $_.Name -imatch '{stage_regex}' }} "
    ps_cmd = (
        f"Add-Type -AssemblyName System.IO.Compression.FileSystem -ErrorAction SilentlyContinue; "
        f"Get-ChildItem -LiteralPath '{win_base}' -Force -ErrorAction SilentlyContinue "
        f"{stage_filter_ps}"
        f"| Sort-Object LastWriteTime -Descending "
        f"| Select-Object -First {safe_limit} "
        f"| ForEach-Object {{ "
        f"$endT = $_.LastWriteTime; $res = '-'; "
        f"if ($_.PSIsContainer) {{ "
        f"  $meta = Join-Path $_.FullName 'ctp_log_metadata.yaml'; "
        f"  $logf = Join-Path $_.FullName ($_.Name + '.log'); "
        f"  $mesf = Join-Path $_.FullName 'mesdetails.log'; "
        f"  foreach ($f in @($meta, $logf, $mesf)) {{ "
        f"    if (Test-Path -LiteralPath $f) {{ "
        f"      $ft = (Get-Item -LiteralPath $f).LastWriteTime; "
        f"      if ($ft -gt $endT) {{ $endT = $ft }} "
        f"    }} "
        f"  }}; "
        f"  if (Test-Path -LiteralPath $meta) {{ "
        f"    $mc = Get-Content -LiteralPath $meta -Raw -ErrorAction SilentlyContinue; "
        f"    if ($mc -match 'FAIL_CODE:|TEST_STATUS:\\s*(ERROR|STOPPED|FAIL)') {{ $res = 'FAIL' }} "
        f"    elseif ($mc -match 'TEST_STATUS:\\s*COMPLETED') {{ $res = 'PASS' }} "
        f"    elseif ($mc -match 'TEST_STATUS:\\s*RUNNING') {{ $res = 'RUN' }} "
        f"  }}; "
        f"  if (($res -eq '-' -or $res -eq 'RUN') -and (Test-Path -LiteralPath $logf)) {{ "
        f"    $lt = (Get-Content -LiteralPath $logf -Tail 80 -ErrorAction SilentlyContinue) -join \"`n\"; "
        f"    if ($lt -match 'Failure routine duration:|Script .* failed|FAIL_CODE') {{ $res = 'FAIL' }} "
        f"    elseif ($lt -match 'Script .* passed|updated test PASS successfully|FIS ''PUT'' PASS') {{ $res = 'PASS' }} "
        f"  }} "
        f"}} elseif ($_.Extension -ieq '.zip') {{ "
        f"  $zf = $null; "
        f"  try {{ "
        f"    $zf = [System.IO.Compression.ZipFile]::OpenRead($_.FullName); "
        f"    $me = $zf.Entries | Where-Object {{ $_.FullName -match '(^|[\\\\/])ctp_log_metadata\\.yaml$' }} | Select-Object -First 1; "
        f"    if ($me) {{ "
        f"      $sr = New-Object System.IO.StreamReader($me.Open()); "
        f"      try {{ $mc = $sr.ReadToEnd() }} finally {{ $sr.Dispose() }}; "
        f"      if ($mc -match 'FAIL_CODE:|TEST_STATUS:\\s*(ERROR|STOPPED|FAIL)') {{ $res = 'FAIL' }} "
        f"      elseif ($mc -match 'TEST_STATUS:\\s*COMPLETED') {{ $res = 'PASS' }} "
        f"      elseif ($mc -match 'TEST_STATUS:\\s*RUNNING') {{ $res = 'RUN' }} "
        f"    }}; "
        f"  }} catch {{ }} finally {{ if ($zf) {{ $zf.Dispose() }} }} "
        f"}}; "
        f"$t = ([DateTimeOffset]$endT).ToUnixTimeSeconds(); "
        f"$k = if ($_.PSIsContainer) {{ 'd' }} else {{ 'f' }}; "
        f"$p = $_.FullName.Replace('\\','/'); "
        f"Write-Output \"$($_.Name)`t$t`t$k`t$res`t$p\" "
        f"}}"
    )
    b64 = base64.b64encode(ps_cmd.encode("utf-16le")).decode("ascii")
    return f"powershell -NoProfile -NonInteractive -EncodedCommand {b64}"


def build_windows_find_command(remote_base_path: str, serial_number: str) -> str:
    """Build PowerShell EncodedCommand inspecting folders and .zip archives read-only."""
    win_base = remote_base_path.replace("/", "\\").replace("'", "''")
    safe_sn = serial_number.replace("'", "''")
    ps_cmd = (
        f"Add-Type -AssemblyName System.IO.Compression.FileSystem -ErrorAction SilentlyContinue; "
        f"Get-ChildItem -LiteralPath '{win_base}' -Depth 1 -Force -ErrorAction SilentlyContinue | "
        f"Where-Object {{ $_.Name -like '*{safe_sn}*' }} | "
        f"ForEach-Object {{ "
        f"$endT = $_.LastWriteTime; $res = '-'; "
        f"if ($_.PSIsContainer) {{ "
        f"  $meta = Join-Path $_.FullName 'ctp_log_metadata.yaml'; "
        f"  $logf = Join-Path $_.FullName ($_.Name + '.log'); "
        f"  $mesf = Join-Path $_.FullName 'mesdetails.log'; "
        f"  foreach ($f in @($meta, $logf, $mesf)) {{ "
        f"    if (Test-Path -LiteralPath $f) {{ "
        f"      $ft = (Get-Item -LiteralPath $f).LastWriteTime; "
        f"      if ($ft -gt $endT) {{ $endT = $ft }} "
        f"    }} "
        f"  }}; "
        f"  if (Test-Path -LiteralPath $meta) {{ "
        f"    $mc = Get-Content -LiteralPath $meta -Raw -ErrorAction SilentlyContinue; "
        f"    if ($mc -match 'FAIL_CODE:|TEST_STATUS:\\s*(ERROR|STOPPED|FAIL)') {{ $res = 'FAIL' }} "
        f"    elseif ($mc -match 'TEST_STATUS:\\s*COMPLETED') {{ $res = 'PASS' }} "
        f"    elseif ($mc -match 'TEST_STATUS:\\s*RUNNING') {{ $res = 'RUN' }} "
        f"  }}; "
        f"  if (($res -eq '-' -or $res -eq 'RUN') -and (Test-Path -LiteralPath $logf)) {{ "
        f"    $lt = (Get-Content -LiteralPath $logf -Tail 80 -ErrorAction SilentlyContinue) -join \"`n\"; "
        f"    if ($lt -match 'Failure routine duration:|Script .* failed|FAIL_CODE') {{ $res = 'FAIL' }} "
        f"    elseif ($lt -match 'Script .* passed|updated test PASS successfully|FIS ''PUT'' PASS') {{ $res = 'PASS' }} "
        f"  }} "
        f"}} elseif ($_.Extension -ieq '.zip') {{ "
        f"  $zf = $null; "
        f"  try {{ "
        f"    $zf = [System.IO.Compression.ZipFile]::OpenRead($_.FullName); "
        f"    $me = $zf.Entries | Where-Object {{ $_.FullName -match '(^|[\\\\/])ctp_log_metadata\\.yaml$' }} | Select-Object -First 1; "
        f"    if ($me) {{ "
        f"      $sr = New-Object System.IO.StreamReader($me.Open()); "
        f"      try {{ $mc = $sr.ReadToEnd() }} finally {{ $sr.Dispose() }}; "
        f"      if ($mc -match 'FAIL_CODE:|TEST_STATUS:\\s*(ERROR|STOPPED|FAIL)') {{ $res = 'FAIL' }} "
        f"      elseif ($mc -match 'TEST_STATUS:\\s*COMPLETED') {{ $res = 'PASS' }} "
        f"      elseif ($mc -match 'TEST_STATUS:\\s*RUNNING') {{ $res = 'RUN' }} "
        f"    }}; "
        f"    if ($res -eq '-' -or $res -eq 'RUN') {{ "
        f"      $stem = [System.IO.Path]::GetFileNameWithoutExtension($_.Name); "
        f"      $escStem = [regex]::Escape($stem); "
        f"      $le = $zf.Entries | Where-Object {{ $_.FullName -match ('(^|[\\\\/])' + $escStem + '\\.log$') }} | Select-Object -First 1; "
        f"      if ($le) {{ "
        f"        $sr2 = New-Object System.IO.StreamReader($le.Open()); "
        f"        try {{ "
        f"          $buf = New-Object char[] 65536; $prev = ''; $curr = ''; "
        f"          while (($n = $sr2.Read($buf, 0, $buf.Length)) -gt 0) {{ "
        f"            $prev = $curr; $curr = -join $buf[0..($n - 1)]; "
        f"          }}; "
        f"          $lt = $prev + $curr; "
        f"        }} finally {{ $sr2.Dispose() }}; "
        f"        if ($lt -match 'Failure routine duration:|Script .* failed|FAIL_CODE|updated test FAIL') {{ $res = 'FAIL' }} "
        f"        elseif ($lt -match 'Script .* passed|updated test PASS successfully|FIS .PUT. PASS') {{ $res = 'PASS' }} "
        f"      }} "
        f"    }} "
        f"  }} catch {{ }} finally {{ if ($zf) {{ $zf.Dispose() }} }} "
        f"}}; "
        f"$t = ([DateTimeOffset]$endT).ToUnixTimeSeconds(); "
        f"$k = if ($_.PSIsContainer) {{ 'd' }} else {{ 'f' }}; "
        f"$p = $_.FullName.Replace('\\','/'); "
        f"Write-Output \"$($_.Name)`t$t`t$k`t$res`t$p\" "
        f"}}"
    )
    b64 = base64.b64encode(ps_cmd.encode("utf-16le")).decode("ascii")
    return f"powershell -NoProfile -NonInteractive -EncodedCommand {b64}"


def infer_result_from_name(name: str) -> str:
    """Predict PASS/FAIL from a log folder or archive name when metadata is absent."""
    upper = name.upper()
    if re.search(r"(?:^|[_\-\.])PASS(?:$|[_\-\.])", upper):
        return "PASS"
    if re.search(r"(?:^|[_\-\.])FAIL(?:$|[_\-\.])", upper):
        return "FAIL"
    return "-"


def parse_find_output(output: str, remote_base_path: str) -> List[RemoteLogEntry]:
    """Parse tab-separated find output into RemoteLogEntry instances."""
    entries: List[RemoteLogEntry] = []
    clean_base = remote_base_path.rstrip("/")
    for line in output.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        name, mtime_str, type_char = parts[0], parts[1], parts[2]
        test_result = "-"
        full_remote = f"{clean_base}/{name}"

        if len(parts) == 4:
            p3 = parts[3].strip()
            if p3.upper() in ("PASS", "FAIL", "RUN", "-"):
                test_result = p3.upper()
            elif p3:
                full_remote = p3
        elif len(parts) >= 5:
            p3 = parts[3].strip().upper()
            if p3 in ("PASS", "FAIL", "RUN", "-"):
                test_result = p3
            if parts[4].strip():
                full_remote = parts[4].strip()

        if test_result == "-":
            test_result = infer_result_from_name(name)

        entry_type = "dir" if type_char == "d" else "file"
        try:
            mtime_epoch = float(mtime_str)
        except ValueError:
            continue
        entries.append(
            RemoteLogEntry(
                name=name,
                remote_path=normalize_remote_path(full_remote),
                mtime_epoch=mtime_epoch,
                entry_type=entry_type,
                test_result=test_result,
                start_time_epoch=extract_start_epoch_from_name(name),
            )
        )
    return entries
