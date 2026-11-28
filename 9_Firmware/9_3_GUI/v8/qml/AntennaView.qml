// 08 Antenna: 16 x 32 array-factor model with interactive steering and taper.
import QtQuick
import QtQuick.Layouts

Item {
    id: root
    property var shell
    readonly property var st: beam.stats

    RowLayout {
        anchors.fill: parent
        spacing: 12

        Panel {
            Layout.fillWidth: true
            Layout.fillHeight: true
            title: qsTr("ARRAY PATTERN // POLAR CUTS"); code: "08-A"
            source: qsTr("v8.antenna (model of 5_Simulations/array_pattern_Kaiser25dB_like.py) · engineering reference, not live beam state")
            accent: theme.violet
            tools: [
                AButton { compact: true; checkable: true; checked: beam.scanning; text: qsTr("SCAN"); accent: theme.violet; tip: qsTr("Animate a ±30° steering sweep"); onToggled: beam.scanning = checked },
                AButton { compact: true; text: qsTr("RESET"); onClicked: beam.resetDefaults() }
            ]
            PolarPattern {
                anchors.fill: parent
                anchors.topMargin: 36
                seriesA: beam.patternE
                seriesB: beam.patternH
                steerDeg: beam.steer
                floorDb: root.st.floorDb !== undefined ? root.st.floorDb : -40
            }
            Column {
                x: 4; y: 0; spacing: 4
                Row { spacing: 8; Rectangle { width: 18; height: 3; color: theme.cyan; anchors.verticalCenter: parent.verticalCenter }
                      Text { text: qsTr("E-PLANE (φ=0°) · steered θ₀ = %1°").arg(beam.steer.toFixed(1)); color: theme.text; font.family: theme.mono; font.pixelSize: 12 } }
                Row { spacing: 8; Rectangle { width: 18; height: 3; color: theme.amber; anchors.verticalCenter: parent.verticalCenter }
                      Text { text: qsTr("H-PLANE (φ=90°) · boresight"); color: theme.text; font.family: theme.mono; font.pixelSize: 12 } }
            }
        }

        ColumnLayout {
            Layout.preferredWidth: 620
            Layout.maximumWidth: 680
            Layout.fillHeight: true
            spacing: 12

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: qsTr("GAIN // θ x φ"); code: "08-B"
                accent: theme.violet
                Chart {
                    anchors.fill: parent
                    anchors.rightMargin: 74
                    xTitle: qsTr("THETA (deg)")
                    yTitle: qsTr("PHI (deg)")
                    xTicks: ticks(6, 0, 90, 0, "")
                    yTicks: ticks(6, -90, 90, 0, "")
                    Image {
                        anchors.fill: parent
                        source: "image://live/antenna/" + beam.rev
                        cache: false
                        smooth: true
                    }
                }
                ColorBar {
                    anchors.right: parent.right
                    height: parent.height - 30
                    lut: "spectral"
                    topLabel: "0"
                    bottomLabel: root.st.floorDb !== undefined ? root.st.floorDb.toFixed(0) : ""
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 220
                title: qsTr("BEAM CONTROLS"); code: "08-C"
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    FieldRow {
                        label: qsTr("Steering θ₀")
                        labelWidth: 120
                        ASlider { Layout.fillWidth: true; accent: theme.violet; from: -beam.steerLimit; to: beam.steerLimit; stepSize: 0.5; value: beam.steer; onMoved: { beam.scanning = false; beam.steer = value; } }
                        Text { text: beam.steer.toFixed(1) + "°"; color: theme.textBright; font.family: theme.mono; font.pixelSize: 12; Layout.preferredWidth: 56 }
                    }
                    FieldRow {
                        label: qsTr("Kaiser β (z)")
                        hint: qsTr("default %1").arg(beam.defaultBeta)
                        labelWidth: 120
                        ASlider { Layout.fillWidth: true; accent: theme.violet; from: 0; to: 8; stepSize: 0.05; value: beam.beta; onMoved: beam.beta = value }
                        Text { text: beam.beta.toFixed(2); color: theme.textBright; font.family: theme.mono; font.pixelSize: 12; Layout.preferredWidth: 56 }
                    }
                    Item {   // taper weights bar chart
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Row {
                            anchors.fill: parent
                            spacing: 2
                            Repeater {
                                model: beam.taper
                                Rectangle {
                                    required property real modelData
                                    width: (parent.width - 2 * (beam.taper.length - 1)) / beam.taper.length
                                    height: Math.max(1, modelData * parent.height)
                                    anchors.bottom: parent.bottom
                                    color: theme.violet
                                    opacity: 0.4 + 0.6 * modelData
                                }
                            }
                        }
                        Text { text: qsTr("TAPER (32 elements, z)"); color: theme.textDim; font.family: theme.mono; font.pixelSize: 10 }
                    }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 200
                title: qsTr("BEAM PARAMETERS"); code: "08-D"
                accent: theme.amber
                GridLayout {
                    anchors.fill: parent
                    columns: 3; rowSpacing: 8; columnSpacing: 8
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("HPBW E"); value: (root.st.hpbwE || 0).toFixed(2); unit: "°" }
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("HPBW H"); value: (root.st.hpbwH || 0).toFixed(2); unit: "°" }
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("SCAN LOSS"); value: (root.st.scanLossDb || 0).toFixed(2); unit: qsTr("dB"); level: (root.st.scanLossDb || 0) < -3 ? "warn" : "ok" }
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("PSL E"); value: (root.st.pslE || 0).toFixed(1); unit: qsTr("dB") }
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("PSL H"); value: (root.st.pslH || 0).toFixed(1); unit: qsTr("dB") }
                    StatTile { Layout.fillWidth: true; big: false; label: qsTr("ARRAY"); value: (root.st.rows || 0) + "x" + (root.st.cols || 0); unit: qsTr("%1 GHz").arg((root.st.freqGHz || 0).toFixed(1)) }
                }
            }
        }
    }
}
