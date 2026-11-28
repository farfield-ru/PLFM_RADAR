// Form row: label (+ optional hint) on the left, control(s) on the right.
import QtQuick
import QtQuick.Layouts

RowLayout {
    id: root
    property string label: ""
    property string hint: ""
    property int labelWidth: 150
    default property alias controls: holder.data
    spacing: 10
    Layout.fillWidth: true

    Column {
        Layout.preferredWidth: root.labelWidth
        Layout.alignment: Qt.AlignVCenter
        spacing: 1
        Text {
            width: root.labelWidth
            text: root.label
            color: theme.text
            font.family: theme.mono; font.pixelSize: 12
            elide: Text.ElideRight
        }
        Text {
            visible: root.hint !== ""
            width: root.labelWidth
            text: root.hint
            color: theme.textDim
            font.family: theme.mono; font.pixelSize: 10
            wrapMode: Text.WordWrap
        }
    }
    RowLayout {
        id: holder
        Layout.fillWidth: true
        spacing: 6
    }
}
