#!/usr/bin/env python3
# Author: David M. Anderson
# Built with AI assistance (Claude, Anthropic)
"""Judge a flyleaf against dublin/SPEC.md section 3.

    check-dublin.py <case-directory-or-flyleaf>...
    check-dublin.py --examples

Prints each verdict, with the rule that decides a non-conformant one. With
--examples, judges every case in dublin/examples/manifest.toml and exits 1
where a verdict or rule differs from the manifest's, or where a case directory
and the manifest do not name each other.
"""

import pathlib
import sys
import tomllib

URI = "https://slipcaseformat.org/profiles/dublin"
ELEMENTS = {
    "title", "creator", "subject", "description", "publisher", "contributor",
    "date", "type", "format", "identifier", "source", "language", "relation",
    "coverage", "rights",
}
EXAMPLES = pathlib.Path(__file__).parent.parent / "dublin" / "examples"


def judge(flyleaf: dict) -> tuple[str, str]:
    named = flyleaf.get("dublin")
    carried = [name for name, table in flyleaf.items()
               if isinstance(table, dict) and table.get("profile") == URI]
    if named is None and not carried:
        return "not-dublin", ""
    if carried != ["dublin"]:
        return "non-conformant", "FRAMEWORK 3"
    table = flyleaf["dublin"]
    if table.get("profile_version") != "1.0":
        return "out-of-scope", "FRAMEWORK 6"
    if table.get("kind") != "resource":
        return "non-conformant", "FRAMEWORK 5"
    for key in sorted(ELEMENTS & table.keys()):
        items = table[key]
        if not isinstance(items, list) or not items:
            return "non-conformant", "2.3"
        if not all(isinstance(item, str) and item for item in items):
            return "non-conformant", "2.3"
    return "conformant", ""


def read(path: pathlib.Path) -> dict:
    if path.is_dir():
        path = path / "slipcase.flyleaf.toml"
    return tomllib.loads(path.read_text(encoding="utf-8"))


def examples() -> int:
    manifest = tomllib.loads((EXAMPLES / "manifest.toml").read_text(encoding="utf-8"))
    cases = {case["name"]: case for case in manifest["case"]}
    dirs = {d.name: d for group in ("valid", "invalid") for d in (EXAMPLES / group).iterdir()}
    failed = 0
    for name in sorted(cases.keys() ^ dirs.keys()):
        where = "the manifest" if name in cases else "dublin/examples"
        print(f"{name}: only in {where}")
        failed += 1
    for name in sorted(cases.keys() & dirs.keys()):
        case = cases[name]
        verdict, rule = judge(read(dirs[name]))
        wanted = (case["verdict"], case["rule"] if case["verdict"] != "conformant" else "")
        expected_dir = "valid" if case["verdict"] == "conformant" else "invalid"
        if (verdict, rule) != wanted or dirs[name].parent.name != expected_dir:
            print(f"{name}: manifest {case['verdict']} ({case['rule']}), "
                  f"in {dirs[name].parent.name}/, judged {verdict} ({rule})")
            failed += 1
    print(f"{len(cases)} cases, {failed} disagreeing")
    return 1 if failed else 0


def main() -> int:
    args = sys.argv[1:]
    if args == ["--examples"]:
        return examples()
    if not args:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    worst = 0
    for arg in args:
        verdict, rule = judge(read(pathlib.Path(arg)))
        print(f"{arg}: {verdict}" + (f" ({rule})" if rule else ""))
        worst = max(worst, {"conformant": 0, "non-conformant": 1}.get(verdict, 3))
    return worst


if __name__ == "__main__":
    sys.exit(main())
