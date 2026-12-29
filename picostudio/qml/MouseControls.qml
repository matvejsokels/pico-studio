import QtQuick
import QtQuick.Controls.Basic

// What a mouse step does, and where.
Column {
    id: controls
    required property var studio
    required property int row
    required property var step
    signal pickOnScreen()

    spacing: 10

    component Caption: Label {
        color: Theme.muted
        height: 34
        verticalAlignment: Text.AlignVCenter
    }

    Choice {
        objectName: "action"
        options: [{ value: "click", label: "Click" }, { value: "move", label: "Move to" }, { value: "scroll", label: "Scroll" }]
        value: controls.step.action
        onPicked: v => controls.studio.setMouse(controls.row, "action", v)
    }

    // ---- click
    Flow {
        visible: controls.step.action === "click"
        width: parent.width
        spacing: 12
        Choice {
            objectName: "button"
            options: [{ value: 1, label: "Left" }, { value: 4, label: "Middle" }, { value: 2, label: "Right" }]
            value: controls.step.button
            onPicked: v => controls.studio.setMouse(controls.row, "button", v)
        }
        Row {
            spacing: 8
            NumField {
                objectName: "clicks"
                from: 1; to: 1000; value: controls.step.repeat
                Accessible.name: "How many clicks"
                onEdited: v => controls.studio.setNumber(controls.row, "repeat", v)
            }
            Caption { text: controls.step.repeat === 1 ? "click" : controls.step.repeat === 2 ? "clicks (a double click)" : "clicks" }
        }
        Row {
            spacing: 8
            Caption { text: "Hold for" }
            NumField {
                objectName: "clickHold"
                to: 60000; stepSize: 10; value: controls.step.hold
                Accessible.name: "Hold time in milliseconds"
                onEdited: v => controls.studio.setNumber(controls.row, "hold", v)
            }
            Caption { text: "ms" }
        }
    }

    // ---- move
    Row {
        visible: controls.step.action === "move"
        spacing: 16
        Item {      // the whole desktop in miniature
            id: map
            objectName: "map"
            readonly property var desktop: controls.studio.screens[0]
            readonly property real fit: Math.min(190 / desktop.w, 118 / desktop.h)
            width: desktop.w * fit
            height: desktop.h * fit
            Repeater {
                model: controls.studio.screens.slice(1)
                Rectangle {
                    required property var modelData
                    x: modelData.x * map.width
                    y: modelData.y * map.height
                    width: modelData.w * map.width
                    height: modelData.h * map.height
                    radius: 3
                    color: Theme.field
                    border.color: Theme.lineStrong
                }
            }
            Rectangle { x: spot.x + 5.5; width: 1; height: parent.height; color: Theme.accent; opacity: 0.45 }
            Rectangle { y: spot.y + 5.5; height: 1; width: parent.width; color: Theme.accent; opacity: 0.45 }
            Rectangle {
                id: spot
                x: controls.step.x / 10000 * map.width - 6
                y: controls.step.y / 10000 * map.height - 6
                width: 12
                height: 12
                radius: 6
                color: Theme.accent
                border.color: "white"
                border.width: 2
            }
            MouseArea {
                anchors.fill: parent
                preventStealing: true
                cursorShape: Qt.CrossCursor
                function place(e) { controls.studio.setPlace(controls.row, e.x / width, e.y / height) }
                onPressed: e => place(e)
                onPositionChanged: e => place(e)
            }
        }
        Column {
            spacing: 6
            Row {
                spacing: 8
                NumField {
                    objectName: "placeX"
                    to: 100; value: Math.round(controls.step.x / 100)
                    Accessible.name: "Percent across the desktop"
                    // The spot can be finer than whole percents, so only take real changes.
                    onEdited: v => { if (v !== Math.round(controls.step.x / 100)) controls.studio.setNumber(controls.row, "x", v * 100) }
                }
                Caption { text: "% across" }
            }
            Row {
                spacing: 8
                NumField {
                    objectName: "placeY"
                    to: 100; value: Math.round(controls.step.y / 100)
                    Accessible.name: "Percent down the desktop"
                    onEdited: v => { if (v !== Math.round(controls.step.y / 100)) controls.studio.setNumber(controls.row, "y", v * 100) }
                }
                Caption { text: "% down" }
            }
            Btn {
                objectName: "pick"
                iconName: "target"
                text: "Pick on screen"
                implicitHeight: 34
                onClicked: controls.pickOnScreen()
            }
        }
    }

    // ---- scroll
    Row {
        visible: controls.step.action === "scroll"
        spacing: 12
        Choice {
            objectName: "direction"
            options: [{ value: false, label: "Down" }, { value: true, label: "Up" }]
            value: controls.step.up
            onPicked: v => controls.studio.setMouse(controls.row, "up", v)
        }
        Row {
            spacing: 8
            NumField {
                objectName: "amount"
                from: 1; to: 100; value: controls.step.amount
                Accessible.name: "How many notches of the wheel"
                onEdited: v => controls.studio.setNumber(controls.row, "amount", v)
            }
            Caption { text: controls.step.amount === 1 ? "notch" : "notches" }
        }
    }
}
