import QtQuick
import QtQuick.Window

// A line icon from icons.py, in any colour.
Image {
    property string name
    property color color: Theme.text
    property real size: 18

    width: size
    height: size
    sourceSize: Qt.size(Math.ceil(size * Screen.devicePixelRatio), Math.ceil(size * Screen.devicePixelRatio))
    source: name ? "image://icon/" + name + "/" + color.toString().slice(-6) : ""
}
