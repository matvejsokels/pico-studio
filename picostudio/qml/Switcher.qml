import QtQuick
import QtQuick.Controls.Basic

Switch {
    id: control
    implicitWidth: 46
    implicitHeight: 26
    padding: 0
    indicator: Rectangle {
        width: 46
        height: 26
        radius: 13
        color: control.checked ? Theme.accent : Theme.field
        border.width: control.visualFocus ? 2 : 1
        border.color: control.visualFocus ? Theme.gold : control.checked ? Theme.accent : Theme.lineStrong
        Behavior on color { ColorAnimation { duration: 120 } }
        Rectangle {
            x: control.checked ? parent.width - width - 4 : 4
            anchors.verticalCenter: parent.verticalCenter
            width: 18
            height: 18
            radius: 9
            color: control.checked ? "white" : Theme.muted
            Behavior on x { NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
        }
    }
    contentItem: Item {}
}
