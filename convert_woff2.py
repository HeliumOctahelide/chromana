# convert_woff2.py
from fontTools.ttLib import TTFont

# 输入 TTF 路径
infile = "build/Chromana.ttf"
# 输出 WOFF2 路径
outfile = "build/Chromana.woff2"

font = TTFont(infile)
font.flavor = "woff2"   # 关键：设置输出 flavor
font.save(outfile)

print(f"Converted {infile} -> {outfile}")
