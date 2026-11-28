// Small section heading with a trailing rule.
import QtQuick
import QtQuick.Layouts

RowLayout {
    id: root
    property string text: ""
    property color color: theme.steel
    Layout.fillWidth: true
    spacing: 8
    Text {
        text: root.text
        color: root.color
        font.family: theme.mono; font.pixelSize: 11; font.bold: true; font.letterSpacing: 2
    }
    Rectangle { Layout.fillWidth: true; height: 1; color: theme.grid }
}
