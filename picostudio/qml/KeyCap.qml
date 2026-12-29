import QtQuick

// One key. It sinks when pressed or chosen.
Item {
    id: cap
    property string label
    property string sub
    property bool dark: false
    property bool chosen: false
    property bool usable: true
    property bool down: false       // held on the real keyboard
    property bool removable: false  // in a step, where clicking takes it out
    property real unit: 46
    signal clicked()

    readonly property bool sunk: chosen || down || (usable && mouse.pressed)
    readonly property bool leaving: removable && mouse.containsMouse
    readonly property bool lit: chosen || down || leaving
    property real glow: down ? 1 : 0    // fades out, so even the quickest tap can be seen
    Behavior on glow { enabled: !cap.down; NumberAnimation { duration: 260 } }
    readonly property real depth: Math.max(2, unit * 0.09)
    readonly property color ink: lit ? "white" : dark ? Theme.modText : Theme.capText

    opacity: usable ? 1 : 0.32
    Accessible.role: Accessible.Button
    Accessible.name: label
    Behavior on opacity { NumberAnimation { duration: 120 } }

    Rectangle {     // skirt
        anchors.fill: parent
        anchors.topMargin: cap.depth
        radius: cap.unit * 0.17
        color: cap.lit ? Theme.accentDeep : cap.dark ? Theme.modSide : Theme.capSide
    }
    Rectangle {     // top
        id: top
        width: parent.width
        height: parent.height - cap.depth
        y: cap.sunk ? cap.depth * 0.75 : 0
        radius: cap.unit * 0.17
        color: cap.lit ? Theme.accent : cap.dark ? Theme.modTop : Theme.capTop
        Behavior on y { NumberAnimation { duration: 60 } }

        Rectangle { // the dished part your finger rests on
            anchors.fill: parent
            anchors.margins: Math.max(2, cap.unit * 0.07)
            anchors.topMargin: Math.max(1, cap.unit * 0.04)
            radius: cap.unit * 0.12
            color: mouse.containsMouse && cap.usable ? Theme.dishHover : Theme.dish
        }
        Rectangle {
            anchors.fill: parent
            radius: parent.radius
            color: Theme.accent
            opacity: cap.glow
        }
        Text {
            visible: cap.sub !== ""
            text: cap.sub
            color: cap.ink
            opacity: 0.68
            font.pixelSize: cap.unit * 0.25
            x: cap.unit * 0.18
            y: cap.unit * 0.09
        }
        Text {
            text: cap.label
            color: cap.ink
            font.pixelSize: cap.label.length === 1 ? cap.unit * 0.36 : Math.max(11, cap.unit * 0.25)
            font.weight: Font.Medium
            fontSizeMode: Text.HorizontalFit
            minimumPixelSize: 7
            width: parent.width - cap.unit * 0.2
            horizontalAlignment: Text.AlignHCenter
            anchors.horizontalCenter: parent.horizontalCenter
            y: cap.sub !== "" ? parent.height - height - cap.unit * 0.08 : (parent.height - height) / 2
        }
    }
    Rectangle {
        visible: cap.leaving
        anchors { horizontalCenter: parent.right; verticalCenter: parent.top; horizontalCenterOffset: -3; verticalCenterOffset: 4 }
        width: 15
        height: 15
        radius: 8
        color: Theme.text
        Icon { anchors.centerIn: parent; name: "close"; size: 11; color: Theme.accentDeep }
    }
    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: cap.usable ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: if (cap.usable) cap.clicked()
        // A fast second click counts as another press, not as nothing.
        onDoubleClicked: if (cap.usable) cap.clicked()
    }
}
