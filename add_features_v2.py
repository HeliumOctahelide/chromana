#!/usr/bin/env python3
import json, pathlib, re
from fontTools.ttLib import TTFont
from fontTools.feaLib.builder import addOpenTypeFeatures
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable

BASE_TTF = pathlib.Path("build/build/Chromana-Regular.ttf")
OUT_TTF  = pathlib.Path("build/Chromana.ttf")
GLYPH_JSON = pathlib.Path("glyph_map.json")
FEA_FILE   = pathlib.Path("features.fea")
TOML_FILE  = pathlib.Path("mtg-symbols.toml")

# ---------- helpers ----------
def parse_toml_codepoints(toml_path: pathlib.Path):
    m, cur = {}, {}
    for line in toml_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#"): continue
        if s == "[[glyph]]":
            if "filename" in cur and "codepoint" in cur:
                m[cur["filename"].split("/")[-1]] = cur["codepoint"]
            cur = {}
        elif s.startswith("filename"):
            cur["filename"] = s.split("=",1)[1].strip().strip('"').strip("'")
        elif s.startswith("codepoint"):
            rhs = s.split("=",1)[1].strip()
            cur["codepoint"] = int(rhs.split('#')[0], 16) if rhs.lower().startswith("0x") else int(rhs)
    if "filename" in cur and "codepoint" in cur:
        m[cur["filename"].split("/")[-1]] = cur["codepoint"]
    return m  # { "symbol_W.svg": 0xE600, ... }

def add_empty_input_glyph(font, name, advance=0):
    if name in font["glyf"].glyphs: return
    from fontTools.ttLib.tables._g_l_y_f import Glyph
    g = Glyph(); g.numberOfContours = 0
    g.xMin = g.yMin = g.xMax = g.yMax = 0
    font["glyf"].glyphs[name] = g
    font["hmtx"].metrics[name] = (advance, 0)
    order = font.getGlyphOrder(); order.append(name); font.setGlyphOrder(order)

def add_mapping_to_existing_unicode_cmaps(font, mapping):
    """只往现有 Unicode 子表里 *补* 映射，不新建、不覆盖已有映射。"""
    cmap = font["cmap"]
    for st in cmap.tables:
        if st.platformID == 0 or (st.platformID == 3 and st.platEncID in (1,10)):
            for cp, g in mapping.items():
                if cp not in st.cmap:
                    st.cmap[cp] = g

def hard_sync(font):
    glyf = font["glyf"]; hmtx = font["hmtx"]
    order = list(font.getGlyphOrder())
    order = [n for n in order if n in glyf.glyphs]
    for n in glyf.glyphs.keys():
        if n not in order: order.append(n)
    for n in order:
        if n not in hmtx.metrics: hmtx.metrics[n] = (0,0)
    font.setGlyphOrder(order); glyf.glyphOrder = order

def _unify_unicode_cmaps(font):
    cmap = font["cmap"]
    union = {}
    subs = []
    for st in cmap.tables:
        if st.platformID == 0 or (st.platformID == 3 and st.platEncID in (1, 10)):
            subs.append(st)
            union.update(st.cmap)
    for st in subs:
        for cp, g in union.items():
            st.cmap.setdefault(cp, g)

def _update_os2_unicode_ranges(font):
    # 没有 OS/2 就直接返回（nanoemoji 生成的一般都有）
    if "OS/2" not in font:
        return
    os2 = font["OS/2"]  # 不需要额外 import

    # 收集现有 Unicode 码点（合并 0 / 3,1 / 3,10 子表）
    cps = set()
    for st in font["cmap"].tables:
        if st.platformID == 0 or (st.platformID == 3 and st.platEncID in (1, 10)):
            cps.update(st.cmap.keys())
    if not cps:
        return

    # Basic Latin (bit 0) 和 Private Use Area (bit 31)
    def setb(v, b): return (v or 0) | (1 << b)
    os2.ulUnicodeRange1 = setb(getattr(os2, "ulUnicodeRange1", 0), 0)  if any(0x0000 <= cp <= 0x007F for cp in cps) else getattr(os2, "ulUnicodeRange1", 0)
    os2.ulUnicodeRange1 = setb(getattr(os2, "ulUnicodeRange1", 0), 31) if any(0xE000 <= cp <= 0xF8FF for cp in cps) else getattr(os2, "ulUnicodeRange1", 0)

    # （可选）Latin-1 Supplement（bit 1）
    if any(0x0080 <= cp <= 0x00FF for cp in cps):
        os2.ulUnicodeRange1 = setb(getattr(os2, "ulUnicodeRange1", 0), 1)

    # BMP 边界：帮助某些栈做覆盖判断
    bmp = [cp for cp in cps if cp <= 0xFFFF]
    if bmp:
        os2.usFirstCharIndex = min(bmp)
        os2.usLastCharIndex  = max(bmp)

# ---------- main ----------
def main():
    # 0) 打开基础 TTF（保持 nanoemoji 的 COLR/CPAL 不动）
    font = TTFont(str(BASE_TTF))
    best_cmap = font.getBestCmap() or {}

    # 1) 构建 “语义名 -> 实际 glyph 名”（通过 glyph_map.json + toml + cmap）
    filename_to_cp = parse_toml_codepoints(TOML_FILE)
    j = json.loads(GLYPH_JSON.read_text(encoding="utf-8"))
    semantic_to_real = {}
    for filename, meta in j.items():
        name = meta.get("name")
        cp = filename_to_cp.get(filename.split("/")[-1])
        if name and cp in best_cmap:
            semantic_to_real[name] = best_cmap[cp]

    # 2) 生成一个“已解析”的 features 文本：同时替换
    #    a) 右侧目标:  by <语义名> ;
    #    b) 左侧单字形: sub <语义名> by <...> ;
    fea = FEA_FILE.read_text(encoding="utf-8")

    # a) 右侧目标替换
    def repl_target(m):
        nm = m.group(1)
        real = semantic_to_real.get(nm)
        return " by %s;" % (real if real else nm)

    fea1 = re.sub(r"\sby\s+([A-Za-z0-9_\.]+)\s*;", repl_target, fea)

    # b) 左侧单字形替换（只在 'sub <glyph> by' 这种单一 glyph 形态下替换）
    def repl_source(m):
        head, nm, tail = m.group(1), m.group(2), m.group(3)
        real = semantic_to_real.get(nm, nm)
        return f"{head}{real}{tail}"

    fea_resolved = re.sub(r"(sub\s+)([A-Za-z0-9_\.]+)(\s+by\s+)", repl_source, fea1)

    tmp_fea = FEA_FILE.with_name("features.resolved.fea")
    tmp_fea.write_text(fea_resolved, encoding="utf-8")

    # 3) 准备“输入字符”最小集：创建空 glyph，并把映射补到现有所有 Unicode 子表
    inputs = {
        "braceleft": 0x007B, "braceright": 0x007D, "slash": 0x002F,
        "onehalf": 0x00BD, "uni221E": 0x221E,
    }
    for i, gname in enumerate(("zero","one","two","three","four","five","six","seven","eight","nine")):
        inputs[gname] = 0x30 + i
    for cp in range(0x41, 0x5B):  # A-Z
        inputs[chr(cp)] = cp

    for gname in inputs.keys():
        add_empty_input_glyph(font, gname, advance=0)
    add_mapping_to_existing_unicode_cmaps(font, {cp:g for g,cp in inputs.items()})

    hard_sync(font)

    # 4) 注入已解析的 fea（只建 GSUB）
    addOpenTypeFeatures(font, str(tmp_fea), tables=["GSUB"])

    # 5) 保存
    _unify_unicode_cmaps(font)
    _update_os2_unicode_ranges(font)
    hard_sync(font)
    OUT_TTF.parent.mkdir(parents=True, exist_ok=True)
    font.save(str(OUT_TTF))
    print("OK ->", OUT_TTF)

if __name__ == "__main__":
    main()
