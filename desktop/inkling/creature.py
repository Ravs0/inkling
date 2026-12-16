"""The octopus: a pen-and-ink sketch that swims around your screen on its own.

Drawing: every outline is a hand-jittered pen stroke over a faint white halo
(so it reads on dark and light screens), with hatching for shade, suckers on
the arms and horizontal, slit-shaped pupils like a real octopus. Lines
"boil" (re-jitter) about seven times a second, like hand-drawn animation.

Movement: it jets in pulses (mantle squeezes, arms stream behind), glides,
hovers and sometimes rests with its arm tips curled. Each arm is a soft chain,
so it trails and ripples naturally. When it fixes something, it swims over to
your caret without covering the line you're typing.
"""
from __future__ import annotations

import math
import random
import time

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QCursor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication, QPainter,
                           QPainterPath, QPen, QPixmap, QRadialGradient)
from PySide6.QtWidgets import QWidget

from . import winio as win

INKS = {"iron": (30, 32, 48), "sepia": (86, 56, 32), "indigo": (34, 44, 96)}
RISK_INK = (142, 40, 28)
FPS = 30
TAU = math.tau


def hand_font(size: float) -> QFont:
    fams = set(QFontDatabase.families())
    for name in ("Ink Free", "Segoe Print", "Segoe Script"):
        if name in fams:
            f = QFont(name)
            f.setPointSizeF(size)
            return f
    f = QFont("Georgia")
    f.setPointSizeF(size)
    f.setItalic(True)
    return f


def smooth(pts) -> QPainterPath:
    """Catmull-Rom spline through points, as cubic Béziers."""
    path = QPainterPath(QPointF(*pts[0]))
    n = len(pts)
    for i in range(n - 1):
        p0 = pts[i - 1] if i else pts[i]
        p1, p2 = pts[i], pts[i + 1]
        p3 = pts[i + 2] if i + 2 < n else p2
        path.cubicTo(p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6,
                     p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6, p2[0], p2[1])
    return path


def sample(path: QPainterPath, n: int, a=0.0, b=1.0):
    out = []
    for i in range(n):
        q = path.pointAtPercent(a + (b - a) * i / (n - 1))
        out.append((q.x(), q.y()))
    return out


def lerp_angle(a, b, k):
    d = (b - a + math.pi) % TAU - math.pi
    return a + d * k


class Arm:
    def __init__(self, k: int, n: int = 13):
        self.k, self.n = k, n
        phi = math.pi * (0.06 + 0.88 * k / 7)
        self.root_x, self.root_y = -math.cos(phi) * 20, 9 + math.sin(phi) * 4
        self.seg = [12.8 * (1 - 0.5 * i / n) for i in range(n)]
        self.curl = random.choice((-1, 1)) * random.uniform(0.7, 1.25)
        self.phase = random.uniform(0, TAU)
        self.front = k in (1, 3, 4, 6)
        self.pts = [[0.0, 0.0] for _ in range(n)]
        self.prev = [[0.0, 0.0] for _ in range(n)]

    def place(self, x, y):
        for i in range(self.n):
            self.pts[i] = [x, y + i * 9]
            self.prev[i] = [x, y + i * 9]

    def step(self, body, t, spread, activity, curlmul, extra=0.0):
        rx, ry = body.to_world(self.root_x, self.root_y)
        P, prev = self.pts, self.prev
        P[0] = [rx, ry]
        prev[0] = [rx, ry]
        for i in range(1, self.n):
            vx, vy = (P[i][0] - prev[i][0]) * 0.86, (P[i][1] - prev[i][1]) * 0.86
            prev[i] = P[i][:]
            P[i][0] += vx
            P[i][1] += vy + 0.05
        a = -((self.k - 3.5) / 3.5) * spread + extra
        dx, dy = body.down()
        tx, ty = rx, ry
        for i in range(1, self.n):
            u = i / (self.n - 1)
            a += self.curl * curlmul * 0.24 * u * u + math.sin(t * 1.6 - i * 0.5 + self.phase) * 0.07 * activity * (0.35 + u)
            ca, sa = math.cos(a), math.sin(a)
            ddx, ddy = dx * ca - dy * sa, dx * sa + dy * ca
            tx += ddx * self.seg[i - 1]
            ty += ddy * self.seg[i - 1]
            s = 0.20 * (1 - u) ** 1.5 + 0.02
            P[i][0] += (tx - P[i][0]) * s
            P[i][1] += (ty - P[i][1]) * s
        for _ in range(2):
            for i in range(1, self.n):
                ax, ay = P[i - 1]
                bx, by = P[i]
                ddx, ddy = bx - ax, by - ay
                d = math.hypot(ddx, ddy) or 1e-6
                L = self.seg[i - 1]
                P[i][0] = ax + ddx / d * L
                P[i][1] = ay + ddy / d * L


class Octopus(QWidget):
    clicked = Signal()
    pdf_dropped = Signal(str)
    menu_requested = Signal(QPoint)
    moved_by_user = Signal(bool)

    S = 380

    def __init__(self, cfg):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool |
                         Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.cfg = cfg
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.resize(self.S, self.S)
        g = QGuiApplication.primaryScreen().availableGeometry()
        self.px, self.py = g.right() - 260.0, g.bottom() - 260.0
        self.vx = self.vy = 0.0
        self.theta = 0.0
        self.t = 0.0
        self.jet = 0.0
        self.mode = "wander"
        self.until = 0.0
        self.next_jet = 0.0
        self.tx, self.ty = self.px - 300, self.py - 200
        self.look = (0.0, 1.0)
        self.caret = None          # (x, y, h) in logical px
        self.typed_at = -99.0
        self.blink_at = 3.0
        self.drag = None
        self.arms = [Arm(k) for k in range(8)]
        for a in self.arms:
            a.place(*self.to_world(a.root_x, a.root_y))
        rnd = random.Random(7)
        self.hatch = [(rnd.uniform(-1.4, 1.4), rnd.uniform(0.75, 1.0)) for _ in range(40)]
        self.spots = [(rnd.uniform(-22, 6), rnd.uniform(-66, -18), rnd.uniform(0, TAU), rnd.uniform(1.2, 2.2)) for _ in range(9)]
        self.timer = QTimer(self, interval=int(1000 / FPS), timeout=self.tick)
        self.timer.start()
        self.on_tick = None
        self.mood = "neutral"
        self.mood_until = 0.0
        self.mood_start = 0.0
        self.speaking = False
        self.listening = False
        self.hearing = False
        self.setAcceptDrops(True)  # drop a PDF on the octopus to have it fixed

    # ---------------------------------------------------------- frames
    def to_world(self, x, y):
        c, s = math.cos(self.theta), math.sin(self.theta)
        return self.px + c * x - s * y, self.py + s * x + c * y

    def down(self):
        return -math.sin(self.theta), math.cos(self.theta)

    def showEvent(self, e):
        super().showEvent(e)
        win.make_no_activate(int(self.winId()))

    # ---------------------------------------------------------- behaviour
    def screens_rect(self):
        rect = None
        for s in QGuiApplication.screens():
            g = s.availableGeometry()
            rect = g if rect is None else rect.united(g)
        return rect

    def screen_at_body(self):
        for s in QGuiApplication.screens():
            if s.availableGeometry().contains(int(self.px), int(self.py)):
                return s.availableGeometry()
        return QGuiApplication.primaryScreen().availableGeometry()

    def covers(self, x, y, cx, cy, ch):
        return (x - 75 < cx < x + 75) and (y - 100 < cy + ch and cy < y + 130)

    def pick_wander(self):
        g = self.screen_at_body()
        if random.random() < 0.08 and len(QGuiApplication.screens()) > 1:
            g = random.choice(QGuiApplication.screens()).availableGeometry()
        m = 130
        recent = self.caret and self.t - self.typed_at < 12
        for _ in range(30):
            if recent:
                cx, cy, ch = self.caret
                ang, r = random.uniform(0, TAU), random.uniform(220, 420)
                x, y = cx + math.cos(ang) * r, cy + math.sin(ang) * r * 0.7
            else:
                x, y = random.uniform(g.left() + m, g.right() - m), random.uniform(g.top() + m, g.bottom() - m)
            x = min(max(x, g.left() + m), g.right() - m)
            y = min(max(y, g.top() + 100), g.bottom() - 140)
            if not (recent and self.covers(x, y, *self.caret)):
                break
        self.tx, self.ty = x, y
        self.mode = "wander"

    def set_mood(self, mood, seconds=6.0):
        """Show an expression for a while: happy, excited, thinking, concerned, sad, surprised, love,
        laughing, sleepy, proud, focused or neutral."""
        self.mood = mood or "neutral"
        self.mood_until = self.t + seconds
        self.mood_start = self.t
        if mood in ("excited", "surprised", "proud", "laughing") and self.mode != "drag":
            self.vy -= 2.5  # a little hop

    def go_to_caret(self, caret):
        """Swim beside the caret: above the line if there's room, otherwise below; never on top of it."""
        if caret:
            self.caret = caret
            self.typed_at = self.t
        if not self.caret or self.mode == "drag":
            return
        cx, cy, ch = self.caret
        g = self.screen_at_body()
        for s in QGuiApplication.screens():
            if s.availableGeometry().contains(int(cx), int(cy)):
                g = s.availableGeometry()
        x = cx + 150 if cx + 230 < g.right() else cx - 150
        y = cy - 135 if cy - 230 > g.top() else cy + ch + 110
        self.tx, self.ty = x, y
        if self.mode != "stay":
            self.mode = "approach"
            self.next_jet = min(self.next_jet, self.t + 0.05)

    def keep_company(self, caret):
        """You're typing: drift nearer if far away, but don't rush."""
        if caret:
            self.caret = caret
        self.typed_at = self.t
        if self.mode in ("wander", "hover") and self.caret:
            cx, cy, _ = self.caret
            if math.hypot(self.px - cx, self.py - cy) > 650 and random.random() < 0.35:
                self.pick_wander()

    def summon(self, x, y):
        self.caret = (x, y, 18)
        self.typed_at = self.t
        self.mode = "approach"
        self.tx, self.ty = x + 140, y - 120
        self.next_jet = self.t

    def tick(self):
        dt = 1 / FPS
        self.t += dt
        t = self.t
        roam = self.cfg.roam
        if self.mode == "drag":
            self.vx = self.vy = 0
        else:
            if not roam and self.mode in ("wander", "hover", "rest"):
                self.mode, self.until = "stay", 1e12
            dx, dy = self.tx - self.px, self.ty - self.py
            dist = math.hypot(dx, dy)
            moving = self.mode in ("wander", "approach")
            if moving and dist < 28:
                if self.mode == "approach":
                    self.mode, self.until = "linger", t + 7
                else:
                    r = random.random()
                    self.mode, self.until = ("rest", t + random.uniform(9, 22)) if r < 0.25 else ("hover", t + random.uniform(2, 7))
            elif moving and t >= self.next_jet:
                push = min(max(dist * 0.032, 2.4), 9.5 if self.mode == "approach" else 6.5)
                self.vx += dx / dist * push
                self.vy += dy / dist * push
                self.jet = 1.0
                self.next_jet = t + (random.uniform(0.45, 0.7) if self.mode == "approach" else random.uniform(0.8, 1.6))
            if self.mode in ("hover", "rest", "linger") and t > self.until:
                self.pick_wander()
            drift = 0.02 if self.mode != "rest" else 0.008
            self.vx += math.sin(t * 0.61) * drift
            self.vy += math.cos(t * 0.47) * drift
            k = 0.935 if self.mode != "rest" else 0.88
            self.vx *= k
            self.vy *= k
            self.px += self.vx
            self.py += self.vy
            r = self.screens_rect()
            if r is not None:
                self.px = min(max(self.px, r.left() + 40), r.right() - 40)
                self.py = min(max(self.py, r.top() + 90), r.bottom() - 60)
        speed = math.hypot(self.vx, self.vy)
        if speed > 1.1:
            target = math.atan2(self.vx, -self.vy)
            self.theta = lerp_angle(self.theta, target, 0.09)
        else:
            self.theta = lerp_angle(self.theta, math.sin(t * 0.5) * 0.10, 0.04)
        self.jet *= 0.90
        # where the eyes look
        cur = QCursor.pos()
        mx, my = cur.x() - self.px, cur.y() - self.py
        if self.caret and t - self.typed_at < 8:
            lx, ly = self.caret[0] - self.px, self.caret[1] - self.py
        elif math.hypot(mx, my) < 420:
            lx, ly = mx, my
        else:
            lx, ly = self.vx * 40, self.vy * 40 + 1
        d = math.hypot(lx, ly) or 1
        self.look = (lx / d, ly / d)
        if self.mood != "neutral" and t > self.mood_until:
            self.mood = "neutral"
        mood = self.mood if self.mood != "neutral" else ("sleepy" if self.mode == "rest" else "neutral")
        rest = self.mode == "rest"
        gliding = speed > 1.6
        spread = (0.55 if gliding else 0.9) - 0.4 * self.jet + (0.45 if rest else 0)
        activity = 1.0 if not rest else 0.35
        curlmul = (2.6 if rest else 1.0 if gliding else 1.8) * (1 - 0.8 * self.jet)
        gesture = {"excited": "up", "proud": "up", "surprised": "up", "laughing": "up", "happy": "wave", "love": "hug",
                   "sad": "curl", "sleepy": "curl", "concerned": "curl", "thinking": "chin"}.get(mood)
        if gesture == "up":
            spread, curlmul, activity = 1.9, -0.6, 1.6
        elif gesture == "curl":
            spread, curlmul, activity = 0.35, 3.2, 0.4
        elif gesture == "hug":
            spread, curlmul = 0.25, 2.2
        for a in self.arms:
            extra = 0.0
            if gesture == "wave" and a.k == 6:
                extra = -2.4 + math.sin(t * 9) * 0.35
            elif gesture == "chin" and a.k == 4:
                extra = -2.7
            a.step(self, t, spread, activity, curlmul, extra)
        if t > self.blink_at + 0.14:
            self.blink_at = t + random.uniform(2.5, 6.0)
        self.move(int(self.px - self.S / 2), int(self.py - self.S / 2))
        self.update()
        if self.on_tick:
            self.on_tick()

    # ---------------------------------------------------------- input
    def dragEnterEvent(self, e):
        if any(u.toLocalFile().lower().endswith(".pdf") for u in e.mimeData().urls()):
            e.acceptProposedAction()
            self.set_mood("excited", 2)

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            if u.toLocalFile().lower().endswith(".pdf"):
                self.pdf_dropped.emit(u.toLocalFile())
                break

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.drag = (e.globalPosition().toPoint(), self.px, self.py, False)
        elif e.button() == Qt.RightButton:
            self.menu_requested.emit(e.globalPosition().toPoint())

    def mouseMoveEvent(self, e):
        if not self.drag:
            return
        start, ox, oy, moved = self.drag
        d = e.globalPosition().toPoint() - start
        if moved or abs(d.x()) + abs(d.y()) > 5:
            self.drag = (start, ox, oy, True)
            self.mode = "drag"
            self.px, self.py = ox + d.x(), oy + d.y()

    def mouseReleaseEvent(self, e):
        if not self.drag:
            return
        moved = self.drag[3]
        self.drag = None
        if moved:
            self.mode, self.until = ("stay", 1e12) if not self.cfg.roam else ("linger", self.t + 25)
            self.tx, self.ty = self.px, self.py
            self.moved_by_user.emit(True)
        else:
            self.clicked.emit()

    def mouseDoubleClickEvent(self, e):
        self.cfg.roam = not self.cfg.roam
        self.mode = "stay" if not self.cfg.roam else "wander"
        self.until = 1e12 if not self.cfg.roam else 0
        self.moved_by_user.emit(False)

    # ---------------------------------------------------------- drawing
    def ink(self, alpha=235):
        r, g, b = INKS.get(self.cfg.ink, INKS["iron"])
        return QColor(r, g, b, alpha)

    def body_pixmap(self, seed):
        """The body is redrawn only when the lines 'boil' (7 times a second) or its shape changes."""
        blink = self.blink_at < self.t < self.blink_at + 0.14
        key = (seed, round(self.jet, 1), self.cfg.ink)
        if key != getattr(self, "_bkey", None):
            dpr = self.devicePixelRatioF() or 1.0
            pm = QPixmap(int(130 * dpr), int(150 * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            q = QPainter(pm)
            q.setRenderHint(QPainter.Antialiasing)
            q.translate(65, 100)
            th, self.theta = self.theta, self.theta
            self.draw_body(q, random.Random(seed))
            q.end()
            self._bpix, self._bkey = pm, key
        return self._bpix

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        ox, oy = self.px - self.S / 2, self.py - self.S / 2
        seed = int(self.t * 7)
        back = [a for a in self.arms if not a.front]
        front = [a for a in self.arms if a.front]
        for a in back:
            self.draw_arm(p, a, ox, oy, random.Random(seed * 31 + a.k), 0.62)
        pm = self.body_pixmap(seed)
        p.save()
        p.translate(self.px - ox, self.py - oy)
        p.rotate(math.degrees(self.theta))
        p.drawPixmap(QPointF(-65, -100), pm)
        p.restore()
        for a in front:
            self.draw_arm(p, a, ox, oy, random.Random(seed * 31 + a.k), 1.0)
        p.save()  # the face goes on top of the arms so the mouth always shows
        p.translate(self.px - ox, self.py - oy)
        p.rotate(math.degrees(self.theta))
        self.draw_face(p, random.Random(seed + 7), self.ink())
        p.restore()
        if self.listening:  # the recording light: a ring while listening, solid red while it hears speech
            hx, hy = self.to_world(20, -70)
            p.setPen(QPen(QColor(255, 255, 255, 170), 3.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(hx - ox, hy - oy), 5.5, 5.5)
            if self.hearing:
                pulse = 0.6 + 0.4 * abs(math.sin(self.t * 3))
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(200, 30, 30, int(235 * pulse)))
            else:
                p.setPen(QPen(QColor(200, 30, 30, 170), 1.4))
            p.drawEllipse(QPointF(hx - ox, hy - oy), 4.5, 4.5)
        if self.jet > 0.25:
            self.draw_jet(p, ox, oy)
        p.end()

    def stroke(self, p, pts, w, color, rng, jit=0.55, halo=True):
        j = [(x + rng.uniform(-jit, jit), y + rng.uniform(-jit, jit)) for x, y in pts]
        path = smooth(j)
        p.setBrush(Qt.NoBrush)  # a pen line, never a filled shape
        if halo:
            p.setPen(QPen(QColor(255, 255, 255, 120), w + 3.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)
        p.setPen(QPen(color, w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
        if len(j) > 4:  # a second, lighter pass over part of the line, like a pen going back over it
            a = rng.randint(0, len(j) // 3)
            b = min(len(j), a + rng.randint(len(j) // 2, len(j)))
            sub = [(x + 0.7, y + 0.5) for x, y in j[a:b]]
            if len(sub) > 1:
                c = QColor(color)
                c.setAlpha(int(color.alpha() * 0.38))
                p.setPen(QPen(c, max(0.6, w * 0.6), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPath(smooth(sub))

    def silhouette(self):
        jet, b = self.jet, math.sin(self.t * 2.1) * 0.03
        W, L = 1 + b - 0.17 * jet, 1 + 0.09 * jet - b * 0.5
        path = QPainterPath(QPointF(-19, -4))
        path.cubicTo(-31 * W, -26 * L, -27 * W, -74 * L, 4, -77 * L)
        path.cubicTo(30 * W, -79 * L, 34 * W, -27 * L, 19, -4)
        mantle = QPainterPath(path)
        path.cubicTo(24, 2, 22, 9, 16, 12)
        path.quadTo(0, 16, -16, 12)
        path.cubicTo(-22, 9, -24, 2, -19, -4)
        return path, mantle

    def draw_body(self, p, rng):
        ink = self.ink()
        sil, mantle = self.silhouette()
        jet, b = self.jet, math.sin(self.t * 2.1) * 0.03
        W, L = 1 + b - 0.17 * jet, 1 + 0.09 * jet - b * 0.5
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(250, 247, 239, 95)))
        p.drawPath(sil)
        wash = QRadialGradient(QPointF(-10, -58 * L), 70)
        wash.setColorAt(0.0, QColor(0, 0, 0, 0))
        wash.setColorAt(0.45, self.ink(10))
        wash.setColorAt(1.0, self.ink(70))
        p.setBrush(QBrush(wash))
        p.drawPath(sil)
        # web between the arm roots
        for k in range(7):
            a, c = self.arms[k], self.arms[k + 1]
            mx, my = (a.root_x + c.root_x) / 2, (a.root_y + c.root_y) / 2 + 7
            self.stroke(p, [(a.root_x, a.root_y + 2), (mx, my), (c.root_x, c.root_y + 2)], 0.7, self.ink(110), rng, 0.3, halo=False)
        # shading: contour lines that follow the mantle's curve, heavier on the lower right
        cx, cy, rx, ry = 2.0, -40 * L, 26 * W, 38 * L
        p.save()
        p.setClipPath(sil)
        for j, v in enumerate((-0.62, -0.42, -0.22, -0.02, 0.18, 0.38, 0.58, 0.76)):
            yb = cy + v * ry
            hw = rx * math.sqrt(max(0.0, 1 - v * v))
            start = 0.05 if v > 0.1 else 0.3
            pts = []
            for i in range(7):
                f = start + (0.98 - start) * i / 6
                x = cx + f * hw
                pts.append((x, yb + 4.5 * math.sqrt(max(0.0, 1 - f * f))))
            self.stroke(p, pts, 0.75, self.ink(95 + j * 12), rng, 0.3, halo=False)
        p.setPen(QPen(self.ink(150), 0.7, Qt.SolidLine, Qt.RoundCap))
        for i, (off, ln) in enumerate(self.hatch[:22]):
            x0 = cx + rx * 0.25 + i * 1.6 + off
            y0 = cy - ry * 0.1 + i * 2.6
            p.drawLine(QPointF(x0 - 5 * ln + rng.uniform(-.3, .3), y0 + 7 * ln), QPointF(x0 + 5 * ln, y0 - 7 * ln + rng.uniform(-.3, .3)))
        p.restore()
        # outlines: mantle, cheeks, neck crease and fold
        self.stroke(p, sample(mantle, 30), 1.5, ink, rng)
        self.stroke(p, [(19, -4), (23.5, 1), (22.5, 7.5), (16, 12)], 1.3, ink, rng, 0.4)
        self.stroke(p, [(-19, -4), (-23.5, 1), (-22.5, 7.5), (-16, 12)], 1.3, ink, rng, 0.4)
        self.stroke(p, [(-18, -6), (-7, -2.5), (7, -2.5), (18, -6)], 0.85, self.ink(150), rng, 0.4, halo=False)
        self.stroke(p, [(-6, -9), (0, -8), (7, -10)], 0.6, self.ink(90), rng, 0.4, halo=False)
        for (sx, sy, a, r) in self.spots:
            pts = [(sx * W + math.cos(a + k * 0.9) * r, sy * L + math.sin(a + k * 0.9) * r) for k in range(3)]
            self.stroke(p, pts, 0.65, self.ink(105), rng, 0.15, halo=False)
        # siphon (funnel) on the side of the head
        self.stroke(p, [(21, 3), (27, 4.5), (31, 8)], 1.0, ink, rng, 0.3)
        self.stroke(p, [(21, 8), (26.5, 9), (29.5, 11.5)], 0.9, ink, rng, 0.3)
    def draw_face(self, p, rng, ink):
        """Eyes with horizontal slit pupils, brows, a sketched mouth, blush and ink doodles, all by mood."""
        mood = self.mood if self.mood != "neutral" else ("sleepy" if self.mode == "rest" else "neutral")
        blink = self.blink_at < self.t < self.blink_at + 0.14
        lx, ly = self.look
        c, s = math.cos(-self.theta), math.sin(-self.theta)
        llx, lly = c * lx - s * ly, s * lx + c * ly
        wide = mood in ("surprised", "excited", "love")
        h_top, h_bot = (4.4, 3.8) if wide else (3.2, 3.0)
        if mood in ("sleepy", "focused"):
            h_top = 1.2 if mood == "sleepy" else 1.8
        if mood in ("sad", "concerned"):
            h_top = 2.6
        # brows: (inner lift, outer lift); negative = raised
        brows = {"surprised": (-3.5, -3.0), "excited": (-2.0, -1.5), "happy": (-1.0, -0.5), "proud": (-1.0, -1.5),
                 "sad": (-3.0, 1.5), "concerned": (-3.0, 1.0), "focused": (2.2, -0.5), "love": (-1.5, -1.0),
                 "laughing": (-1.0, -1.0), "sleepy": (1.0, 1.0)}.get(mood, (0, 0))
        p.save()  # the face is drawn a third larger than life so expressions read at a glance
        p.translate(0, 2)
        p.scale(1.32, 1.32)
        p.translate(0, -2)
        for side in (-1, 1):
            ex, ey = 13.0 * side, 0.5
            bi, bo = brows
            if mood == "thinking":
                bi, bo = (-3.5, -2.0) if side == 1 else (0.8, 0.8)
            self.stroke(p, [(ex - 7 * side, ey - 1.5 + bi * 0.6), (ex - 2 * side, ey - 7 + bi), (ex + 4 * side, ey - 6.5 + bo),
                            (ex + 8 * side, ey - 1 + bo * 0.5)], 1.25, ink, rng, 0.35)
            wink = mood == "proud" and side == 1 and 0.18 < self.t - self.mood_start < 0.65
            if blink or wink or mood == "laughing":
                arc = [(ex - 5, ey + 0.8), (ex, ey - 2.6), (ex + 5, ey + 0.8)] if wink or mood == "laughing" else [(ex - 5, ey), (ex, ey + 1.2), (ex + 5, ey)]
                self.stroke(p, arc, 1.5, ink, rng, 0.2)
                continue
            if mood == "happy":  # smiling eyes: lower lid pushed up into a crescent
                h_bot = 1.2
            droop = 1.8 if mood in ("sad", "concerned") else 0.0
            top = [(ex - 5, ey + 0.4), (ex - 2, ey - h_top), (ex + 2, ey - h_top - 0.2), (ex + 5, ey + 0.2)]
            bot = [(ex - 5, ey + 0.4), (ex - 1.5, ey + h_bot), (ex + 2, ey + h_bot - 0.2), (ex + 5, ey + 0.2)]
            if droop:  # outer corners sag
                j = 3 if side == 1 else 0
                top[j] = (top[j][0], top[j][1] + droop)
                bot[j] = (bot[j][0], bot[j][1] + droop)
            eye = smooth(top)
            eye.connectPath(smooth(bot[::-1]))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(252, 249, 238, 235))
            p.drawPath(eye)
            p.save()
            p.setClipPath(eye)
            p.setPen(QPen(self.ink(80), 0.55))
            for i in range(-6, 7, 2):
                p.drawLine(QPointF(ex + i - 2, ey + 4), QPointF(ex + i + 2, ey - 4))
            p.translate(ex + llx * 1.3, ey + 0.3 + lly * 0.6 + (-1.0 if mood == "thinking" else 0))
            p.rotate(-math.degrees(self.theta))  # the pupil stays level with the horizon, like a real octopus
            k = 1.25 if wide else 0.85 if mood in ("sad", "sleepy") else 1.0
            p.setPen(QPen(self.ink(150), 0.5))
            p.setBrush(QColor(63, 184, 165, 235) if mood in ("happy", "excited", "proud") else QColor(196, 160, 92, 210))
            p.drawEllipse(QPointF(0, 0), 2.7 * k, 2.6 * k)
            bar = QPainterPath()
            bar.addRoundedRect(QRectF(-2.1 * k, -0.85 * k, 4.2 * k, 1.7 * k), 0.8 * k, 0.8 * k)
            p.setPen(Qt.NoPen)
            p.setBrush(self.ink(250))
            p.drawPath(bar)
            p.setBrush(QColor(255, 255, 255, 235))
            p.drawEllipse(QPointF(1.0 * k, -1.0 * k), 0.75 * k, 0.75 * k)
            p.restore()
            self.stroke(p, top, 1.5, ink, rng, 0.2, halo=False)  # no halo here: it would wash out the iris
            self.stroke(p, bot, 0.8, self.ink(170), rng, 0.2, halo=False)
            if mood in ("love", "happy", "laughing", "proud", "excited"):  # hatched blush
                p.setPen(QPen(QColor(205, 70, 70, 130), 0.7))
                for i in range(4):
                    x0 = ex + side * 3 - 3 + i * 1.6
                    p.drawLine(QPointF(x0, ey + 6.2), QPointF(x0 + 1.6, ey + 4.4))
        # mouth: small and sketched; it moves while Inkling talks
        talking = self.speaking and int(self.t * 7) % 2 == 0
        mx, my = 0.0, 8.5
        if talking or mood == "surprised":
            o = QPainterPath()
            o.addEllipse(QPointF(mx, my + 0.5), 2.4 if talking else 1.8, 2.0 if talking else 2.4)
            p.setPen(Qt.NoPen)
            p.setBrush(self.ink(200))
            p.drawPath(o)
        elif mood in ("laughing", "excited"):
            d = QPainterPath(QPointF(mx - 4.5, my - 0.5))
            d.quadTo(mx, my + 6, mx + 4.5, my - 0.5)
            d.closeSubpath()
            p.setPen(QPen(ink, 1.1))
            p.setBrush(self.ink(150))
            p.drawPath(d)
        else:
            shape = {"happy": [(-4, 7.5), (0, 10.5), (4, 7.5)], "proud": [(-3.5, 8), (0.5, 10), (4, 7)],
                     "love": [(-3, 8), (-1.5, 9.8), (0, 8.5), (1.5, 9.8), (3, 8)], "sad": [(-3.5, 10), (0, 7.8), (3.5, 10)],
                     "concerned": [(-3.5, 9), (-1.2, 8.2), (1.2, 9.6), (3.5, 8.6)], "focused": [(-2.5, 9), (2.5, 9)],
                     "thinking": [(-2, 9.4), (1, 9), (3, 8.2)], "sleepy": [(-1.5, 9), (1.5, 9)]}.get(mood, [(-3, 8.6), (0, 9.8), (3, 8.6)])
            self.stroke(p, [(mx + x, y) for x, y in shape], 1.1, ink, rng, 0.15, halo=False)
        p.restore()
        # ink doodles around the head
        f = math.sin(self.t * 2.2) * 2
        if mood == "love":
            for hx, hy, sc in ((24, -86 + f, 1.0), (-22, -80 - f, 0.7)):
                hp = QPainterPath(QPointF(hx, hy + 3 * sc))
                hp.cubicTo(hx - 6 * sc, hy - 2 * sc, hx - 2 * sc, hy - 6 * sc, hx, hy - 2.5 * sc)
                hp.cubicTo(hx + 2 * sc, hy - 6 * sc, hx + 6 * sc, hy - 2 * sc, hx, hy + 3 * sc)
                p.setPen(QPen(QColor(190, 40, 40, 220), 1.1))
                p.setBrush(QColor(220, 70, 70, 120))
                p.drawPath(hp)
        elif mood in ("excited", "proud"):
            for sx, sy in ((-28, -78 + f), (30, -70 - f), (22, -92)):
                self.stroke(p, [(sx - 3.5, sy), (sx + 3.5, sy)], 1.0, ink, rng, 0.1, halo=False)
                self.stroke(p, [(sx, sy - 3.5), (sx, sy + 3.5)], 1.0, ink, rng, 0.1, halo=False)
        elif mood == "thinking":
            for i, (dx_, dy_) in enumerate(((26, -84), (31, -90), (37, -96))):
                p.setPen(Qt.NoPen)
                p.setBrush(self.ink(200 if int(self.t * 3) % 3 >= i else 60))
                p.drawEllipse(QPointF(dx_, dy_), 1.3 + i * 0.3, 1.3 + i * 0.3)
        elif mood == "surprised":
            self.stroke(p, [(30, -96), (29, -84)], 1.6, ink, rng, 0.1)
            p.setBrush(ink)
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(28.8, -80.5), 1.2, 1.2)
        elif mood == "sad":
            y0 = 5 + (self.t * 4) % 6
            tear = QPainterPath(QPointF(-14, y0))
            tear.quadTo(-16, y0 + 4, -14, y0 + 5)
            tear.quadTo(-12, y0 + 4, -14, y0)
            p.setPen(QPen(QColor(60, 90, 160, 200), 0.8))
            p.setBrush(QColor(120, 160, 220, 140))
            p.drawPath(tear)
        elif mood == "concerned":
            # A small, rising exclamation mark makes warnings readable at tray scale.
            mark = QColor(203, 82, 51, 235)
            self.stroke(p, [(31, -83 + f), (30, -73 + f)], 2.2, mark, rng, 0.1)
            p.setPen(Qt.NoPen)
            p.setBrush(mark)
            p.drawEllipse(QPointF(30, -68 + f), 1.6, 1.6)
        elif mood == "sleepy":
            p.setFont(QFont("Ink Free", 9))
            p.setPen(self.ink(170))
            p.drawText(QPointF(24, -82 + f), "z")
            p.drawText(QPointF(31, -92 + f), "z")

    def draw_arm(self, p, arm, ox, oy, rng, alpha):
        pts = [(x - ox, y - oy) for x, y in arm.pts]
        n = len(pts)
        L, R, widths = [], [], []
        for i in range(n):
            u = i / (n - 1)
            w = 7.4 * (1 - u) ** 1.1 + 0.55
            a = pts[max(i - 1, 0)]
            b = pts[min(i + 1, n - 1)]
            dx, dy = b[0] - a[0], b[1] - a[1]
            d = math.hypot(dx, dy) or 1
            nx, ny = -dy / d, dx / d
            widths.append((w, nx, ny))
            L.append((pts[i][0] + nx * w / 2, pts[i][1] + ny * w / 2))
            R.append((pts[i][0] - nx * w / 2, pts[i][1] - ny * w / 2))
        ink = self.ink(int(235 * alpha))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(250, 247, 239, int(80 * alpha)))
        p.drawPath(smooth(L + R[::-1]))
        jl = [(x + rng.uniform(-.35, .35), y + rng.uniform(-.35, .35)) for x, y in L]
        jr = [(x + rng.uniform(-.35, .35), y + rng.uniform(-.35, .35)) for x, y in R + [L[-1]]]
        edges = smooth(jl)
        edges.addPath(smooth(jr))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, int(115 * alpha)), 4.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(edges)
        p.setPen(QPen(ink, 1.15, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(edges)
        side = 1 if arm.curl > 0 else -1
        marks = QPainterPath()
        for i in range(2, n - 2):
            w, nx, ny = widths[i]
            r = max(0.9, w * 0.22)
            cx, cy = pts[i][0] + nx * side * w * 0.28, pts[i][1] + ny * side * w * 0.28
            marks.addEllipse(QPointF(cx + rng.uniform(-.25, .25), cy + rng.uniform(-.25, .25)), r, r * 0.85)
        p.setPen(QPen(self.ink(int(150 * alpha)), 0.65))
        p.drawPath(marks)
        ticks = QPainterPath()
        for i in range(1, n - 3):
            w, nx, ny = widths[i]
            ex, ey = pts[i][0] - nx * side * w / 2, pts[i][1] - ny * side * w / 2
            ticks.moveTo(ex, ey)
            ticks.lineTo(ex + nx * side * w * 0.5, ey + ny * side * w * 0.5)
        p.setPen(QPen(self.ink(int(120 * alpha)), 0.7, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(ticks)

    def draw_jet(self, p, ox, oy):
        sx, sy = self.to_world(30, 10)
        sp = math.hypot(self.vx, self.vy) or 1
        bx, by = -self.vx / sp, -self.vy / sp
        rng = random.Random(int(self.t * 9))
        col = self.ink(int(140 * self.jet))
        for k in (-1, 0, 1):
            pts = []
            for i in range(5):
                d = 6 + i * 7
                wob = math.sin(i * 1.7 + k) * 2.2
                pts.append((sx - ox + bx * d - by * (k * 4 + wob), sy - oy + by * d + bx * (k * 4 + wob)))
            self.stroke(p, pts, 0.8, col, rng, 0.3, halo=False)


class Note(QWidget):
    """A handwritten note on a scrap of paper that appears beside the octopus."""

    def __init__(self, cfg):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool |
                         Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput | Qt.NoDropShadowWindowHint)
        self.cfg = cfg
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.big = hand_font(13)
        self.small = hand_font(10)
        self.parts, self.sub, self.tone = [], "", "fix"
        self.shown_at, self.duration = 0.0, 4.5
        self.fade = QTimer(self, interval=40, timeout=self._fade)
        self.seed = 1

    def showEvent(self, e):
        super().showEvent(e)
        win.make_no_activate(int(self.winId()))

    def say(self, parts, sub="", tone="fix", duration=4.5):
        """parts: list of (text, style) with style in '', 'strike', 'bold'."""
        if not self.cfg.notes:
            return
        self.parts, self.sub, self.tone, self.duration = parts, sub, tone, duration
        self.seed = random.randint(0, 10**6)
        fm, fs = QFontMetricsF(self.big), QFontMetricsF(self.small)
        line_w = sum(fm.horizontalAdvance(t) for t, _ in parts)
        w = min(max(line_w, 140) + 34, 380)
        sub_h = fs.boundingRect(QRectF(0, 0, w - 34, 200), Qt.TextWordWrap, sub).height() if sub else 0
        title_h = fm.boundingRect(QRectF(0, 0, w - 34, 200), Qt.TextWordWrap, "".join(t for t, _ in parts)).height()
        self.resize(int(w), int(title_h + sub_h + 34))
        self.shown_at = time.monotonic()
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.fade.start()

    def _fade(self):
        age = time.monotonic() - self.shown_at
        if age < 0.25:
            self.setWindowOpacity(age / 0.25)
        elif age < self.duration:
            self.setWindowOpacity(1.0)
        elif age < self.duration + 0.6:
            self.setWindowOpacity(1 - (age - self.duration) / 0.6)
        else:
            self.fade.stop()
            self.hide()

    def follow(self, px, py):
        if not self.isVisible():
            return
        g = None
        for s in QGuiApplication.screens():
            if s.availableGeometry().contains(int(px), int(py)):
                g = s.availableGeometry()
        g = g or QGuiApplication.primaryScreen().availableGeometry()
        w, h = self.width(), self.height()
        x = px + 62 if px + 62 + w < g.right() else px - 62 - w
        y = min(max(py - 95 - h / 2, g.top() + 4), g.bottom() - h - 4)
        self.move(int(x), int(y))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rng = random.Random(self.seed)
        r, g, b = RISK_INK if self.tone == "risk" else INKS.get(self.cfg.ink, INKS["iron"])
        ink = QColor(r, g, b, 240)
        w, h = self.width(), self.height()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(251, 248, 240, 238))
        p.drawRoundedRect(QRectF(5, 5, w - 10, h - 10), 3, 3)
        corners = [(6, 6), (w - 6, 5), (w - 5, h - 6), (6, h - 5), (6, 6)]
        for pas in range(2):
            pts = []
            for i in range(4):
                (x0, y0), (x1, y1) = corners[i], corners[i + 1]
                for k in range(6):
                    f = k / 6
                    pts.append((x0 + (x1 - x0) * f + rng.uniform(-0.9, 0.9), y0 + (y1 - y0) * f + rng.uniform(-0.9, 0.9)))
            pts.append(pts[0])
            c = QColor(ink)
            c.setAlpha(200 if pas == 0 else 80)
            p.setPen(QPen(c, 1.1 if pas == 0 else 0.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(smooth(pts))
        x, y = 17.0, 15.0
        fm = QFontMetricsF(self.big)
        p.setFont(self.big)
        base = y + fm.ascent()
        for text, style in self.parts:
            tw = fm.horizontalAdvance(text)
            if x + tw > w - 14 and x > 17:
                x, base = 17.0, base + fm.height()
            p.setPen(QColor(r, g, b, 150) if style == "strike" else ink)
            p.drawText(QPointF(x, base), text)
            if style == "bold":
                p.drawText(QPointF(x + 0.5, base), text)
            if style == "strike":
                pts = [(x - 1 + tw * k / 5, base - fm.ascent() * 0.33 + rng.uniform(-1.2, 1.2)) for k in range(6)]
                p.setPen(QPen(QColor(*RISK_INK, 210), 1.2, Qt.SolidLine, Qt.RoundCap))
                p.drawPath(smooth(pts))
            x += tw
        if self.sub:
            p.setFont(self.small)
            p.setPen(QColor(r, g, b, 175))
            top = base + fm.descent() + 4
            p.drawText(QRectF(17, top, w - 34, h - top - 8), Qt.TextWordWrap, self.sub)
        p.end()
