// 07 FPGA control: full register map with pending/applied/readback state, actions, presets.
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Item {
    id: root
    property var shell
    readonly property bool canSend: radar.acceptsCommands
    readonly property bool hwLink: radar.running && (radar.mode === "LIVE" || radar.mode === "MOCK")

    RowLayout {
        anchors.fill: parent
        spacing: 12

        // ---- left: actions --------------------------------------------------
        ColumnLayout {
            Layout.preferredWidth: 400
            Layout.maximumWidth: 420
            Layout.fillHeight: true
            spacing: 12

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 250
                title: qsTr("COMMAND LINK"); code: "07-A"
                accent: root.canSend ? theme.green : theme.steel
                hazard: !root.canSend
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    StatTile {
                        Layout.fillWidth: true
                        big: false
                        label: qsTr("TARGET")
                        value: !radar.running ? qsTr("NOT CONNECTED") : radar.mode === "REPLAY" ? qsTr("SOFTWARE FPGA")
                             : radar.mode === "SIM" ? qsTr("NONE (SIM)") : prefs.iface + (radar.mode === "MOCK" ? " " + radar.modeLabel("MOCK") : "")
                        level: root.canSend ? "ok" : "idle"
                    }
                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        text: radar.mode === "REPLAY" ? qsTr("Register writes re-process the current replay frame through v7.software_fpga (timing registers are not modelled).")
                            : radar.mode === "MOCK" ? qsTr("Mock link: commands are logged, the generator ignores them.")
                            : radar.mode === "LIVE" ? qsTr("4-byte {opcode, addr, value_hi, value_lo} commands over USB. Readback arrives in status packets.")
                            : qsTr("Start LIVE, MOCK or REPLAY to send commands. Values can still be edited and saved as a preset.")
                        color: theme.textDim; font.family: theme.mono; font.pixelSize: 11
                    }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2; rowSpacing: 6; columnSpacing: 6
                        AButton { Layout.fillWidth: true; text: qsTr("REQUEST STATUS"); enabled: root.hwLink; tip: qsTr("Opcode 0xFF: FPGA replies with a status packet"); onClicked: radar.sendAction("status") }
                        AButton { Layout.fillWidth: true; text: qsTr("TRIGGER CHIRP"); enabled: root.hwLink; tip: qsTr("Opcode 0x02: one chirp in single-chirp mode"); onClicked: radar.sendAction("trigger") }
                        AButton { Layout.fillWidth: true; text: qsTr("RUN SELF-TEST"); enabled: root.hwLink; accent: theme.amber; tip: qsTr("Opcode 0x30, then 0x31 readback"); onClicked: radar.sendAction("selfTest") }
                        AButton { Layout.fillWidth: true; text: qsTr("READ SELF-TEST"); enabled: root.hwLink; tip: qsTr("Opcode 0x31"); onClicked: radar.sendAction("selfTestRead") }
                    }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 196
                title: qsTr("CUSTOM COMMAND"); code: "07-B"
                accent: theme.amber
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    FieldRow {
                        label: qsTr("Opcode (hex)")
                        labelWidth: 120
                        AField { id: opField; Layout.preferredWidth: 90; text: "FF"; validator: RegularExpressionValidator { regularExpression: /^[0-9a-fA-F]{1,2}$/ } }
                    }
                    FieldRow {
                        label: qsTr("Value")
                        hint: qsTr("decimal or 0x…")
                        labelWidth: 120
                        AField { id: valField; Layout.preferredWidth: 90; text: "0"; validator: RegularExpressionValidator { regularExpression: /^(0[xX][0-9a-fA-F]{1,4}|\d{1,5})$/ } }
                        AButton {
                            text: qsTr("SEND")
                            enabled: root.canSend && opField.acceptableInput && valField.acceptableInput
                            accent: theme.amber
                            onClicked: root.shell.confirm.ask(qsTr("SEND RAW COMMAND"),
                                qsTr("Send opcode 0x%1 with value %2 to the %3?").arg(opField.text.toUpperCase()).arg(valField.text).arg((radar.mode === "REPLAY" ? qsTr("software FPGA") : qsTr("FPGA"))),
                                function() { radar.sendRaw(opField.text, valField.text); }, qsTr("SEND"), true)
                        }
                    }
                    Item { Layout.fillHeight: true }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: qsTr("PRESETS"); code: "07-C"
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        text: qsTr("Presets store the pending register values (JSON). Loading a preset does not send it: review, then APPLY CHANGED.")
                        color: theme.textDim; font.family: theme.mono; font.pixelSize: 11
                    }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2; rowSpacing: 6; columnSpacing: 6
                        AButton {
                            Layout.fillWidth: true; text: qsTr("LOAD…")
                            onClicked: root.shell.pickFile(qsTr("Load register preset"), [qsTr("Register presets (*.json)"), qsTr("All files (*)")], false,
                                function(p) { var m = registers.loadPreset(p); radar.notice(m === "" ? "ok" : "warn", m === "" ? qsTr("Preset loaded: %1").arg(p) : m); })
                        }
                        AButton {
                            Layout.fillWidth: true; text: qsTr("SAVE…")
                            onClicked: root.shell.pickFile(qsTr("Save register preset"), [qsTr("Register presets (*.json)")], true,
                                function(p) { if (!/\.json$/i.test(p)) p += ".json"; var e = registers.savePreset(p); radar.notice(e === "" ? "ok" : "error", e === "" ? qsTr("Preset saved: %1").arg(p) : e); })
                        }
                        AButton {
                            Layout.fillWidth: true; text: qsTr("RESET DEFAULTS")
                            tip: qsTr("Pending values back to the FPGA reset defaults (radar_system_top.v)")
                            onClicked: registers.revertToDefaults()
                        }
                        AButton {
                            Layout.fillWidth: true; text: qsTr("WRITE ALL"); accent: theme.amber
                            enabled: root.canSend
                            tip: qsTr("Send every register (forces the device to match this table)")
                            onClicked: root.shell.confirm.ask(qsTr("WRITE ALL REGISTERS"),
                                qsTr("Send all %1 registers to the %2? Chirp timing changes take effect immediately.").arg(regList.count).arg((radar.mode === "REPLAY" ? qsTr("software FPGA") : qsTr("FPGA"))),
                                function() { registers.applyAll(); }, qsTr("WRITE ALL"), true)
                        }
                    }
                    Item { Layout.fillHeight: true }
                }
            }
        }

        // ---- right: register table -------------------------------------------
        Panel {
            Layout.fillWidth: true
            Layout.fillHeight: true
            title: qsTr("FPGA REGISTER MAP"); code: "07-D"
            source: qsTr("opcodes, widths and reset defaults: radar_system_top.v · readback: status packets / software FPGA")
            tools: [
                Text {
                    anchors.verticalCenter: parent ? parent.verticalCenter : undefined
                    text: registers.dirtyCount > 0 ? qsTr("%1 PENDING").arg(registers.dirtyCount) : qsTr("IN SYNC")
                    color: registers.dirtyCount > 0 ? theme.amber : theme.textDim
                    font.family: theme.mono; font.pixelSize: 12; font.bold: true
                },
                AButton { compact: true; text: qsTr("REVERT"); enabled: registers.dirtyCount > 0; tip: qsTr("Pending values back to the last sent values"); onClicked: registers.revertToApplied() },
                AButton { compact: true; text: qsTr("APPLY CHANGED"); primary: registers.dirtyCount > 0 && root.canSend; accent: theme.amber; enabled: root.canSend && registers.dirtyCount > 0; onClicked: registers.applyDirty() }
            ]
            ListView {
                id: regList
                anchors.fill: parent
                clip: true
                model: registers
                spacing: 2
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                section.property: "group"
                section.delegate: Item {
                    required property string section
                    width: ListView.view.width
                    height: 30
                    SectionLabel { anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.bottomMargin: 4; text: (radar.language, registers.groupTitle(parent.section)); color: theme.cyan }
                }
                delegate: Rectangle {
                    required property int index
                    required property int opcode
                    width: ListView.view.width - 12
                    height: 40
                    color: index % 2 ? Qt.rgba(1, 1, 1, 0.022) : "transparent"
                    RegisterEditor {
                        anchors.fill: parent
                        anchors.leftMargin: 6; anchors.rightMargin: 6
                        opcode: parent.opcode
                        labelWidth: 170
                    }
                }
            }
        }
    }
}
