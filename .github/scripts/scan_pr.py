#!/usr/bin/env -S python3 -I
"""scan_pr.py BASE HEAD: look for signs of a malicious change in what HEAD adds since BASE.

Run by .github/workflows/scan.yml. Reads git objects only: nothing of the pull request is checked out or run.
A finding ("::error::") fails the scan: things an honest change to this project does not need. A note
("::notice::") does not: places where a harmful change would do the most, to be read with care.
It knows only the tricks listed here. A clean scan is no proof that a change is safe; a person still reads it.
"""
import re
import subprocess
import sys

# characters that show code in another order than it runs, or do not show at all ("Trojan Source"); tabs are fine
HIDDEN = re.compile("[\u00ad\u061c\u115f\u1160\u180e\u200b-\u200f\u2028-\u202e\u2060-\u2069\u3164\ufeff\uffa0"
                    "\U000e0000-\U000e007f\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
FAR_RIGHT = re.compile(r"\S[ \t]{120,}\S")
LONG_LINE = 1500
# files that a program on the reader's computer runs or obeys when the folder is opened
AUTORUN = re.compile(r"(^|/)(\.claude|\.vscode|\.idea|\.cursor|\.devcontainer|\.husky)/|"
                     r"(^|/)(\.mcp\.json|\.envrc|\.gitmodules|\.gitattributes|\.cursorrules|package\.json|conftest\.py|"
                     r"sitecustomize\.py|usercustomize\.py)$|\.pth$")
SHELL = r"(?:sudo\s+)?(?:env\s+)?(?:/(?:usr/)?bin/)?(?:ba|z|da|fi)?sh\b|(?:sudo\s+)?python3?\b"
COMMANDS = {
    "a download is run at once": re.compile(rf"\b(?:curl|wget)\b[^#\n]*\|\s*(?:{SHELL})|"
                                            rf"(?:{SHELL})[^#\n]*(?:<\(|\$\()\s*(?:curl|wget)\b"),
    "encoded text is run": re.compile(rf"\b(?:base64|base32|xxd|openssl)\b[^#\n]*\|\s*(?:{SHELL})|"
                                      r"\b(?:eval|exec)\s*\(\s*(?:\w+\.)*(?:b64decode|fromhex|decompress|atob)\b"),
    "a raw network connection from a shell": re.compile(r"/dev/(?:tcp|udp)/|\b(?:nc|ncat|socat)\b[^#\n]*\s(?:-e|-c|exec:)",
                                                        re.I),
}
WORKFLOW = {
    "an action that is not pinned to a commit": re.compile(r"^\s*(?:-\s*)?uses:\s*(?!\./)(?!\S+@[0-9a-f]{40}(?:\s|$))\S+"),
    "a workflow with the rights of the repository": re.compile(r"\bpull_request_target\b|\bworkflow_run\b"),
    "a workflow that asks for write rights": re.compile(r"^\s*(?:[\w-]+:\s*write|permissions:\s*write-all)\b"),
    "text from outside inside a command": re.compile(r"\$\{\{[^}]*github\.(?:head_ref|event\.(?:issue|pull_request|comment|"
                                                    r"review|head_commit)[\w.]*\.(?:title|body|ref|label|message|name))"),
}
MAGIC = {"png": rb"\x89PNG\r\n\x1a\n", "jpg": rb"\xff\xd8\xff", "jpeg": rb"\xff\xd8\xff", "gif": rb"GIF8[79]a",
         "webp": rb"RIFF.{4}WEBP", "ttf": rb"\x00\x01\x00\x00|true", "otf": rb"OTTO"}
SENSITIVE = {
    "runs in CI": re.compile(r"^\.github/"),
    "the installer": re.compile(r"^(install\.sh|tools/install\.py)$"),
    "handles a password": re.compile(r"^sleepylock|polkit/|Launcher\.qml$"),
    "tells an agent what to do": re.compile(r"(^|/)(AGENTS|CLAUDE|GEMINI)\.md$|^docs/agents/"),
}
NOTE_LINE = {
    "names a secret": re.compile(r"\bsecrets\.\w+"),
    "asks for more rights": re.compile(r"\b(?:sudo|pkexec|doas|setuid)\b"),
    "a new address": re.compile(r"https?://[^\s\"'`<>)]+"),
}
TEXT_ABOUT_CODE = re.compile(r"\.(md|txt)$")


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, check=True, timeout=120).stdout


def changed(base, head):
    """(mode, blob, path) of every file HEAD adds or changes; -z keeps odd names whole"""
    fields = git("diff-tree", "-r", "-z", "--no-renames", "--diff-filter=d", base, head).decode("utf-8", "surrogateescape").split("\0")
    for meta, path in zip(fields[::2], fields[1::2]):
        _, mode, _, blob, _ = meta.lstrip(":").split(" ")
        yield mode, blob, path


def added(base, head, path):
    """(line number, text) of the lines HEAD adds to a file"""
    out = git("diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--text", "--unified=0", base, head, "--",
              f":(literal){path}").decode("utf-8", "replace")
    number = 0
    in_hunk = False
    # only "\n" ends a line here: splitlines() would also cut at the hidden characters this looks for
    for line in out.split("\n"):
        hunk = re.match(r"@@ -\S+ \+(\d+)", line)
        if hunk:
            number, in_hunk = int(hunk[1]), True
        elif in_hunk and line.startswith("+"):
            yield number, line[1:].removesuffix("\r")
            number += 1


def scan(base, head):
    """([(path, line, text)] findings, the same for notes)"""
    findings, notes = [], []
    for mode, blob, path in changed(base, head):
        for why, pattern in SENSITIVE.items():
            if pattern.search(path):
                notes.append((path, 0, why))
        if HIDDEN.search(path) or "\n" in path:
            findings.append((path, 0, "a file name with hidden characters"))
        if AUTORUN.search(path):
            findings.append((path, 0, "a file that programs run or obey when the folder is opened"))
        if mode == "160000":
            findings.append((path, 0, "a submodule: code from another repository"))
            continue
        if mode == "120000":
            findings.append((path, 0, "a symbolic link"))
            continue
        ext = path.rsplit(".", 1)[-1].lower()
        data = git("cat-file", "blob", blob)
        if ext in MAGIC:
            if not re.match(MAGIC[ext], data, re.S):
                findings.append((path, 0, f"not a real .{ext} file"))
            continue
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            findings.append((path, 0, "a binary file, which nobody can review"))
            continue
        workflow = path.startswith(".github/") and ext in ("yml", "yaml")
        for number, line in added(base, head, path):
            hidden = HIDDEN.search(line)
            if hidden:
                findings.append((path, number, f"a hidden character, U+{ord(hidden[0]):04X}"))
            if FAR_RIGHT.search(line):
                findings.append((path, number, "text pushed out of sight by spaces"))
            if len(line) > LONG_LINE and not TEXT_ABOUT_CODE.search(path):
                findings.append((path, number, f"a line of {len(line)} characters"))
            if not TEXT_ABOUT_CODE.search(path):
                findings += [(path, number, why) for why, p in COMMANDS.items() if p.search(line)]
                notes += [(path, number, why) for why, p in NOTE_LINE.items() if p.search(line)]
            if workflow:
                findings += [(path, number, why) for why, p in WORKFLOW.items() if p.search(line)]
    return findings, notes


def say(kind, path, line, text):
    # a file name is the author's text: nothing in it may end this line or start another command
    name = re.sub(r"[^\w./ -]", "?", path, flags=re.A)[:200]
    print(f"::{kind}::{name}{f':{line}' if line else ''}: {text}")


def main():
    if len(sys.argv) != 3 or not all(re.fullmatch(r"[0-9a-f]{40}", a) for a in sys.argv[1:]):
        print("usage: scan_pr.py BASE HEAD (full commit ids)", file=sys.stderr)
        return 2
    findings, notes = scan(*sys.argv[1:])
    for f in findings:
        say("error", *f)
    for n in notes[:50]:
        say("notice", *n)
    print(f"scan: {len(findings)} findings, {len(notes)} places to read with care. A clean scan is no proof.")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
