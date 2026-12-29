import QtQuick
import QtQuick.Controls.Basic

// A number with - and + buttons; type into it or click.
SpinBox {
    id: box
    signal edited(int value)

    editable: true
    live: true
    implicitWidth: 122
    implicitHeight: 34
    leftPadding: 32
    rightPadding: 32
    font.pixelSize: 14
    // Plain digits: thousands separators get in the way while typing.
    textFromValue: value => value.toString()
    // Qt adds them by itself from four digits on, so drop anything that isn't a digit.
    valueFromText: text => parseInt(text.replace(/\D/g, ""), 10) || 0
    validator: IntValidator { bottom: 0; top: box.to }
    // Not onValueModified: that isn't sent while typing.
    property bool ready: false
    Component.onCompleted: ready = true
    onValueChanged: if (ready) edited(value)

    contentItem: TextInput {
        id: digits
        // Not a binding: the box changes its own text in answer to this one, which would loop.
        function show() { text = box.displayText.replace(/\D/g, "") }
        Component.onCompleted: show()
        Connections { target: box; function onDisplayTextChanged() { digits.show() } }
        color: Theme.text
        font: box.font
        selectByMouse: true
        selectionColor: Theme.accent
        selectedTextColor: "white"
        horizontalAlignment: Qt.AlignHCenter
        verticalAlignment: Qt.AlignVCenter
        inputMethodHints: Qt.ImhDigitsOnly
        validator: box.validator
        readOnly: !box.editable
        clip: true
    }
    background: Rectangle {
        radius: 9
        color: Theme.field
        border.width: box.activeFocus ? 2 : 1
        border.color: box.activeFocus ? Theme.accent : Theme.line
    }
    component Stepper: Rectangle {
        property string symbol
        property var source
        implicitWidth: 28
        implicitHeight: 28
        y: 3
        height: box.height - 6
        radius: 7
        color: source.pressed ? Theme.line : source.hovered ? Theme.cardActive : "transparent"
        Icon {
            anchors.centerIn: parent
            name: parent.symbol
            size: 14
            opacity: parent.enabled ? 1 : 0.35
        }
    }
    down.indicator: Stepper { x: 3; symbol: "minus"; source: box.down }
    up.indicator: Stepper { x: box.width - width - 3; symbol: "plus"; source: box.up }
}
