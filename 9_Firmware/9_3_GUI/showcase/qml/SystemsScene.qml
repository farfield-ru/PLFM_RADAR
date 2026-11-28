// Scene 08: systems: self-test, links, register mirror, waveform, live log.
import QtQuick

Item {
    id: root

    Panel {
        x: 0; y: 0; width: 620; height: 340
        title: "BOARD SELF-TEST (0x30)"; code: "08-A"
        hazard: true
        source: "status packets only exist on hardware"
        Column {
            id: stCol
            anchors.fill: parent; spacing: 6
            Repeater {
                model: radar.selfTests
                StatTile { width: stCol.width; height: (stCol.height - 4 * stCol.spacing) / 5; big: false; label: modelData.name; value: modelData.state; level: "idle" }
            }
        }
    }

    Panel {
        x: 0; y: 352; width: 620; height: 320
        title: "LINKS & DEPENDENCIES"; code: "08-B"
        Grid {
            anchors.fill: parent; columns: 2; spacing: 10
            StatTile { width: 291; big: false; label: "FPGA USB"; value: radar.sourceName === "MOCK" ? "FT2232H MOCK" : radar.sourceName; level: "warn" }
            StatTile { width: 291; big: false; label: "STM32 GPS"; value: "NOT CONNECTED"; level: "idle" }
            Repeater {
                model: radar.dependencies
                StatTile { width: 291; big: false; label: modelData.name.toUpperCase(); value: modelData.ok ? "AVAILABLE" : "ABSENT"; level: modelData.ok ? "ok" : "idle" }
            }
        }
    }

    Panel {
        x: 0; y: 684; width: 620; height: 236
        title: "WAVEFORM"; code: "08-C"
        source: "v7.models.WaveformConfig"
        Grid {
            anchors.fill: parent; columns: 2; rowSpacing: 4; columnSpacing: 20
            Repeater {
                model: radar.waveform
                Row {
                    Text { width: 130; text: modelData.k; color: theme.textDim; font.family: theme.mono; font.pixelSize: 13 }
                    Text { text: modelData.v; color: theme.textBright; font.family: theme.mono; font.pixelSize: 13; font.bold: true }
                }
            }
        }
    }

    Panel {
        x: 636; y: 0; width: 520; height: 920
        title: "FPGA REGISTER MIRROR"; code: "08-D"
        source: "v7.software_fpga.SoftwareFPGA reset defaults"
        Column {
            anchors.fill: parent; spacing: 2
            Repeater {
                model: radar.registers
                Rectangle {
                    width: parent.width; height: 34
                    color: index % 2 ? Qt.rgba(1, 1, 1, 0.025) : "transparent"
                    Text { x: 8; anchors.verticalCenter: parent.verticalCenter; text: modelData.op; color: theme.amber; font.family: theme.mono; font.pixelSize: 15; font.bold: true }
                    Text { x: 80; anchors.verticalCenter: parent.verticalCenter; text: modelData.name; color: theme.text; font.family: theme.mono; font.pixelSize: 15 }
                    Text {
                        anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
                        text: modelData.value + "  (0x" + modelData.value.toString(16).toUpperCase() + ")"
                        color: theme.textBright; font.family: theme.mono; font.pixelSize: 15
                    }
                }
            }
        }
    }

    Panel {
        x: 1172; y: 0; width: 700; height: 920
        title: "SYSTEM LOG"; code: "08-E"
        accent: theme.green
        Rectangle {
            anchors.fill: parent
            color: "#020604"
            border.color: theme.greenDim; border.width: 1
            Column {
                anchors.fill: parent; anchors.margins: 10
                spacing: 4
                clip: true
                Repeater {
                    model: radar.logLines
                    Text {
                        width: parent.width
                        text: modelData
                        wrapMode: Text.WrapAnywhere
                        maximumLineCount: 3
                        color: modelData.indexOf(" E ") >= 0 ? theme.red : (modelData.indexOf(" W ") >= 0 ? theme.amber : theme.green)
                        font.family: theme.mono; font.pixelSize: 13
                    }
                }
            }
            Rectangle {
                anchors.bottom: parent.bottom; anchors.left: parent.left; anchors.margins: 10
                width: 10; height: 16; color: theme.green
                SequentialAnimation on opacity {
                    loops: Animation.Infinite
                    NumberAnimation { to: 0; duration: 500 }
                    NumberAnimation { to: 1; duration: 500 }
                }
            }
        }
    }
}
