#!/usr/bin/env python3
# build_from_yaml.py
import sys, os, re, json, shutil, subprocess, glob, pathlib
from typing import List, Dict, Any
import yaml

from fontTools.ttLib import TTFont
from fontTools.feaLib.builder import addOpenTypeFeatures

# =========================
# Helpers: FS & logging
# =========================
def info(*a): print("[INFO]", *a)
def warn(*a): print("[WARN]", *a)
def die(*a):
    print("[ERR ]", *a)
    sys.exit(1)

def ensure_dir(p: pathlib.Path):
    p.mkdir(parents=True, exist_ok=True)

def load_yaml(cfg_path: str) -> Dict[str, Any]:
    with open(cfg_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

def parse_hex_codepoint(s: str) -> int:
    # Accept "0xE600" or integer
    if isinstance(s, int): return s
    s = str(s).strip()
    return int(s, 16) if s.lower().startswith("0x") else int(s)

# =========================
# FEA tokenization
# =========================
DIGIT_WORD = {
    "0":"zero","1":"one","2":"two","3":"three","4":"four",
    "5":"five","6":"six","7":"seven","8":"eight","9":"nine",
}
SPECIAL_MAP = {
    "½":"onehalf",
    "∞":"uni221E",
    "/":"slash",
}
def meaning_to_fea_lhs(meaning: str) -> str:
    """
    "{W/U}" -> "braceleft W slash U braceright"
    "{100}" -> "braceleft one zero zero braceright"
    "{TK}"  -> "braceleft T K braceright"
    "{½}"   -> "braceleft onehalf braceright"
    "{∞}"   -> "braceleft uni221E braceright"
    """
    if not (meaning.startswith("{") and meaning.endswith("}")):
        die(f"meaning must be wrapped in {{}}: {meaning}")
    inner = meaning[1:-1]

    tokens = []
    for ch in inner:
        if ch in SPECIAL_MAP:
            tokens.append(SPECIAL_MAP[ch])
        elif ch.isdigit():
            tokens.append(DIGIT_WORD[ch])
        elif ch.isalpha():
            tokens.append(ch.upper())
        elif ch == " ":
            # ignore spaces inside e.g. "{ C H A O S }" (not expected)
            continue
        elif ch == "/":
            tokens.append("slash")
        else:
            die(f"Unsupported char in meaning '{meaning}': {repr(ch)}")
    return "braceleft " + " ".join(tokens) + " braceright"

def dedent(s: str) -> str:
    return re.sub(r"\n[ \t]+", "\n", s).strip() + "\n"

# =========================
# TOML generation (optional)
# =========================
def generate_toml(cfg: Dict[str,Any]) -> str:
    font = cfg.get("font", {})
    color_format = font.get("color_format", "glyf_colr_0")
    out = []
    out.append(f'family = "{font.get("family","Chromana")}"')
    out.append(f'style = "{font.get("style","Regular")}"')
    out.append(f'version = "{font.get("version","1.0.0")}"')
    out.append("axis = {}")
    out.append("")
    out.append(f'color_format = "{color_format}"')
    out.append("")
    for g in cfg["glyphs"]:
        file = g["file"]
        cp = parse_hex_codepoint(g["codepoint"])
        out.append("[[glyph]]")
        out.append(f'filename = "../cleaned_svgs/{file}"')
        out.append(f"codepoint = 0x{cp:04X}")
        out.append("")
    return "\n".join(out)

# =========================
# FEA generation
# =========================
def generate_liga_feature(cfg: Dict[str,Any]) -> str:
    lines = ["feature liga {"]
    seen = {}
    for g in cfg["glyphs"]:
        if g.get("variant"):        # 变体不参加 liga
            continue
        meaning = g.get("meaning")
        name = g.get("name")
        if not meaning:
            continue                # 没有 meaning 的也不参加 liga
        if meaning in seen:
            prev = seen[meaning]
            raise ValueError(f"Duplicate meaning in liga: {meaning} for {prev} and {name}. "
                             "Remove meaning from variants and use ss01/ss02 instead.")
        seen[meaning] = name
        lhs = meaning_to_fea_lhs(meaning)
        lines.append(f"  sub {lhs} by {name};")
    lines.append("} liga;")
    return "\n".join(lines)


def generate_ss_feature(ss_map: Dict[str,str], tag: str) -> str:
    """
    ss_map like { "{T}": "tap_alt1", "{S}": "snow_alt" }
    """
    lines = [f"feature {tag} {{"]
    for meaning, target in ss_map.items():
        lhs = meaning_to_fea_lhs(meaning)
        lines.append(f"  sub {lhs} by {target};")
    lines.append(f"}} {tag};")
    return "\n".join(lines)

def generate_features_fea(cfg: Dict[str,Any]) -> str:
    head = dedent("""
    languagesystem DFLT dflt;
    languagesystem latn dflt;
    languagesystem hani dflt;
    languagesystem kana dflt;
    languagesystem hang dflt;
    languagesystem bopo dflt;
    """)
    parts = [head, generate_liga_feature(cfg)]
    feats = cfg.get("features", {})
    if "ss01" in feats and feats["ss01"]:
        parts.append(generate_ss_feature(feats["ss01"], "ss01"))
    if "ss02" in feats and feats["ss02"]:
        parts.append(generate_ss_feature(feats["ss02"], "ss02"))
    return "\n\n".join(parts) + "\n"

# =========================
# Prep: copy & rename SVGs
# =========================
def prep_sources(cfg: Dict[str,Any], base_dir: pathlib.Path):
    src_dir = base_dir / cfg["paths"]["source_svg_dir"]
    out_dir = base_dir / cfg["paths"]["renamed_output_dir"]
    ensure_dir(out_dir)
    copied = 0
    for g in cfg["glyphs"]:
        file = g["file"]
        cp = parse_hex_codepoint(g["codepoint"])
        src = src_dir / file
        if not src.exists():
            warn("Missing SVG:", src)
            continue
        stem = pathlib.Path(file).stem
        dest = out_dir / f"emoji_u{cp:04X}-{stem}.svg"
        shutil.copyfile(src, dest)
        copied += 1
    info(f"Copied {copied} svg(s) into {out_dir}")

# =========================
# Build with nanoemoji
# =========================
def run_nanoemoji(cfg: Dict[str,Any], base_dir: pathlib.Path):
    build_dir = base_dir / cfg["paths"]["build_dir"]
    out_basename = cfg["paths"]["out_ttf_basename"]
    out_ttf = build_dir / "build" / out_basename  # nanoemoji 默认再建一层 build
    ensure_dir(build_dir)

    color_format = cfg["font"].get("color_format", "glyf_colr_0")
    renamed_dir = base_dir / cfg["paths"]["renamed_output_dir"]
    svgs = sorted(glob.glob(str(renamed_dir / "*.svg")))
    if not svgs:
        die("No renamed SVGs found. Did prep_sources run?")

    cmd = [
        "nanoemoji", "--color_format", color_format,
        "--family", cfg["font"]["family"],
        "--output_file", str(out_ttf),
        *svgs
    ]
    info("Running:", " ".join(cmd[:6]), f"...({len(svgs)} svgs)")
    subprocess.run(cmd, check=True)
    if not out_ttf.exists():
        die("nanoemoji output not found:", out_ttf)
    info("nanoemoji OK ->", out_ttf)
    return out_ttf

# =========================
# Feature injection & final TTF
# =========================
INPUT_GLYPHS = {
    "braceleft": 0x007B, "braceright": 0x007D, "slash": 0x002F,
    "onehalf": 0x00BD, "uni221E": 0x221E,
    "zero": 0x30, "one": 0x31, "two": 0x32, "three": 0x33, "four": 0x34,
    "five": 0x35, "six": 0x36, "seven": 0x37, "eight": 0x38, "nine": 0x39,
    # Letters A–Z
    **{ chr(cp): cp for cp in range(0x41, 0x5B) }
}

def add_empty_input_glyph(font: TTFont, name: str, advance=0):
    if name in font["glyf"].glyphs: return
    from fontTools.ttLib.tables._g_l_y_f import Glyph
    g = Glyph(); g.numberOfContours = 0
    g.xMin = g.yMin = g.xMax = g.yMax = 0
    font["glyf"].glyphs[name] = g
    font["hmtx"].metrics[name] = (advance, 0)
    order = font.getGlyphOrder(); order.append(name); font.setGlyphOrder(order)

def add_mapping_to_unicode_cmaps(font: TTFont, mapping: Dict[int,str]):
    cmap = font["cmap"]
    for st in cmap.tables:
        if st.platformID == 0 or (st.platformID == 3 and st.platEncID in (1,10)):
            for cp, g in mapping.items():
                if cp not in st.cmap:
                    st.cmap[cp] = g

def hard_sync(font: TTFont):
    glyf = font["glyf"]; hmtx = font["hmtx"]
    order = list(font.getGlyphOrder())
    order = [n for n in order if n in glyf.glyphs]
    for n in glyf.glyphs.keys():
        if n not in order: order.append(n)
    for n in order:
        if n not in hmtx.metrics: hmtx.metrics[n] = (0,0)
    font.setGlyphOrder(order); glyf.glyphOrder = order

def unify_unicode_cmaps(font: TTFont):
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

def update_os2_unicode_ranges(font: TTFont):
    if "OS/2" not in font: return
    os2 = font["OS/2"]
    cps = set()
    for st in font["cmap"].tables:
        if st.platformID == 0 or (st.platformID == 3 and st.platEncID in (1,10)):
            cps.update(st.cmap.keys())
    if not cps: return

    def setb(v, b): return (v or 0) | (1 << b)

    # Basic Latin bit 0
    if any(0x0000 <= cp <= 0x007F for cp in cps):
        os2.ulUnicodeRange1 = setb(getattr(os2,"ulUnicodeRange1",0), 0)
    # Latin-1 Supplement bit 1
    if any(0x0080 <= cp <= 0x00FF for cp in cps):
        os2.ulUnicodeRange1 = setb(getattr(os2,"ulUnicodeRange1",0), 1)
    # Private Use Area bit 31
    if any(0xE000 <= cp <= 0xF8FF for cp in cps):
        os2.ulUnicodeRange1 = setb(getattr(os2,"ulUnicodeRange1",0), 31)

    bmp = [cp for cp in cps if cp <= 0xFFFF]
    if bmp:
        os2.usFirstCharIndex = min(bmp)
        os2.usLastCharIndex  = max(bmp)

def resolve_features_rhs_to_real_glyphs(font: TTFont, fea_text: str, name_map: Dict[str,str]) -> str:
    """
    Replace 'by <semantic_name>;' with real glyph names from cmap/name_map.
    Also replace single-glyph LHS occurrences 'sub <name> by' similarly.
    """
    def repl_target(m):
        nm = m.group(1)
        real = name_map.get(nm, nm)
        return f" by {real};"
    fea1 = re.sub(r"\sby\s+([A-Za-z0-9_\.]+)\s*;", repl_target, fea_text)

    def repl_source(m):
        head, nm, tail = m.group(1), m.group(2), m.group(3)
        real = name_map.get(nm, nm)
        return f"{head}{real}{tail}"
    fea2 = re.sub(r"(sub\s+)([A-Za-z0-9_\.]+)(\s+by\s+)", repl_source, fea1)
    return fea2

def demote_monochrome_glyphs(font: TTFont, cfg: Dict[str,Any], sem_to_real: Dict[str,str]):
    """
    对 YAML 中 monochrome: true 的字形执行“降级”：
      - 若该字形在 COLR v0 中存在 ColorLayers，则把 base glyph 改为 composite，
        组件引用所有 layer glyph（平移为 0,0），从而变为普通 glyf 渲染；
      - 从 COLR.ColorLayers 中删除该 base 的记录（不再彩色绘制）。
    注意：这里不做复杂的“轮廓合并”，直接用 composite 组件最稳且简单。
    """
    if "COLR" not in font:
        return

    colr = font["COLR"]  # 注意：不要再用 .table
    # 仅处理 v0：fontTools 为 v0 提供 ColorLayers 字典
    if not hasattr(colr, "ColorLayers") or not colr.ColorLayers:
        return

    glyf = font["glyf"]
    hmtx = font["hmtx"]
    order = font.getGlyphOrder()

    # 收集需要降级的真实 glyph 名
    to_demote = set()
    for g in cfg["glyphs"]:
        if g.get("monochrome"):
            nm = g.get("name")
            real = sem_to_real.get(nm)
            if real:
                to_demote.add(real)

    if not to_demote:
        return

    from fontTools.ttLib.tables._g_l_y_f import Glyph, GlyphComponent

    patched = []
    for base_name in list(to_demote):
        layers = colr.ColorLayers.get(base_name)
        if not layers:
            # 无彩色层，可能本就不是彩色字形，跳过
            continue

        # layers 可能是 [(layerName, paletteIndex), ...] 或对象；统一取名字
        layer_names = []
        for item in layers:
            # 兼容两种表示
            if isinstance(item, tuple):
                lname = item[0]
            else:
                # 某些版本使用 otTables.LayerRecord；尝试属性名
                lname = getattr(item, "name", None) or getattr(item, "Glyph", None) or getattr(item, "glyphName", None)
                if lname is None:
                    # 最后兜底：某些情况下 layer 是 GlyphID，转换为名字
                    gid = getattr(item, "GlyphID", None)
                    if gid is not None and 0 <= gid < len(order):
                        lname = order[gid]
            if lname:
                layer_names.append(lname)

        if not layer_names:
            continue

        # 构造一个 composite base：组件引用所有 layer glyph
        new_g = Glyph()
        new_g.numberOfContours = -1  # composite
        new_g.components = []

        for lname in layer_names:
            if lname not in glyf.glyphs:
                continue
            comp = GlyphComponent()
            comp.glyphName = lname
            comp.x, comp.y = 0, 0
            comp.flags = 0
            new_g.components.append(comp)

        # 设置度量：沿用第一层的度量（若有）
        adv, lsb = None, None
        first = layer_names[0]
        if first in hmtx.metrics:
            adv, lsb = hmtx.metrics[first]

        glyf.glyphs[base_name] = new_g
        if adv is not None:
            hmtx.metrics[base_name] = (adv, lsb or 0)

        # 从 COLR 中移除它的彩色层记录
        try:
            del colr.ColorLayers[base_name]
        except KeyError:
            pass

        patched.append(base_name)

    if patched:
        # 如果删空了 ColorLayers，清除 COLR 表（可选）
        if not colr.ColorLayers:
            del font["COLR"]

def inject_features_and_finalize(cfg: Dict[str,Any], base_dir: pathlib.Path, base_ttf_path: pathlib.Path):
    build_dir = base_dir / cfg["paths"]["build_dir"]
    final_ttf = base_dir / cfg["paths"]["final_ttf"]
    final_woff2 = base_dir / cfg["paths"]["final_woff2"]

    font = TTFont(str(base_ttf_path))
    best_cmap = font.getBestCmap() or {}

    # semantic_name -> real glyph name via cmap(cp)
    sem_to_real = {}
    for g in cfg["glyphs"]:
        cp = parse_hex_codepoint(g["codepoint"])
        if cp in best_cmap:
            sem_to_real[g["name"]] = best_cmap[cp]
        else:
            warn(f"Codepoint U+{cp:04X} not in cmap; name mapping for {g['name']} may fail.")

    # Generate FEA text (semantic)
    fea_semantic = generate_features_fea(cfg)
    # Resolve to real names
    fea_resolved = resolve_features_rhs_to_real_glyphs(font, fea_semantic, sem_to_real)

    demote_monochrome_glyphs(font, cfg, sem_to_real)

    # Prepare input glyphs
    for gname, cp in INPUT_GLYPHS.items():
        add_empty_input_glyph(font, gname, advance=0)
    add_mapping_to_unicode_cmaps(font, {cp: name for name, cp in INPUT_GLYPHS.items()})

    hard_sync(font)

    # Write temp fea and add to GSUB
    tmp_fea = build_dir / "features.resolved.fea"
    ensure_dir(tmp_fea.parent)
    tmp_fea.write_text(fea_resolved, encoding="utf-8")

    addOpenTypeFeatures(font, str(tmp_fea), tables=["GSUB"])

    # Sync & fix cmap/OS2
    unify_unicode_cmaps(font)
    update_os2_unicode_ranges(font)
    hard_sync(font)

    ensure_dir(final_ttf.parent)
    font.save(str(final_ttf))
    info("Final TTF ->", final_ttf)

    # WOFF2
    font = TTFont(str(final_ttf))
    font.flavor = "woff2"
    font.save(str(final_woff2))
    info("Final WOFF2 ->", final_woff2)

    # Also dump generated fea/toml for reference
    fea_out = build_dir / "features.fea"
    fea_out.write_text(generate_features_fea(cfg), encoding="utf-8")
    toml_out = build_dir / "mtg-symbols.toml"
    toml_out.write_text(generate_toml(cfg), encoding="utf-8")
    info("Wrote reference:", fea_out, "and", toml_out)

# =========================
# Main
# =========================
def main():
    if len(sys.argv) < 2:
        die("Usage: python build_from_yaml.py chromana.yaml")
    cfg_path = pathlib.Path(sys.argv[1]).resolve()
    base_dir = cfg_path.parent
    cfg = load_yaml(str(cfg_path))

    # Validate minimal keys
    for k in ("font","paths","glyphs"):
        if k not in cfg: die(f"YAML missing '{k}'")

    # 1) prep sources
    prep_sources(cfg, base_dir)

    # 2) nanoemoji
    base_ttf = run_nanoemoji(cfg, base_dir)

    # 3) inject features & finalize
    inject_features_and_finalize(cfg, base_dir, base_ttf)

    from create_cheatsheet import generate_cheatsheet_html
    generate_cheatsheet_html(cfg, base_dir)

    info("All done.")

if __name__ == "__main__":
    main()
