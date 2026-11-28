// Numeric entry: editable spin box (wheel, arrows, typing).  Integers only.
import QtQuick
import QtQuick.Controls.Basic

SpinBox {
    id: control
    property color accent: theme.cyan
    property bool hex: false
    property string suffix: ""
    property bool modified: false
    editable: true
    hoverEnabled: true
    wheelEnabled: activeFocus || hovered
    implicitWidth: 128
    implicitHeight: 28
    font.family: theme.mono
    font.pixelSize: 13

    textFromValue: function(v, locale) {
        return (hex ? "0x" + v.toString(16).toUpperCase() : v.toString()) + suffix;
    }
    valueFromText: function(text, locale) {
        var t = text.replace(suffix, "").trim();
        var v = t.toLowerCase().indexOf("0x") === 0 ? parseInt(t, 16) : parseInt(t, 10);
        return isNaN(v) ? value : Math.max(from, Math.min(to, v));
    }
    validator: RegularExpressionValidator { regularExpression: /^\s*(0[xX][0-9a-fA-F]+|-?\d+)\s*\S*$/ }

    contentItem: TextInput {
        text: control.displayText
        font: control.font
        color: control.enabled ? (control.modified ? theme.amber : theme.textBright) : theme.textDim
        selectionColor: theme.cyanDim
        selectedTextColor: theme.textBright
        horizontalAlignment: Qt.AlignRight
        verticalAlignment: Qt.AlignVCenter
        rightPadding: 4
        readOnly: !control.editable
        validator: control.validator
        inputMethodHints: Qt.ImhFormattedNumbersOnly
        selectByMouse: true
    }

    up.indicator: Rectangle {
        x: control.width - width
        height: control.height
        implicitWidth: 22
        color: control.up.pressed ? Qt.rgba(0.22, 0.91, 1, 0.3) : control.up.hovered ? Qt.rgba(0.22, 0.91, 1, 0.12) : "transparent"
        border.color: theme.grid
        Text { anchors.centerIn: parent; text: "+"; color: control.enabled ? theme.cyan : theme.textDim; font.family: theme.mono; font.pixelSize: 15; font.bold: true }
    }
    down.indicator: Rectangle {
        x: 0
        height: control.height
        implicitWidth: 22
        color: control.down.pressed ? Qt.rgba(0.22, 0.91, 1, 0.3) : control.down.hovered ? Qt.rgba(0.22, 0.91, 1, 0.12) : "transparent"
        border.color: theme.grid
        Text { anchors.centerIn: parent; text: "−"; color: control.enabled ? theme.cyan : theme.textDim; font.family: theme.mono; font.pixelSize: 15; font.bold: true }
    }
    background: Rectangle {
        implicitWidth: 128
        color: Qt.rgba(0, 0, 0, 0.35)
        border.color: !control.enabled ? theme.grid
                    : control.activeFocus ? control.accent
                    : control.hovered ? theme.gridHi : theme.grid
        border.width: 1
    }
}
