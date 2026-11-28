// Left navigation rail: one entry per view, keyboard Ctrl+1..9, Ctrl+0.
import QtQuick
import QtQuick.Controls.Basic

Rectangle {
    id: rail
    property var views: []
    property int current: 0
    signal picked(int index)
    implicitWidth: 84
    color: Qt.rgba(0.03, 0.05, 0.07, 0.9)
    Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: theme.grid }

    Column {
        anchors.fill: parent
        anchors.topMargin: 8
        spacing: 2
        Repeater {
            model: rail.views
            AbstractButton {
                id: btn
                required property var modelData
                required property int index
                readonly property bool active: index === rail.current
                width: rail.width - 1
                height: 62
                hoverEnabled: true
                focusPolicy: Qt.TabFocus
                onClicked: rail.picked(index)
                background: Rectangle {
                    color: btn.active ? Qt.rgba(0.22, 0.91, 1, 0.12) : btn.hovered ? Qt.rgba(1, 1, 1, 0.04) : "transparent"
                    Rectangle { visible: btn.active; width: 3; height: parent.height; color: theme.cyan }
                    Rectangle { visible: btn.visualFocus; anchors.fill: parent; color: "transparent"; border.color: theme.textBright }
                }
                contentItem: Column {
                    spacing: 4
                    topPadding: 8
                    Icon {
                        anchors.horizontalCenter: parent.horizontalCenter
                        name: btn.modelData.icon
                        color: btn.active ? theme.cyan : btn.hovered ? theme.textBright : theme.steel
                    }
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: btn.modelData.short
                        color: btn.active ? theme.textBright : theme.textDim
                        font.family: theme.mono; font.pixelSize: 10; font.bold: btn.active; font.letterSpacing: 1
                    }
                }
                ATip { visible: btn.hovered; text: btn.modelData.title + "  [Ctrl+" + ((btn.index + 1) % 10) + "]" }
            }
        }
    }
}
