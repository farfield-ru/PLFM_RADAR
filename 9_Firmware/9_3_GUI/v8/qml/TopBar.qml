// Header: brand, source selection, START/STOP, recording, alarms, clock.
import QtQuick
import QtQuick.Layouts
import QtQuick.Shapes

Item {
    id: bar
    signal browseReplayFile()
    signal browseReplayFolder()
    signal openDiagnostics()
    implicitHeight: 60

    readonly property string sel: prefs.mode
    readonly property bool running: radar.running

    Shape {
        preferredRendererType: Shape.CurveRenderer
        anchors.fill: parent
        ShapePath {
            strokeColor: theme.line; strokeWidth: 1
            fillColor: Qt.rgba(0.04, 0.07, 0.09, 0.96)
            startX: 0; startY: 0
            PathLine { x: bar.width; y: 0 }
            PathLine { x: bar.width; y: bar.height - 10 }
            PathLine { x: bar.width - 10; y: bar.height }
            PathLine { x: 10; y: bar.height }
            PathLine { x: 0; y: bar.height - 10 }
            PathLine { x: 0; y: 0 }
        }
    }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 16; anchors.rightMargin: 16
        spacing: 14

        // ---- brand ----
        Column {
            Layout.alignment: Qt.AlignVCenter
            spacing: 1
            Row {
                spacing: 9
                Shape {
                    preferredRendererType: Shape.CurveRenderer
                    width: 22; height: 22
                    anchors.verticalCenter: parent.verticalCenter
                    ShapePath {
                        strokeColor: theme.cyan; strokeWidth: 2; fillColor: Qt.rgba(0.22, 0.91, 1, 0.15)
                        startX: 11; startY: 1
                        PathLine { x: 21; y: 21 }
                        PathLine { x: 1; y: 21 }
                        PathLine { x: 11; y: 1 }
                    }
                }
                Text {
                    text: qsTr("AERIS-10")
                    color: theme.textBright; font.family: theme.mono; font.pixelSize: 22; font.bold: true; font.letterSpacing: 4
                }
            }
            Text {
                text: qsTr("RADAR CONSOLE · 10.5 GHz PLFM")
                color: theme.textDim; font.family: theme.mono; font.pixelSize: 10; font.letterSpacing: 2
            }
        }

        Rectangle { width: 1; Layout.fillHeight: true; Layout.topMargin: 10; Layout.bottomMargin: 10; color: theme.grid }

        // ---- source ----
        Column {
            Layout.alignment: Qt.AlignVCenter
            spacing: 3
            Text { text: qsTr("SOURCE"); color: theme.textDim; font.family: theme.mono; font.pixelSize: 9; font.letterSpacing: 2 }
            ASegment {
                enabled: !bar.running
                current: bar.sel
                accent: theme.amber
                options: [
                    { value: "LIVE", label: qsTr("LIVE"), tip: qsTr("Radar hardware over USB (FT2232H / FT601)") },
                    { value: "MOCK", label: qsTr("MOCK"), tip: qsTr("Built-in USB packet generator (no hardware)") },
                    { value: "REPLAY", label: qsTr("REPLAY"), tip: qsTr("Recorded data through the software FPGA") },
                    { value: "SIM", label: qsTr("SIM"), tip: qsTr("Offline demonstration: simulated frames and targets") }
                ]
                onActivated: function(v) { radar.setMode(v); }
            }
        }
        Column {
            visible: bar.sel === "LIVE" || bar.sel === "MOCK"
            Layout.alignment: Qt.AlignVCenter
            spacing: 3
            Text { text: qsTr("USB INTERFACE"); color: theme.textDim; font.family: theme.mono; font.pixelSize: 9; font.letterSpacing: 2 }
            ACombo {
                width: 150
                enabled: !bar.running
                model: radar.interfaces
                currentIndex: Math.max(0, radar.interfaces.indexOf(prefs.iface))
                onActivated: function(i) { prefs.iface = radar.interfaces[i]; }
                tip: qsTr("FT2232H = production board, FT601 = premium board")
            }
        }
        Column {
            visible: bar.sel === "REPLAY"
            Layout.alignment: Qt.AlignVCenter
            Layout.maximumWidth: 360
            spacing: 3
            Text { text: qsTr("REPLAY SOURCE"); color: theme.textDim; font.family: theme.mono; font.pixelSize: 9; font.letterSpacing: 2 }
            Row {
                spacing: 4
                Rectangle {
                    width: 210; height: 26
                    color: Qt.rgba(0, 0, 0, 0.35); border.color: theme.grid
                    Text {
                        anchors.fill: parent; anchors.leftMargin: 6; anchors.rightMargin: 6
                        verticalAlignment: Text.AlignVCenter
                        text: prefs.replayPath !== "" ? prefs.replayPath : qsTr("(default) co-sim real data")
                        elide: Text.ElideLeft
                        color: prefs.replayPath !== "" ? theme.textBright : theme.textDim
                        font.family: theme.mono; font.pixelSize: 11
                    }
                }
                AButton { compact: true; text: qsTr("FILE"); enabled: !bar.running; tip: qsTr("HDF5 recording (.h5) or raw IQ (.npy)"); onClicked: bar.browseReplayFile() }
                AButton { compact: true; text: qsTr("DIR"); enabled: !bar.running; tip: qsTr("Co-sim directory (doppler_map_i/q.npy)"); onClicked: bar.browseReplayFolder() }
            }
        }

        Item { Layout.fillWidth: true }

        // ---- run control ----
        Row {
            Layout.alignment: Qt.AlignVCenter
            spacing: 8
            Rectangle {
                width: 12; height: 12; radius: 6
                anchors.verticalCenter: parent.verticalCenter
                color: bar.running ? theme.green : theme.steel
                SequentialAnimation on opacity {
                    running: bar.running; loops: Animation.Infinite
                    NumberAnimation { to: 0.35; duration: 600 }
                    NumberAnimation { to: 1; duration: 600 }
                }
            }
            Column {
                anchors.verticalCenter: parent.verticalCenter
                Text { text: bar.running ? qsTr("%1 · RUNNING").arg(radar.modeLabel(radar.mode)) : qsTr("IDLE"); color: bar.running ? theme.green : theme.steel; font.family: theme.mono; font.pixelSize: 12; font.bold: true }
                Text { text: bar.running ? qsTr("%1 fps").arg(radar.fps.toFixed(1)) : qsTr("select a source"); color: theme.textDim; font.family: theme.mono; font.pixelSize: 10 }
            }
            AButton {
                width: 118; height: 38
                text: bar.running ? qsTr("■ STOP") : qsTr("▶ START")
                primary: true
                accent: bar.running ? theme.red : theme.green
                tip: (bar.running ? qsTr("Stop the session") : qsTr("Start %1").arg(radar.modeLabel(bar.sel))) + "  [F5]"
                onClicked: radar.toggleRun()
            }
            AButton {
                width: 104; height: 38
                enabled: radar.recordingAvailable && bar.running
                checkable: true
                checked: radar.recording
                accent: theme.red
                text: radar.recording ? "● " + Math.floor(radar.recordElapsed / 60) + ":" + ("0" + Math.floor(radar.recordElapsed % 60)).slice(-2) : qsTr("● REC")
                tip: !radar.recordingAvailable ? qsTr("Recording needs h5py") : (radar.recording ? qsTr("%1 · %2 frames").arg(radar.recordPath).arg(radar.recordFrames) : qsTr("Record frames to HDF5") + "  [Ctrl+R]")
                onClicked: { checked = Qt.binding(function() { return radar.recording; }); radar.toggleRecording(); }
            }
        }

        Rectangle { width: 1; Layout.fillHeight: true; Layout.topMargin: 10; Layout.bottomMargin: 10; color: theme.grid }

        // ---- alarms ----
        Item {
            Layout.alignment: Qt.AlignVCenter
            width: alarmRow.implicitWidth; height: 38
            readonly property int errs: logModel.errorCount
            readonly property int warns: logModel.warningCount
            Row {
                id: alarmRow
                anchors.verticalCenter: parent.verticalCenter
                spacing: 6
                Icon { name: "alert"; color: parent.parent.errs > 0 ? theme.red : parent.parent.warns > 0 ? theme.amber : theme.textDim; anchors.verticalCenter: parent.verticalCenter }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    Text { text: qsTr("%1 ERR").arg(parent.parent.parent.errs); color: parent.parent.parent.errs > 0 ? theme.red : theme.textDim; font.family: theme.mono; font.pixelSize: 11; font.bold: true }
                    Text { text: qsTr("%1 WARN").arg(parent.parent.parent.warns); color: parent.parent.parent.warns > 0 ? theme.amber : theme.textDim; font.family: theme.mono; font.pixelSize: 11 }
                }
            }
            MouseArea { id: alarmMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { logModel.acknowledge(); bar.openDiagnostics(); } }
            ATip { visible: alarmMouse.containsMouse; text: qsTr("Open the log (clears the counters)") }
        }

        // ---- clock ----
        Column {
            Layout.alignment: Qt.AlignVCenter
            Text {
                id: clock
                color: theme.cyan; font.family: theme.mono; font.pixelSize: 17; font.bold: true
                Timer {
                    interval: 250; running: true; repeat: true; triggeredOnStart: true
                    onTriggered: {
                        var d = new Date();
                        clock.text = d.toISOString().substr(11, 8) + "Z";
                        local.text = qsTr("LOCAL %1").arg(d.toTimeString().substr(0, 8));
                    }
                }
            }
            Text { id: local; color: theme.textDim; font.family: theme.mono; font.pixelSize: 10 }
        }
    }
}
