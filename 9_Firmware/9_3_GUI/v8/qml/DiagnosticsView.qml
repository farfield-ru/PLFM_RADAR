// 09 Diagnostics: self-test, FPGA status readback, links, statistics, dependencies, log.
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Item {
    id: root
    property var shell
    property var gpsDevices: []

    RowLayout {
        anchors.fill: parent
        spacing: 12

        ColumnLayout {
            Layout.preferredWidth: 560
            Layout.maximumWidth: 600
            Layout.fillHeight: true
            spacing: 12

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 232
                title: qsTr("BOARD SELF-TEST (0x30)"); code: "09-A"
                hazard: !radar.hasStatus
                tools: [
                    AButton { compact: true; text: qsTr("RUN"); accent: theme.amber; enabled: radar.running && (radar.mode === "LIVE" || radar.mode === "MOCK"); onClicked: radar.sendAction("selfTest") },
                    AButton { compact: true; text: qsTr("READ"); enabled: radar.running && (radar.mode === "LIVE" || radar.mode === "MOCK"); onClicked: radar.sendAction("selfTestRead") }
                ]
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 6
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 5; columnSpacing: 6
                        Repeater {
                            model: radar.selfTests
                            StatTile {
                                required property var modelData
                                Layout.fillWidth: true
                                big: false
                                label: modelData.name
                                value: modelData.state
                                level: modelData.level
                            }
                        }
                    }
                    Text {
                        Layout.fillWidth: true
                        text: radar.hasStatus ? qsTr("flags 0b%1 · detail %2").arg(radar.selfTestDetail.flags).arg(radar.selfTestDetail.detail) + (radar.selfTestDetail.busy ? " · " + qsTr("BUSY") : "")
                                              : qsTr("Self-test results arrive in FPGA status packets (LIVE hardware only).")
                        color: theme.textDim; font.family: theme.mono; font.pixelSize: 11
                        wrapMode: Text.Wrap
                    }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2; columnSpacing: 16; rowSpacing: 2
                        Repeater {
                            model: radar.statusFields
                            Row {
                                required property var modelData
                                Text { width: 140; text: parent.modelData.k; color: theme.textDim; font.family: theme.mono; font.pixelSize: 11 }
                                Text { text: parent.modelData.v; color: theme.textBright; font.family: theme.mono; font.pixelSize: 11 }
                            }
                        }
                    }
                    Item { Layout.fillHeight: true }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 190
                title: qsTr("LINKS"); code: "09-B"
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    RowLayout {
                        Layout.fillWidth: true
                        StatTile {
                            Layout.fillWidth: true; big: false; label: qsTr("RADAR DATA")
                            value: radar.running ? radar.modeLabel(radar.mode) + (radar.mode === "LIVE" || radar.mode === "MOCK" ? " · " + prefs.iface : "") : qsTr("DISCONNECTED")
                            level: radar.running ? (radar.mode === "LIVE" ? "ok" : "warn") : "idle"
                        }
                        StatTile {
                            Layout.fillWidth: true; big: false; label: qsTr("STATUS PACKETS")
                            value: radar.hasStatus ? qsTr("%1 · %2 s ago").arg(radar.statusPackets).arg(radar.statusAge.toFixed(1)) : qsTr("NONE")
                            level: radar.hasStatus ? (radar.statusAge < 5 ? "ok" : "warn") : "idle"
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        Text { text: qsTr("STM32 GPS"); color: theme.text; font.family: theme.mono; font.pixelSize: 12; Layout.preferredWidth: 90 }
                        ACombo {
                            id: gpsCombo
                            Layout.fillWidth: true
                            enabled: !radar.gpsConnected
                            model: root.gpsDevices.length ? root.gpsDevices : [qsTr("(no devices — refresh)")]
                        }
                        AButton { compact: true; text: qsTr("REFRESH"); enabled: !radar.gpsConnected; onClicked: root.gpsDevices = radar.refreshGpsDevices() }
                        AButton {
                            compact: true
                            text: radar.gpsConnected ? qsTr("DISCONNECT") : qsTr("CONNECT")
                            accent: radar.gpsConnected ? theme.red : theme.green
                            enabled: radar.gpsConnected || root.gpsDevices.length > 0
                            onClicked: radar.gpsConnected ? radar.disconnectGps() : radar.connectGps(gpsCombo.currentIndex)
                        }
                    }
                    Text {
                        Layout.fillWidth: true
                        text: radar.gpsConnected ? qsTr("%1 · %2 fixes · pitch %3°").arg(radar.gpsDevice).arg(radar.gpsCount).arg(radar.site.pitch.toFixed(1))
                                                 : qsTr("GPS sets the site position, heading and pitch correction while connected.")
                        color: radar.gpsConnected ? theme.green : theme.textDim
                        font.family: theme.mono; font.pixelSize: 11
                        elide: Text.ElideRight
                    }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 150
                title: qsTr("SESSION"); code: "09-C"
                accent: theme.amber
                GridLayout {
                    anchors.fill: parent
                    columns: 3; rowSpacing: 8; columnSpacing: 8
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("FRAMES"); value: radar.frames }
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("FRAME RATE"); value: radar.fps.toFixed(1); unit: qsTr("fps") }
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("ERRORS"); value: radar.errors; level: radar.errors > 0 ? "bad" : "ok" }
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("COMMANDS"); value: radar.commandsSent }
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("TARGETS"); value: tracks.count }
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("UPTIME"); value: Math.floor(radar.uptime / 60) + ":" + ("0" + Math.floor(radar.uptime % 60)).slice(-2) }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: qsTr("OPTIONAL DEPENDENCIES"); code: "09-D"
                Column {
                    anchors.fill: parent
                    spacing: 4
                    Repeater {
                        model: radar.dependencies
                        Row {
                            required property var modelData
                            spacing: 10
                            Rectangle { width: 8; height: 8; radius: 4; anchors.verticalCenter: parent.verticalCenter; color: parent.modelData.ok ? theme.green : theme.steel }
                            Text { width: 120; text: parent.modelData.name; color: theme.textBright; font.family: theme.mono; font.pixelSize: 12 }
                            Text { width: 90; text: parent.modelData.ok ? qsTr("AVAILABLE") : qsTr("MISSING"); color: parent.modelData.ok ? theme.green : theme.amber; font.family: theme.mono; font.pixelSize: 11; font.bold: true }
                            Text { text: parent.modelData.use; color: theme.textDim; font.family: theme.mono; font.pixelSize: 11 }
                        }
                    }
                }
            }
        }

        Panel {
            Layout.fillWidth: true
            Layout.fillHeight: true
            title: qsTr("SYSTEM LOG"); code: "09-E"
            accent: theme.green
            tools: [
                ASegment {
                    current: logModel.minLevel
                    accent: theme.green
                    options: [{ value: 10, label: qsTr("DEBUG") }, { value: 20, label: qsTr("INFO") }, { value: 30, label: qsTr("WARN") }, { value: 40, label: qsTr("ERROR") }]
                    onActivated: function(v) { logModel.minLevel = v; }
                },
                AField { implicitWidth: 110; implicitHeight: 26; placeholderText: qsTr("filter…"); onTextChanged: logModel.textFilter = text },
                AButton { compact: true; checkable: true; checked: true; text: qsTr("FOLLOW"); id: followBtn; accent: theme.green },
                AButton {
                    compact: true; text: qsTr("SAVE…")
                    onClicked: root.shell.pickFile(qsTr("Save log"), [qsTr("Text files (*.txt *.log)"), qsTr("All files (*)")], true, function(p) { radar.saveLog(p); })
                },
                AButton { compact: true; text: qsTr("CLEAR"); onClicked: logModel.clear() }
            ]
            Rectangle {
                anchors.fill: parent
                color: "#020604"
                border.color: theme.greenDim; border.width: 1
                ListView {
                    id: logView
                    anchors.fill: parent
                    anchors.margins: 8
                    clip: true
                    model: logModel
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    onCountChanged: if (followBtn.checked) Qt.callLater(positionViewAtEnd)
                    delegate: Text {
                        required property string time
                        required property string level
                        required property int levelNo
                        required property string source
                        required property string message
                        width: ListView.view.width - 12
                        text: time + "  " + level.padEnd(8, " ") + source + ": " + message
                        wrapMode: Text.WrapAnywhere
                        color: levelNo >= 40 ? theme.red : (levelNo >= 30 ? theme.amber : (levelNo < 20 ? theme.textDim : theme.green))
                        font.family: theme.mono; font.pixelSize: 12
                    }
                }
                Text {
                    visible: logView.count === 0
                    anchors.centerIn: parent
                    text: qsTr("NO MATCHING RECORDS")
                    color: theme.textDim; font.family: theme.mono; font.pixelSize: 13
                }
            }
        }
    }
}
