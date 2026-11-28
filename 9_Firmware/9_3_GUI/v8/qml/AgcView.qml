// 06 AGC: inner-loop strip charts, loop state and AGC register controls.
import QtQuick
import QtQuick.Layouts

Item {
    id: root
    property var shell
    readonly property var now: agc.now
    readonly property string src: agc.source === "FPGA" ? qsTr("FPGA status packets (rx_gain_control.v)")
                                : agc.source === "MODEL" ? qsTr("v7.agc_sim bit-accurate model on frame I/Q (no status packets)")
                                : qsTr("no data")

    RowLayout {
        anchors.fill: parent
        spacing: 12

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 12
            StripChart {
                Layout.fillWidth: true; Layout.fillHeight: true
                title: qsTr("INNER-LOOP GAIN"); code: "06-A"
                source: root.src
                capacity: agc.history
                values: agc.gain
                stepped: true
                traceColor: theme.cyan
                yTicksIn: [{ pos: 0, label: "-7" }, { pos: 0.5, label: "0" }, { pos: 1, label: "+7" }]
                refLines: [{ pos: 0.0, color: theme.red, label: qsTr("MAX ATTEN") }, { pos: 1.0, color: theme.red, label: qsTr("MAX GAIN") }]
                readout: qsTr("GAIN %1").arg((root.now.gain > 0 ? "+" : "") + root.now.gain)
            }
            StripChart {
                Layout.fillWidth: true; Layout.fillHeight: true
                title: qsTr("PEAK MAGNITUDE (8-BIT)"); code: "06-B"
                source: root.src
                capacity: agc.history
                values: agc.peak
                traceColor: theme.amber
                yTicksIn: [{ pos: 0, label: "0" }, { pos: 0.5, label: "128" }, { pos: 1, label: "255" }]
                refLines: [{ pos: (registers.rev, registers.get(0x29).value) / 255, color: theme.green, label: qsTr("TARGET %1").arg((registers.rev, registers.get(0x29).value)) }]
                readout: qsTr("PEAK %1").arg(root.now.peak)
            }
            StripChart {
                Layout.fillWidth: true; Layout.fillHeight: true
                title: qsTr("SATURATION COUNT"); code: "06-C"
                source: root.src
                capacity: agc.history
                values: agc.sat
                filled: true
                traceColor: theme.red
                yTicksIn: [{ pos: 0, label: "0" }, { pos: 0.5, label: (agc.satScale / 2).toFixed(0) }, { pos: 1, label: agc.satScale.toFixed(0) }]
                readout: qsTr("SAT %1").arg(root.now.sat)
                hazard: root.now.sat > 0
            }
            StripChart {
                Layout.fillWidth: true; Layout.fillHeight: true
                visible: agc.source === "MODEL"
                title: qsTr("POST-GAIN RMS (MODEL)"); code: "06-D"
                source: root.src
                capacity: agc.history
                values: agc.rms
                filled: true
                traceColor: theme.violet
                yTicksIn: [{ pos: 0, label: "0" }, { pos: 0.5, label: (agc.rmsScale / 2).toFixed(0) }, { pos: 1, label: agc.rmsScale.toFixed(0) }]
                readout: qsTr("RMS %1").arg(root.now.rms)
            }
        }

        ColumnLayout {
            Layout.preferredWidth: 480
            Layout.maximumWidth: 520
            Layout.fillHeight: true
            spacing: 12

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 380
                title: qsTr("LOOP STATE"); code: "06-E"
                accent: theme.amber
                hazard: root.now.sat > 0
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 210
                        Gauge {
                            Layout.fillWidth: true; Layout.fillHeight: true
                            minValue: -7; maxValue: 7; segments: 14
                            value: root.now.gain
                            valueText: (root.now.gain > 0 ? "+" : "") + root.now.gain
                            label: qsTr("GAIN SHIFT")
                        }
                        Gauge {
                            Layout.fillWidth: true; Layout.fillHeight: true
                            minValue: 0; maxValue: 255; segments: 16
                            value: root.now.peak
                            warnAbove: 254
                            color: theme.amber
                            label: qsTr("PEAK")
                        }
                    }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2; rowSpacing: 8; columnSpacing: 8
                        StatTile { Layout.fillWidth: true; big: false; label: qsTr("SOURCE"); value: (agc.source === "FPGA" ? qsTr("FPGA") : agc.source === "MODEL" ? qsTr("MODEL") : qsTr("NONE")); level: agc.source === "FPGA" ? "ok" : (agc.source === "MODEL" ? "warn" : "idle") }
                        StatTile { Layout.fillWidth: true; big: false; label: qsTr("MODE"); value: root.now.enabled ? qsTr("AUTO") : qsTr("MANUAL"); level: root.now.enabled ? "ok" : "idle" }
                        StatTile { Layout.fillWidth: true; big: false; label: qsTr("SATURATIONS"); value: root.now.satTotal; level: root.now.satTotal > 10 ? "bad" : (root.now.satTotal > 0 ? "warn" : "ok") }
                        StatTile { Layout.fillWidth: true; big: false; label: qsTr("HOLDOFF CTR"); value: agc.source === "MODEL" ? root.now.holdoff : "--" }
                    }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: qsTr("AGC REGISTERS (0x28-0x2C)"); code: "06-F"
                source: radar.mode === "REPLAY" ? qsTr("writes go to the software FPGA") : (radar.acceptsCommands ? qsTr("writes go to the FPGA") : qsTr("not connected: values feed the model only"))
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 6
                    Repeater {
                        model: [0x28, 0x29, 0x2A, 0x2B, 0x2C]
                        RegisterEditor {
                            required property int modelData
                            Layout.fillWidth: true
                            opcode: modelData
                            labelWidth: 110
                            editorWidth: 140
                            showDetail: false
                        }
                    }
                    Item { Layout.fillHeight: true }
                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        text: qsTr("Inner loop runs in the FPGA (rx_gain_control.v); the STM32 outer loop adjusts the ADAR1000 analog gain.")
                        color: theme.textDim; font.family: theme.mono; font.pixelSize: 10
                    }
                }
            }
        }
    }
}
