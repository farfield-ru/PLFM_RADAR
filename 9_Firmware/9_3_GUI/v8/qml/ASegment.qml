// Segmented single-choice selector.  options: [{value, label, tip?}] or plain strings.
import QtQuick
import QtQuick.Controls.Basic

Row {
    id: root
    property var options: []
    property var current
    property color accent: theme.cyan
    property bool compact: true
    signal activated(var value)
    spacing: 2

    Repeater {
        model: root.options
        AButton {
            required property var modelData
            readonly property var val: typeof modelData === "object" ? modelData.value : modelData
            text: typeof modelData === "object" ? modelData.label : modelData
            tip: typeof modelData === "object" && modelData.tip ? modelData.tip : ""
            compact: root.compact
            accent: root.accent
            checkable: true
            checked: root.current === val
            onClicked: { checked = Qt.binding(function() { return root.current === val; }); root.activated(val); }
        }
    }
}
