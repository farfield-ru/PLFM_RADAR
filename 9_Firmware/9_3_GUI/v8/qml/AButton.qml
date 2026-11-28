// Chamfered industrial push button.  primary = filled, danger = red, checkable supported.
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Shapes

Button {
    id: control
    property color accent: theme.cyan
    property bool primary: false
    property bool danger: false
    property bool compact: false
    property string tip: ""
    readonly property color tint: danger ? theme.red : accent
    readonly property bool filled: primary || checked

    implicitHeight: compact ? 26 : 32
    implicitWidth: Math.max(compact ? 44 : 72, label.implicitWidth + leftPadding + rightPadding)
    leftPadding: compact ? 9 : 14
    rightPadding: leftPadding
    hoverEnabled: true
    font.family: theme.mono
    font.pixelSize: compact ? 11 : 12
    font.bold: true
    font.letterSpacing: 1.2

    contentItem: Text {
        id: label
        text: control.text
        font: control.font
        color: !control.enabled ? (control.checked ? control.tint : theme.textDim)
             : control.filled ? theme.bg
             : control.down ? theme.textBright : control.tint
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }

    background: Shape {
        implicitWidth: 72
        implicitHeight: 32
        ShapePath {
            readonly property real a: control.down ? 0.34 : control.hovered ? 0.18 : 0.06
            strokeColor: !control.enabled ? (control.checked ? Qt.rgba(control.tint.r, control.tint.g, control.tint.b, 0.5) : theme.grid)
                       : control.visualFocus ? theme.textBright : control.tint
            strokeWidth: control.visualFocus ? 2 : 1
            fillColor: !control.enabled ? (control.checked ? Qt.rgba(control.tint.r, control.tint.g, control.tint.b, 0.16) : "transparent")
                     : control.filled ? (control.down ? Qt.darker(control.tint, 1.3)
                                        : control.hovered ? Qt.lighter(control.tint, 1.15) : control.tint)
                     : Qt.rgba(control.tint.r, control.tint.g, control.tint.b, a)
            startX: 6; startY: 0
            PathLine { x: control.width; y: 0 }
            PathLine { x: control.width; y: control.height - 6 }
            PathLine { x: control.width - 6; y: control.height }
            PathLine { x: 0; y: control.height }
            PathLine { x: 0; y: 6 }
            PathLine { x: 6; y: 0 }
        }
    }

    ATip { visible: control.tip !== "" && control.hovered; text: control.tip }
}
