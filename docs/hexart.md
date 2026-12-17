# Making byte art

A hexadecimal digit has sixteen possible values. The digits 0–9 are followed by A–F for ten through fifteen. One hex digit occupies four bits. Two digits fill a byte, so the range 00–FF represents 0–255. For example, 41 in base sixteen means 4 × 16 + 1 = 65. ASCII assigns 65 to A.

Try drawing the same six bytes two ways from the project root.

```bash
pdfreaper hexart --palette examples/palette.json --columns 6 --hex "41 42 43 20 3C 26" --output output/bytes.svg
pdfreaper hexart --palette examples/palette.json --columns 6 --text 'ABC <&' --ascii --output output/letters.png
```

Cells run left to right, then top to bottom. In ASCII mode, a printable byte becomes a character. A space stays blank and other bytes outside 32–126 appear as dots. Text input uses UTF-8. Try ñ with the hex labels turned on. It occupies two cells, C3 and B1.

## Color

Each #RRGGBB entry gives red, green and blue intensities in that order. #FF0000 is red. #2AA99C mixes 42 red, 169 green and 156 blue. In a new file called ocean.json, save a palette such as

```json
["#081C36", "#157893", "#33C9B9", "#FFECB4", "#FA715D"]
```

Each byte selects a palette index using the remainder after division by the number of colors. With five colors, byte 41 (65) uses index 0. Changing the order changes the picture without changing the data.

## Procedural drawing

Omit both data options for a square tile pattern.

```bash
pdfreaper hexart --palette ocean.json --columns 24 --output output/tide.pdf
```

At column x and row y, the byte is `((x ^ y) * 17) % 256`. XOR sets each bit where the two coordinates differ. Along the diagonal, identical coordinates produce zero. Across it, swapping x and y leaves the same value. Multiplication spreads neighboring numbers across the palette. Try widths of 8, 16 and 32 and give each export a fresh name.

SVG and PDF use vector text and shapes. PNG uses 40 pixels per cell. Dimensions are limited to 64 columns and 64 rows. Byte art can visibly encode its input, so use original messages you are comfortable sharing.
