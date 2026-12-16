"""Renders every expression to tests/expressions.png (light and dark backgrounds)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from PySide6.QtCore import QRect, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from inkling.creature import Octopus  # noqa: E402


class C:
    roam, ink, notes = True, "iron", True


CLOSE = "--close" in sys.argv
app = QApplication([])
o = Octopus(C())
o.timer.stop()
moods = ["neutral", "happy", "excited", "laughing", "love", "proud", "thinking", "focused", "surprised", "concerned", "sad", "sleepy", "talking"]
cell = 230
cols = 5
rows = (len(moods) + cols - 1) // cols
sheet = QImage(cols * cell, rows * cell, QImage.Format_ARGB32)
sheet.fill(QColor(250, 250, 248))
p = QPainter(sheet)
for i, m in enumerate(moods):
    o.mode, o.until = "hover", 1e9
    o.vx = o.vy = 0
    o.speaking = m == "talking"
    o.set_mood("neutral" if m == "talking" else m, 999)
    o.blink_at = 1e9
    for _ in range(45):
        o.tick()
        o.vx = o.vy = 0
    img = o.grab().toImage()
    x, y = (i % cols) * cell, (i // cols) * cell
    if i % 2:
        p.fillRect(x, y, cell, cell, QColor(36, 38, 44))
    src = QRect((img.width() - 90) // 2, (img.height() - 90) // 2 + 2, 90, 90) if CLOSE else QRect((img.width() - 260) // 2, (img.height() - 300) // 2 - 20, 260, 260)
    p.drawImage(QRect(x, y, cell, cell), img, src)
    p.setPen(QColor(120, 120, 120))
    p.setFont(QFont("Segoe UI", 10))
    p.drawText(x + 8, y + 18, m)
p.end()
out = os.path.join(ROOT, "tests", "expressions-close.png" if CLOSE else "expressions.png")
sheet.save(out)
print(out)
