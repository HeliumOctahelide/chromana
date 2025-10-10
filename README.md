# Chromana

## 简介 Introduction

一个使用连字和COLRv0特性的万智牌法术力符号字体。

图标来自[MTG Wiki](https://mtg.wiki)。

当前版本只包含了法术力图标和牌张类别图标，并没有像[mana](https://mana.andrewgioia.com/)那样包含大量的扩展符号。也许以后会这么做？

A font for Magic: The Gathering mana symbols, using ligatures and COLRv0.

Icons are from [MTG Wiki](https://mtg.wiki).

Current version only includes mana symbols and card type symbols, not the extensive set like [mana](https://mana.andrewgioia.com/). Maybe in the future?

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

首先用`picosvg`和`scour`清理 SVG 文件，生成`cleaned_svgs`目录：

First use `picosvg` and `scour` to clean the SVG files, generating the `cleaned_svgs` directory:

```bash
for f in raw_svgs/*.svg; do
  picosvg "$f" > "$f.tmp" && mv "$f.tmp" "$f"
done
```

```bash
for f in raw_svgs/*.svg; do
  scour -i "$f" -o "cleaned_svgs/${f##*/}"
done
```

然后运行`build_from_yaml.py`：

Then run `build_from_yaml.py`:

```bash
python build_from_yaml.py chromana.yaml
```

这样就完成了。`ttf`和`woff2`文件会出现在根目录下。

That's it. The `ttf` and `woff2` files will appear in the root directory.

## 加字 Adding Glyphs

加字需要编辑配置文件：`chromana.yaml`。可以参考已有的条目来添加新的符号，SVG文件的文件名须保持`symbol_*.svg`的格式。

To add glyphs, edit the configuration file `chromana.yaml`. You can refer to existing entries to add new symbols. The SVG file names must follow the `symbol_*.svg` format.