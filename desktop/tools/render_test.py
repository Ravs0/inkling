import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QPainter, QColor
from PySide6.QtCore import Qt
from inkling.creature import Octopus
class C: roam=True; ink='iron'; notes=True
app = QApplication([])
o = Octopus(C()); o.timer.stop()
out = QImage(1360, 340, QImage.Format_ARGB32); out.fill(QColor(255,255,255))
p = QPainter(out); p.fillRect(680, 0, 680, 340, QColor(32,33,38))
def run(n):
    for _ in range(n): o.tick()
o.mode='hover'; o.until=1e9; run(80); p.drawImage(0,0,o.grab().toImage())
o.mode='rest'; o.until=1e9; run(200); p.drawImage(340,0,o.grab().toImage())
o.mode='hover'; o.until=1e9; run(60); p.drawImage(680,0,o.grab().toImage())
o.mode='approach'; o.tx, o.ty = o.px+900, o.py-300; o.next_jet=0; run(14); p.drawImage(1020,0,o.grab().toImage())
p.end(); out.save(sys.argv[1])
big = o.grab().toImage().scaled(680,680, Qt.KeepAspectRatio, Qt.SmoothTransformation)
o.mode='hover'; run(60); big = o.grab().toImage()
bg = QImage(340,340,QImage.Format_ARGB32); bg.fill(QColor(255,255,255)); q=QPainter(bg); q.drawImage(0,0,big); q.end()
bg.scaled(680,680, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(sys.argv[2])
t=time.perf_counter()
for _ in range(40): o.tick(); o.grab()
print('ms/frame', (time.perf_counter()-t)/40*1000)
