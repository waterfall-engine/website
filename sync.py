#!/usr/bin/env python3
"""Refresh the site's content from the engine on this machine.

    REMIC_HOME=/path/to/home REMIC_DEALS_DB=/path/to/deals.db python3 sync.py [/path/to/waterfall-engine] [--examples | --validation]

Copies the examples and their expected outputs into content/examples/, runs the
command-line tour and the deal-page app and keeps what they print, and writes
the validation summaries of the featured deals to content/validation.json.
The site build (build.py) reads only these files, so the published repository
needs no database and no engine.
"""
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
FLAGS = [a for a in sys.argv[1:] if a.startswith("--")]          # --examples or --validation: that part only
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
ENGINE = os.path.abspath(ARGS[0]) if ARGS else os.path.expanduser("~/Documents/aimbs/waterfall-engine")
EX_SRC = os.path.join(ENGINE, "examples")
EX_DST = os.path.join(ROOT, "content", "examples")
FEATURED = ["FRE:4452", "FNM:2025-060", "GNM:2024-051"]      # one deal per agency, the guide's own
DEAL_PAGE_KEY = "3136B5K95"

REPO_LINES = (
    "sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))",
    "# running from the repository rather than an installed package",
)


def strip_repo_lines(src: str) -> str:
    """The published script is what a user with the package installed would run:
    without the line that puts the repository on the path, and without imports
    that line alone needed."""
    lines = [l for l in src.splitlines() if not any(l.startswith(r) for r in REPO_LINES)]
    body = "\n".join(lines)
    for mod in ("os", "sys"):
        if not re.search(rf"\b{mod}\.", body):
            lines = [l for l in lines if l != f"import {mod}"]
    out = []
    for l in lines:
        l = l.replace("import remic  # noqa: E402", "import remic")
        out.append(l)
    text = "\n".join(out)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.rstrip("\n") + "\n"


def run(cmd, cwd=ENGINE) -> str:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"{' '.join(cmd)} failed:\n{r.stderr}")
    return r.stdout


def sync_examples():
    os.makedirs(EX_DST, exist_ok=True)
    for old in glob.glob(os.path.join(EX_DST, "*")):
        os.remove(old)
    names = sorted(os.path.basename(p)[:-3] for p in glob.glob(os.path.join(EX_SRC, "[0-9][0-9]_*.py")))
    for name in names:
        src = open(os.path.join(EX_SRC, name + ".py"), encoding="utf-8").read()
        open(os.path.join(EX_DST, name + ".py"), "w", encoding="utf-8").write(strip_repo_lines(src))
        exp = os.path.join(EX_SRC, "expected", name + ".txt")
        if not os.path.exists(exp):
            sys.exit(f"no expected output for {name}: run examples/check.py --update first")
        open(os.path.join(EX_DST, name + ".txt"), "w", encoding="utf-8").write(open(exp, encoding="utf-8").read())
        print(f"  {name}")

    readme = os.path.join(EX_SRC, "README.md")
    if os.path.exists(readme):
        open(os.path.join(EX_DST, "README.md"), "w", encoding="utf-8").write(open(readme, encoding="utf-8").read())

    # the command-line tour: the script as is, and what it prints
    tour = open(os.path.join(EX_SRC, "cli_tour.sh"), encoding="utf-8").read()
    open(os.path.join(EX_DST, "cli_tour.sh"), "w", encoding="utf-8").write(tour)
    print("  cli_tour (running)")
    out = run(["bash", os.path.join(EX_SRC, "cli_tour.sh")])
    open(os.path.join(EX_DST, "cli_tour.txt"), "w", encoding="utf-8").write(out.lstrip("\n"))

    # the deal-page app, run on one CUSIP
    src = open(os.path.join(EX_SRC, "deal_page.py"), encoding="utf-8").read()
    open(os.path.join(EX_DST, "deal_page.py"), "w", encoding="utf-8").write(strip_repo_lines(src))
    print("  deal_page (running)")
    out = run([sys.executable, os.path.join(EX_SRC, "deal_page.py"), DEAL_PAGE_KEY])
    open(os.path.join(EX_DST, "deal_page.txt"), "w", encoding="utf-8").write(
        f"$ python3 examples/deal_page.py {DEAL_PAGE_KEY}\n{out}")
    return names


def sync_validation():
    sys.path.insert(0, ENGINE)
    import remic   # noqa: E402

    deals = []
    built = None
    for did in FEATURED:
        d = remic.deal(did)
        groups, without = [], []
        for g in d.groups:
            gv = g.validation()
            if gv is None:
                without.append(g.number)
                continue
            built = gv.get("as_of_build") or built
            classes = []
            for name in gv["classes"]:
                try:
                    k = d.cls(name)
                except KeyError:                       # a summary row under a name the deal has no class for
                    print(f"  {did} group {g.number}: no class {name}, skipped")
                    continue
                cv = k.validation()
                if cv is None:
                    continue
                classes.append({
                    "class": name, "cusip": k.cusip,
                    "principal_type": k.principal_type, "interest_type": k.interest_type,
                    "shares_table_with": cv["shares_table_with"],
                    "rows": cv["rows"],
                })
            groups.append({
                "grp": g.number, "cells": gv["cells"], "ok": gv["ok"], "tolerance_years": gv["tolerance_years"],
                "basis": gv["basis"], "original_balance": g.original_balance, "collateral_kind": g.collateral_kind,
                "classes": classes,
            })
        deals.append({
            "deal_id": d.id, "name": d.name, "closing_date": d.closing_date,
            "original_balance": d.original_balance, "groups": groups, "without_summary": without,
        })
        print(f"  {did}: {len(groups)} groups with summaries, {sum(len(g['classes']) for g in groups)} classes; "
              f"without: {without or 'none'}")
    data = {"built": built, "deals": deals}
    with open(os.path.join(ROOT, "content", "validation.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)


def main():
    for var in ("REMIC_HOME", "REMIC_DEALS_DB"):
        if var not in os.environ:
            sys.exit(f"set {var} (see the docstring)")
    if not os.path.isdir(EX_SRC):
        sys.exit(f"no examples directory at {EX_SRC}")
    if "--validation" not in FLAGS:
        print("examples -> content/examples/")
        sync_examples()
    if "--examples" not in FLAGS:
        print("validation -> content/validation.json")
        sync_validation()
    print("done; now: python3 build.py")


if __name__ == "__main__":
    main()
