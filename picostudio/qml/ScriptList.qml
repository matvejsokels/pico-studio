import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts

// Every script on this computer.
Rectangle {
    id: panel
    required property var studio
    property int renaming: -1

    radius: 16
    color: Theme.panel
    border.color: Theme.line

    readonly property var fileTypes: ["Pico Studio scripts (*.json)"]
    FileDialog {
        id: exportDialog
        objectName: "exportDialog"
        property int index: -1
        title: "Export script"
        fileMode: FileDialog.SaveFile
        nameFilters: panel.fileTypes
        defaultSuffix: "json"
        onAccepted: panel.studio.exportScript(index, selectedFile)
    }
    FileDialog {
        id: importDialog
        objectName: "importDialog"
        title: "Import scripts"
        fileMode: FileDialog.OpenFiles
        nameFilters: panel.fileTypes
        onAccepted: panel.studio.importScripts(selectedFiles)
    }

    RowLayout {
        id: header
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14; leftMargin: 18; rightMargin: 10 }
        Text {
            Layout.fillWidth: true
            text: "Scripts"
            color: Theme.text
            font.pixelSize: 16
            font.weight: Font.Bold
        }
        Btn {
            objectName: "import"
            look: "ghost"
            iconName: "folder"
            tip: "Import scripts from files"
            onClicked: importDialog.open()
        }
        Btn {
            objectName: "newScript"
            look: "ghost"
            iconName: "plus"
            tip: "New script"
            onClicked: panel.studio.newScript()
        }
    }

    Flickable {
        id: view
        anchors { left: parent.left; right: parent.right; top: header.bottom; bottom: parent.bottom; margins: 8; topMargin: 10 }
        contentHeight: list.height
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {
            policy: view.contentHeight > view.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
            contentItem: Rectangle { implicitWidth: 5; radius: 3; color: Theme.lineStrong }
        }
        Column {
            id: list
            width: view.width
            spacing: 4
            Repeater {
                model: panel.studio.scripts
                Rectangle {
                    id: entry
                    required property int index
                    required property var modelData
                    readonly property bool current: panel.studio.currentScript === index
                    readonly property bool renaming: panel.renaming === index
                    objectName: "script" + index
                    width: list.width
                    height: 40
                    radius: 10
                    color: current ? Theme.cardActive : hover.hovered ? Theme.card : "transparent"
                    border.width: current ? 1 : 0
                    border.color: Theme.lineStrong
                    Accessible.role: Accessible.ListItem
                    Accessible.name: modelData.name + (modelData.onPico ? ", on the Pico" : "")

                    HoverHandler { id: hover }
                    MouseArea {
                        anchors.fill: parent
                        acceptedButtons: Qt.LeftButton | Qt.RightButton
                        cursorShape: Qt.PointingHandCursor
                        onClicked: e => {
                            panel.studio.openScript(entry.index)
                            if (e.button === Qt.RightButton)
                                panel.openMenu(entry.index, entry)
                        }
                        onDoubleClicked: panel.renaming = entry.index
                    }
                    Rectangle {     // lit like the Pico's LED when this script is on it
                        id: led
                        x: 12
                        anchors.verticalCenter: parent.verticalCenter
                        width: 8
                        height: 8
                        radius: 4
                        color: entry.modelData.onPico ? Theme.leaf : "transparent"
                        border.width: entry.modelData.onPico ? 0 : 1
                        border.color: Theme.lineStrong
                        HoverHandler { id: ledHover }
                        ToolTip.visible: ledHover.hovered && entry.modelData.onPico
                        ToolTip.text: "This one is on the Pico"
                    }
                    Text {
                        visible: !entry.renaming
                        anchors { left: led.right; right: menuButton.left; verticalCenter: parent.verticalCenter; leftMargin: 10; rightMargin: 4 }
                        text: entry.modelData.name
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        color: entry.current ? Theme.text : Theme.muted
                        font.weight: entry.current ? Font.DemiBold : Font.Normal
                    }
                    Btn {
                        id: menuButton
                        objectName: "scriptMenu"
                        visible: !entry.renaming
                        opacity: hover.hovered || entry.current || activeFocus ? 1 : 0
                        anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter }
                        look: "ghost"
                        iconName: "more"
                        implicitHeight: 30
                        Accessible.name: "More for " + entry.modelData.name
                        onClicked: panel.openMenu(entry.index, menuButton)
                    }
                    TextField {
                        objectName: "rename"
                        visible: entry.renaming
                        anchors { left: led.right; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 4; rightMargin: 5 }
                        height: 30
                        leftPadding: 6
                        rightPadding: 6
                        maximumLength: 60
                        color: Theme.text
                        selectionColor: Theme.accent
                        selectedTextColor: "white"
                        background: Rectangle { radius: 7; color: Theme.field; border.color: Theme.accent }
                        onVisibleChanged: {
                            if (visible) {
                                text = entry.modelData.name
                                forceActiveFocus()
                                selectAll()
                            }
                        }
                        Keys.onEscapePressed: panel.renaming = -1
                        onEditingFinished: {
                            if (entry.renaming) {
                                panel.renaming = -1
                                panel.studio.renameScript(entry.index, text)
                            }
                        }
                    }
                }
            }
        }
    }

    function openMenu(index, item) {
        menu.index = index
        menu.popup(item, 0, item.height + 2)
    }
    component Entry: MenuItem {
        id: choice
        implicitHeight: 34
        contentItem: Text { text: choice.text; color: Theme.text; verticalAlignment: Text.AlignVCenter; leftPadding: 6 }
        background: Rectangle { radius: 7; color: choice.highlighted ? Theme.line : "transparent" }
    }
    Menu {
        id: menu
        objectName: "scriptPopup"
        property int index: -1
        padding: 5
        width: 170
        background: Rectangle { radius: 11; color: Theme.card; border.color: Theme.lineStrong }
        Entry { objectName: "menuRename"; text: "Rename"; onTriggered: panel.renaming = menu.index }
        Entry { objectName: "menuDuplicate"; text: "Duplicate"; onTriggered: panel.studio.duplicateScript(menu.index) }
        Entry {
            objectName: "menuExport"
            text: "Export…"
            onTriggered: {
                exportDialog.index = menu.index
                exportDialog.selectedFile = panel.studio.exportPlace(menu.index)
                exportDialog.open()
            }
        }
        Entry { objectName: "menuDelete"; text: "Delete"; onTriggered: panel.studio.deleteScript(menu.index) }
    }
}
