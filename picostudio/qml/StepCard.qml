import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// One step of the script. Steps between a "loop" and its "end" are set in, along a rail.
Item {
    id: card
    required property int index
    required property string kind
    required property string text
    required property var caps
    required property bool together
    required property bool canBeTogether
    required property int hold
    required property int repeat
    required property int ms
    required property var mouse
    required property string problem
    required property int number
    required property bool inLoop
    required property var studio
    required property string monoFont
    readonly property bool active: studio.selected === index
    readonly property Item editor: kind === "text" ? input : null
    readonly property Item recorder: kind === "keys" ? keyField : null
    readonly property Item typingTarget: editor || recorder     // what takes real key presses
    readonly property bool playing: studio.preview.open && studio.preview.step === index
    readonly property color tint: kind === "text" ? Theme.leaf : kind === "keys" ? Theme.rose : kind === "mouse" ? Theme.sky : kind === "loop" ? Theme.plum : Theme.gold
    readonly property bool isEnd: kind === "end"
    readonly property int controlHeight: isEnd ? 32 : kind === "keys" ? 52 : 34
    property bool dragging: grip.pressed
    property real gap: 0            // the space between two steps, which the rail bridges
    // Not done with x: the list's own sliding animation would put an old one back.
    property real indent: inLoop ? 34 : 0
    Behavior on indent { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }

    signal pickOnScreen()
    signal dragged(real top)        // where the pointer wants the top of this step
    signal cursorMoved(rect where)

    objectName: "card" + index
    implicitHeight: isEnd ? controlHeight : body.implicitHeight + 24
    scale: dragging ? 1.012 : 1
    Behavior on scale { NumberAnimation { duration: 100 } }

    Rectangle {
        objectName: "plate"
        x: card.indent
        width: card.width - x
        height: card.height
        radius: 12
        color: card.active ? Theme.cardActive : Theme.card
        border.width: card.active || card.playing ? 2 : 1
        border.color: card.playing ? Theme.gold : card.active ? Theme.accent : Theme.line
        Behavior on color { ColorAnimation { duration: 120 } }
    }
    Rectangle {
        objectName: "rail"
        visible: card.inLoop || card.isEnd
        x: 16
        y: -card.gap
        width: 3
        height: card.gap + (card.isEnd ? 0 : card.height)
        color: Theme.plum
        opacity: 0.7
    }

    TapHandler {
        gesturePolicy: TapHandler.ReleaseWithinBounds
        onTapped: {
            card.studio.select(card.index)
            if (card.typingTarget)
                card.typingTarget.forceActiveFocus()
        }
    }

    MouseArea {
        id: grip
        objectName: "grip"
        property real grabbed: 0
        x: card.indent + 6
        y: card.isEnd ? 0 : 12
        width: 22
        height: card.controlHeight
        hoverEnabled: true
        preventStealing: true
        cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
        onPressed: e => {
            grabbed = y + e.y
            card.studio.select(card.index)
            card.forceActiveFocus()     // so Alt+Up and Alt+Down move the step
        }
        onPositionChanged: e => {
            if (pressed)
                card.dragged(mapToItem(card.parent, e.x, e.y).y - grabbed)
        }
        ToolTip.visible: containsMouse && !pressed
        ToolTip.delay: 600
        ToolTip.text: (card.isEnd ? "Drag to choose which steps repeat" : card.kind === "loop"
                       ? "Drag to move all of it" : "Drag to reorder") + " (or Alt+Up / Alt+Down)"
        Icon {
            anchors.centerIn: parent
            name: "grip"
            size: 18
            color: grip.containsMouse || grip.pressed ? Theme.text : Theme.lineStrong
        }
    }

    Row {
        visible: card.isEnd
        anchors { left: grip.right; leftMargin: 14; verticalCenter: parent.verticalCenter }
        spacing: 10
        Text { text: "End of repeat"; color: Theme.plum; font.pixelSize: 13; font.weight: Font.DemiBold }
        Text { text: "Drag this to choose which steps repeat"; color: Theme.muted; font.pixelSize: 13 }
    }

    RowLayout {
        id: body
        visible: !card.isEnd
        anchors { left: grip.right; right: parent.right; top: parent.top; margins: 12; leftMargin: 10 }
        spacing: 10

        Row {
            Layout.preferredWidth: 104
            Layout.preferredHeight: card.controlHeight
            Layout.alignment: Qt.AlignTop
            spacing: 9
            Text {
                width: 18
                anchors.verticalCenter: parent.verticalCenter
                text: card.number
                color: Theme.muted
                font.pixelSize: 13
                horizontalAlignment: Text.AlignRight
            }
            Icon { name: card.isEnd ? "" : card.kind; color: card.tint; size: 18; anchors.verticalCenter: parent.verticalCenter }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: card.kind === "text" ? "Type" : card.kind === "keys" ? "Press" : card.kind === "mouse" ? "Mouse" : card.kind === "loop" ? "Repeat" : "Wait"
                color: Theme.text
                font.weight: Font.DemiBold
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignTop
            spacing: 8

            TextArea {
                id: input
                objectName: "editor"
                visible: card.kind === "text"
                Layout.fillWidth: true
                topPadding: 7
                bottomPadding: 7
                leftPadding: 11
                rightPadding: 11
                color: Theme.text
                font.family: card.monoFont
                font.pixelSize: 14
                placeholderText: "What should it type?"
                placeholderTextColor: Theme.muted
                selectionColor: Theme.accent
                selectedTextColor: "white"
                wrapMode: TextEdit.Wrap
                textFormat: TextEdit.PlainText
                selectByMouse: true
                persistentSelection: true
                // Tab moves on, like everywhere else; the on-screen Tab key types one.
                KeyNavigation.priority: KeyNavigation.BeforeItem
                KeyNavigation.tab: copyButton
                background: Rectangle {
                    radius: 8
                    color: Theme.field
                    border.color: input.activeFocus ? Theme.lineStrong : Theme.line
                }
                Component.onCompleted: { text = card.text; cursorPosition = length }
                onTextChanged: if (card.kind === "text") card.studio.setText(card.index, text)
                onActiveFocusChanged: if (activeFocus) card.studio.select(card.index)
                onCursorRectangleChanged: {
                    if (activeFocus)
                        card.cursorMoved(mapToItem(card.parent, cursorRectangle))
                }
            }

            Rectangle {
                id: keyField
                objectName: "recorder"
                visible: card.kind === "keys"
                Layout.fillWidth: true
                implicitHeight: capFlow.implicitHeight + 16
                radius: 8
                color: Theme.field
                border.color: activeFocus ? Theme.lineStrong : Theme.line
                activeFocusOnTab: true
                Accessible.role: Accessible.EditableText
                Accessible.name: "Keys to press"

                // Everything typed here is recorded, including shortcuts such as Ctrl+S.
                Keys.onShortcutOverride: e => e.accepted = true
                Keys.onPressed: e => e.accepted = e.isAutoRepeat || card.studio.keyPressed(e.nativeScanCode, e.text, e.key)
                Keys.onReleased: e => {
                    if (!e.isAutoRepeat)
                        card.studio.keyReleased(e.nativeScanCode)
                    e.accepted = true
                }
                onActiveFocusChanged: {
                    if (activeFocus)
                        card.studio.select(card.index)
                    else
                        card.studio.releaseKeys()
                }

                Flow {
                    id: capFlow
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 8 }
                    spacing: 6
                    Repeater {
                        model: card.caps
                        Row {
                            required property var modelData
                            spacing: 6
                            KeyCap {
                                objectName: "cap"
                                label: parent.modelData.label
                                removable: true
                                dark: label.length > 1
                                unit: 36
                                height: 36
                                width: Math.max(36, 22 + label.length * 8)
                                Accessible.name: "Remove " + label
                                onClicked: {
                                    keyField.forceActiveFocus()
                                    card.studio.removeKey(card.index, parent.modelData.stroke, parent.modelData.bit)
                                }
                            }
                            Text {
                                visible: parent.modelData.joined
                                height: 34
                                verticalAlignment: Text.AlignVCenter
                                text: "+"
                                color: Theme.muted
                                font.pixelSize: 16
                            }
                        }
                    }
                    Item {      // caret
                        width: 2
                        height: 36
                        Rectangle {
                            id: caret
                            anchors.verticalCenter: parent.verticalCenter
                            width: 2
                            height: 22
                            color: Theme.text
                            visible: keyField.activeFocus && blink.on
                            Timer {
                                id: blink
                                property bool on: true
                                interval: 530
                                repeat: true
                                running: keyField.activeFocus
                                onTriggered: on = !on
                                onRunningChanged: on = true
                            }
                        }
                    }
                    Text {
                        visible: card.caps.length === 0
                        height: 36
                        verticalAlignment: Text.AlignVCenter
                        text: "Type or click the keys to press"
                        color: Theme.muted
                    }
                }
            }
            Flow {
                visible: card.kind === "keys"
                Layout.fillWidth: true
                spacing: 18
                Row {
                    spacing: 8
                    Label { text: "Hold for"; color: Theme.muted; height: 34; verticalAlignment: Text.AlignVCenter }
                    NumField {
                        objectName: "hold"
                        to: 60000; stepSize: 10; value: card.hold
                        Accessible.name: "Hold time in milliseconds"
                        onEdited: v => card.studio.setNumber(card.index, "hold", v)
                    }
                    Label { text: "ms"; color: Theme.muted; height: 34; verticalAlignment: Text.AlignVCenter }
                }
                Row {
                    spacing: 8
                    Label { text: "Press"; color: Theme.muted; height: 34; verticalAlignment: Text.AlignVCenter }
                    NumField {
                        objectName: "repeat"
                        from: 1; to: 1000; value: card.repeat
                        Accessible.name: "How many times to press"
                        onEdited: v => card.studio.setNumber(card.index, "repeat", v)
                    }
                    Label { text: card.repeat === 1 ? "time" : "times"; color: Theme.muted; height: 34; verticalAlignment: Text.AlignVCenter }
                }
                Row {
                    visible: card.canBeTogether
                    spacing: 8
                    Label { text: "All at once"; color: Theme.muted; height: 34; verticalAlignment: Text.AlignVCenter }
                    Switcher {
                        objectName: "together"
                        y: 4
                        checked: card.together
                        onToggled: card.studio.setTogether(card.index, checked)
                        Accessible.name: "Hold all these keys at once"
                    }
                }
            }

            Loader {
                active: card.kind === "mouse"
                visible: active
                Layout.fillWidth: true
                sourceComponent: MouseControls {
                    studio: card.studio
                    row: card.index
                    step: card.mouse
                    onPickOnScreen: card.pickOnScreen()
                }
            }

            Row {
                visible: card.kind === "wait"
                Layout.fillWidth: true
                spacing: 8
                NumField {
                    objectName: "ms"
                    to: 600000; stepSize: 100; value: card.ms
                    Accessible.name: "Wait time in milliseconds"
                    onEdited: v => card.studio.setNumber(card.index, "ms", v)
                }
                Label {
                    text: "ms" + (card.ms >= 1000 ? "  (" + +(card.ms / 1000).toFixed(2) + " s)" : "")
                    color: Theme.muted
                    height: 34
                    verticalAlignment: Text.AlignVCenter
                }
            }

            Row {
                visible: card.kind === "loop"
                Layout.fillWidth: true
                spacing: 8
                NumField {
                    objectName: "times"
                    from: 1; to: 1000; value: card.repeat
                    Accessible.name: "How many times to repeat these steps"
                    onEdited: v => { if (card.kind === "loop") card.studio.setNumber(card.index, "repeat", v) }
                }
                Label {
                    text: card.repeat === 1 ? "time" : "times"
                    color: Theme.muted
                    height: 34
                    verticalAlignment: Text.AlignVCenter
                }
            }

            Row {
                visible: card.problem !== ""
                Layout.fillWidth: true
                spacing: 7
                Icon { name: "warn"; size: 15; color: Theme.gold; anchors.verticalCenter: parent.verticalCenter }
                Text { text: card.problem; textFormat: Text.PlainText; color: Theme.gold; font.pixelSize: 13 }
            }
        }

        Row {
            Layout.alignment: Qt.AlignTop
            spacing: 2
            Btn {
                id: copyButton
                objectName: "copy"
                look: "ghost"; iconName: "copy"; tip: card.kind === "loop" ? "Duplicate with its steps" : "Duplicate step"
                implicitHeight: 34
                onClicked: card.studio.duplicateStep(card.index)
            }
            Btn {
                objectName: "delete"
                look: "ghost"; iconName: "trash"; tip: card.kind === "loop" ? "Stop repeating these steps" : "Delete step"
                implicitHeight: 34
                onClicked: card.studio.removeStep(card.index)
            }
        }
    }
}
