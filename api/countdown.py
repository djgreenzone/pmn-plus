# /api/countdown — live countdown GIF for emails ("ends in HH : MM : SS").
#
# GET /api/countdown?end=2026-12-01T07:59:59Z
#   Returns an animated GIF that counts down 60 seconds from the moment the email is opened (the image is
#   drawn on every request, so it always starts from the real time left). After the end time it shows
#   "SALE ENDED". Default end = Black Friday 2026 (Mon Nov 30, 11:59:59pm PT).
# Used by the Klaviyo BF abandoned-cart email. Pillow comes from requirements.txt; the font lives in api/_fonts.
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from datetime import datetime, timezone
import io, os

from PIL import Image, ImageDraw, ImageFont

DEFAULT_END = "2026-12-01T07:59:59Z"
W, H = 600, 150
BG, BOX, INK, DIM = (0, 0, 0), (24, 24, 27), (255, 255, 255), (138, 138, 142)
FONT = os.path.join(os.path.dirname(__file__), "_fonts", "BebasNeue-Regular.ttf")
F_NUM = ImageFont.truetype(FONT, 96)
F_LAB = ImageFont.truetype(FONT, 20)
F_END = ImageFont.truetype(FONT, 64)
FRAMES = 60


def parse_end(qs):
    raw = (qs.get("end") or [DEFAULT_END])[0]
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return datetime.fromisoformat(DEFAULT_END.replace("Z", "+00:00"))


def frame(secs):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    if secs <= 0:
        d.text((W / 2, H / 2), "SALE ENDED", font=F_END, fill=DIM, anchor="mm")
        return im
    h, rem = divmod(secs, 3600)
    m, s = divmod(rem, 60)
    parts = [(f"{h:02d}", "HOURS"), (f"{m:02d}", "MINUTES"), (f"{s:02d}", "SECONDS")]
    bw, gap = 168, 28
    x0 = (W - (3 * bw + 2 * gap)) / 2
    for i, (num, lab) in enumerate(parts):
        x = x0 + i * (bw + gap)
        d.rounded_rectangle((x, 6, x + bw, H - 6), radius=16, fill=BOX)
        d.text((x + bw / 2, 66), num, font=F_NUM, fill=INK, anchor="mm")
        d.text((x + bw / 2, 122), lab, font=F_LAB, fill=DIM, anchor="mm")
        if i < 2:
            d.text((x + bw + gap / 2, 62), ":", font=F_NUM, fill=DIM, anchor="mm")
    return im


def render(end):
    left = int((end - datetime.now(timezone.utc)).total_seconds())
    if left <= 0:
        frames = [frame(0)]
    else:
        frames = [frame(max(left - i, 0)) for i in range(min(FRAMES, left + 1))]
    # one shared palette so unchanged areas stay identical between frames (keeps the GIF small)
    base = frames[0].quantize(colors=16, dither=Image.Dither.NONE)
    pal = [f.quantize(palette=base, dither=Image.Dither.NONE) for f in frames]
    buf = io.BytesIO()
    if len(pal) == 1:
        pal[0].save(buf, format="GIF")
    else:
        # no loop key: plays once and stops on the last frame
        pal[0].save(buf, format="GIF", save_all=True, append_images=pal[1:], duration=1000, optimize=True, disposal=1)
    return buf.getvalue()


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = render(parse_end(parse_qs(urlparse(self.path).query)))
        self.send_response(200)
        self.send_header("Content-Type", "image/gif")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
