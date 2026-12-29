import QtQuick

// A little Pico whose LED shows whether yours is connected.
Item {
    id: board
    property string state_: "none"
    property bool busy: false
    implicitWidth: 92
    implicitHeight: 42
    opacity: state_ === "none" ? 0.5 : 1
    Behavior on opacity { NumberAnimation { duration: 250 } }

    Rectangle {     // USB port
        x: 0; y: 13; width: 14; height: 16; radius: 2
        color: "#c3cac5"
        border.color: "#8f9b93"
    }
    Rectangle {
        x: 6; width: 86; height: 42; radius: 5
        color: "#1f7a4a"
        border.color: "#2f9a62"
        Repeater {  // gold pads along both edges
            model: 22
            Rectangle {
                required property int index
                x: 5 + (index % 11) * 7.1
                y: index < 11 ? 2 : 36
                width: 4; height: 4; radius: 2
                color: "#e5bb5f"
            }
        }
        Rectangle { x: 36; y: 12; width: 18; height: 18; radius: 2; color: "#141a17" }
        Rectangle { x: 62; y: 16; width: 10; height: 10; radius: 1; color: "#141a17" }
        Rectangle { x: 18; y: 20; width: 9; height: 9; radius: 2; color: "#e9ede8" }
        Rectangle { // LED glow
            anchors.centerIn: led
            width: 18; height: 18; radius: 9
            color: led.color
            opacity: board.state_ === "ready" ? 0.35 : 0
        }
        Rectangle {
            id: led
            x: 13; y: 10; width: 6; height: 6; radius: 2
            color: board.state_ === "ready" ? "#9dffbe" : board.state_ === "bootloader" ? "#e5bb5f" : "#3f5a4b"
            SequentialAnimation on opacity {
                running: board.busy
                loops: Animation.Infinite
                alwaysRunToEnd: true
                NumberAnimation { to: 0.2; duration: 220 }
                NumberAnimation { to: 1; duration: 220 }
            }
        }
    }
}
