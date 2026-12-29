import QtQuick
import QtQuick.Window

// A see-through sheet over the screen, for clicking the place a mouse step should go.
Window {
    id: picker
    required property var studio
    property int row: -1
    readonly property bool low: mouse.mouseY < 140 && Math.abs(mouse.mouseX - width / 2) < 330

    flags: Qt.Window | Qt.FramelessWindowHint
    color: "#50070c09"
    title: "Pick a place"
    function open(step) { row = step; showFullScreen(); requestActivate() }

    Item {
        anchors.fill: parent
        focus: true
        Keys.onEscapePressed: picker.close()
    }
    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.CrossCursor
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: e => {
            if (e.button === Qt.LeftButton)
                picker.studio.setPlaceInWindow(picker.row, picker, e.x, e.y)
            picker.close()
        }
    }
    Rectangle { x: mouse.mouseX; width: 1; height: parent.height; color: Theme.accent }
    Rectangle { y: mouse.mouseY; height: 1; width: parent.width; color: Theme.accent }
    Rectangle {     // gets out of the way when the pointer comes near
        anchors.horizontalCenter: parent.horizontalCenter
        y: picker.low ? parent.height - height - 40 : 40
        width: hint.implicitWidth + 48
        height: 56
        radius: 14
        color: Theme.card
        border.color: Theme.lineStrong
        Text {
            id: hint
            anchors.centerIn: parent
            text: "Click the place the mouse should go to. Esc cancels."
            color: Theme.text
            font.pixelSize: 16
        }
    }
}
