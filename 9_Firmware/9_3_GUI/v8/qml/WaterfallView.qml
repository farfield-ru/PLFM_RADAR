// 04 Range/time waterfall + A-scope with max-hold + stream figures.
import QtQuick
import QtQuick.Layouts

Item {
    id: root
    property var shell

    RowLayout {
        anchors.fill: parent
        spacing: 12

        Panel {
            Layout.fillWidth: true
            Layout.fillHeight: true
            title: qsTr("RANGE WATERFALL // RANGE x TIME"); code: "04-A"
            source: radar.sourceLabel
            tools: [
                ACombo {
                    implicitWidth: 130; implicitHeight: 26
                    model: radar.colormapLabels
                    currentIndex: Math.max(0, video.colormaps.indexOf(prefs.wfColormap))
                    onActivated: function(i) { prefs.wfColormap = video.colormaps[i]; }
                },
                AButton { compact: true; checkable: true; checked: video.waterfallPaused; text: qsTr("PAUSE"); accent: theme.amber; onToggled: video.waterfallPaused = checked }
            ]
            Chart {
                anchors.fill: parent
                anchors.rightMargin: 74
                yTitle: qsTr("FRAMES AGO")
                xTitle: qsTr("RANGE (m)")
                xTicks: ticks(4, 0, radar.maxRange, 0, "")
                yTicks: ticks(4, video.waterfallDepth, 0, 0, "")
                Image {
                    anchors.fill: parent
                    source: "image://live/wf/" + video.wfRev
                    cache: false
                    smooth: false
                }
                Rectangle { width: parent.width; height: 2; color: theme.amber; opacity: 0.8 }
                Text { x: 6; y: 6; text: video.waterfallPaused ? qsTr("II PAUSED") : qsTr("▼ NOW"); color: theme.amber; font.family: theme.mono; font.pixelSize: 11; font.bold: true }
            }
            ColorBar {
                anchors.right: parent.right
                height: parent.height - 30
                lut: prefs.wfColormap
                topLabel: qsTr("MAX")
                bottomLabel: "−" + prefs.rdSpanDb.toFixed(0)
            }
        }

        ColumnLayout {
            Layout.preferredWidth: 620
            Layout.maximumWidth: 700
            Layout.fillHeight: true
            spacing: 12

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: qsTr("A-SCOPE // LIVE + MAX HOLD"); code: "04-B"
                source: qsTr("double-click: reset hold")
                tools: [
                    AButton { id: holdBtn; compact: true; checkable: true; checked: true; text: qsTr("HOLD"); accent: theme.amber },
                    AButton { compact: true; text: qsTr("RESET"); onClicked: video.resetHold() }
                ]
                RangeProfileView { anchors.fill: parent; showHold: holdBtn.checked }
            }

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 270
                title: qsTr("STREAM"); code: "04-C"
                accent: theme.amber
                GridLayout {
                    anchors.fill: parent
                    columns: 3; rowSpacing: 8; columnSpacing: 8
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("SOURCE"); value: radar.running ? radar.modeLabel(radar.mode) : qsTr("IDLE"); level: radar.running ? "ok" : "idle" }
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("FRAME RATE"); value: radar.fps.toFixed(1); unit: qsTr("fps") }
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("FRAMES"); value: radar.frames }
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("FRAME #"); value: video.frameNumber }
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("DETECTIONS"); value: video.detectionCount }
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("ERRORS"); value: radar.errors; level: radar.errors > 0 ? "bad" : "ok" }
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("RANGE BIN"); value: radar.rangePerBin.toFixed(2); unit: qsTr("m") }
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("MAX RANGE"); value: radar.maxRange.toFixed(0); unit: qsTr("m") }
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("UPTIME"); value: Math.floor(radar.uptime / 60) + ":" + ("0" + Math.floor(radar.uptime % 60)).slice(-2) }
                }
            }
        }
    }
}
