import QtQuick
import QtQuick.Controls.Basic

// Which keyboard layout the computer you plug the Pico into uses.
ComboBox {
    id: box
    required property var studio
    model: studio.layouts
    textRole: "name"
    valueRole: "id"
    implicitHeight: 34
    currentIndex: studio.layouts.findIndex(l => l.id === studio.layout)
    onActivated: i => studio.setLayout(studio.layouts[i].id)
    Accessible.name: "Keyboard layout"

    contentItem: Text {
        leftPadding: 12
        rightPadding: 30
        text: box.displayText
        color: Theme.text
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }
    indicator: Icon { x: box.width - width - 10; y: (box.height - height) / 2; name: "down"; size: 15; color: Theme.muted }
    background: Rectangle {
        radius: 9
        color: Theme.field
        border.width: box.visualFocus || box.popup.visible ? 2 : 1
        border.color: box.visualFocus || box.popup.visible ? Theme.accent : Theme.line
    }
    delegate: ItemDelegate {
        id: entry
        required property var modelData
        required property int index
        objectName: "layout-" + modelData.id
        width: ListView.view ? ListView.view.width : 0
        height: 32
        highlighted: box.highlightedIndex === index
        contentItem: Text {
            text: entry.modelData.name
            color: entry.index === box.currentIndex ? Theme.accentSoft : Theme.text
            elide: Text.ElideRight
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle { radius: 7; color: entry.highlighted ? Theme.line : "transparent" }
    }
    popup: Popup {
        y: box.height + 4
        width: box.width
        height: 330
        padding: 5
        background: Rectangle { radius: 11; color: Theme.card; border.color: Theme.lineStrong }
        contentItem: ListView {
            clip: true
            model: box.delegateModel
            currentIndex: box.highlightedIndex
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { contentItem: Rectangle { implicitWidth: 5; radius: 3; color: Theme.lineStrong } }
        }
    }
}
