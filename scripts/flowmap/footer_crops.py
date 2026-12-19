import sys
from pathlib import Path
from PIL import Image
shots = Path(sys.argv[1])
for path in sorted(shots.glob("update-*.png")):
    if path.stem.endswith("-footer"):
        continue
    image = Image.open(path)
    w, h = image.size
    crop = image.crop((w - 380, h - 34, w, h))
    crop = crop.resize((crop.width * 2, crop.height * 2), Image.LANCZOS)
    crop.save(shots / f"{path.stem}-footer.png")
    print("wrote", path.stem + "-footer")
