import QtQuick
import QtQuick.Controls.Basic

// A few options side by side, one of them chosen.
Rectangle {
    id: choice
    property var options: []    // [{value, label}]
    property var value
    signal picked(var value)

    implicitWidth: row.width + 6
    implicitHeight: 34
    radius: 9
    color: Theme.field
    border.color: Theme.line

    Row {
        id: row
        x: 3
        y: 3
        Repeater {
            model: choice.options
            AbstractButton {
                id: option
                required property var modelData
                readonly property bool current: modelData.value === choice.value
                objectName: "option" + modelData.label
                height: choice.height - 6
                width: label.implicitWidth + 24
                hoverEnabled: true
                Accessible.role: Accessible.RadioButton
                Accessible.name: modelData.label
                onClicked: choice.picked(modelData.value)
                background: Rectangle {
                    radius: 7
                    color: option.current ? Theme.lineStrong : option.hovered ? Theme.cardActive : "transparent"
                    border.width: option.visualFocus ? 2 : 0
                    border.color: Theme.gold
                }
                contentItem: Text {
                    id: label
                    text: option.modelData.label
                    color: option.current ? Theme.text : Theme.muted
                    font.pixelSize: 13
                    font.weight: option.current ? Font.DemiBold : Font.Normal
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }
        }
    }
}
