// On/off switch with label (text on the left, indicator on the right).
import QtQuick
import QtQuick.Controls.Basic

Switch {
    id: control
    property color accent: theme.cyan
    property string tip: ""
    hoverEnabled: true
    spacing: 10
    font.family: theme.mono
    font.pixelSize: 12
    padding: 2

    indicator: Rectangle {
        implicitWidth: 40
        implicitHeight: 18
        x: control.width - width - control.rightPadding
        y: control.topPadding + (control.availableHeight - height) / 2
        color: control.checked ? Qt.rgba(control.accent.r, control.accent.g, control.accent.b, 0.25) : "transparent"
        border.color: !control.enabled ? theme.grid
                    : control.visualFocus ? theme.textBright
                    : control.checked ? control.accent : theme.gridHi
        border.width: 1
        Rectangle {
            x: control.checked ? parent.width - width - 3 : 3
            y: 3
            width: 14; height: 12
            color: !control.enabled ? theme.grid : control.checked ? control.accent : theme.steel
            Behavior on x { NumberAnimation { duration: 120 } }
        }
    }

    contentItem: Text {
        rightPadding: control.indicator.width + control.spacing
        text: control.text
        font: control.font
        color: control.enabled ? theme.text : theme.textDim
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }

    ATip { visible: control.tip !== "" && control.hovered; text: control.tip }
}
