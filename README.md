# Reindeer Napping

[![make.fun · u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df](https://make.fun/badge/u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df.svg)](https://make.fun/bounty/u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df?utm_source=github&utm_medium=readme&utm_campaign=u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df)
[![rank](https://make.fun/badge/u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df/atu098/reindeer-napping-image/rank.svg)](https://make.fun/bounty/u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df)
[![reward](https://make.fun/badge/u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df/atu098/reindeer-napping-image/reward.svg)](https://make.fun/bounty/u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df?utm_source=github&utm_medium=readme&utm_campaign=u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df)

A wordless Christmas Eve picture drawn entirely by `main.py` using only the
Python standard library: Santa's reindeer fast asleep on a pillow in the
snow, Santa hat slipped down over its eyes, harness half on — one strap
buckled round its chest, the other trailing loose in the snow with its
bells scattered — while the gift-laden sleigh waits beside it, reins
slack, a mug of cocoa going cold on the empty seat and an alarm clock
ignored in the snow.

The scene is rendered at twice the final size with a small hand-written
rasteriser (ellipses, capsules, polygons, thick lines) and box-downsampled
for clean anti-aliased edges; the PNG is encoded by hand with `zlib` and
`struct`. No third-party packages, no image assets, no text in the picture.

## Run and verify

```sh
python3 -P -s main.py            # writes /output/entry.png
MAKEFUN_OUTPUT_DIR=/tmp python3 -P -s main.py   # writes /tmp/entry.png
```

The program prints the output path with the image size and byte count.
The result is a 1024x1024 PNG well under the 1 MiB limit; verify with any
PNG header reader, e.g. `python3 -c "import struct; print(struct.unpack('>II', open('/output/entry.png','rb').read()[16:24]))"`.
