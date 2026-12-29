import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

ApplicationWindow {
    id: win
    required property var studio
    required property string monoFont
    property int countdown: 0

    width: 1380
    height: 900
    minimumWidth: 1120
    minimumHeight: 760
    visible: true
    title: "Pico Studio"
    color: Theme.back
    palette.toolTipBase: Theme.cardActive
    palette.toolTipText: Theme.text

    function cardAt(row) { return row >= 0 && row < cards.count ? cards.itemAt(row) : null }
    function reveal(top, bottom) {
        const limit = Math.max(0, scroller.contentHeight - scroller.height)
        if (top < scroller.contentY + 8)
            scroller.contentY = Math.max(0, top - 8)
        else if (bottom > scroller.contentY + scroller.height - 8)
            scroller.contentY = Math.min(limit, bottom - scroller.height + 8)
    }
    // Bring a new or moved step into view once its layout has settled.
    function showSelected(focus) {
        Qt.callLater(() => {
            const card = cardAt(studio.selected)
            if (!card)
                return
            if (focus && card.typingTarget)
                card.typingTarget.forceActiveFocus()
            list.forceLayout()
            reveal(card.y, card.y + card.height)
        })
    }
    function add(kind) {
        if (kind === "loop")
            studio.addLoop()
        else
            studio.addStep(kind)
        if (kind !== "text" && kind !== "keys")
            list.forceActiveFocus()
        showSelected(true)
    }
    function move(by) {
        studio.moveStep(studio.selected, by)
        showSelected(false)
    }
    // Where a step belongs, whether or not it's still sliding there.
    function topOf(row) {
        let y = 0
        for (let i = 0; i < row; i++)
            y += cards.itemAt(i).height + list.spacing
        return y
    }
    // Swap places with a neighbour once the dragged step covers half of it.
    function drag(row, top) {
        const own = studio.movesWith(row)
        const bottom = top + topOf(own[1]) + cards.itemAt(own[1]).height - topOf(own[0])
        for (const by of [-1, 1]) {
            const other = studio.passes(row, by)
            if (!other.length)
                continue
            const middle = (topOf(other[0]) + topOf(other[1]) + cards.itemAt(other[1]).height) / 2
            if (by < 0 ? top < middle : bottom > middle) {
                studio.moveStep(row, by)
                reveal(topOf(row + by), topOf(row + by) + 40)
                return
            }
        }
    }

    Binding { target: Theme; property: "light"; value: win.studio.light }
    Binding { target: Theme; property: "accentName"; value: win.studio.accent }

    Shortcut { sequences: [StandardKey.Save]; onActivated: if (saveButton.enabled) studio.save(false) }
    Shortcut { sequence: "Alt+Up"; onActivated: win.move(-1) }
    Shortcut { sequence: "Alt+Down"; onActivated: win.move(1) }

    Connections {
        target: win.studio
        function onToast(message, isError) { toast.show(message, isError) }
        function onConfirmReplace(test) { replaceDialog.test = test; replaceDialog.open() }
        function onTestStarted() { win.countdown = 4; testDialog.open(); ticker.restart() }
        function onSelectionChanged() { win.refreshCard() }
        function onCanUndoChanged() { if (!win.studio.canUndo && toast.undo) toast.hide() }
    }
    Connections {   // follow a preview down the list
        target: win.studio.preview
        property int step: -1
        function onChanged() {
            const now = target.open ? target.step : -1
            if (now !== step && now >= 0) {
                const card = win.cardAt(now)
                if (card)
                    win.reveal(card.y, card.y + card.height)
            }
            step = now
        }
    }
    property StepCard currentCard: null
    function refreshCard() {
        currentCard = cardAt(studio.selected)
    }

    ColumnLayout {
        anchors { fill: parent; margins: 20 }
        spacing: 16

        // ---- header
        RowLayout {
            Layout.fillWidth: true
            spacing: 14
            PicoBoard {
                state_: win.studio.deviceState
                busy: win.studio.busy
            }
            Column {
                Layout.fillWidth: true
                spacing: 2
                Text {
                    objectName: "deviceTitle"
                    text: win.studio.deviceTitle
                    color: Theme.text
                    font.pixelSize: 18
                    font.weight: Font.Bold
                }
                Text {
                    objectName: "deviceDetail"
                    text: win.studio.deviceDetail
                    color: win.studio.inSync ? Theme.leaf : Theme.muted
                    font.pixelSize: 13
                }
            }
            Btn {
                id: lookButton
                objectName: "look"
                look: "ghost"
                iconName: "look"
                tip: "Colours"
                onClicked: lookPopup.visible ? lookPopup.close() : lookPopup.open()

                Popup {
                    id: lookPopup
                    objectName: "lookPopup"
                    x: lookButton.width - width
                    y: lookButton.height + 6
                    padding: 16
                    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutsideParent
                    background: Rectangle { radius: 14; color: Theme.raised; border.color: Theme.lineStrong }
                    contentItem: Column {
                        spacing: 14
                        Choice {
                            objectName: "theme"
                            options: [{ value: false, label: "Dark" }, { value: true, label: "Light" }]
                            value: win.studio.light
                            onPicked: v => win.studio.light = v
                        }
                        Row {
                            spacing: 6
                            Repeater {
                                model: Theme.accents
                                AbstractButton {
                                    id: swatch
                                    required property var modelData
                                    objectName: "accent-" + modelData.name
                                    width: 30
                                    height: 30
                                    hoverEnabled: true
                                    checked: modelData.name === Theme.chosen.name
                                    Accessible.role: Accessible.RadioButton
                                    Accessible.name: modelData.label
                                    onClicked: win.studio.accent = modelData.name
                                    background: Rectangle {
                                        radius: 15
                                        color: "transparent"
                                        border.width: 2
                                        border.color: swatch.visualFocus ? Theme.gold : swatch.checked ? Theme.text
                                                      : swatch.hovered ? Theme.lineStrong : "transparent"
                                        Rectangle { anchors { fill: parent; margins: 5 } radius: 10; color: swatch.modelData.main }
                                    }
                                    ToolTip.visible: hovered
                                    ToolTip.delay: 600
                                    ToolTip.text: modelData.label
                                }
                            }
                        }
                    }
                }
            }
            Btn {
                objectName: "load"
                look: "ghost"
                iconName: "load"
                text: "Load from Pico"
                visible: win.studio.canLoad
                tip: "Add the script that's on the Pico to your scripts"
                onClicked: win.studio.loadFromPico()
            }
            Btn {
                objectName: "test"
                iconName: "play"
                text: "Save and test"
                tip: "Saves, then types it after a short countdown"
                enabled: saveButton.enabled
                onClicked: win.studio.save(true)
            }
            Btn {
                id: saveButton
                objectName: "save"
                look: "primary"
                iconName: "save"
                text: "Save to Pico"
                tip: "Ctrl+S"
                enabled: win.studio.deviceState === "ready" && !win.studio.busy && win.studio.problem === ""
                onClicked: win.studio.save(false)
            }
        }

        // ---- steps and settings
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 16

            ScriptList {
                Layout.preferredWidth: 208
                Layout.fillHeight: true
                studio: win.studio
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                radius: 16
                color: Theme.panel
                border.color: Theme.line

                RowLayout {
                    id: stepsHeader
                    readonly property bool roomy: width > 620     // the list of scripts has the name too
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14; leftMargin: 18 }
                    spacing: 8
                    Text {
                        visible: stepsHeader.roomy
                        Layout.fillWidth: true
                        objectName: "scriptTitle"
                        text: win.studio.scriptName
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        color: Theme.text
                        font.pixelSize: 16
                        font.weight: Font.Bold
                    }
                    Text { visible: stepsHeader.roomy; text: "Add"; color: Theme.muted }
                    Btn { objectName: "addText"; iconName: "text"; text: "Type"; tip: "Add text to type"; onClicked: win.add("text") }
                    Btn { objectName: "addKeys"; iconName: "keys"; text: "Press"; tip: "Add a key or shortcut to press"; onClicked: win.add("keys") }
                    Btn { objectName: "addMouse"; iconName: "mouse"; text: "Mouse"; tip: "Add a click, move or scroll"; onClicked: win.add("mouse") }
                    Btn { objectName: "addWait"; iconName: "wait"; text: "Wait"; tip: "Add a pause"; onClicked: win.add("wait") }
                    Btn { objectName: "addLoop"; iconName: "loop"; text: "Repeat"; tip: "Repeat the selected step, and others you drag in"; onClicked: win.add("loop") }
                    Item { visible: !stepsHeader.roomy; Layout.fillWidth: true }
                }

                Flickable {
                    id: scroller
                    objectName: "scroller"
                    anchors { left: parent.left; right: parent.right; top: stepsHeader.bottom; bottom: parent.bottom; margins: 2; topMargin: 12; bottomMargin: 12 }
                    contentHeight: list.implicitHeight
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar {
                        policy: scroller.contentHeight > scroller.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
                        contentItem: Rectangle { implicitWidth: 6; radius: 3; color: Theme.lineStrong }
                    }
                    Column {
                        id: list
                        x: 14
                        width: scroller.width - 28
                        spacing: 10
                        move: Transition { NumberAnimation { property: "y"; duration: 140; easing.type: Easing.OutCubic } }

                        Repeater {
                            id: cards
                            model: win.studio.steps
                            onItemAdded: Qt.callLater(win.refreshCard)
                            onItemRemoved: Qt.callLater(win.refreshCard)
                            StepCard {
                                width: list.width
                                gap: list.spacing
                                studio: win.studio
                                monoFont: win.monoFont
                                onDragged: top => win.drag(index, top)
                                onPickOnScreen: picker.open(index)
                                onCursorMoved: r => win.reveal(r.y, r.y + r.height)
                            }
                        }
                    }
                }
                Text {
                    anchors.centerIn: scroller
                    visible: cards.count === 0
                    text: "Nothing to do yet. Add a step above."
                    color: Theme.muted
                }
            }

            Rectangle {
                Layout.preferredWidth: 296
                Layout.fillHeight: true
                radius: 16
                color: Theme.panel
                border.color: Theme.line

                component Setting: RowLayout {
                    property string title
                    property string unit
                    default property alias control: slot.data
                    Layout.fillWidth: true
                    spacing: 8
                    Text { Layout.fillWidth: true; text: parent.title; color: Theme.text; wrapMode: Text.Wrap }
                    Item {
                        id: slot
                        implicitWidth: childrenRect.width
                        implicitHeight: childrenRect.height
                    }
                    Text { visible: parent.unit !== ""; text: parent.unit; color: Theme.muted; Layout.preferredWidth: 20 }
                }

                Flickable {
                    anchors { fill: parent; margins: 18; bottomMargin: 8 }
                    contentHeight: settings.implicitHeight
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    ColumnLayout {
                        id: settings
                        width: parent.width
                        spacing: 12
                        Text { text: "How it runs"; color: Theme.text; font.pixelSize: 16; font.weight: Font.Bold }
                        Text {
                            objectName: "summary"
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            textFormat: Text.PlainText
                            lineHeight: 1.15
                            font.pixelSize: 13
                            color: win.studio.problem ? Theme.gold : Theme.muted
                            text: win.studio.problem
                                  || "Takes about " + win.studio.duration + (win.studio.keyDelay === 0 ? " at full speed." : ".")
                        }
                        Setting {
                            title: "Run when plugged in"
                            unit: " "
                            Switcher {
                                objectName: "enabled"
                                checked: win.studio.enabled
                                onToggled: win.studio.enabled = checked
                                Accessible.name: "Run when plugged in"
                            }
                        }
                        Btn {
                            objectName: "skip"
                            Layout.fillWidth: true
                            iconName: "skip"
                            look: win.studio.skipping ? "gold" : "plain"
                            text: win.studio.skipping ? "Won't run next time (undo)" : "Don't run next time"
                            tip: win.studio.skipping ? "Let it run the next time you plug it in"
                                 : "The Pico does nothing the next time you plug it in, then runs as usual again"
                            enabled: win.studio.canSkip
                            onClicked: win.studio.setSkip(!win.studio.skipping)
                        }
                        Setting {
                            title: "Layout"
                            LayoutPicker { objectName: "layout"; studio: win.studio; width: 190 }
                        }
                        Setting {
                            title: "Wait first"
                            unit: "ms"
                            NumField {
                                objectName: "startDelay"
                                to: 60000; stepSize: 100; value: win.studio.startDelay
                                Accessible.name: "Wait before starting, in milliseconds"
                                onEdited: v => win.studio.startDelay = v
                            }
                        }
                        Setting {
                            title: "Pause per key"
                            unit: "ms"
                            NumField {
                                objectName: "keyDelay"
                                to: 2000; stepSize: 5; value: win.studio.keyDelay
                                Accessible.name: "Pause after each key, in milliseconds"
                                onEdited: v => win.studio.keyDelay = v
                            }
                        }
                        Setting {
                            title: "Times to play"
                            unit: " "
                            NumField {
                                objectName: "repeatAll"
                                from: 1; to: 100; value: win.studio.repeat
                                Accessible.name: "How many times to play the whole script"
                                onEdited: v => win.studio.repeat = v
                            }
                        }
                    }
                }
            }
        }

        Keyboard {
            Layout.fillWidth: true
            studio: win.studio
            monoFont: win.monoFont
            editor: win.currentCard ? win.currentCard.editor : null
            recorder: win.currentCard ? win.currentCard.recorder : null
            onRecorded: win.showSelected(false)
        }
    }

    Picker {
        id: picker
        objectName: "picker"
        studio: win.studio
        visible: false
    }

    // ---- messages
    Rectangle {
        id: toast
        objectName: "toast"
        property bool isError: false
        property alias message: toastText.text
        readonly property bool undo: undoButton.visible
        function show(message, error) {
            toastText.text = message
            isError = error
            undoButton.visible = !error && win.studio.canUndo
            opacity = 1
            hideTimer.interval = Math.max(4000, message.length * 70)
            hideTimer.restart()
        }
        function hide() { opacity = 0 }
        anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 14 }
        width: toastRow.width + 32
        height: toastRow.height + 20
        radius: 12
        color: Theme.raised
        border.color: isError ? Theme.gold : Theme.lineStrong
        opacity: 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 160 } }
        Timer { id: hideTimer; onTriggered: toast.hide() }
        Row {
            id: toastRow
            anchors.centerIn: parent
            spacing: 14
            Icon { visible: toast.isError; name: "warn"; color: Theme.gold; anchors.verticalCenter: parent.verticalCenter }
            Text {
                id: toastText
                anchors.verticalCenter: parent.verticalCenter
                width: Math.min(implicitWidth, 620)
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                color: Theme.text
            }
            Btn {
                id: undoButton
                objectName: "undo"
                look: "ghost"
                text: "Undo"
                implicitHeight: 32
                onClicked: { win.studio.undo(); toast.hide(); win.showSelected(false) }
            }
        }
    }

    component Sheet: Popup {
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: 440
        padding: 26
        modal: true
        background: Rectangle { radius: 18; color: Theme.card; border.color: Theme.lineStrong }
        Overlay.modal: Rectangle { color: Theme.shade }
    }

    Sheet {
        id: replaceDialog
        objectName: "replaceDialog"
        property bool test: false
        contentItem: Column {
            spacing: 14
            Text { text: "Replace the program on this Pico?"; color: Theme.text; font.pixelSize: 18; font.weight: Font.Bold }
            Text {
                width: parent.width
                wrapMode: Text.Wrap
                color: Theme.muted
                lineHeight: 1.15
                text: "Something else was set up on it before. A copy will be kept on this computer first."
            }
            Row {
                anchors.right: parent.right
                spacing: 10
                Btn { text: "Cancel"; onClicked: replaceDialog.close() }
                Btn {
                    objectName: "confirmReplace"
                    look: "primary"
                    text: "Replace it"
                    onClicked: { replaceDialog.close(); win.studio.save(replaceDialog.test, true) }
                }
            }
        }
    }

    Sheet {
        id: testDialog
        objectName: "testDialog"
        closePolicy: Popup.NoAutoClose
        Timer {
            id: ticker
            interval: 1000
            repeat: true
            onTriggered: {
                if (--win.countdown <= 0) {
                    stop()
                    testDialog.close()
                }
            }
        }
        contentItem: Column {
            spacing: 10
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: win.countdown
                color: Theme.accentSoft
                font.pixelSize: 64
                font.weight: Font.Bold
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Click where it should type"
                color: Theme.text
                font.pixelSize: 18
                font.weight: Font.Bold
            }
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                color: Theme.muted
                text: "It types into whichever window is active."
            }
        }
    }

    Component.onCompleted: refreshCard()
}
