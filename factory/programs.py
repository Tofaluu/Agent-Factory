"""Names a command that runs nothing from the list in activity.py, so that no time disappears without a word:
"Rscript fit.R" by the program and its file, "psql -c ..." as "psql …", because two of those can do different things."""

import json
import re

ANY = " …"  # ends a name that says nothing about what the program was to do
# These only look, move files or steer the shell. Their time counts as running, without a name.
QUIET = """
cat head tail sed awk grep egrep rg find fd ls ll dir tree wc sort uniq cut tr diff cmp comm stat file du df
less more echo printf print pwd cd pushd popd mkdir rmdir rm cp mv ln touch chmod chown tee xargs basename
dirname realpath readlink which where type export set unset source alias read test true false exit return
break continue wait sleep date env id whoami uname hostname ps kill pkill taskkill tasklist jobs nproc free
top jq yq column paste seq yes clear history git python python3 py node bash sh zsh pwsh powershell cmd
ssh-add eval exec if then else elif fi for while until do done case esac in function select foreach switch try
catch finally param throw trap local declare await const let var text store load import from def class
assert del
"""
QUIET = frozenset(QUIET.split())
BEFORE = re.compile(
    r"(?:\w+=\S*|env|sudo|time|nohup|command|call|start|then|do|else|!|&|\(|\{|timeout(?: -\S+)* \S+|(?:npx|bunx|uvx|uv run|poetry run|bundle exec)(?: -\S+)*)\s+"
)
QUOTED = re.compile(r"\"(?:[^\"\\]|\\.)*\"|'[^']*'")
GIVEN = re.compile(
    r"\b(?:cmd|command)[\"']?\s*:\s*(\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|`(?:[^`\\]|\\.)*`)"
)
POURED = re.compile(r"\)\(\s*(`(?:[^`\\]|\\.)*`)")
SCRIPT = re.compile(
    r"\w[\w.-]*\.(?:r|rmd|qmd|jl|sql|lua|pl|rb|php|m?[jt]s|sh|ps1|py|scala|kts?|clj|exs?|do|sas|m|f90|tf|nf|smk|ipynb|tex|hs|ml|go|rs|c|cc|cpp|java|swift|dart|ya?ml)",
    re.I,
)
INSIDE = re.compile(r"\$\([^()]*\)|`[^`\n]*`")  # its answer is only a part of the command


def shell(given):
    """The command inside a call of Codex, which is often a piece of JavaScript or JSON around it."""
    if (m := GIVEN.search(given) or POURED.search(given)) and "${" not in m[1]:
        try:
            return json.loads(m[1]) if m[1][0] == '"' else m[1][1:-1]
        except ValueError:
            return m[1][1:-1]
    return "" if re.match(r"\s*(?:[{\[]|await\b|const\b|let\b|var\b|text\(|//)", given) else given


def named(command):
    """The first program of note, and whether its name tells what it did."""
    whole = QUOTED.sub(lambda m: re.sub(r"[\s;&|()=]+", "_", m[0][1:-1]), INSIDE.sub("_", command))
    vague = None
    for part in re.split(r"[;\n|]+|&&", whole):
        part = part.strip() + " "
        while m := BEFORE.match(part):
            part = part[m.end() :]
        words = part.split()
        if not words or "=" in words[0] or words[1:2] and words[1][0] in "=+(":
            continue  # nothing, or an assignment
        program = re.split(r"[\\/]", words[0])[-1]
        path = program != words[0]
        program = re.sub(r"\.(?:exe|cmd|bat)$", "", program, flags=re.I)
        if not re.fullmatch(r"R|[A-Za-z][\w+]+(?:-[a-z0-9]\w*)*", program) or program.lower() in QUIET:
            continue
        files = (re.split(r"[\\/]", w)[-1] for w in words[1:] if w[0] not in "-<>$")
        if file := next((f for f in files if SCRIPT.fullmatch(f)), None):
            return f"{program} {file}"[:60], True
        if re.fullmatch(r"[a-z][a-z0-9+-]+", program) and (
            not path or words[0].lower().endswith(".exe") or "bin/" in words[0]
        ):
            under = words[1] if words[1:] and re.fullmatch(r"[a-z][a-z-]{1,15}", words[1]) else ""
            vague = vague or " ".join(filter(None, (program, under)))[:58]
    return (vague + ANY, False) if vague else (None, False)
