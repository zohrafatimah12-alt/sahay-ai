from PIL import Image, ImageDraw, ImageFont, ImageOps

from config.settings import COLORS


def load_image(file, max_side=1280):
    img = ImageOps.exif_transpose(Image.open(file)).convert("RGB")
    img.thumbnail((max_side, max_side))
    return img


def annotate(image, findings, path_zone=None, door_zone=None):
    img = image.copy()
    d = ImageDraw.Draw(img)
    w, h = img.size
    font = ImageFont.load_default(max(14, w // 55))
    for zone, name in ((path_zone, "walking path"), (door_zone, "doorway")):
        if zone:
            xy = [zone[0] * w, zone[1] * h, zone[2] * w - 1, zone[3] * h - 1]
            d.rectangle(xy, outline=COLORS["grey"], width=2)
            d.text((xy[0] + 6, xy[1] + 4), name, fill=COLORS["cream"], font=font)
    style = {"potential hazard": (COLORS["copper"], 5), "uncertain": (COLORS["cream"], 2),
             "detected object": (COLORS["grey"], 2)}
    for f in findings:
        color, width = style[f["status"]]
        x1, y1, x2, y2 = f["box"]
        d.rectangle([x1 * w, y1 * h, x2 * w, y2 * h], outline=color, width=width)
        text = f"{f['label']} {f['confidence']:.0%}" + ("?" if f["status"] == "uncertain" else "")
        pos = (x1 * w + 3, max(0, y1 * h - font.size - 6))
        d.rectangle(d.textbbox(pos, text, font=font), fill=COLORS["bg"])
        d.text(pos, text, fill=color, font=font)
    return img
