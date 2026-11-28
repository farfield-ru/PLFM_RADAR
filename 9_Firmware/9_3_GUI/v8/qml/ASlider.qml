// Horizontal slider with a diamond handle.
import QtQuick
import QtQuick.Controls.Basic

Slider {
    id: control
    property color accent: theme.cyan
    hoverEnabled: true
    implicitHeight: 24
    implicitWidth: 180

    background: Item {
        x: control.leftPadding
        y: control.topPadding + control.availableHeight / 2 - 2
        width: control.availableWidth
        height: 4
        Rectangle { anchors.fill: parent; color: theme.grid }
        Rectangle {
            width: control.visualPosition * parent.width
            height: parent.height
            color: control.enabled ? control.accent : theme.steel
            opacity: 0.8
        }
    }
    handle: Rectangle {
        x: control.leftPadding + control.visualPosition * (control.availableWidth - width)
        y: control.topPadding + control.availableHeight / 2 - height / 2
        width: 14; height: 14
        rotation: 45
        antialiasing: true
        color: control.pressed ? theme.textBright : theme.bg
        border.color: !control.enabled ? theme.steel : control.visualFocus ? theme.textBright : control.accent
        border.width: 2
    }
}
