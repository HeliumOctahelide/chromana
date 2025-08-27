#!/usr/bin/env python3
import re, pathlib, shutil

TOML = pathlib.Path("mtg-symbols.toml")
SRC_DIR = pathlib.Path("cleaned")
OUT_DIR = pathlib.Path("build/src_renamed")
OUT_DIR.mkdir(parents=True, exist_ok=True)

# 极简解析 [[glyph]] filename + codepoint
pairs = []
cur = {}
for line in TOML.read_text(encoding="utf-8").splitlines():
    s = line.strip()
    if not s or s.startswith("#"): 
        continue
    if s == "[[glyph]]":
        if "filename" in cur and "codepoint" in cur:
            pairs.append((cur["filename"], cur["codepoint"]))
        cur = {}
    elif s.startswith("filename"):
        cur["filename"] = s.split("=",1)[1].strip().strip('"').strip("'")
    elif s.startswith("codepoint"):
        rhs = s.split("=",1)[1].strip()
        cur["codepoint"] = int(rhs.split('#')[0], 16) if rhs.lower().startswith("0x") else int(rhs)
# 收尾
if "filename" in cur and "codepoint" in cur:
    pairs.append((cur["filename"], cur["codepoint"]))

if not pairs:
    raise SystemExit("No [[glyph]] entries parsed from mtg-symbols.toml")

copied = 0
for rel, cp in pairs:
    src = SRC_DIR / rel.split("/")[-1]  # 允许你写了 cleaned/symbol_*.svg 或 symbol_*.svg
    if not src.exists():
        print(f"SKIP (missing): {src}")
        continue
    # 取原名的“逻辑名”做个备注，主要为了排查方便
    stem = pathlib.Path(rel).stem
    dest = OUT_DIR / f"emoji_u{cp:04X}-{stem}.svg"
    shutil.copyfile(src, dest)
    copied += 1
print(f"Done. Copied {copied} svg(s) into {OUT_DIR}")
