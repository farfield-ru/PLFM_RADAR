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
            title: "RANGE WATERFALL // RANGE x TIME"; code: "04-A"
            source: radar.sourceLabel
            tools: [
                ACombo {
                    implicitWidth: 130; implicitHeight: 26
                    model: video.colormaps
                    currentIndex: Math.max(0, video.colormaps.indexOf(prefs.wfColormap))
                    onActivated: function(i) { prefs.wfColormap = video.colormaps[i]; }
                },
                AButton { compact: true; checkable: true; checked: video.waterfallPaused; text: "PAUSE"; accent: theme.amber; onToggled: video.waterfallPaused = checked }
            ]
            Chart {
                anchors.fill: parent
                anchors.rightMargin: 74
                yTitle: "FRAMES AGO"
                xTitle: "RANGE (m)"
                xTicks: ticks(4, 0, radar.maxRange, 0, "")
                yTicks: ticks(4, video.waterfallDepth, 0, 0, "")
                Image {
                    anchors.fill: parent
                    source: "image://live/wf/" + video.wfRev
                    cache: false
                    smooth: false
                }
                Rectangle { width: parent.width; height: 2; color: theme.amber; opacity: 0.8 }
                Text { x: 6; y: 6; text: video.waterfallPaused ? "II PAUSED" : "▼ NOW"; color: theme.amber; font.family: theme.mono; font.pixelSize: 11; font.bold: true }
            }
            ColorBar {
                anchors.right: parent.right
                height: parent.height - 30
                lut: prefs.wfColormap
                topLabel: "MAX"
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
                title: "A-SCOPE // LIVE + MAX HOLD"; code: "04-B"
                source: "double-click: reset hold"
                tools: [
                    AButton { id: holdBtn; compact: true; checkable: true; checked: true; text: "HOLD"; accent: theme.amber },
                    AButton { compact: true; text: "RESET"; onClicked: video.resetHold() }
                ]
                RangeProfileView { anchors.fill: parent; showHold: holdBtn.checked }
            }

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 270
                title: "STREAM"; code: "04-C"
                accent: theme.amber
                GridLayout {
                    anchors.fill: parent
                    columns: 3; rowSpacing: 8; columnSpacing: 8
                    StatTile { Layout.fillWidth: true; big: false; label: "SOURCE"; value: radar.running ? radar.mode : "IDLE"; level: radar.running ? "ok" : "idle" }
                    StatTile { Layout.fillWidth: true; big: false; label: "FRAME RATE"; value: radar.fps.toFixed(1); unit: "fps" }
                    StatTile { Layout.fillWidth: true; big: false; label: "FRAMES"; value: radar.frames }
                    StatTile { Layout.fillWidth: true; big: false; label: "FRAME #"; value: video.frameNumber }
                    StatTile { Layout.fillWidth: true; big: false; label: "DETECTIONS"; value: video.detectionCount }
                    StatTile { Layout.fillWidth: true; big: false; label: "ERRORS"; value: radar.errors; level: radar.errors > 0 ? "bad" : "ok" }
                    StatTile { Layout.fillWidth: true; big: false; label: "RANGE BIN"; value: radar.rangePerBin.toFixed(2); unit: "m" }
                    StatTile { Layout.fillWidth: true; big: false; label: "MAX RANGE"; value: radar.maxRange.toFixed(0); unit: "m" }
                    StatTile { Layout.fillWidth: true; big: false; label: "UPTIME"; value: Math.floor(radar.uptime / 60) + ":" + ("0" + Math.floor(radar.uptime % 60)).slice(-2) }
                }
            }
        }
    }
}
