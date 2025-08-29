import html as _html
import pathlib
from typing import Dict, Any

def info(*a): print("[INFO]", *a)

def _parse_cp(cp_val):
    # 统一把 YAML 的 "0x...." 或 int 转成 int
    if isinstance(cp_val, int):
        return cp_val
    s = str(cp_val).strip()
    return int(s, 16) if s.lower().startswith("0x") else int(s)

def _is_variant_entry(g):
    # 约定：variant: true 或无 meaning 即视作“仅用于风格集的变体”
    return g.get("variant") or ("meaning" not in g)

def _collect_ss_maps(cfg):
    """收集所有 stylistic set，形如 {'ss01': {'{T}':'tap_alt1', ...}, 'ss02': {...}}"""
    out = {}
    feats = cfg.get("features", {}) or {}
    for k, v in feats.items():
        if isinstance(k, str) and k.lower().startswith("ss") and isinstance(v, dict):
            out[k] = v
    # 固定顺序：ss01, ss02, ss03...
    return dict(sorted(out.items(), key=lambda kv: kv[0]))
    
def generate_cheatsheet_html(cfg: Dict[str,Any], base_dir: pathlib.Path):
    """
    生成 build/cheatsheet.html
    - 只把“带 meaning 的条目”当作一条“基本字符”
    - 其变体来源于 features.ssXX 对同一 meaning 的替换目标
    """
    out_html = base_dir / "cheatsheet.html"
    final_woff2 = cfg["paths"]["final_woff2"]  # 相对 build_dir
    # 映射：name -> glyph entry / meaning -> base glyph entry
    entries = cfg["glyphs"]
    name_index = {g["name"]: g for g in entries if "name" in g}
    base_rows = [g for g in entries if (not _is_variant_entry(g))]  # 有 meaning 的
    # stylistic sets
    ss_maps = _collect_ss_maps(cfg)

    # HTML 头与样式
    head = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Chromana Cheatsheet</title>
<style>
  @font-face {{
    font-family: 'Chromana';
    src: url('{_html.escape(final_woff2)}') format('woff2');
    font-display: swap;
  }}
  :root {{
    --bg: #0b1020;
    --fg: #e8eefc;
    --muted:#91a0c0;
    --border:#233055;
  }}
  body {{
    margin: 24px;
    font: 14px/1.5 system-ui, -apple-system, Segoe UI, Roboto, 'Helvetica Neue', Arial;
    background: var(--bg);
    color: var(--fg);
  }}
  h1, h2 {{
    margin: 0 0 12px;
    font-weight: 700;
  }}
  .note {{ color: var(--muted); margin-bottom: 16px; }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin-top: 10px;
  }}
  th, td {{
    border-bottom: 1px solid var(--border);
    padding: 8px 10px;
    vertical-align: top;
  }}
  th {{ text-align: left; white-space: nowrap; position: sticky; top: 0; background: #0e1530; }}
  code, .cp {{
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace;
  }}
  .mana {{
    font-family: 'Chromana';
    display: inline-block;
    font-feature-settings: "liga" 1;
  }}
  .mana-noliga {{ font-feature-settings: "liga" 0; }}  /* 展示 PUA 直显 */
  .ss01 {{ font-feature-settings: "liga" 0, "ss01" 1; }}
  .ss02 {{ font-feature-settings: "liga" 0, "ss02" 1; }}
  .variant-badge {{
    display:inline-flex; align-items:center; gap:8px;
    padding:4px 6px; border:1px solid var(--border); border-radius:8px; margin:2px 0;
  }}
  .chip {{
    display:inline-block; font-size:12px; padding:0 6px; border:1px solid var(--border);
    border-radius:999px; color:var(--muted); margin-left:6px;
  }}
  .preview {{
    display:inline-flex; align-items:center; justify-content:center;
    min-width: 42px; min-height: 42px; border:1px solid var(--border);
    border-radius:8px; padding:4px 8px; background:#11183a;
  }}
  .preview.light {{ background: #f6f7fb; color: #111; }}
  .grid-variants {{ display:flex; flex-direction:column; gap:6px; }}
</style>
</head>
<body>
<h1>Chromana Cheatsheet</h1>
<div class="note">
  This file previews default ligatures and stylistic-set variants.
  It also shows direct PUA rendering (with "liga" off) to verify codepoint coverage and monochrome coloring.
</div>
<table>
<thead>
<tr>
  <th>#</th>
  <th>Meaning</th>
  <th>Base glyph</th>
  <th>Codepoint</th>
  <th>Type</th>
  <th>Preview</th>
  <th>Variants</th>
  <th>Direct PUA</th>
</tr>
</thead>
<tbody>
"""
    rows_html = []

    base_rows_sorted = base_rows # 按原始顺序。你也可以改成按 name 排序

    for idx, g in enumerate(base_rows_sorted, start=1):
        meaning = g["meaning"]                  # e.g. "{W}", "{100}", "{W/U}"
        name = g["name"]                        # semantic name e.g. "w", "num_100"
        cp = _parse_cp(g["codepoint"])
        mono = bool(g.get("monochrome"))
        cp_hex = f"U+{cp:04X}"
        direct_char = chr(cp)

        # 默认预览（启用 liga）
        # 两种底色：深底（与 body 同）和浅底（对比查看）
        preview_default = (
            f'<div class="preview"><span class="mana">{_html.escape(meaning)}</span></div> '
            f'<div class="preview light"><span class="mana">{_html.escape(meaning)}</span></div>'
        )

        # 变体（遍历所有 ssXX；只展示对本 meaning 有映射的）
        variants_bits = []
        for ss_tag, mapping in ss_maps.items():
            target_name = mapping.get(meaning)
            if not target_name:
                continue
            v_entry = name_index.get(target_name)
            v_cp = _parse_cp(v_entry["codepoint"]) if v_entry and "codepoint" in v_entry else None
            v_cp_hex = f"U+{v_cp:04X}" if v_cp is not None else "—"
            # class for ss: ss01/ss02
            ss_class = ss_tag.lower()
            # 预览用同一个 meaning 触发（liga 0，ssXX 1）
            v_preview = (
                f'<div class="variant-badge">'
                f'<span><strong>{_html.escape(ss_tag)}</strong>'
                f'<span class="chip">{_html.escape(target_name)}</span>'
                f'<span class="chip">{_html.escape(v_cp_hex)}</span></span>'
                f'<span class="preview"><span class="mana {ss_class}">{_html.escape(meaning)}</span></span>'
                f'<span class="preview light"><span class="mana {ss_class}">{_html.escape(meaning)}</span></span>'
                f'</div>'
            )
            variants_bits.append(v_preview)
        variants_html = '<div class="grid-variants">' + "".join(variants_bits) + "</div>" if variants_bits else "—"

        # 直接 PUA 预览（禁用 liga）
        # 直接渲染码点字符，验证不走 GSUB 也能显示（特别是单色可跟随 color）
        direct_html = (
            f'<div class="preview"><span class="mana mana-noliga">{_html.escape(direct_char)}</span></div> '
            f'<div class="preview light"><span class="mana mana-noliga">{_html.escape(direct_char)}</span></div>'
        )

        rows_html.append(
            "<tr>"
            f"<td>{idx}</td>"
            f"<td><code>{_html.escape(meaning)}</code></td>"
            f"<td><code>{_html.escape(name)}</code></td>"
            f"<td><code>{_html.escape(cp_hex)}</code></td>"
            f"<td>{'mono' if mono else 'color'}</td>"
            f"<td>{preview_default}</td>"
            f"<td>{variants_html}</td>"
            f"<td>{direct_html}</td>"
            "</tr>"
        )

    tail = """</tbody>
</table>
</body>
</html>
"""
    out_html.write_text(head + "\n".join(rows_html) + tail, encoding="utf-8")
    info("Cheatsheet ->", out_html)
