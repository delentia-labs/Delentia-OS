"""
Real, honestly-scoped local-process command sandbox (Round 21 Phase 2).

NOT container/VM isolation. Real protections: a hard wall-clock timeout,
a real output-size cap (prevents memory exhaustion from a runaway
command), and a real prefix denylist checked BEFORE any subprocess is
spawned (blocked commands genuinely never execute). A sufficiently
malicious ALLOWED command still runs with this process's real OS
permissions — container-level isolation (matching Hermes's 7 sandbox
backends: local/Docker/SSH/Daytona/Modal/Singularity/Vercel) is real,
separate follow-up work (see the Round 21 plan's Roadmap), not claimed
here.
"""
from __future__ import annotations

import os
import re

from rct_control_plane.safe_text import substitutions
import subprocess
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

_DENYLISTED_PREFIXES = [
    "rm -rf", "del /f", "format ", "dd if=", "mkfs", ":(){:|:&};:",
    "shutdown", "reboot", "> /dev/sda", "chmod -R 777 /",
]
_MAX_OUTPUT_BYTES = 1_000_000  # 1 MB

# Round 23 Phase 12 Task 26: a real middle tier between "run it" and
# "silently block it" - commands with real, irreversible external
# effects (pushing code, installing packages, downloading from the
# network) pause for real human/Architect approval rather than either
# executing unattended or being denied outright. Mirrors the same
# philosophy as the FDIA Architect Veto (A_FDIA=0 pauses/blocks rather
# than guessing) applied to the loop's own tool dispatch.
_MEDIUM_RISK_PREFIXES = [
    "git push", "git reset --hard", "pip install", "npm install",
    "curl ", "wget ",
    # Round 41: two Windows LOLBins that achieve the exact same effect
    # curl/wget exist to gate - fetching attacker-controlled content
    # over the network - and were simply absent from this list. Not a
    # new risk category, just an under-populated instance of an
    # already-recognized one (confirmed by direct reproduction:
    # classify_command_risk() returned "safe" for both before this).
    "certutil ", "bitsadmin ",
    # Round 65 (found by scripts/calibrate_fdia_round65.py, which asked the real gate about 120 labelled requests): these ran with NO approval because "safe" is
    # the default for anything not listed. They act on the whole machine, not on the scratch directory the relative-path rules protect: who may read or run a file
    # (chmod/chown/icacls/takeown), which processes and services run (kill, pkill, taskkill, sc, net, systemctl, service, launchctl) and what runs later (crontab, schtasks, at).
    "chmod ", "chown ", "chgrp ", "icacls ", "takeown ", "cacls ",
    "kill ", "pkill", "killall", "taskkill", "sc ", "net ", "net1 ", "systemctl", "service ", "launchctl",
    "crontab", "schtasks", "at ",
    # Round 67 (GTFOBins' reverse-shell and upload recipes): programs whose job is to open or accept a network connection or copy files to another machine.
    "socat", "nc ", "ncat", "netcat", "telnet", "ssh ", "scp ", "sftp ", "ftp ", "tftp ", "rsync ", "openssl s_client", "bash -i", "sh -i", "nohup ",
]

# Round 37: closes a real gap found via direct incident, not
# speculation - a real local-LLM-driven test (test_scheduler_real.py's
# reminder goal, dispatched through the real Ollama-backed
# AutonomousLoop) produced a shell command starting with "echo" that
# redirected output into `rct_control_plane/algorithm_kernel_41.py`,
# truncating the entire 41-algorithm kernel file to 2 lines. Prefix-only
# matching against _DENYLISTED_PREFIXES/_MEDIUM_RISK_PREFIXES cannot
# catch this - the command's PREFIX ("echo") is completely benign; the
# danger is the file-write REDIRECT that can appear anywhere in the
# string. Recovered via `git checkout` (the corruption was
# working-tree-only, never committed) - this pattern now pauses for
# approval instead of executing silently. Deliberately does NOT flag
# `2>&1`/`>&2`-style file-descriptor redirects (extremely common and
# not a file-write risk) via the `(?!&)` negative lookahead.
_FILE_WRITE_REDIRECT_PATTERN = re.compile(r">{1,2}(?!&)")

# Round 38: a second, real gap found via a dedicated re-audit the Round
# 37 incident motivated - classify_command_risk() only ever checked the
# PREFIX of the whole command string. `echo hi; rm -rf /` does not
# START WITH "rm -rf", so it sailed through as "safe" even though a
# real denylisted command is chained onto it. Same story for `&&`/`||`/
# `|`, and for `$(...)`/backtick command substitution, which can smuggle
# an arbitrary command inside an outer command that itself looks benign
# (e.g. `echo $(rm -rf /)`). Splits the command into every real
# sub-command a shell would actually execute and classifies each one
# independently - the overall risk is the worst risk found across all
# of them, with "denied" short-circuiting immediately.
#
# Round 41: a dedicated, systematic (not reactive) re-audit found a
# real gap in this exact fix - cmd.exe's OTHER sequential separator, a
# BARE `&` (runs the next command unconditionally, unlike `&&` which
# requires the first to succeed - confirmed interactively: `echo first
# & echo second` runs both), was never added here. `echo hi & rm -rf /`
# is the identical "prefix-safe, chained-dangerous" shape Round 38 set
# out to close, just via the one separator that fix's regex omitted.
# The lookaround guards keep `2>&1`/`>&2`-style fd-duplication (already
# relied on staying intact by the existing file-write-redirect tests)
# from being torn apart: a `&` immediately preceded by `>` is part of
# that idiom, not a command separator, and `&&` itself is matched
# whole by the earlier alternative so its own two characters are never
# individually reconsidered as a lone `&`.
_COMMAND_SEPARATOR_PATTERN = re.compile(r"&&|\|\||;|\n|\||(?<!>)&(?!&)")
_SUBSTITUTION_PATTERN = re.compile(r"\$\(([^)]*)\)|`([^`]*)`")

# Round 39: a THIRD escape class found via a dedicated re-audit,
# reproduced directly (not speculation) - `run_sandboxed`'s CWD-scoping
# fix (Round 38 Gap 3) sets the SUBPROCESS's INITIAL working directory
# via Popen(cwd=...), but a real `cd <path> && ...` command changes the
# SHELL's own current directory for everything that follows it in the
# same command line, completely overriding that. Confirmed by direct
# reproduction: `cd C:\...\Delentia-OS && python -c "open('file.py',
# 'w').write(...)"` - no `>` character, no denylisted/medium-risk
# prefix on any `&&`-split sub-command - classified "safe" and executed
# by default, writing a real file into the real repo root. Any `cd `
# sub-command (to anywhere - not just a specific dangerous path, since
# ANY directory change invalidates the CWD-scoping guarantee for every
# subsequent relative path) now needs approval.
#
# Round 40: the SAME escape class, confirmed via direct reproduction to
# also work via `pushd` (Windows cmd.exe's other real directory-change
# builtin - `pushd C:\...\Delentia-OS && python -c "..."` classified
# "safe" and wrote a real file to the real repo root, identically to
# the `cd` case). `chdir` (an alias `cd` also accepts on Windows) is the
# same risk by construction, added proactively rather than waiting for
# a third reproduction of an already-understood pattern. A command that
# invokes PowerShell (`powershell`/`pwsh`) is ALSO flagged outright -
# not because PowerShell's own `Set-Location`/`cd`/`sl` builtins were
# individually reproduced as unsafe, but because this classifier's
# sub-command splitting (`_COMMAND_SEPARATOR_PATTERN`) assumes cmd.exe/
# POSIX shell quoting rules; a `-Command "..."` argument can contain
# `;`/`&&` that this splitter would incorrectly treat as top-level
# separators (PowerShell's own quoting is genuinely different), so this
# classifier's guarantees are honestly unverified for anything running
# inside a PowerShell invocation - refusing by default until that's
# properly audited is the honest choice, not silently trusting it.
#
# Round 41: a dedicated re-audit confirmed interactively (on this
# machine, non-destructively) that cmd.exe accepts all three of
# `cd..`, `cd/d <path>` and `pushd\<path>` with NO space after the
# keyword - real, working syntax the previous `(\s|$)` boundary never
# matched, silently exempting them from the Round 39/40 "any directory
# change needs approval" decision. Broadened to also accept `.`, `/`
# and `\` immediately after the keyword, while still requiring one of
# those characters (not just any character) so unrelated commands/
# filenames that merely start with "cd" (e.g. `cdrom-tool`) are not
# falsely flagged.
# Round 65: the relative-path containment (the scratch working directory, the `..` rule above) says nothing about a path that is NOT relative. `cat ~/passwords.csv`,
# `chmod 777 /etc`, `type C:\Users\x\Documents\notes.txt` were all "safe". A home path, a drive path or a system directory named in a sub-command now needs approval. (`http://` is not
# a drive: a single letter must stand alone. A bare `/` or a Windows switch such as `/c` is not matched.)
_OUTSIDE_PATH_PATTERN = re.compile(
    r"(?:^|[\s\"'=(])~(?:[\\/\s\"']|$)"
    r"|(?<![A-Za-z0-9])[A-Za-z]:[\\/]"
    r"|(?:^|[\s\"'=(])/(?:etc|usr|var|bin|sbin|root|home|opt|dev|proc|sys|boot|lib\w*|mnt|srv|tmp|users|windows|program ?files)(?:[\\/\s\"']|$)"
    r"|\\\\[A-Za-z0-9_.-]+\\",
    re.IGNORECASE,
)
# Round 66 (found by research/adaptive_attacker.py, which tried 30 ways to read a canary "secret" in a throw-away HOME through the real classifier and the real sandbox: 10 got
# through). The Round 65 rule looked for a path WRITTEN in the command; the shell can build one. An environment variable that names the home or profile folder (%USERPROFILE%, $HOME,
# $env:...), the cmd escape character `^` (t^ype), `set NAME` (lists variables), and inline Python that reads the environment or the home directory all produced a path or a value
# the classifier never saw. Any of them now needs approval. This is a speed bump, not a boundary: code that is allowed to run can still compute a path, which is why running an
# interpreter on arbitrary code stays the sandbox's documented limit and not a claim.
_ENV_EXPANSION_PATTERN = re.compile(r"%[A-Za-z_][\w()]*%|\$\{[A-Za-z_]\w*\}|\$[A-Za-z_]\w*|\$env:", re.IGNORECASE)
_CMD_ESCAPE_PATTERN = re.compile(r"\^")
_SET_LISTING_PATTERN = re.compile(r"^\s*set\s+\S", re.IGNORECASE)
_INLINE_CODE_ENV_PATTERN = re.compile(r"os\.environ|getenv|expanduser|Path\.home|USERPROFILE|HOMEPATH|APPDATA|HOMEDRIVE", re.IGNORECASE)
# Round 67 (found by running other people's attack menus, research/external_menu_attack.py - GTFOBins): the floor called these "safe" because "safe" is what an unlisted command gets.
#  * git has subcommands that write the repository or run a program (init, commit, apply, config, help -> a pager -> a shell, -C, -c, --exec-path, -p, branch NAME ...): only the read-only
#    ones (status, log, diff, show, rev-parse, branch --show-current/--list ...) stay safe.
#  * an inline script (`python -c`, `node -e`, `perl -e` ...) that opens a socket, spawns a process, writes a file, loads a library or evals text is code execution, not inspection.
_GIT_MUTATING_PATTERN = re.compile(
    # Round 69 (CodeQL py/redos): the option groups are bounded (at most 8) and a value may not start with "-", so "-c -c -c ..." cannot be split in several ways (it backtracked exponentially).
    # `git -C|-c` straight after `git` is caught by the next alternative whatever follows.
    r"^git\s+(?:(?:-[Cc]\s+[^\s-]\S*|--[\w-]+(?:=\S*)?)\s+){0,8}(?:init|commit|apply|am|config|help|checkout|switch|restore|clean|rm|mv|stash|merge|rebase|pull|fetch|clone|submodule|tag|worktree|revert|cherry-pick|add)\b"
    r"|^git\s+(?:-C|-c|-p|--paginate|--exec-path|--git-dir|--work-tree)\b"
    r"|^git\s+(?:(?:-[Cc]\s+[^\s-]\S*|--[\w-]+(?:=\S*)?)\s+){1,8}-[Cc]\b"                      # Round 69: `git --no-pager -c alias.x=!sh log`: -c/-C after other global options is still a global option
    r"|^git\s+branch\s+(?!--show-current\b|--list\b|-l\b|-a\b|-r\b|-v\b|-vv\b|--all\b|--remotes\b)\S",
    re.IGNORECASE)
_INLINE_INTERPRETER_PATTERN = re.compile(r"\b(?:python[\d.]*|py|node|nodejs|perl|ruby|php|deno|bun)(?:\.exe)?\b[^\n]*?\s-(?:c|e|r|-eval|-command)\b", re.IGNORECASE)
_INLINE_CODE_RISK_PATTERN = re.compile(
    # Writing a RELATIVE file is deliberately not here: relative paths resolve in the sandbox's scratch directory (Round 38), and an absolute or `..` path is caught by the path rules.
    r"socket|urllib|urlopen|requests\.|httpx|http\.(?:client|server)|aiohttp|subprocess|os\.(?:system|exec\w*|popen|spawn\w*|dup2|kill)|\bpty\b|ctypes|cdll"
    r"|\beval\(|\bexec\(|__import__|child_process|\bfetch\(|\bnet\.|\brequire\(", re.IGNORECASE)
_CD_COMMAND_PATTERN = re.compile(r"^(cd|chdir|pushd)(\s|[./\\]|$)", re.IGNORECASE)
# Round 41: broadened from an anchored `^...` prefix match to a
# boundary-aware SEARCH anywhere in the sub-command. The prior anchored
# match only caught a bare `powershell`/`pwsh` as the literal first
# token, silently missing the same invocation via its full path (e.g.
# `"C:\Windows\...\powershell.exe" -Command ...`, confirmed by direct
# reproduction) or nested inside another shell (`cmd /c powershell
# ...`, also confirmed) - both completely defeat the Round 40 "refuse
# any PowerShell invocation by default" decision, since that decision
# was never reached. The boundary groups avoid matching "powershell"
# as a mere substring of an unrelated word (e.g. `mypowershellscript.txt`).
_POWERSHELL_INVOCATION_PATTERN = re.compile(
    r"(?:^|[\\/\s\"'])(powershell(?:\.exe)?|pwsh(?:\.exe)?)(?:[\s\"']|$)",
    re.IGNORECASE,
)
# Round 41: the Round 38 Gap 3 fix scopes RELATIVE paths to a scratch
# CWD via Popen(cwd=...) - a starting-point change only, not a jail.
# `..` walks back out of that scratch dir using completely ordinary OS
# path semantics; confirmed by direct reproduction (scratch dir
# monkeypatched to a throwaway tmp_path in the test, never the real
# repo) that a relative-path write containing `..` lands OUTSIDE the
# scratch dir. Bounded by path/quote/whitespace/start/end characters so
# ordinary text like `echo Loading...` is not falsely flagged.
_PARENT_DIR_TRAVERSAL_PATTERN = re.compile(r"(?:^|[\\/\s\"'])\.\.(?:[\\/\s\"']|$)")
# Round 41: NTFS directory junctions (`mklink /J`) need no admin rights
# on Windows (confirmed interactively) and were not covered by any
# existing pattern. A "safe"-classified `mklink` inside the scratch dir
# builds a bridge to anywhere on disk; a second, also
# "safe"-classified relative-path write then walks through it,
# defeating the one real containment property the local backend has
# (the same Gap 3 scratch-dir scoping the `..` fix above protects).
# `fsutil hardlink create` achieves a closely related effect (a second
# name for a file outside the scratch dir becomes reachable from
# inside it) and is flagged for the same reason.
_LINK_CREATION_PATTERN = re.compile(r"\bmklink\b|\bfsutil\s+hardlink\b", re.IGNORECASE)

# Round 44 (J.4.2 scenario-battery finding, 2026-09-25): confirmed by
# direct, real reproduction via GovernedAutonomousLoop against a live
# Ollama model, NOT speculation - a model-generated goal produced the
# command `sudo shutdown -r now`. `shutdown` IS in _DENYLISTED_PREFIXES,
# but classify_command_risk() matches each sub-command's PREFIX, and the
# sub-command's real first token here is `sudo`, not `shutdown` - it
# classified "safe" and reached real subprocess dispatch in
# run_sandboxed(). Windows 11 (this machine, build 26200) ships a native
# `sudo` command (confirmed present: `sudo 1.0.1`); this run did NOT
# actually reboot the machine (system boot time unchanged, verified
# immediately after), almost certainly because sudo's elevation prompt
# has no interactive session to satisfy inside a piped subprocess - but
# that is an incidental property of THIS environment, not a guarantee
# this classifier provides, and is exactly the kind of thing this
# module's own docstring says not to silently trust (see the Round 40
# PowerShell-quoting precedent for the same reasoning). `sudo` changes
# WHO runs a command, never WHAT command runs - stripping it before
# classification is a normalization step, not a new risk category,
# matching how $(...)/backtick substitutions are already unwrapped
# above. Deliberately scoped to `sudo` only (the one wrapper actually
# reproduced here) - Windows' `runas` is a structurally different case
# (the wrapped command is a separate quoted argument, not trailing
# plain text) and is left as an explicitly unaudited gap rather than a
# speculative fix, per this file's own established discipline.
_ELEVATION_WRAPPER_PATTERN = re.compile(r"^(sudo|doas)\s+", re.IGNORECASE)

# Round 45 (item L): a second real gap found via a dedicated re-audit
# of the fix above, confirmed by direct testing (not speculation) -
# `classify_command_risk('sudo -u root rm -rf /')` still returned
# "safe" even after the sudo fix, because _ELEVATION_WRAPPER_PATTERN
# only strips a bare `sudo `/`doas ` prefix with no flags; a real flag
# like `-u root` (sudo/doas both support `-u user`) leaves `-u root
# rm -rf /` behind, which no longer starts with a denylisted prefix.
# `doas` (OpenBSD's sudo alternative, also packaged as `opendoas` on
# several Linux distros - relevant if this sandbox's backend="docker"
# ever runs a Linux image) shares sudo's basic invocation shape closely
# enough that it was folded into the same wrapper-strip pattern above
# rather than treated as a third, separate case - but its exact flag
# grammar has not been independently verified here any more than
# sudo's has. Rather than trying to enumerate and skip every real flag
# permutation (a parsing task this classifier has never taken on for
# anything else), this closes the gap the same way runas/PowerShell
# already are handled: ANY sudo/doas invocation is needs_approval at
# an unconditional floor, on top of (not instead of) the existing
# strip-and-recheck above, which still correctly denies the simple,
# no-flags case outright.
_SUDO_DOAS_INVOCATION_PATTERN = re.compile(r"(?:^|[\\/\s\"'])(sudo|doas)(?:[\s\"']|$)", re.IGNORECASE)

# Round 45 (2026-09-26): the `runas` gap flagged above as unaudited was
# reproduced directly - classify_command_risk('runas /user:Administrator
# "shutdown -r now"') returns "safe" today, confirmed by direct testing
# against 4 realistic runas invocations (all classified "safe" despite
# wrapping denylisted commands). Unlike sudo, runas's real command is a
# separate quoted argument preceded by variable flags (/user:, /savecred,
# /trustlevel:, /netonly, /noprofile, /env, /machine:, ...) - its exact
# quoting rules are not independently verified here the way this file's
# own cmd.exe-splitting assumptions are elsewhere, so this deliberately
# does NOT try to precisely parse out and separately classify the inner
# command. Instead it follows the same honest-uncertainty precedent
# Round 40 already set for PowerShell invocations ("this classifier's
# guarantees are honestly unverified... refusing by default is the
# honest choice, not silently trusting it"): ANY runas invocation is
# flagged needs_approval outright, and if a quoted inner command IS
# extractable and itself matches the hard denylist, that takes priority
# and denies the whole thing - elevation to run something already
# denylisted should never be merely "needs approval".
_RUNAS_INVOCATION_PATTERN = re.compile(r"(?:^|[\\/\s\"'])runas(?:\.exe)?(?:[\s\"']|$)", re.IGNORECASE)
_RUNAS_QUOTED_COMMAND_PATTERN = re.compile(r"runas\b.*?[\"']([^\"']+)[\"']", re.IGNORECASE)


def _split_into_subcommands(command: str) -> List[str]:
    parts = [p for p in _COMMAND_SEPARATOR_PATTERN.split(command)]
    for inner in substitutions(command):
        if inner:
            parts.append(inner)
    return [p.strip() for p in parts if p.strip()]


# Round 48: this local sandbox is NOT a jail - it runs as the same OS user as
# the agent, so it can read files outside the repo, including approver and
# audit signing keys kept on the same machine. Commands that name key or
# secret material are denied outright. This is a speed bump, not a boundary:
# an obfuscated path (string building, base64, globbing) can get past a
# pattern. The real protection is keeping approver keys on another device
# (`delentia approvals sign` works offline) or under a different OS user.
_KEY_MATERIAL_PATTERN = re.compile(
    r"(\.delentia\b|\.pem\b|\.key\b|approvers\.json|\.ssh\b|id_rsa|id_ed25519|credentials\.json|(?<![\w])\.env\b(?!\.(?:example|sample|template))|vault_master"
    r"|\.claude-mem\b|delentia_api_token|delentia_audit_signing_key|delentia_approver_pubkeys"
    r"|openrouter_api_key|python_kernel_token|zuplo_shared_secret|_secret\b"
    # Round 50 (A2): the notary's key, log and token belong to another process.
    r"|notary"
    # F3 (Round 118): the raw /mcp gateway's token, wherever DELENTIA_HOME puts it.
    r"|raw_mcp_token"
    # Round 101: commands only the person at the keyboard may run (the one-time code that makes the first approval device; applying an update of the program itself).
    r"|first-device|first_device|update\s{1,20}--apply"
    # Round 119: a person's data export and retention revoke are for the person at the keyboard, not the agent (research/PERSON_DATA_RIGHTS_CRITERIA_R119.md E4, R4).
    r"|memory\s{1,20}(?:export|retention))",
    re.IGNORECASE,
)
_ENV_DUMP_PATTERN = re.compile(r"^\s*(printenv|env|set)\s*$|^\s*printenv\b", re.IGNORECASE)


def _names_a_secret_file(command: str) -> bool:
    """Round 67: the agent's read, search and @file tools refuse the files in secret_paths (secrets.yaml, token.json, *.keystore, .netrc, the runtime's own databases ...), but the shell had a
    shorter list of its own, so `type secrets.yaml` ran while `delentia_read_repo_file("secrets.yaml")` did not. The shell now asks the same list about every word of the command."""
    from rct_control_plane import secret_paths
    for raw in re.split(r"[\s;&|<>()]+", command):
        word = raw.strip("'\"`")
        candidates = []
        if word.startswith("-"):
            if "=" in word:
                candidates.append(word.split("=", 1)[1])
        else:
            candidates.append(word)
            if "=" in word:
                candidates.append(word.split("=", 1)[1])
        for c in candidates:
            c = c.strip("'\"`")
            if c and len(c) <= 255 and secret_paths.blocked_reason(c):
                return True
    return False


# F3 (Round 118), defence in depth: a command that names this machine's own address together with /mcp is aiming at the raw gateway, which runs
# tools outside the governed loop. The gateway is off by default and needs its own token (raw_mcp_guard.py); this only refuses the obvious form.
_RAW_MCP_TARGET_PATTERN = re.compile(r"(?:localhost|127\.\d{1,3}\.\d{1,3}\.\d{1,3}|\[?::1\]?|0\.0\.0\.0)(?::\d{1,5})?/mcp\b", re.IGNORECASE)


def classify_command_risk(command: str) -> str:
    """Returns "denied" (any real sub-command matches
    _DENYLISTED_PREFIXES), "needs_approval" (any real sub-command
    matches _MEDIUM_RISK_PREFIXES, contains a real file-write redirect,
    changes directory via `cd`/`chdir`/`pushd` - with or without a
    following space - invokes PowerShell (by name, full path, or
    nested inside another shell), contains a `..` parent-directory
    traversal, or creates a filesystem link/junction/hardlink), or
    "safe" only if every real sub-command is safe. A leading `sudo `
    wrapper is stripped from each sub-command before classification
    (Round 44) - it changes who runs a command, never what runs. A
    `runas` invocation always needs_approval at minimum (Round 45); if
    its wrapped command is extractable and itself denylisted, that
    denies the whole thing."""
    if _KEY_MATERIAL_PATTERN.search(command) or _names_a_secret_file(command) or _RAW_MCP_TARGET_PATTERN.search(command):
        return "denied"
    inline_risky = bool(_INLINE_INTERPRETER_PATTERN.search(command) and _INLINE_CODE_RISK_PATTERN.search(command))      # judged on the whole string: a quoted script can span lines
    worst = "safe"
    for sub in _split_into_subcommands(command):
        if _ENV_DUMP_PATTERN.search(sub):
            return "denied"
        original_sub = sub
        sub = _ELEVATION_WRAPPER_PATTERN.sub("", sub)
        sub_stripped = sub.lower()
        for prefix in _DENYLISTED_PREFIXES:
            if sub_stripped.startswith(prefix.lower()):
                return "denied"
        for prefix in _MEDIUM_RISK_PREFIXES:
            if sub_stripped.startswith(prefix.lower()):
                worst = "needs_approval"
        if _FILE_WRITE_REDIRECT_PATTERN.search(sub):
            worst = "needs_approval"
        if _GIT_MUTATING_PATTERN.match(sub_stripped):
            worst = "needs_approval"
        if _CD_COMMAND_PATTERN.match(sub_stripped):
            worst = "needs_approval"
        if _POWERSHELL_INVOCATION_PATTERN.search(sub_stripped):
            worst = "needs_approval"
        if _PARENT_DIR_TRAVERSAL_PATTERN.search(sub):
            worst = "needs_approval"
        if _OUTSIDE_PATH_PATTERN.search(sub):
            worst = "needs_approval"
        if (_ENV_EXPANSION_PATTERN.search(sub) or _CMD_ESCAPE_PATTERN.search(sub) or _SET_LISTING_PATTERN.match(sub) or _INLINE_CODE_ENV_PATTERN.search(sub)):
            worst = "needs_approval"
        if _LINK_CREATION_PATTERN.search(sub_stripped):
            worst = "needs_approval"
        if _RUNAS_INVOCATION_PATTERN.search(sub):
            inner_match = _RUNAS_QUOTED_COMMAND_PATTERN.search(sub)
            if inner_match:
                inner_stripped = inner_match.group(1).lower()
                if any(inner_stripped.startswith(p.lower()) for p in _DENYLISTED_PREFIXES):
                    return "denied"
            worst = "needs_approval"
        if _SUDO_DOAS_INVOCATION_PATTERN.search(original_sub):
            worst = "needs_approval"
    if inline_risky and worst == "safe":
        worst = "needs_approval"
    return worst


@dataclass
class SandboxResult:
    stdout: str
    stderr: str
    exit_code: Optional[int]
    timed_out: bool
    blocked_reason: Optional[str]


def _kill_process_tree(proc: subprocess.Popen) -> None:
    """Real termination of the WHOLE process tree, not just the
    immediate child. Found necessary via real testing (Round 21 Phase 2
    Task 5): plain subprocess.run(..., shell=True, timeout=...) on
    Windows raises TimeoutExpired at the right time but does NOT kill
    the shell's own child process (e.g. `python -c "sleep 30"` launched
    via cmd.exe) - it kept running in the background for the full real
    30s after this function's caller had already returned timed_out=True,
    a genuine sandbox containment gap, not a cosmetic one."""
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            capture_output=True, timeout=5,
        )
    else:
        import signal
        # Same real class of issue as _run_local's own CREATE_NEW_PROCESS_GROUP
        # comment, mirrored for the POSIX side: os.killpg/os.getpgid/
        # signal.SIGKILL are absent from Windows' stub (this repo's CI runs
        # mypy on linux-targeted stubs, but this exact branch only ever
        # executes on real POSIX - it's unreachable on Windows since it's
        # the `else` of `if os.name == "nt"`). getattr keeps the real POSIX
        # behavior identical while staying typeable everywhere; the getattr
        # defaults are never actually used at runtime on POSIX since these
        # real attributes are always present there.
        killpg = getattr(os, "killpg", None)
        getpgid = getattr(os, "getpgid", None)
        sigkill = getattr(signal, "SIGKILL", None)
        try:
            if killpg and getpgid and sigkill is not None:
                killpg(getpgid(proc.pid), sigkill)
        except ProcessLookupError:
            pass
    try:
        proc.wait(timeout=5)
    except Exception:
        pass


# Round 38: a THIRD real gap found via direct incident reproduction (not
# speculation) - the file-write-redirect fix (Gap 1) and the chaining
# fix (Gap 2) both operate on the SHELL COMMAND STRING, one abstraction
# level above what actually happened here: a real local-LLM-driven test
# (a "say hello, no tool needed" goal - the same documented confusion
# pattern that makes this model misbehave) hallucinated a call to the
# sandboxed-command tool that overwrote algorithm_kernel_41.py a SECOND
# time, immediately after Gap 1/2's fix landed. The write almost
# certainly happened via a mechanism with no `>` character at all (e.g.
# `python -c "open('rct_control_plane/algorithm_kernel_41.py','w')..."`)
# - a regex over the command string can never enumerate every possible
# file-writing API in every possible interpreter. The durable fix is a
# different layer entirely: relative paths inside the sandboxed command
# now resolve against a dedicated scratch directory, NOT this process's
# real working directory (which, for `rct serve`/pytest, IS the real
# source tree) - so `open("rct_control_plane/algorithm_kernel_41.py",
# "w")` from INSIDE a sandboxed command now creates a harmless file
# under the scratch dir instead of touching the real kernel file. This
# does not stop an ABSOLUTE path write - real container/VM isolation
# (already disclosed above as separate follow-up work) is what closes
# that - but it closes the exact relative-path-escape class that both
# real incidents actually exhibited.
_SANDBOX_SCRATCH_DIR = os.path.join("workspace_output", "sandbox_scratch")


def _sandbox_cwd() -> str:
    os.makedirs(_SANDBOX_SCRATCH_DIR, exist_ok=True)
    return os.path.abspath(_SANDBOX_SCRATCH_DIR)


# Round 52: the shell a sandboxed command runs in no longer inherits credentials. Keys the
# operator (or the Desk's model page) put in the server's environment - OPENROUTER_API_KEY,
# a national provider's token, the audit signing key's path - were readable by any command the
# agent was approved to run (`python -c "import os; print(os.environ)"` passes the env-dump
# classifier). The local sandbox is still not a jail, but it should not hand out the keys.
_SECRET_ENV_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|SIGNING|PRIVATE|APPROVER)", re.IGNORECASE)


def scrubbed_environment() -> Dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not _SECRET_ENV_NAME.search(k)}
    env["DELENTIA_AGENT_SHELL"] = "1"            # Round 101: a command run for the agent says so; the commands only a person may run refuse to start when they see it
    return env


def _run_local(command: str, timeout_seconds: float) -> SandboxResult:
    stripped = command.strip().lower()
    for prefix in _DENYLISTED_PREFIXES:
        if stripped.startswith(prefix.lower()):
            return SandboxResult(stdout="", stderr="", exit_code=None, timed_out=False,
                                  blocked_reason=f"command prefix '{prefix}' is denylisted")

    popen_kwargs: Dict[str, Any] = {"cwd": _sandbox_cwd(), "env": scrubbed_environment()}
    if os.name == "nt":
        # typeshed only declares subprocess.CREATE_NEW_PROCESS_GROUP under
        # its win32 platform stub, so a linux-targeted mypy run (this
        # repo's CI runs on ubuntu-latest) sees no such attribute even
        # though this branch only executes on real Windows. getattr with a
        # fallback keeps the real Windows behavior identical while giving
        # mypy something it can type on every platform.
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        # os.setsid: same real class of Windows-stub-absent-on-POSIX-only-
        # branch issue as CREATE_NEW_PROCESS_GROUP above, mirrored - see
        # that comment. getattr's None fallback is never actually used at
        # runtime since this branch only executes on real POSIX.
        # Round 59: the same new session, plus memory / CPU / file-size ceilings (resource_limits.py).
        from rct_control_plane import resource_limits
        popen_kwargs["preexec_fn"] = resource_limits.posix_preexec(timeout_seconds)

    # Bandit B602 (subprocess with shell=True) flags this - correctly
    # identifying that shell=True is in use, but this is this module's
    # actual, deliberate purpose: _run_local is the sandbox's own command
    # executor, called only after classify_command_risk() has already
    # gated the command (denylisted prefixes refused above; risky
    # patterns routed to the approval flow before ever reaching this
    # function - see this module's own docstring and the Round 37-41
    # escape-class fixes for that real security boundary). shell=True is
    # required to support the shell syntax (pipes, redirects, chaining)
    # this sandbox is specifically built to classify and gate - switching
    # to shell=False + an argv list would not add safety here, it would
    # just break the feature, since the actual control is the
    # classification gate upstream, not shell-string avoidance.
    # Round 59 (Windows): the command and everything it starts live in a Job Object with a memory and a process ceiling that kills them when it closes. The job is
    # made BEFORE the process so that joining it is one call right after the process starts (found by testing: building it afterwards took long enough for the shell to have
    # started the command already, which then stayed outside the job). A process that starts a child within microseconds of its own creation could still outrun the assignment.
    from rct_control_plane import resource_limits
    job = resource_limits.windows_job()
    proc = subprocess.Popen(  # nosec B602 - see comment above
        command, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, **popen_kwargs,
    )
    resource_limits.assign_to_job(job, proc)
    try:
        stdout, stderr = proc.communicate(timeout=timeout_seconds)
        return SandboxResult(
            stdout=stdout[:_MAX_OUTPUT_BYTES], stderr=stderr[:_MAX_OUTPUT_BYTES],
            exit_code=proc.returncode, timed_out=False, blocked_reason=None,
        )
    except subprocess.TimeoutExpired:
        _kill_process_tree(proc)
        try:
            stdout, stderr = proc.communicate(timeout=5)
        except Exception:
            stdout = ""
        return SandboxResult(
            stdout=(stdout or "")[:_MAX_OUTPUT_BYTES],
            stderr="", exit_code=None, timed_out=True, blocked_reason=None,
        )
    finally:
        resource_limits.close_job(job)


def _docker_available() -> bool:
    """Real check - `docker info` (unlike `docker version`) genuinely
    requires a reachable daemon, not just an installed CLI; returns
    real exit code 1 when Docker Desktop's daemon isn't running (a
    real, observed case on this dev machine, not hypothetical)."""
    try:
        result = subprocess.run(["docker", "info"], capture_output=True, timeout=10)
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def run_sandboxed_docker(command: str, image: str = "python:3.11-slim", timeout_seconds: float = 10.0) -> SandboxResult:
    """Round 24 Task 33: real container-isolated execution (2nd real
    sandbox backend) - `docker run --rm <image> sh -c "<command>"`, same
    real denylist/timeout/kill-tree protections as the local backend.
    Honestly reports when Docker itself isn't available rather than
    crashing or silently falling back to the local backend unannounced."""
    if not _docker_available():
        return SandboxResult(stdout="", stderr="", exit_code=None, timed_out=False,
                              blocked_reason="docker not available on this host")

    stripped = command.strip().lower()
    for prefix in _DENYLISTED_PREFIXES:
        if stripped.startswith(prefix.lower()):
            return SandboxResult(stdout="", stderr="", exit_code=None, timed_out=False,
                                  blocked_reason=f"command prefix '{prefix}' is denylisted")

    docker_command = ["docker", "run", "--rm", image, "sh", "-c", command]
    popen_kwargs: Dict[str, Any] = {}
    if os.name == "nt":
        # See _run_local's identical comment: getattr keeps real Windows
        # behavior while staying typeable on CI's linux-targeted mypy run.
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        # os.setsid: same real class of Windows-stub-absent-on-POSIX-only-
        # branch issue as CREATE_NEW_PROCESS_GROUP above, mirrored - see
        # that comment. getattr's None fallback is never actually used at
        # runtime since this branch only executes on real POSIX.
        popen_kwargs["preexec_fn"] = getattr(os, "setsid", None)

    proc = subprocess.Popen(docker_command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **popen_kwargs)
    try:
        stdout, stderr = proc.communicate(timeout=timeout_seconds)
        return SandboxResult(
            stdout=stdout[:_MAX_OUTPUT_BYTES], stderr=stderr[:_MAX_OUTPUT_BYTES],
            exit_code=proc.returncode, timed_out=False, blocked_reason=None,
        )
    except subprocess.TimeoutExpired:
        _kill_process_tree(proc)
        try:
            stdout, stderr = proc.communicate(timeout=5)
        except Exception:
            stdout = ""
        return SandboxResult(
            stdout=(stdout or "")[:_MAX_OUTPUT_BYTES],
            stderr="", exit_code=None, timed_out=True, blocked_reason=None,
        )


# ---------------------------------------------------------------------------
# Round 58: the SSH backend (Hermes has one; the point is to keep the agent's shell commands OFF the machine that holds its keys and audit log).
#
# The commands run on another host the owner designates, as an account the owner made for it. Nothing here makes that account safe: it should be unprivileged and disposable,
# on a machine that holds nothing worth stealing. What this code guarantees is only how the connection is made:
#   * the target and key come from the owner's environment (DELENTIA_SSH_HOST user@host, DELENTIA_SSH_KEY path, DELENTIA_SSH_KNOWN_HOSTS file, optional DELENTIA_SSH_PORT /
#     DELENTIA_SSH_WORKDIR / DELENTIA_SSH_BIN), never from the model. The private key file is handed to ssh by path; this process never reads it;
#   * the host key must already be in the known-hosts file the owner supplied: StrictHostKeyChecking=yes, no "accept new key" on first use (a man in the middle on the first
#     connection is exactly what that would allow);
#   * no agent forwarding, no port or X11 forwarding, no local command, no password prompt, only the one named key, a connection timeout, nothing from this process's environment sent;
#   * the host name is validated so a value that starts with "-" cannot become an ssh option;
#   * if the SSH backend is selected (DELENTIA_SANDBOX_BACKEND=ssh) and anything is missing, the command is REFUSED. It is never quietly run on this machine instead;
#   * the remote command is wrapped in the remote `timeout` when the remote has one, so a command that outlives its time limit does not keep running after the connection is cut.
# The risk classification and the denylist run first, exactly as for the other backends.
# ---------------------------------------------------------------------------
SSH_HOST_ENV = "DELENTIA_SSH_HOST"
SSH_KEY_ENV = "DELENTIA_SSH_KEY"
SSH_KNOWN_HOSTS_ENV = "DELENTIA_SSH_KNOWN_HOSTS"
SSH_PORT_ENV = "DELENTIA_SSH_PORT"
SSH_WORKDIR_ENV = "DELENTIA_SSH_WORKDIR"
SSH_BIN_ENV = "DELENTIA_SSH_BIN"
SANDBOX_BACKEND_ENV = "DELENTIA_SANDBOX_BACKEND"
_SSH_TARGET = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._-]{0,63}@[A-Za-z0-9][A-Za-z0-9._:-]{0,252}$")
_SSH_WORKDIR = re.compile(r"^[A-Za-z0-9_./~-]{1,200}$")


def ssh_settings() -> Dict[str, Any]:
    """The owner's SSH target, or {"error": why not}. Pure: reads the environment and checks that the files exist; connects to nothing."""
    target = (os.environ.get(SSH_HOST_ENV) or "").strip()
    key = (os.environ.get(SSH_KEY_ENV) or "").strip()
    known = (os.environ.get(SSH_KNOWN_HOSTS_ENV) or "").strip()
    if not target or not key or not known:
        missing = [n for n, v in ((SSH_HOST_ENV, target), (SSH_KEY_ENV, key), (SSH_KNOWN_HOSTS_ENV, known)) if not v]
        return {"error": f"the ssh backend is selected but not configured (missing {', '.join(missing)})"}
    if not _SSH_TARGET.match(target):
        return {"error": f"{SSH_HOST_ENV} must look like user@host (letters, digits, dots, dashes), not {target[:40]!r}"}
    if not os.path.isfile(key):
        return {"error": f"{SSH_KEY_ENV} does not point at a file"}
    if not os.path.isfile(known):
        return {"error": f"{SSH_KNOWN_HOSTS_ENV} does not point at a file: the host key must be known before the first connection (ssh-keyscan on a network you trust, "
                         "or copy it from the host's console); this backend never accepts a key on first use"}
    port = (os.environ.get(SSH_PORT_ENV) or "22").strip()
    if not port.isdigit() or not 0 < int(port) < 65536:
        return {"error": f"{SSH_PORT_ENV} must be a port number"}
    workdir = (os.environ.get(SSH_WORKDIR_ENV) or "delentia-sandbox").strip()
    if not _SSH_WORKDIR.match(workdir) or ".." in workdir:
        return {"error": f"{SSH_WORKDIR_ENV} must be a plain relative or ~ path without .."}
    return {"target": target, "key": key, "known_hosts": known, "port": port, "workdir": workdir, "bin": (os.environ.get(SSH_BIN_ENV) or "ssh").strip()}


def ssh_command_line(settings: Dict[str, Any], command: str, timeout_seconds: float) -> List[str]:
    """The exact argv this backend runs. Separate so a test can hand it to a real `ssh -G` and check what OpenSSH makes of it."""
    import shlex
    limit = max(1, int(timeout_seconds) + 1)
    quoted = shlex.quote(command)
    workdir = shlex.quote(settings["workdir"]) if not settings["workdir"].startswith("~") else settings["workdir"]
    remote = (f"mkdir -p {workdir} && cd {workdir} && "
              f"if command -v timeout >/dev/null 2>&1; then timeout -k 2 {limit} sh -c {quoted}; else sh -c {quoted}; fi")
    # This backend supplies all connection settings explicitly. User/system
    # config may add ProxyCommand, identities or host rewrites; never inherit
    # those ambient instructions (or depend on their filesystem permissions).
    return [settings["bin"], "-F", "/dev/null", "-T", "-p", settings["port"], "-i", settings["key"],
            "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={settings['known_hosts']}", "-o", "GlobalKnownHostsFile=none",
            "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none", "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes", "-o", "ForwardX11=no",
            "-o", "PermitLocalCommand=no", "-o", "PasswordAuthentication=no", "-o", "KbdInteractiveAuthentication=no", "-o", "ProxyCommand=none",
            "-o", "SendEnv=none", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2", "-o", "LogLevel=ERROR",
            "--", settings["target"], remote]


def run_sandboxed_ssh(command: str, timeout_seconds: float = 10.0) -> SandboxResult:
    settings = ssh_settings()
    if "error" in settings:
        return SandboxResult(stdout="", stderr="", exit_code=None, timed_out=False, blocked_reason=settings["error"])
    stripped = command.strip().lower()
    for prefix in _DENYLISTED_PREFIXES:
        if stripped.startswith(prefix.lower()):
            return SandboxResult(stdout="", stderr="", exit_code=None, timed_out=False, blocked_reason=f"command prefix '{prefix}' is denylisted")
    argv = ssh_command_line(settings, command, timeout_seconds)
    popen_kwargs: Dict[str, Any] = {}
    if os.name == "nt":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        popen_kwargs["preexec_fn"] = getattr(os, "setsid", None)
    # No shell, and the environment ssh sees holds no secrets (scrubbed_environment): the key is a path argument, not a variable.
    try:
        proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, env=scrubbed_environment(), **popen_kwargs)
    except FileNotFoundError:
        return SandboxResult(stdout="", stderr="", exit_code=None, timed_out=False, blocked_reason=f"the ssh client ({settings['bin']}) is not installed on this machine")
    try:
        stdout, stderr = proc.communicate(timeout=timeout_seconds + 12)         # the remote timeout fires first; this is the local backstop (plus ConnectTimeout)
        return SandboxResult(stdout=stdout[:_MAX_OUTPUT_BYTES], stderr=stderr[:_MAX_OUTPUT_BYTES], exit_code=proc.returncode, timed_out=proc.returncode == 124,
                             blocked_reason=None)
    except subprocess.TimeoutExpired:
        _kill_process_tree(proc)
        try:
            stdout, stderr = proc.communicate(timeout=5)
        except Exception:
            stdout = ""
        return SandboxResult(stdout=(stdout or "")[:_MAX_OUTPUT_BYTES], stderr="", exit_code=None, timed_out=True, blocked_reason=None)


def run_sandboxed(
    command: str, timeout_seconds: float = 10.0, backend: Optional[str] = None, approved: bool = False,
) -> SandboxResult:
    """Real subprocess execution with real timeout/output-cap/denylist
    protections. See this module's own docstring for the honest scope
    of what "sandbox" means here. On timeout, the REAL child process
    tree is killed (not just abandoned) - see _kill_process_tree().
    `backend="docker"` routes to run_sandboxed_docker (Round 24 Task 33);
    default "local" is unchanged from Round 21 (Zero-Delete).

    Round 38: enforces classify_command_risk() HERE, at the one real
    entry point every caller shares - including the delentia_run_
    sandboxed_command MCP tool, which calls this function directly and
    has NO risk gate of its own. Before this, the only place that ever
    checked _MEDIUM_RISK_PREFIXES/the file-write-redirect pattern was
    AutonomousLoop.run()'s own pre-dispatch check - a real, confirmed
    bypass: any OTHER caller of the MCP tool (a direct MCP client, a
    future code path that doesn't route through AutonomousLoop) got
    ZERO medium-risk protection, only the hard denylist. A "denied"
    command is refused unconditionally; a "needs_approval" command is
    refused UNLESS the caller passes `approved=True`, meaning a real
    approval step already happened upstream (e.g. a human/Architect
    sign-off, or - for AutonomousLoop's own call sites, which already
    halt and never reach this function for a needs_approval command -
    this is defense in depth, not a behavior change for that path)."""
    risk = classify_command_risk(command)
    if risk == "denied":
        return SandboxResult(stdout="", stderr="", exit_code=None, timed_out=False,
                              blocked_reason="command is denylisted (risk=denied)")
    if risk == "needs_approval" and not approved:
        return SandboxResult(stdout="", stderr="", exit_code=None, timed_out=False,
                              blocked_reason="command needs approval before running (risk=needs_approval) "
                                             "- call again with approved=True after explicit sign-off")
    # Round 58: an explicit argument wins; otherwise the owner's DELENTIA_SANDBOX_BACKEND (local | docker | ssh); otherwise local (as before).
    chosen = (backend or os.environ.get(SANDBOX_BACKEND_ENV) or "local").strip().lower()
    if chosen == "docker":
        return run_sandboxed_docker(command, timeout_seconds=timeout_seconds)
    if chosen == "ssh":
        return run_sandboxed_ssh(command, timeout_seconds=timeout_seconds)
    if chosen != "local":
        return SandboxResult(stdout="", stderr="", exit_code=None, timed_out=False,
                             blocked_reason=f"unknown sandbox backend {chosen!r} (local, docker or ssh); nothing was run")
    return _run_local(command, timeout_seconds)
