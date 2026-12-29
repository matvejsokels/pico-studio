import QtQuick
import QtQuick.Controls.Basic

// The on-screen keyboard. It always edits the selected step.
Rectangle {
    id: board
    required property var studio
    property Item editor: null          // the selected text step's field
    property Item recorder: null        // the selected key-press step's field
    property bool shift: false          // only used while typing text
    property bool caps: false
    property bool altGr: false
    property bool more: false
    property string monoFont
    signal recorded()
    readonly property var recording: studio.recording
    readonly property bool taping: recording.open
    readonly property bool typing: !taping && studio.selectedKind === "text"
    readonly property bool choosing: !taping && studio.selectedKind === "keys"
    readonly property int waitingMods: taping ? recording.waitingMods : choosing ? studio.waitingMods : 0
    readonly property real unit: Math.min(48, (width - 28) / studio.keyboardWidth)
    readonly property real rows: 6.25 + (more ? 1.25 : 0)

    implicitHeight: header.height + rows * unit + 30
    color: Theme.keyboard
    border.color: Theme.line
    radius: 16
    readonly property var preview: studio.preview
    readonly property var down: preview.open ? preview.keysDown : studio.heldKeys
    onTypingChanged: { shift = false; caps = false; altGr = false }
    onTapingChanged: if (taping) catcher.forceActiveFocus()

    Item {      // takes every real key press while recording, shortcuts too
        id: catcher
        objectName: "catcher"
        enabled: board.taping
        Keys.onShortcutOverride: e => e.accepted = true
        Keys.onPressed: e => {
            if (!e.isAutoRepeat)
                board.studio.keyPressed(e.nativeScanCode, e.text, e.key)
            e.accepted = true
        }
        Keys.onReleased: e => {
            if (!e.isAutoRepeat)
                board.studio.keyReleased(e.nativeScanCode)
            e.accepted = true
        }
        onActiveFocusChanged: if (!activeFocus) board.studio.releaseKeys()
    }

    // Which of a key's four characters the held modifiers give.
    function level(key) {
        const shifted = typing ? shift : (waitingMods & 0x22) !== 0
        const alt = typing ? altGr : (waitingMods & 0x40) !== 0
        return ((key.letter ? shifted !== caps : shifted) ? 1 : 0) + (alt ? 2 : 0)
    }
    function character(key) { return key.levels[level(key)] }
    function editsText(key) {
        if (key.kind === "mod")
            return (key.code & 0x22) !== 0 || (key.code === 0x40 && key.label === "AltGr")
        return key.kind === "key" && (key.typeable[level(key)]
                                      || [0x2A, 0x4C, 0x39, 0x4A, 0x4D, 0x4F, 0x50].includes(key.code))
    }
    function isChosen(key) {
        if (typing)
            return key.kind === "mod" ? ((key.code & 0x22) !== 0 && shift) || (key.code === 0x40 && altGr)
                                      : key.kind === "key" && key.code === 0x39 && caps
        // A modifier stays lit while it waits for the key it goes with.
        return key.kind === "mod" && (waitingMods & key.code) !== 0
    }
    function typeKey(key) {
        const e = editor
        if (!e)
            return
        if (key.kind === "mod") {
            if (key.code === 0x40)
                altGr = !altGr
            else
                shift = !shift
            return
        }
        if (key.code === 0x39) { caps = !caps; return }
        e.forceActiveFocus()
        const selected = e.selectionStart !== e.selectionEnd
        const at = e.cursorPosition
        // Step over both halves of characters such as emoji.
        const back = at > 1 && /[\uDC00-\uDFFF]/.test(e.getText(at - 1, at)) ? 2 : 1
        const ahead = /[\uD800-\uDBFF]/.test(e.getText(at, at + 1)) ? 2 : 1
        switch (key.levels[0] === "" ? key.code : 0) {
        case 0x2A: selected ? e.remove(e.selectionStart, e.selectionEnd) : at > 0 && e.remove(at - back, at); return
        case 0x4C: selected ? e.remove(e.selectionStart, e.selectionEnd) : at < e.length && e.remove(at, at + ahead); return
        case 0x4A: e.cursorPosition = 0; return
        case 0x4D: e.cursorPosition = e.length; return
        case 0x50: e.cursorPosition = Math.max(0, at - back); return
        case 0x4F: e.cursorPosition = Math.min(e.length, at + ahead); return
        }
        if (selected)
            e.remove(e.selectionStart, e.selectionEnd)
        e.insert(e.cursorPosition, character(key))
        shift = false
        altGr = false
    }
    function press(key) {
        preview.close()
        if (taping) {
            catcher.forceActiveFocus()
            studio.recordClick(key.kind, key.code)
        } else if (typing)
            typeKey(key)
        else if (choosing) {
            if (recorder)
                recorder.forceActiveFocus()
            studio.addKey(key.kind, key.code)
        }
    }

    Item {
        id: header
        x: 18
        width: parent.width - 28
        height: 46
        Row {
            visible: !board.preview.open && !board.taping
            anchors.verticalCenter: parent.verticalCenter
            spacing: 9
            Icon {
                name: "keys"
                size: 19
                color: board.typing ? Theme.leaf : board.choosing ? Theme.rose : Theme.muted
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                objectName: "keyboardHint"
                anchors.verticalCenter: parent.verticalCenter
                color: Theme.text
                text: board.typing ? "Typing into step " + board.studio.selectedNumber
                    : board.choosing ? "Adding keys to step " + board.studio.selectedNumber
                    : "Select a Type or Press step to use the keyboard"
                font.weight: Font.DemiBold
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                color: Theme.muted
                font.pixelSize: 13
                text: board.typing ? "For shortcuts and F-keys, add a Press step"
                    : board.choosing ? "Type or click them. To remove one, click it in the step." : ""
            }
        }
        Row {   // what a preview has typed so far
            visible: board.preview.open
            anchors { left: parent.left; right: buttons.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
            spacing: 10
            Text {
                id: previewTitle
                anchors.verticalCenter: parent.verticalCenter
                text: "Preview"
                color: Theme.gold
                font.weight: Font.DemiBold
            }
            Rectangle {
                width: parent.width - previewTitle.width - 10
                height: 30
                radius: 8
                color: Theme.field
                border.color: Theme.line
                clip: true
                Text {
                    objectName: "previewText"
                    anchors { fill: parent; leftMargin: 10; rightMargin: 10 }
                    verticalAlignment: Text.AlignVCenter
                    text: board.preview.text + (board.preview.cutShort && !board.preview.playing ? "  (the rest is too long to preview)" : "")
                    textFormat: Text.PlainText
                    elide: Text.ElideLeft
                    color: Theme.text
                    font.family: board.monoFont
                    font.pixelSize: 13
                }
            }
        }
        Row {   // what has been recorded so far
            visible: board.taping
            anchors { left: parent.left; right: buttons.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
            spacing: 10
            Rectangle {
                id: dot
                anchors.verticalCenter: parent.verticalCenter
                width: 12
                height: 12
                radius: 6
                color: Theme.live
                SequentialAnimation on opacity {
                    running: board.taping && catcher.activeFocus
                    loops: Animation.Infinite
                    alwaysRunToEnd: true
                    NumberAnimation { to: 0.25; duration: 600; easing.type: Easing.InOutQuad }
                    NumberAnimation { to: 1; duration: 600; easing.type: Easing.InOutQuad }
                }
            }
            Text {
                id: recordingTitle
                anchors.verticalCenter: parent.verticalCenter
                text: "Recording"
                color: Theme.live
                font.weight: Font.DemiBold
            }
            Rectangle {
                width: parent.width - dot.width - recordingTitle.width - 20
                height: 30
                radius: 8
                color: Theme.field
                border.color: catcher.activeFocus ? Theme.live : Theme.line
                clip: true
                Text {
                    objectName: "recordedText"
                    readonly property bool shown: catcher.activeFocus && board.recording.text !== ""
                    anchors { fill: parent; leftMargin: 10; rightMargin: 10 }
                    verticalAlignment: Text.AlignVCenter
                    text: !catcher.activeFocus ? "Click here to go on recording"
                        : board.recording.text || "Type now. Click keys your desktop would catch, such as Super."
                    textFormat: Text.PlainText
                    elide: shown ? Text.ElideLeft : Text.ElideRight
                    color: shown ? Theme.text : catcher.activeFocus ? Theme.muted : Theme.gold
                    font.family: shown ? board.monoFont : Qt.application.font.family
                    font.pixelSize: 13
                }
                MouseArea {
                    objectName: "recordedField"
                    anchors.fill: parent
                    onClicked: catcher.forceActiveFocus()
                }
            }
        }
        Row {
            id: buttons
            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
            spacing: 4
            Row {
                visible: board.preview.open
                spacing: 8
                rightPadding: 8
                Text { text: "Slow motion"; color: Theme.muted; anchors.verticalCenter: parent.verticalCenter }
                Switcher {
                    objectName: "slow"
                    anchors.verticalCenter: parent.verticalCenter
                    checked: board.preview.slow
                    onToggled: board.preview.slow = checked
                    Accessible.name: "Slow motion"
                }
                Btn {
                    objectName: "replay"
                    implicitHeight: 32
                    iconName: "play"
                    text: "Again"
                    focusPolicy: Qt.TabFocus
                    onClicked: board.preview.replay()
                }
                Btn {
                    objectName: "closePreview"
                    implicitHeight: 32
                    look: "ghost"
                    iconName: "close"
                    tip: "Stop the preview"
                    focusPolicy: Qt.TabFocus
                    onClicked: board.preview.close()
                }
            }
            Row {
                visible: board.taping
                spacing: 8
                rightPadding: 8
                Text { text: "Keep pauses"; color: Theme.muted; anchors.verticalCenter: parent.verticalCenter }
                Switcher {
                    objectName: "pauses"
                    anchors.verticalCenter: parent.verticalCenter
                    focusPolicy: Qt.TabFocus
                    checked: board.recording.pauses
                    onToggled: board.recording.pauses = checked
                    Accessible.name: "Keep pauses of half a second or more"
                }
                Btn {
                    objectName: "stopRecording"
                    implicitHeight: 32
                    look: "primary"
                    iconName: "stop"
                    text: "Stop"
                    tip: "Adds what you did to the script"
                    focusPolicy: Qt.TabFocus
                    onClicked: { board.studio.stopRecording(); board.recorded() }
                }
                Btn {
                    objectName: "cancelRecording"
                    implicitHeight: 32
                    look: "ghost"
                    iconName: "close"
                    tip: "Throw this recording away"
                    focusPolicy: Qt.TabFocus
                    onClicked: board.recording.cancel()
                }
            }
            Btn {
                objectName: "record"
                visible: !board.preview.open && !board.taping
                implicitHeight: 32
                iconName: "record"
                text: "Record"
                tip: "Do it once on your keyboard to get the steps for it"
                focusPolicy: Qt.TabFocus
                onClicked: board.studio.startRecording()
            }
            Btn {
                objectName: "preview"
                visible: !board.preview.open && !board.taping
                implicitHeight: 32
                iconName: "play"
                text: "Preview"
                tip: "Watch the script on this keyboard. Nothing is really typed."
                focusPolicy: Qt.TabFocus
                enabled: board.studio.problem === ""
                onClicked: board.studio.startPreview()
            }
            Btn {
                objectName: "moreKeys"
                look: "ghost"
                implicitHeight: 32
                text: board.more ? "Fewer keys" : "More keys"
                tip: "F13 to F24, track skip, brightness and others"
                focusPolicy: Qt.TabFocus
                onClicked: board.more = !board.more
            }
        }
    }

    Item {
        id: field
        y: header.height + (board.more ? 1.25 * board.unit : 0)
        width: board.studio.keyboardWidth * board.unit
        anchors.horizontalCenter: parent.horizontalCenter
        Repeater {
            model: board.studio.keyboard
            KeyCap {
                required property var modelData
                objectName: modelData.kind + modelData.code
                visible: !modelData.extra || board.more
                unit: board.unit
                x: modelData.x * board.unit + 2
                y: modelData.y * board.unit + 2
                width: modelData.w * board.unit - 4
                height: modelData.h * board.unit - 4
                readonly property int level: board.level(modelData)
                readonly property bool changed: level > 1 || (level === 1 && modelData.letter)
                dark: modelData.kind !== "key" || modelData.levels[0].trim() === ""
                label: changed && !dark ? modelData.levels[level] : modelData.label
                sub: changed ? "" : modelData.sub
                chosen: board.isChosen(modelData)
                down: board.down.includes(objectName)
                usable: board.typing ? board.editsText(modelData) : board.choosing || board.taping
                Accessible.name: modelData.name
                onClicked: board.press(modelData)
            }
        }
    }
}
