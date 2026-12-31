"""Generate the SYNTHETIC sample dataset used for testing and demos.

    python scripts/make_sample_data.py            -> writes ../sample_data/

Everything produced here is SYNTHETIC: drawn by this script, labelled as such inside the
images/documents, and NOT official information of any institution. Contacts use the
reserved example.edu domain. Real campus data (campus_places.csv) is copied in separately,
see sample_data/README.md.
"""
from __future__ import annotations

import math
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parents[2] / "sample_data"
FONT_DIRS = [Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu"), Path("/Library/Fonts"),
             Path("/System/Library/Fonts/Supplemental")]


def font(names: list[str], size: int) -> ImageFont.ImageFont:
    for d in FONT_DIRS:
        for n in names:
            p = d / n
            if p.is_file():
                return ImageFont.truetype(str(p), size)
    return ImageFont.load_default(size=size)


SANS = ["arial.ttf", "DejaVuSans.ttf", "Arial.ttf"]
BOLD = ["arialbd.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf"]
HAND = ["segoepr.ttf", "comic.ttf", "Comic Sans MS.ttf", "DejaVuSans.ttf"]


def stamp(d: ImageDraw.ImageDraw, w: int, h: int, text="SYNTHETIC SAMPLE - FOR TESTING ONLY") -> None:
    f = font(SANS, 16)
    d.rectangle([0, h - 28, w, h], fill=(255, 240, 200))
    d.text((10, h - 24), text, fill=(140, 80, 0), font=f)


# --------------------------------------------------------------------------- whiteboard
def whiteboard(path: Path) -> None:
    w, h = 1400, 900
    img = Image.new("RGB", (w, h), (246, 247, 244))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w - 1, h - 1], outline=(150, 150, 150), width=14)
    blue, red, black = (20, 60, 170), (190, 30, 30), (30, 30, 30)
    t, s = font(HAND, 54), font(HAND, 40)
    d.text((70, 50), "Unit 2: Ohm's Law & Electrical Power", fill=blue, font=t)
    d.line([70, 125, 900, 125], fill=blue, width=4)
    lines = [
        ("1) Ohm's law:   V = I x R", black),
        ("     V = voltage (volts), I = current (A), R = resistance (ohm)", black),
        ("2) Power:   P = V x I = I^2 R = V^2 / R", red),
        ("3) Series:   R_total = R1 + R2 + R3", black),
        ("4) Parallel:   1/R_p = 1/R1 + 1/R2", black),
        ("Example: R1 = 100 ohm, V = 5 V  ->  I = 0.05 A = 50 mA", blue),
        ("NOTE: check units before substituting!", red),
    ]
    y = 160
    for text, col in lines:
        d.text((80, y), text, fill=col, font=s)
        y += 82
    # small circuit sketch
    x0, y0 = 1060, 220
    d.rectangle([x0, y0, x0 + 260, y0 + 200], outline=black, width=4)
    for i in range(6):  # resistor zigzag on the top wire
        d.line([x0 + 80 + i * 16, y0 + (-12 if i % 2 else 12), x0 + 96 + i * 16, y0 + (12 if i % 2 else -12)], fill=black, width=4)
    d.text((x0 + 105, y0 - 60), "R", fill=black, font=s)
    d.line([x0 - 18, y0 + 80, x0 + 18, y0 + 80], fill=black, width=5)
    d.line([x0 - 10, y0 + 100, x0 + 10, y0 + 100], fill=black, width=5)
    d.text((x0 - 80, y0 + 70), "V", fill=black, font=s)
    stamp(d, w, h)
    img.filter(ImageFilter.GaussianBlur(0.6)).save(path)


# ------------------------------------------------------------------------------ notice
def notice(path: Path) -> None:
    w, h = 1240, 1650
    img = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(img)
    b, r = font(BOLD, 40), font(SANS, 30)
    d.text((w // 2, 70), "EXAMPLE INSTITUTE OF TECHNOLOGY", fill=(0, 0, 0), font=font(BOLD, 46), anchor="mm")
    d.text((w // 2, 125), "Scholarship Section (SYNTHETIC SAMPLE)", fill=(40, 40, 40), font=r, anchor="mm")
    d.line([80, 165, w - 80, 165], fill=(0, 0, 0), width=3)
    d.text((80, 200), "Ref. No.: EIT/SCH/2026/117", fill=(0, 0, 0), font=r)
    d.text((w - 80, 200), "Date: 02/09/2026", fill=(0, 0, 0), font=r, anchor="ra")
    d.text((w // 2, 300), "NOTICE", fill=(0, 0, 0), font=font(BOLD, 52), anchor="mm")
    d.text((w // 2, 360), "Merit-cum-Means Scholarship 2026-27: Registration", fill=(0, 0, 0), font=b, anchor="mm")
    body = [
        "All eligible first-year B.Tech students are informed that registration",
        "for the Merit-cum-Means Scholarship 2026-27 is now open.",
        "",
        "Eligibility: First-year students admitted in 2026-27 with annual",
        "family income below Rs 8,00,000.",
        "",
        "Last date for registration: 30 September 2026",
        "Document verification: 5 October 2026, 10:00 am to 4:00 pm",
        "Venue: Room 12, Administrative Building",
        "",
        "Documents required:",
        "  1. Income certificate (2025-26)",
        "  2. Admission receipt",
        "  3. Bank passbook copy",
        "",
        "Submit the completed form at the Scholarship Section counter.",
        "Contact: scholarship@example.edu",
    ]
    y = 450
    for line in body:
        d.text((90, y), line, fill=(0, 0, 0), font=r)
        y += 46
    d.text((w - 90, y + 80), "Dean, Student Welfare", fill=(0, 0, 0), font=b, anchor="ra")
    stamp(d, w, h, "SYNTHETIC SAMPLE NOTICE - NOT AN OFFICIAL DOCUMENT OF ANY INSTITUTION")
    img = img.rotate(1.2, expand=False, fillcolor=(235, 235, 235), resample=Image.BICUBIC)
    img.save(path, quality=90)


def poster(path: Path) -> None:
    w, h = 1080, 1350
    img = Image.new("RGB", (w, h), (20, 33, 61))
    d = ImageDraw.Draw(img)
    for i in range(40):
        x, y = random.randint(0, w), random.randint(0, h)
        d.ellipse([x, y, x + 8, y + 8], fill=(46, 196, 182))
    d.text((w // 2, 160), "CODE SPRINT 2026", fill=(255, 255, 255), font=font(BOLD, 96), anchor="mm")
    d.text((w // 2, 260), "24-hour campus hackathon", fill=(200, 220, 255), font=font(SANS, 44), anchor="mm")
    lines = ["Date: 14-15 November 2026", "Venue: Seminar Hall 2, Digital Block", "Teams of up to 4 students",
             "Registration closes: 7 November 2026", "Registration fee: Rs 200 per team",
             "Organised by: Computer Society (sample club)", "Contact: codesprint@example.edu"]
    y = 420
    for line in lines:
        d.text((w // 2, y), line, fill=(255, 255, 255), font=font(SANS, 40), anchor="mm")
        y += 80
    stamp(d, w, h, "SYNTHETIC SAMPLE POSTER - FOR TESTING ONLY")
    img.save(path, quality=90)


# ------------------------------------------------------------------------- maintenance
def wall(path: Path, damaged: bool, seed: int, shift: int = 0, light: float = 1.0) -> None:
    random.seed(seed)
    w, h = 1200, 900
    img = Image.new("RGB", (w, h), (226, 220, 205))
    d = ImageDraw.Draw(img)
    for _ in range(2500):  # plaster texture
        x, y = random.randint(0, w), random.randint(0, h)
        c = random.randint(205, 232)
        d.point((x, y), fill=(c, c - 5, c - 18))
    d.rectangle([0, 760, w, h], fill=(120, 90, 60))                   # skirting / floor
    d.rectangle([780 + shift, 140, 1080 + shift, 520], fill=(250, 250, 250), outline=(90, 90, 90), width=6)  # notice board
    d.line([780 + shift, 140, 1080 + shift, 520], fill=(235, 235, 235), width=1)
    d.rectangle([150 + shift, 600, 230 + shift, 660], fill=(245, 245, 240), outline=(120, 120, 120), width=3)  # switch board
    if damaged:
        pts, x, y = [], 330 + shift, 120
        while y < 700:
            x += random.randint(-22, 22)
            y += random.randint(18, 34)
            pts.append((x, y))
        d.line([(330 + shift, 120)] + pts, fill=(70, 60, 50), width=6)
        d.line(pts[8:14], fill=(70, 60, 50), width=3)
        d.ellipse([420 + shift, 520, 640 + shift, 690], fill=(170, 160, 120))        # damp stain
        d.rectangle([180 + shift, 620, 200 + shift, 680], fill=(60, 60, 60))           # exposed wire gap
        d.line([195 + shift, 660, 215 + shift, 720], fill=(200, 30, 30), width=4)      # dangling red wire
    else:
        d.rectangle([300 + shift, 110, 420 + shift, 710], fill=(234, 229, 214))      # fresh patch, slightly different shade
        d.ellipse([430 + shift, 530, 630 + shift, 680], fill=(222, 214, 192))        # faint stain remains
    if light != 1.0:
        img = img.point(lambda v: max(0, min(255, int(v * light))))
    d = ImageDraw.Draw(img)
    stamp(d, w, h, f"SYNTHETIC SAMPLE - Room 204 north wall - {'BEFORE' if damaged else 'AFTER'} maintenance")
    img.save(path, quality=88)


# ---------------------------------------------------------------------------- hardware
COMPONENTS = [("R1", "220R", "res"), ("R2", "10k", "res"), ("LED1", "red", "led"), ("C1", "100uF", "cap"),
              ("SW1", "push", "sw"), ("U1", "NE555", "ic")]


def breadboard(path: Path, view: str, omit: str | None) -> None:
    w, h = 1300, 900
    img = Image.new("RGB", (w, h), (60, 70, 80))
    d = ImageDraw.Draw(img)
    skew = 0 if view == "top" else 60
    d.polygon([(120 + skew, 140), (1180 - skew, 140), (1180, 760), (120, 760)], fill=(238, 238, 230))
    for row in range(14):
        for col in range(40):
            x = 170 + col * 25 + (skew * (1 - row / 14) if view != "top" else 0) * 0.5
            y = 190 + row * 38
            d.rectangle([x, y, x + 6, y + 6], fill=(120, 120, 120))
    f = font(BOLD, 26)
    pos = {"R1": (260, 260), "R2": (260, 420), "LED1": (560, 300), "C1": (760, 460), "SW1": (980, 300), "U1": (560, 520)}
    for name, value, kind in COMPONENTS:
        if name == omit:
            continue
        x, y = pos[name]
        if view != "top":
            x, y = int(x * 0.95 + 30), int(y * 0.9 + 40)
        if kind == "res":
            d.line([x - 60, y, x + 120, y], fill=(150, 150, 150), width=4)
            d.rounded_rectangle([x, y - 14, x + 70, y + 14], 8, fill=(210, 180, 130))
            for i, c in enumerate([(200, 0, 0), (200, 0, 0), (120, 60, 0)]):
                d.rectangle([x + 12 + i * 15, y - 14, x + 19 + i * 15, y + 14], fill=c)
        elif kind == "led":
            d.ellipse([x, y - 30, x + 50, y + 20], fill=(230, 40, 40))
            d.line([x + 15, y + 20, x + 15, y + 70], fill=(150, 150, 150), width=4)
            d.line([x + 35, y + 20, x + 35, y + 60], fill=(150, 150, 150), width=4)
        elif kind == "cap":
            d.rounded_rectangle([x, y - 40, x + 50, y + 30], 10, fill=(30, 60, 160))
            d.rectangle([x + 34, y - 40, x + 44, y + 30], fill=(200, 200, 220))
        elif kind == "sw":
            d.rectangle([x, y - 30, x + 60, y + 30], fill=(30, 30, 30))
            d.ellipse([x + 15, y - 15, x + 45, y + 15], fill=(200, 30, 30))
        elif kind == "ic":
            d.rectangle([x, y - 30, x + 160, y + 30], fill=(25, 25, 25))
            for i in range(4):
                d.rectangle([x + 15 + i * 38, y - 42, x + 25 + i * 38, y - 30], fill=(190, 190, 190))
                d.rectangle([x + 15 + i * 38, y + 30, x + 25 + i * 38, y + 42], fill=(190, 190, 190))
            d.text((x + 40, y - 14), value, fill=(220, 220, 220), font=font(SANS, 22))
        d.text((x, y + 48), name, fill=(20, 20, 20), font=f)
    # jumper wires
    for (x1, y1, x2, y2, c) in [(200, 230, 200, 700, (220, 30, 30)), (1100, 230, 1100, 700, (30, 30, 30)),
                                (330, 260, 560, 300, (30, 140, 30)), (600, 520, 760, 460, (240, 200, 0))]:
        d.line([x1, y1, x2, y2], fill=c, width=6)
    d.rectangle([40, 300, 100, 600], fill=(30, 30, 30))   # battery pack
    d.text((40, 610), "9V", fill=(255, 255, 255), font=f)
    stamp(d, w, h, f"SYNTHETIC SAMPLE - LED blinker prototype ({view} view)")
    img.save(path, quality=90)


def schematic(path: Path) -> None:
    w, h = 1300, 900
    img = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(img)
    k, f = (0, 0, 0), font(SANS, 26)
    d.text((40, 30), "LED blinker (555 astable) - schematic", fill=k, font=font(BOLD, 34))
    d.rectangle([560, 300, 760, 560], outline=k, width=4)
    d.text((600, 410), "U1 NE555", fill=k, font=f)
    # battery
    d.line([120, 380, 200, 380], fill=k, width=5); d.line([140, 410, 180, 410], fill=k, width=5)
    d.text((60, 440), "BT1 9V", fill=k, font=f)
    d.line([160, 380, 160, 160], fill=k, width=3); d.line([160, 410, 160, 760], fill=k, width=3)
    d.line([160, 160, 1150, 160], fill=k, width=3); d.line([160, 760, 1150, 760], fill=k, width=3)

    def resistor(x, y, label):
        pts = [(x, y)]
        for i in range(7):
            pts.append((x + 12 + i * 12, y + (-14 if i % 2 else 14)))
        pts.append((x + 100, y))
        d.line(pts, fill=k, width=3)
        d.text((x + 10, y - 50), label, fill=k, font=f)
    d.line([300, 160, 300, 220], fill=k, width=3); resistor(300, 240, "R2 10k"); d.line([400, 240, 560, 340], fill=k, width=3)
    d.line([460, 160, 460, 200], fill=k, width=3)
    # switch
    d.line([840, 160, 880, 160], fill=k, width=3); d.line([880, 160, 930, 130], fill=k, width=3)
    d.text((860, 90), "SW1", fill=k, font=f)
    # LED + R1 from output
    d.line([760, 430, 860, 430], fill=k, width=3); resistor(860, 430, "R1 220R")
    d.polygon([(1000, 410), (1000, 450), (1040, 430)], outline=k, width=3); d.line([1040, 410, 1040, 450], fill=k, width=3)
    d.text((990, 470), "LED1", fill=k, font=f); d.line([1040, 430, 1150, 430], fill=k, width=3); d.line([1150, 430, 1150, 760], fill=k, width=3)
    # capacitor
    d.line([660, 560, 660, 620], fill=k, width=3); d.line([620, 620, 700, 620], fill=k, width=4); d.line([620, 640, 700, 640], fill=k, width=4)
    d.line([660, 640, 660, 760], fill=k, width=3); d.text((710, 610), "C1 100uF", fill=k, font=f)
    stamp(d, w, h, "SYNTHETIC SAMPLE SCHEMATIC - FOR TESTING ONLY")
    img.save(path)


# --------------------------------------------------------------------------- documents
def documents(folder: Path) -> None:
    import pymupdf

    doc = pymupdf.open()
    pages = [
        ("SYNTHETIC SAMPLE - Example Institute of Technology - Scholarship Guide 2026-27\n"
         "This document is synthetic test data and is NOT an official document of any institution.\n\n"
         "1. Merit-cum-Means Scholarship\n"
         "First-year B.Tech students admitted in 2026-27 whose annual family income is below Rs 8,00,000\n"
         "may apply. Registration closes on 30 September 2026.\n\n"
         "2. Where to submit\n"
         "Completed scholarship forms must be submitted in person at the Scholarship Section counter,\n"
         "Room 12, Administrative Building, between 10:00 am and 4:00 pm on working days.\n"
         "Online submissions are not accepted."),
        ("3. Documents required\n"
         "Income certificate for 2025-26, admission receipt, copy of bank passbook and Aadhaar-linked\n"
         "bank account details.\n\n"
         "4. Disbursement\n"
         "Approved scholarships are credited to the student's bank account by 31 January 2027.\n\n"
         "5. Contact\n"
         "Scholarship Section, scholarship@example.edu."),
    ]
    for text in pages:
        p = doc.new_page()
        p.insert_textbox(pymupdf.Rect(60, 60, 540, 780), text, fontsize=11)
    doc.save(folder / "SYNTHETIC_scholarship_guide_2026.pdf")
    doc.close()
    (folder / "SYNTHETIC_library_rules.txt").write_text(
        "SYNTHETIC SAMPLE - Example Institute of Technology - Central Library Rules (test data, not official)\n\n"
        "Library timings: Monday to Saturday, 8:00 am to 8:00 pm. Closed on Sundays and public holidays.\n\n"
        "Borrowing: undergraduate students may borrow 4 books for 14 days; postgraduate students 6 books.\n"
        "A fine of Rs 2 per day is charged for late returns.\n\n"
        "The digital library on the first floor has 20 computers for e-journals and NPTEL videos.\n",
        encoding="utf-8")
    (folder / "SYNTHETIC_library_rules_v2_extended_hours.txt").write_text(
        "SYNTHETIC SAMPLE - Example Institute of Technology - Central Library Rules, revised (test data, not official)\n\n"
        "Library timings (revised): Monday to Saturday, 8:00 am to 10:00 pm; Sunday 12:00 noon to 7:30 pm.\n\n"
        "Borrowing: undergraduate students may borrow 4 books for 14 days; postgraduate students 6 books.\n"
        "A fine of Rs 2 per day is charged for late returns.\n", encoding="utf-8")


def timetable(path: Path) -> None:
    w, h = 1600, 1000
    img = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(img)
    b, r, sm = font(BOLD, 30), font(SANS, 24), font(SANS, 20)
    d.text((w // 2, 50), "EXAMPLE INSTITUTE OF TECHNOLOGY - Dept. of Computer Science", fill=(0, 0, 0), font=b, anchor="mm")
    d.text((w // 2, 95), "Time Table: B.Tech Semester III, Section A (w.e.f. 20/07/2026)  Room 204", fill=(0, 0, 0), font=r, anchor="mm")
    slots = ["9:00-10:00", "10:00-11:00", "11:15-12:15", "12:15-1:15", "2:00-4:00"]
    rows = [("MON", ["DSA", "DBMS", "Maths-III", "OOP", "DSA Lab"]),
            ("TUE", ["DBMS", "Maths-III", "DSA", "COA", "OOP Lab"]),
            ("WED", ["COA", "OOP", "DBMS", "Maths-III", "DBMS Lab"]),
            ("THU", ["Maths-III", "DSA", "COA", "DBMS", "Library"]),
            ("FRI", ["OOP", "COA", "DSA", "Tutorial", "Mentoring"])]
    x0, y0, cw, rh = 60, 150, 264, 120
    d.rectangle([x0, y0, x0 + 180, y0 + 70], outline=(0, 0, 0), width=2)
    d.text((x0 + 90, y0 + 35), "Day", fill=(0, 0, 0), font=b, anchor="mm")
    for j, t in enumerate(slots):
        x = x0 + 180 + j * cw
        d.rectangle([x, y0, x + cw, y0 + 70], fill=(230, 236, 250), outline=(0, 0, 0), width=2)
        d.text((x + cw // 2, y0 + 35), t, fill=(0, 0, 0), font=r, anchor="mm")
    for i, (day, subs) in enumerate(rows):
        y = y0 + 70 + i * rh
        d.rectangle([x0, y, x0 + 180, y + rh], outline=(0, 0, 0), width=2)
        d.text((x0 + 90, y + rh // 2), day, fill=(0, 0, 0), font=b, anchor="mm")
        for j, sub in enumerate(subs):
            x = x0 + 180 + j * cw
            d.rectangle([x, y, x + cw, y + rh], outline=(0, 0, 0), width=2)
            d.text((x + cw // 2, y + rh // 2), sub, fill=(0, 0, 0), font=r, anchor="mm")
    d.text((60, h - 60), "Lunch break 1:15-2:00. Short break 11:00-11:15.", fill=(0, 0, 0), font=sm)
    stamp(d, w, h)
    img.save(path)


CIRCULAR_LINES = [
    '# SYNTHETIC SAMPLE - Example Institute of Technology',
    '',
    '**Academic circular No. EIT/ACAD/2026/42 (test data, not an official circular)**',
    '',
    '## Mid-semester examinations, odd semester 2026-27',
    '',
    '- Mid-semester examinations for B.Tech semesters III, V and VII will be held from 14 to 18 September 2026.',
    '- Students must carry their college identity card to every examination. Entry closes 15 minutes after the start.',
    '- The seating arrangement will be displayed on the notice board outside the Examination Cell two days before the first paper.',
    '- Students with attendance below 75% must meet their class mentor before 7 September 2026.',
    '- Re-examination requests on medical grounds must reach the Examination Cell within 3 working days, with a medical certificate.',
    '',
    'Issued by: Dean Academics (synthetic). Contact: exams@example.edu',
    '',
]


def circular(folder: Path) -> None:
    (folder / "SYNTHETIC_academic_circular_mid_semester_exams.md").write_text(
        chr(10).join(CIRCULAR_LINES), encoding="utf-8")


def main() -> int:
    random.seed(7)
    for sub in ("visual_qa", "digest", "dot_connector/maintenance", "dot_connector/hardware", "knowledge"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)
    whiteboard(OUT / "digest" / "SYNTHETIC_whiteboard_ohms_law.png")
    notice(OUT / "digest" / "SYNTHETIC_scholarship_notice.jpg")
    poster(OUT / "digest" / "SYNTHETIC_hackathon_poster.jpg")
    timetable(OUT / "digest" / "SYNTHETIC_timetable_cse_sem3.png")
    wall(OUT / "dot_connector/maintenance" / "SYNTHETIC_room204_before.jpg", True, 3)
    wall(OUT / "dot_connector/maintenance" / "SYNTHETIC_room204_after.jpg", False, 3, shift=18, light=1.08)
    breadboard(OUT / "dot_connector/hardware" / "SYNTHETIC_prototype_top.jpg", "top", omit="C1")
    breadboard(OUT / "dot_connector/hardware" / "SYNTHETIC_prototype_angle.jpg", "angle", omit="C1")
    schematic(OUT / "dot_connector/hardware" / "SYNTHETIC_schematic.png")
    notice(OUT / "visual_qa" / "SYNTHETIC_scholarship_notice_photo.jpg")
    documents(OUT / "knowledge")
    circular(OUT / "knowledge")
    print(f"Synthetic sample data written to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
