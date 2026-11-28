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
                title: "COMMAND LINK"; code: "07-A"
                accent: root.canSend ? theme.green : theme.steel
                hazard: !root.canSend
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    StatTile {
                        Layout.fillWidth: true
                        big: false
                        label: "TARGET"
                        value: !radar.running ? "NOT CONNECTED" : radar.mode === "REPLAY" ? "SOFTWARE FPGA"
                             : radar.mode === "SIM" ? "NONE (SIM)" : prefs.iface + (radar.mode === "MOCK" ? " MOCK" : "")
                        level: root.canSend ? "ok" : "idle"
                    }
                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        text: radar.mode === "REPLAY" ? "Register writes re-process the current replay frame through v7.software_fpga (timing registers are not modelled)."
                            : radar.mode === "MOCK" ? "Mock link: commands are logged, the generator ignores them."
                            : radar.mode === "LIVE" ? "4-byte {opcode, addr, value_hi, value_lo} commands over USB. Readback arrives in status packets."
                            : "Start LIVE, MOCK or REPLAY to send commands. Values can still be edited and saved as a preset."
                        color: theme.textDim; font.family: theme.mono; font.pixelSize: 11
                    }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2; rowSpacing: 6; columnSpacing: 6
                        AButton { Layout.fillWidth: true; text: "REQUEST STATUS"; enabled: root.hwLink; tip: "Opcode 0xFF: FPGA replies with a status packet"; onClicked: radar.sendAction("status") }
                        AButton { Layout.fillWidth: true; text: "TRIGGER CHIRP"; enabled: root.hwLink; tip: "Opcode 0x02: one chirp in single-chirp mode"; onClicked: radar.sendAction("trigger") }
                        AButton { Layout.fillWidth: true; text: "RUN SELF-TEST"; enabled: root.hwLink; accent: theme.amber; tip: "Opcode 0x30, then 0x31 readback"; onClicked: radar.sendAction("selfTest") }
                        AButton { Layout.fillWidth: true; text: "READ SELF-TEST"; enabled: root.hwLink; tip: "Opcode 0x31"; onClicked: radar.sendAction("selfTestRead") }
                    }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 196
                title: "CUSTOM COMMAND"; code: "07-B"
                accent: theme.amber
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    FieldRow {
                        label: "Opcode (hex)"
                        labelWidth: 120
                        AField { id: opField; Layout.preferredWidth: 90; text: "FF"; validator: RegularExpressionValidator { regularExpression: /^[0-9a-fA-F]{1,2}$/ } }
                    }
                    FieldRow {
                        label: "Value"
                        hint: "decimal or 0x…"
                        labelWidth: 120
                        AField { id: valField; Layout.preferredWidth: 90; text: "0"; validator: RegularExpressionValidator { regularExpression: /^(0[xX][0-9a-fA-F]{1,4}|\d{1,5})$/ } }
                        AButton {
                            text: "SEND"
                            enabled: root.canSend && opField.acceptableInput && valField.acceptableInput
                            accent: theme.amber
                            onClicked: root.shell.confirm.ask("SEND RAW COMMAND",
                                "Send opcode 0x" + opField.text.toUpperCase() + " with value " + valField.text + " to the " + (radar.mode === "REPLAY" ? "software FPGA" : "FPGA") + "?",
                                function() { radar.sendRaw(opField.text, valField.text); }, "SEND", true)
                        }
                    }
                    Item { Layout.fillHeight: true }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: "PRESETS"; code: "07-C"
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        text: "Presets store the pending register values (JSON). Loading a preset does not send it: review, then APPLY CHANGED."
                        color: theme.textDim; font.family: theme.mono; font.pixelSize: 11
                    }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2; rowSpacing: 6; columnSpacing: 6
                        AButton {
                            Layout.fillWidth: true; text: "LOAD…"
                            onClicked: root.shell.pickFile("Load register preset", ["Register presets (*.json)", "All files (*)"], false,
                                function(p) { var m = registers.loadPreset(p); radar.notice(m === "" ? "ok" : "warn", m === "" ? "Preset loaded: " + p : m); })
                        }
                        AButton {
                            Layout.fillWidth: true; text: "SAVE…"
                            onClicked: root.shell.pickFile("Save register preset", ["Register presets (*.json)"], true,
                                function(p) { if (!/\.json$/i.test(p)) p += ".json"; var e = registers.savePreset(p); radar.notice(e === "" ? "ok" : "error", e === "" ? "Preset saved: " + p : e); })
                        }
                        AButton {
                            Layout.fillWidth: true; text: "RESET DEFAULTS"
                            tip: "Pending values back to the FPGA reset defaults (radar_system_top.v)"
                            onClicked: registers.revertToDefaults()
                        }
                        AButton {
                            Layout.fillWidth: true; text: "WRITE ALL"; accent: theme.amber
                            enabled: root.canSend
                            tip: "Send every register (forces the device to match this table)"
                            onClicked: root.shell.confirm.ask("WRITE ALL REGISTERS",
                                "Send all " + regList.count + " registers to the " + (radar.mode === "REPLAY" ? "software FPGA" : "FPGA") + "? Chirp timing changes take effect immediately.",
                                function() { registers.applyAll(); }, "WRITE ALL", true)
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
            title: "FPGA REGISTER MAP"; code: "07-D"
            source: "opcodes, widths and reset defaults: radar_system_top.v · readback: status packets / software FPGA"
            tools: [
                Text {
                    anchors.verticalCenter: parent ? parent.verticalCenter : undefined
                    text: registers.dirtyCount > 0 ? registers.dirtyCount + " PENDING" : "IN SYNC"
                    color: registers.dirtyCount > 0 ? theme.amber : theme.textDim
                    font.family: theme.mono; font.pixelSize: 12; font.bold: true
                },
                AButton { compact: true; text: "REVERT"; enabled: registers.dirtyCount > 0; tip: "Pending values back to the last sent values"; onClicked: registers.revertToApplied() },
                AButton { compact: true; text: "APPLY CHANGED"; primary: registers.dirtyCount > 0 && root.canSend; accent: theme.amber; enabled: root.canSend && registers.dirtyCount > 0; onClicked: registers.applyDirty() }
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
                    SectionLabel { anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.bottomMargin: 4; text: parent.section; color: theme.cyan }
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
