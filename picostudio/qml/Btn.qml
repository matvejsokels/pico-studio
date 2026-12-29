import QtQuick
import QtQuick.Controls.Basic

Button {
    id: btn
    property string iconName
    property string tip
    property string look: "plain"   // plain, primary, ghost, gold
    readonly property color ink: !enabled ? Theme.muted : look === "primary" ? "white" : look === "gold" ? Theme.back : Theme.text

    implicitHeight: 38
    leftPadding: text ? 14 : 10
    rightPadding: leftPadding
    hoverEnabled: true
    opacity: enabled ? 1 : 0.55
    Accessible.name: text || tip
    Keys.onReturnPressed: click()
    Keys.onEnterPressed: click()

    contentItem: Item {
        implicitWidth: row.implicitWidth
        implicitHeight: row.implicitHeight
        Row {
            id: row
            anchors.centerIn: parent
            spacing: 8
            Icon {
                visible: btn.iconName !== ""
                name: btn.iconName
                size: 17
                color: btn.ink
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                visible: btn.text !== ""
                text: btn.text
                color: btn.ink
                font.pixelSize: 14
                font.weight: Font.DemiBold
                anchors.verticalCenter: parent.verticalCenter
            }
        }
    }
    background: Rectangle {
        radius: 10
        color: btn.look === "primary"
               ? (btn.down ? Theme.accentDeep : btn.hovered ? Theme.accentHover : Theme.accent)
               : btn.look === "gold" ? (btn.hovered ? Qt.lighter(Theme.gold, 1.08) : Theme.gold)
               : btn.look === "ghost"
                 ? (btn.down ? Theme.line : btn.hovered ? Theme.cardActive : "transparent")
                 : (btn.down ? Theme.line : btn.hovered ? Theme.cardActive : Theme.card)
        border.width: btn.visualFocus ? 2 : btn.look === "plain" ? 1 : 0
        border.color: btn.visualFocus ? Theme.gold : btn.hovered ? Theme.lineStrong : Theme.line
        Behavior on color { ColorAnimation { duration: 90 } }
    }
    ToolTip.visible: tip !== "" && hovered
    ToolTip.delay: 600
    ToolTip.text: tip
}
