// Drop-down selector.  model: list of strings, or objects with textRole/valueRole.
import QtQuick
import QtQuick.Controls.Basic

ComboBox {
    id: control
    property color accent: theme.cyan
    property string tip: ""
    hoverEnabled: true
    implicitHeight: 28
    implicitWidth: 160
    font.family: theme.mono
    font.pixelSize: 12

    delegate: ItemDelegate {
        id: d
        required property int index
        required property var modelData
        width: ListView.view ? ListView.view.width : control.width
        height: 28
        highlighted: control.highlightedIndex === index
        contentItem: Text {
            text: control.textRole && typeof d.modelData === "object" ? d.modelData[control.textRole] : d.modelData
            color: d.highlighted ? theme.bg : (control.currentIndex === d.index ? control.accent : theme.text)
            font: control.font
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
        background: Rectangle { color: d.highlighted ? control.accent : "transparent" }
    }

    indicator: Text {
        x: control.width - width - 8
        y: (control.height - height) / 2
        text: "▾"
        color: control.enabled ? control.accent : theme.textDim
        font.pixelSize: 14
    }

    contentItem: Text {
        leftPadding: 8
        rightPadding: 24
        text: control.displayText
        font: control.font
        color: control.enabled ? theme.textBright : theme.textDim
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }

    background: Rectangle {
        color: Qt.rgba(0, 0, 0, 0.35)
        border.color: !control.enabled ? theme.grid
                    : control.visualFocus || control.popup.visible ? control.accent
                    : control.hovered ? theme.gridHi : theme.grid
        border.width: 1
    }

    popup: Popup {
        y: control.height + 2
        width: control.width
        implicitHeight: Math.min(contentItem.implicitHeight + 2, 320)
        padding: 1
        contentItem: ListView {
            clip: true
            implicitHeight: contentHeight
            model: control.popup.visible ? control.delegateModel : null
            currentIndex: control.highlightedIndex
            ScrollIndicator.vertical: ScrollIndicator {}
        }
        background: Rectangle { color: "#0b151b"; border.color: control.accent; border.width: 1 }
    }

    ATip { visible: control.tip !== "" && control.hovered && !control.popup.visible; text: control.tip }
}
