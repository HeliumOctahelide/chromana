# Chromana

## 简介 Introduction

一个使用连字和COLRv0特性的万智牌法术力符号字体。

图标来自[MTG Wiki](https://mtg.wiki)。

当前版本只包含了最基本的法术力图标，并没有像[mana](https://mana.andrewgioia.com/)那样包含大量的扩展符号。也许以后会这么做？

A font for Magic: The Gathering mana symbols, using ligatures and COLRv0.

Icons are from [MTG Wiki](https://mtg.wiki).

Current version only includes basic mana symbols, not the extensive set like [mana](https://mana.andrewgioia.com/). Maybe in the future?

## 使用 Usage

```css
@font-face {
    font-family: 'Chromana';
    src: url('build/Chromana.woff2') format('woff2');
}

.mana {
    font-family: 'Chromana';
    display: inline-block; /* 加上这一句才能在中文环境中生效 */
    font-variant-ligatures: common-ligatures;
    -webkit-font-feature-settings: "liga" on;
    -moz-font-feature-settings: "liga" on;
    font-feature-settings: "liga" on;
}

.mana.shadow {
    text-shadow: -0.075em 0.075em 0 #000;
}

.mana.ss01 { /* For {T} and {S} */
  font-feature-settings: "liga" 0, "ss01" 1;
}

.mana.ss02 { /* For {T} only */
  font-feature-settings: "liga" 0, "ss02" 1;
}
```

## 编译 Build

首先用`picosvg`和`scour`清理 SVG 文件，生成`cleaned`目录：

First use `picosvg` and `scour` to clean the SVG files, generating the `cleaned` directory:

```bash
for f in raw_svgs/*.svg; do
  picosvg "$f" > "$f.tmp" && mv "$f.tmp" "$f"
done
```

```bash
for f in raw_svgs/*.svg; do
  scour -i "$f" -o "cleaned/${f##*/}"
done
```

然后执行`prep_sources.py`，生成已改名的 SVG 文件。

Next, run `prep_sources.py` to generate renamed SVG files.

然后执行以下`nanoemoji`命令生成字体：

Then run the following `nanoemoji` command to generate the font:

```bash
nanoemoji --color_format glyf_colr_0 build/src_renamed/*.svg --family "Chromana" --output_file build/Chromana-Regular.ttf
```

然后执行`add_features_v2.py`，将连字编译为字体特性，生成带有连字的`Chromana.ttf`。

Then run `add_features_v2.py` to compile ligatures into font features, generating `Chromana.ttf` with ligatures.

最后执行`convert_woff2.py`，将 TTF 转换为 WOFF2。

Finally, run `convert_woff2.py` to convert TTF to WOFF2.

可以直接在`test.html`中测试字体效果。

You can test the font directly in `test.html`.

## 加字 Adding Glyphs

加字需要编辑三个文件：`glyph_map.json`、`features.fea`、`mtg-symbols.toml`。可以参考已有的符号进行添加。

To add glyphs, you need to edit three files: `glyph_map.json`, `features.fea`, and `mtg-symbols.toml`. You can refer to existing symbols for guidance.