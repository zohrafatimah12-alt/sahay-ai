"""Hand-written SVG artwork, returned as data URIs. All of it is illustration, not AI output."""
import base64
import math

CU, CU2, DEEP, CREAM, MUT, BG = "#B8481F", "#E07B39", "#F3E6D6", "#3B2416", "#8A6A55", "#FAF3EA"


def uri(body, w, h):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
           f'font-family="system-ui,sans-serif"><style>@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>{body}</svg>')
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def wave(w=900, h=620):
    """Dotted copper surface."""
    rows = []
    for j in range(30):
        dots = []
        for i in range(62):
            x = i * 15 + j * 3 - 40
            y = 150 + j * 12 + 55 * math.sin(i / 8 + j / 7) + 30 * math.sin(i / 3.7 - j / 5)
            crest = (math.cos(i / 8 + j / 7) + 1) / 2
            fade = max(0, math.sin(math.pi * i / 61)) * (0.25 + 0.75 * crest)
            dots.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{0.8 + 1.6 * crest:.1f}" opacity="{fade:.2f}"/>')
        color = (CU, CREAM, CU2)[j % 3]
        rows.append(f'<g fill="{color}" style="animation:f 7s ease-in-out {-j * 0.23:.2f}s infinite">{"".join(dots)}</g>')
    return uri("<style>@keyframes f{50%{transform:translateY(-16px)}}</style>" + "".join(rows), w, h)


def _box(x, y, w, h, label, delay=0):
    return (f'<g style="animation:a .6s {delay}s both"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="none" stroke="{CU}" stroke-width="2"/>'
            f'<text x="{x}" y="{y - 7}" fill="{CREAM}" font-size="13">{label}</text>'
            f'<circle cx="{x}" cy="{y}" r="3.5" fill="{CREAM}"/><circle cx="{x + w}" cy="{y + h}" r="3.5" fill="{CREAM}"/></g>')


ROOM = (f'<g fill="none" stroke="{MUT}" stroke-width="1.5"><path d="M20 20L150 80H450L580 20M150 80V250H450V80M20 380L150 250M580 380L450 250"/>'
        f'<path d="M265 250V125H335V250"/><path d="M165 250v-55h70v55M180 195v-30h40v30"/><path d="M385 262h48l8 44h-62zM397 262v-14h24v14"/></g>')


def room(delay=0.0, scan=True):
    line = (f'<rect x="20" y="20" width="560" height="2" fill="{CU}" style="animation:s 3s ease-in-out {delay}s infinite alternate"/>'
            if scan else "")
    access = (f'<g transform="translate(532 52)" fill="none" stroke="{CU}" stroke-width="2.5" style="animation:a 1s {delay + 1}s both">'
              f'<circle r="21"/><circle cy="-10" r="3" fill="{CU}"/><path d="M-11-3H11M0-3V5M0 5L-7 14M0 5L7 14"/></g>')
    return uri("<style>@keyframes a{from{opacity:0}}@keyframes s{to{transform:translateY(350px)}}</style>"
               + ROOM + _box(376, 242, 74, 70, "example: bag in path", delay + .3)
               + _box(160, 158, 82, 96, "example: chair", delay + .6) + line + access, 600, 400)


def hand():
    pts = [(300, 350), (250, 320), (214, 283), (190, 248), (170, 222), (262, 240), (246, 180), (237, 142), (230, 108),
           (300, 232), (299, 164), (298, 120), (297, 82), (336, 242), (346, 180), (352, 140), (357, 106), (368, 264),
           (392, 218), (407, 188), (420, 160)]
    bones = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11), (11, 12),
             (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (0, 17), (17, 18), (18, 19), (19, 20)]
    body = "".join(f'<path d="M{pts[a][0]} {pts[a][1]}L{pts[b][0]} {pts[b][1]}" stroke="{CU}" stroke-width="2.5"/>' for a, b in bones)
    body += "".join(f'<circle cx="{x}" cy="{y}" r="5" fill="{CREAM}"/>' for x, y in pts)
    return uri(f'<rect width="600" height="420" rx="18" fill="#FFF8EE"/>{body}<rect x="140" y="55" width="310" height="320" rx="8" fill="none" stroke="{MUT}" stroke-dasharray="8 7"/>'
               f'<text x="24" y="400" fill="{CREAM}" font-size="17">21 landmarks per hand → text → speech</text>', 600, 420)


def notice():
    return uri(f'<rect width="600" height="300" rx="18" fill="#FFF8EE"/><rect x="40" y="60" width="520" height="130" rx="16" fill="{DEEP}" stroke="{CU}" stroke-width="3"/>'
               f'<text x="75" y="140" font-size="46">🔔</text><text x="150" y="118" fill="#fff" font-size="30" font-weight="800">Doorbell</text>'
               f'<text x="150" y="155" fill="#fff" font-size="18">Someone is at the door.</text><rect x="200" y="220" width="200" height="46" rx="23" fill="{CU}"/>'
               f'<text x="300" y="249" text-anchor="middle" fill="{BG}" font-weight="700" font-size="16">Acknowledge</text>', 600, 300)


def care():
    rows = "".join(f'<rect x="30" y="{70 + i * 68}" width="540" height="54" rx="12" fill="#F3E6D6" stroke="{DEEP}"/>'
                   f'<text x="50" y="{103 + i * 68}" fill="{CREAM}" font-size="17">{a}</text>'
                   f'<text x="550" y="{103 + i * 68}" text-anchor="end" fill="{CU}" font-size="14">{b}</text>'
                   for i, (a, b) in enumerate([("Assistance request: Please call me", "Waiting"),
                                               ("Home-safety report (shared by you)", "Acknowledged"),
                                               ("Doorbell alert (simulated)", "Acknowledged")]))
    return uri(f'<rect width="600" height="300" rx="18" fill="#FFF8EE"/><text x="30" y="44" fill="{CU}" font-size="18" font-weight="700">Caregiver view · local demo</text>{rows}', 600, 300)
