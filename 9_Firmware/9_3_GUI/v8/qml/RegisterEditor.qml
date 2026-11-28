// One FPGA register row: opcode, name, editor (by kind), decoded value, readback, SET.
// Edits are pending (amber) until SET / APPLY CHANGED sends them.
import QtQuick
import QtQuick.Layouts

RowLayout {
    id: ed
    property int opcode: 0
    property bool showOpcode: true
    property int labelWidth: 150
    property bool showDetail: true
    property int editorWidth: 236
    readonly property var r: (registers.rev, registers.get(opcode))
    spacing: 8

    Text {
        visible: ed.showOpcode
        Layout.preferredWidth: 38
        text: ed.r.opHex || ""
        color: theme.amber; font.family: theme.mono; font.pixelSize: 12; font.bold: true
    }
    Column {
        Layout.preferredWidth: ed.labelWidth
        Text {
            width: ed.labelWidth
            text: ed.r.label || ""
            color: ed.r.dirty ? theme.amber : theme.text
            font.family: theme.mono; font.pixelSize: 12
            elide: Text.ElideRight
        }
        Text {
            visible: (ed.r.hint || "") !== ""
            width: ed.labelWidth
            text: ed.r.hint || ""
            color: theme.textDim; font.family: theme.mono; font.pixelSize: 9
            elide: Text.ElideRight
        }
    }

    Loader {
        Layout.preferredWidth: ed.editorWidth
        Layout.preferredHeight: 28
        sourceComponent: ed.r.kind === "bool" ? boolEd : ed.r.kind === "enum" ? enumEd
                       : ed.r.kind === "mask" ? maskEd : numEd
    }
    Component {
        id: boolEd
        AToggle {
            text: ed.r.value ? qsTr("ON") : qsTr("OFF")
            checked: ed.r.value === 1
            accent: ed.r.dirty ? theme.amber : theme.cyan
            onToggled: registers.setValue(ed.opcode, checked ? 1 : 0)
        }
    }
    Component {
        id: enumEd
        ACombo {
            model: ed.r.options
            textRole: "label"
            accent: ed.r.dirty ? theme.amber : theme.cyan
            currentIndex: {
                var o = ed.r.options || [];
                for (var i = 0; i < o.length; ++i) if (o[i].value === ed.r.value) return i;
                return -1;
            }
            onActivated: function(i) { registers.setValue(ed.opcode, ed.r.options[i].value); }
        }
    }
    Component {
        id: maskEd
        Row {
            spacing: 2
            Repeater {
                model: ed.r.options
                AButton {
                    required property var modelData
                    compact: true
                    checkable: true
                    accent: ed.r.dirty ? theme.amber : theme.cyan
                    text: modelData.label
                    checked: ((ed.r.value >> modelData.value) & 1) === 1
                    onClicked: registers.setValue(ed.opcode, ed.r.value ^ (1 << modelData.value))
                }
            }
        }
    }
    Component {
        id: numEd
        ASpin {
            from: ed.r.minimum !== undefined ? ed.r.minimum : 0
            to: ed.r.maximum !== undefined ? ed.r.maximum : 65535
            value: ed.r.value !== undefined ? ed.r.value : 0
            modified: ed.r.dirty === true
            accent: ed.r.dirty ? theme.amber : theme.cyan
            onValueModified: registers.setValue(ed.opcode, value)
        }
    }

    Text {
        visible: ed.showDetail
        Layout.preferredWidth: 96
        text: ed.r.detail || ""
        color: theme.textDim; font.family: theme.mono; font.pixelSize: 11
        elide: Text.ElideRight
    }
    Text {
        Layout.preferredWidth: ed.showDetail ? 110 : 60
        Layout.fillWidth: true
        text: ed.r.readback >= 0 ? qsTr("RB %1").arg(ed.r.readbackDetail) : (ed.r.appliedValue >= 0 ? qsTr("SENT") : "")
        color: ed.r.mismatch ? theme.red : (ed.r.readback >= 0 ? theme.green : theme.textDim)
        font.family: theme.mono; font.pixelSize: 11; font.bold: ed.r.mismatch === true
        elide: Text.ElideRight
    }
    AButton {
        compact: true
        text: qsTr("SET")
        enabled: radar.acceptsCommands
        primary: ed.r.dirty === true && radar.acceptsCommands
        accent: theme.amber
        tip: radar.acceptsCommands ? qsTr("Write %1 = %2").arg(ed.r.name || "").arg(ed.r.value) : qsTr("Connect LIVE, MOCK or REPLAY to write registers")
        onClicked: registers.apply(ed.opcode)
    }
}
