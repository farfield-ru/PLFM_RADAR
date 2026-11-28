// 03 Range-Doppler: interactive heatmap, Doppler and range cuts through the pinned cell.
import QtQuick
import QtQuick.Layouts

Item {
    id: root
    property var shell
    readonly property real cutVel: (video.cutDopplerBin - radar.dopplerBins / 2) * radar.velPerBin

    RowLayout {
        anchors.fill: parent
        spacing: 12

        Panel {
            Layout.fillWidth: true
            Layout.fillHeight: true
            title: qsTr("RANGE-DOPPLER MAGNITUDE"); code: "03-A"
            source: radar.sourceLabel + "  ·  " + qsTr("click: pin cell · right-click: unpin")
            tools: [
                AButton { compact: true; checkable: true; checked: prefs.rdShowDetections; text: qsTr("DETECTIONS"); accent: theme.green; tip: qsTr("Show CFAR / threshold detection flags"); onToggled: prefs.rdShowDetections = checked },
                AButton { compact: true; checkable: true; checked: video.frozen; text: qsTr("FREEZE"); accent: theme.amber; tip: qsTr("Hold the current frame for inspection"); onToggled: video.frozen = checked },
                AButton { compact: true; enabled: video.pinned; text: qsTr("UNPIN"); onClicked: video.unpin() }
            ]
            RangeDopplerView { anchors.fill: parent }
        }

        ColumnLayout {
            Layout.preferredWidth: 560
            Layout.maximumWidth: 620
            Layout.fillHeight: true
            spacing: 12

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: qsTr("DOPPLER CUT @ R%1 (%2 m)").arg(video.cutRangeBin).arg((video.cutRangeBin * radar.rangePerBin).toFixed(0))
                code: "03-B"
                Chart {
                    id: dop
                    anchors.fill: parent
                    yTitle: qsTr("dB")
                    xTitle: qsTr("DOPPLER BIN")
                    leftPad: 44
                    yTicks: ticks(4, video.rdLoDb, video.rdHiDb, 0, "")
                    xTicks: [{ pos: 0, label: "0" }, { pos: 0.25, label: "8" }, { pos: 0.5, label: "16" }, { pos: 0.75, label: "24" }, { pos: 1, label: "32" }]
                    Row {
                        anchors.fill: parent
                        Repeater {
                            model: radar.dopplerBins
                            Item {
                                required property int index
                                readonly property real level: video.dopplerCut.length > index ? video.dopplerCut[index] : 0
                                width: dop.plot.width / radar.dopplerBins
                                height: dop.plot.height
                                Rectangle {
                                    anchors.bottom: parent.bottom
                                    x: 1; width: parent.width - 2
                                    height: parent.level * parent.height
                                    gradient: Gradient {
                                        GradientStop { position: 0; color: index === video.cutDopplerBin ? theme.amber : theme.cyan }
                                        GradientStop { position: 1; color: index < 16 ? theme.cyanDim : "#0d4a5a" }
                                    }
                                }
                                MouseArea { anchors.fill: parent; onClicked: video.pin(video.cutRangeBin, parent.index) }
                            }
                        }
                    }
                    Rectangle { x: dop.plot.width / 2 - 1; width: 2; height: dop.plot.height; color: Qt.rgba(1, 0.70, 0.25, 0.5) }
                    Text { x: 8; y: 6; text: qsTr("LONG PRI"); color: theme.textDim; font.family: theme.mono; font.pixelSize: 11 }
                    Text { x: dop.plot.width / 2 + 8; y: 6; text: qsTr("SHORT PRI"); color: theme.textDim; font.family: theme.mono; font.pixelSize: 11 }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: qsTr("RANGE CUT @ D%1 (%2 m/s)").arg(video.cutDopplerBin).arg(root.cutVel.toFixed(1))
                code: "03-C"
                Chart {
                    anchors.fill: parent
                    yTitle: qsTr("dB")
                    xTitle: qsTr("RANGE (m)")
                    leftPad: 44
                    yTicks: ticks(4, video.rdLoDb, video.rdHiDb, 0, "")
                    xTicks: ticks(4, 0, radar.maxRange, 0, "")
                    LineTrace { anchors.fill: parent; values: video.rangeCut; color: theme.violet; filled: true; stepped: true; lineWidth: 1.8 }
                    Rectangle {
                        x: (video.cutRangeBin + 0.5) / radar.rangeBins * parent.width
                        width: 1; height: parent.height; color: theme.amber; opacity: 0.8
                    }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 250
                title: qsTr("CELL & SCALE"); code: "03-D"
                accent: theme.amber
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 4; columnSpacing: 8; rowSpacing: 8
                        StatTile { Layout.fillWidth: true; big: false; label: video.pinned ? qsTr("PINNED") : qsTr("PEAK"); value: "R" + video.cutRangeBin + " D" + video.cutDopplerBin; level: video.pinned ? "warn" : "ok" }
                        StatTile { Layout.fillWidth: true; big: false; label: qsTr("LEVEL"); value: video.cutDb.toFixed(1); unit: qsTr("dB") }
                        StatTile { Layout.fillWidth: true; big: false; label: qsTr("RANGE"); value: (video.cutRangeBin * radar.rangePerBin).toFixed(0); unit: qsTr("m") }
                        StatTile { Layout.fillWidth: true; big: false; label: qsTr("VELOCITY"); value: root.cutVel.toFixed(1); unit: qsTr("m/s") }
                    }
                    FieldRow {
                        label: qsTr("Colour map")
                        labelWidth: 110
                        ACombo {
                            Layout.preferredWidth: 150
                            model: radar.colormapLabels
                            currentIndex: Math.max(0, video.colormaps.indexOf(prefs.rdColormap))
                            onActivated: function(i) { prefs.rdColormap = video.colormaps[i]; }
                        }
                        AToggle { text: qsTr("AUTO FLOOR"); checked: prefs.rdAutoScale; onToggled: prefs.rdAutoScale = checked; tip: qsTr("Noise floor from the 35th percentile (else peak − span)") }
                    }
                    FieldRow {
                        label: qsTr("Display span")
                        labelWidth: 110
                        ASlider { Layout.fillWidth: true; from: 10; to: 90; stepSize: 1; value: prefs.rdSpanDb; onMoved: prefs.rdSpanDb = value }
                        Text { text: qsTr("%1 dB").arg(prefs.rdSpanDb.toFixed(0)); color: theme.textBright; font.family: theme.mono; font.pixelSize: 12; Layout.preferredWidth: 52 }
                    }
                }
            }
        }
    }
}
