// Single-line text entry.
import QtQuick
import QtQuick.Controls.Basic

TextField {
    id: control
    property color accent: theme.cyan
    implicitHeight: 28
    implicitWidth: 160
    font.family: theme.mono
    font.pixelSize: 13
    color: enabled ? theme.textBright : theme.textDim
    placeholderTextColor: theme.textDim
    selectionColor: theme.cyanDim
    selectedTextColor: theme.textBright
    selectByMouse: true
    leftPadding: 8
    background: Rectangle {
        color: Qt.rgba(0, 0, 0, 0.35)
        border.color: !control.enabled ? theme.grid
                    : control.activeFocus ? control.accent
                    : control.hovered ? theme.gridHi : theme.grid
        border.width: 1
    }
}
