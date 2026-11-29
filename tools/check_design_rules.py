#!/usr/bin/env python3
"""Design-rule checker for Nirjas (run in CI and before every commit).

Fails (exit 1) if any screen or widget hard-codes a shape or a colour
instead of using the design system. Rules:

  R1  No BorderRadius.circular(...) / BorderRadius.all / Radius.circular
      outside lib/widgets/app_theme.dart and lib/design/.
  R2  No `BoxShape.circle` / `const CircleBorder()` outside those files
      (use AppShapes.dot / AppShapes.dotBorder).
  R3  RoundedRectangleBorder / StadiumBorder / BeveledRectangleBorder
      only with an AppShapes.* or ShapeStyle.* radius.
  R4  No Color(0x...) literals in lib/screens/ (colours come from
      AppColors). Existing legacy literals are listed in
      tools/design_rules_baseline.txt and may not grow.

Usage:  python3 tools/check_design_rules.py [--update-baseline]
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
LIB = ROOT / "app" / "lib"
ALLOWED = {LIB / "widgets" / "app_theme.dart"}
ALLOWED_DIRS = {LIB / "design"}
BASELINE = ROOT / "tools" / "design_rules_baseline.txt"

R1 = re.compile(r"BorderRadius\.(circular|all|only|vertical|horizontal)\(|Radius\.circular\(")
R2 = re.compile(r"BoxShape\.circle|CircleBorder\(")
R3 = re.compile(r"(RoundedRectangleBorder|StadiumBorder|BeveledRectangleBorder)\(([^)]*)\)", re.S)
R4 = re.compile(r"Color\(0x[0-9A-Fa-f]{8}\)")


def allowed(path: pathlib.Path) -> bool:
    return path in ALLOWED or any(d in path.parents for d in ALLOWED_DIRS)


def main() -> int:
    errors = []
    colour_hits = {}
    for f in sorted(LIB.rglob("*.dart")):
        if allowed(f):
            continue
        text = f.read_text(encoding="utf-8")
        rel = f.relative_to(ROOT).as_posix()
        for i, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("//") or stripped.startswith("///"):
                continue
            if R1.search(line):
                errors.append(f"{rel}:{i}: R1 hard-coded radius -> use AppShapes.* / AppSurface")
            if R2.search(line):
                errors.append(f"{rel}:{i}: R2 hard-coded circle -> use AppShapes.dot / dotBorder")
        for m in R3.finditer(text):
            if "AppShapes." not in m.group(2) and "ShapeStyle." not in m.group(2):
                line_no = text.count("\n", 0, m.start()) + 1
                errors.append(f"{rel}:{line_no}: R3 shape without AppShapes/ShapeStyle radius")
        if "screens" in f.parts:
            n = len(R4.findall(text))
            if n:
                colour_hits[rel] = n

    if "--update-baseline" in sys.argv:
        BASELINE.write_text("".join(f"{k} {v}\n" for k, v in sorted(colour_hits.items())))
        print(f"baseline written ({len(colour_hits)} files)")
    else:
        base = {}
        if BASELINE.exists():
            for line in BASELINE.read_text().splitlines():
                k, v = line.rsplit(" ", 1)
                base[k] = int(v)
        for k, v in colour_hits.items():
            if v > base.get(k, 0):
                errors.append(f"{k}: R4 {v} colour literals (baseline {base.get(k, 0)}) -> use AppColors")

    if errors:
        print("\n".join(errors))
        print(f"\n{len(errors)} design-rule violation(s).")
        return 1
    print("design rules: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
