"""Line icons for QML, as image://icon/<name>/<rrggbb>."""
from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtQuick import QQuickImageProvider
from PySide6.QtSvg import QSvgRenderer

PATHS = {
    "text": "M5 7V5h14v2M12 5v14M9 19h6",
    "keys": "M4 6h16a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2"
            "M6 10h.01M10 10h.01M14 10h.01M18 10h.01M8 14h8",
    "wait": "M12 3a9 9 0 0 1 0 18a9 9 0 0 1 0-18M12 7v5l3 2",
    "copy": "M10 8h9a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-9a2 2 0 0 1-2-2v-9a2 2 0 0 1 2-2"
            "M4 16a2 2 0 0 1-1-2V5a2 2 0 0 1 2-2h9a2 2 0 0 1 2 1",
    "trash": "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5",
    "grip": "M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01",
    "plus": "M12 5v14M5 12h14",
    "minus": "M5 12h14",
    "mouse": "M12 3a6 6 0 0 1 6 6v6a6 6 0 0 1-12 0V9a6 6 0 0 1 6-6M12 7v4",
    "more": "M6 12h.01M12 12h.01M18 12h.01",
    "target": "M12 5a7 7 0 0 1 0 14a7 7 0 0 1 0-14M12 2v5M12 17v5M2 12h5M17 12h5",
    "skip": "M5 5l9 7l-9 7zM18 5v14",
    "down": "M6 9l6 6l6-6",
    "loop": "M17 2l4 4l-4 4M3 11V9a3 3 0 0 1 3-3h15M7 22l-4-4l4-4M21 13v2a3 3 0 0 1-3 3H3",
    "record": "M12 4a8 8 0 0 1 0 16a8 8 0 0 1 0-16M12 9a3 3 0 0 1 0 6a3 3 0 0 1 0-6",
    "folder": "M3 18V6a2 2 0 0 1 2-2h4l2 3h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2",
    "look": "M12 3a9 9 0 0 0 0 18c3 0 2-3 1.500-4c-0.500-2 1-3 3-3h2a2.500 2.500 0 0 0 2.500-2.500"
            "C21 6.500 17 3 12 3M7.500 11h.01M10.500 7h.01M15 7.500h.01",
    "stop": "M7 7h10v10H7z",
    "close": "M6 6l12 12M18 6L6 18",
    "save": "M12 3v11M7 10l5 5l5-5M4 20h16",
    "play": "M7 4l12 8l-12 8z",
    "load": "M12 15V4M7 8l5-5l5 5M4 20h16",
    "warn": "M12 4L2.500 20h19zM12 10v4M12 17h.01",
}
SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{path}" fill="none" '
       'stroke="#{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/></svg>')


class IconProvider(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Pixmap)

    def requestPixmap(self, name, size, requested):
        icon, color = name.split("/")
        side = max(requested.width(), requested.height(), 8)
        pixmap = QPixmap(QSize(side, side))
        pixmap.fill(Qt.GlobalColor.transparent)
        svg = SVG.format(path=PATHS[icon], color=color, width=2.8 if icon in ("grip", "more") else 1.9)
        painter = QPainter(pixmap)
        QSvgRenderer(QByteArray(svg.encode())).render(painter)
        painter.end()
        return pixmap
