// 02 PPI scope with scope controls, selected-target detail and contact list.
import QtQuick
import QtQuick.Layouts

Item {
    id: root
    property var shell
    readonly property var s: tracks.selected

    RowLayout {
        anchors.fill: parent
        spacing: 12

        Panel {
            Layout.fillWidth: true
            Layout.fillHeight: true
            title: "PLAN POSITION INDICATOR"; code: "02-A"
            accent: theme.green
            source: radar.scanMode === "rotate"
                    ? "azimuth not in USB stream · assumed " + prefs.ppiPeriod.toFixed(1) + " s/rev from site heading"
                    : "fixed beam at site heading " + radar.site.heading.toFixed(1) + "° · beamwidth " + radar.beamwidth.toFixed(1) + "°"
            tools: [
                ASegment {
                    current: prefs.ppiZoom
                    accent: theme.green
                    options: [{ value: 1, label: "×1" }, { value: 2, label: "×2" }, { value: 4, label: "×4" }, { value: 8, label: "×8" }]
                    onActivated: function(v) { prefs.ppiZoom = v; }
                },
                AButton { compact: true; checkable: true; checked: prefs.ppiTrails; text: "TRAILS"; accent: theme.green; onToggled: prefs.ppiTrails = checked },
                AButton { compact: true; checkable: true; checked: prefs.ppiLabels; text: "LABELS"; accent: theme.green; onToggled: prefs.ppiLabels = checked }
            ]
            PPIScope { anchors.fill: parent }
        }

        ColumnLayout {
            Layout.preferredWidth: 440
            Layout.maximumWidth: 480
            Layout.fillHeight: true
            spacing: 12

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 214
                title: "SELECTED TARGET"; code: "02-B"
                accent: theme.amber
                GridLayout {
                    anchors.fill: parent
                    columns: 3; rowSpacing: 8; columnSpacing: 8
                    StatTile { Layout.fillWidth: true; big: false; label: "ID"; value: root.s.label !== undefined ? root.s.label : "--"; level: root.s.label !== undefined ? "warn" : "idle" }
                    StatTile { Layout.fillWidth: true; big: false; label: "RANGE"; value: root.s.range !== undefined ? root.s.range.toFixed(0) : "--"; unit: "m" }
                    StatTile { Layout.fillWidth: true; big: false; label: "BEARING"; value: root.s.azimuth !== undefined ? root.s.azimuth.toFixed(1) : "--"; unit: "°" }
                    StatTile { Layout.fillWidth: true; big: false; label: "RADIAL VEL"; value: root.s.velocity !== undefined ? root.s.velocity.toFixed(1) : "--"; unit: "m/s" }
                    StatTile { Layout.fillWidth: true; big: false; label: "SNR"; value: root.s.snr !== undefined ? root.s.snr.toFixed(1) : "--"; unit: "dB" }
                    StatTile { Layout.fillWidth: true; big: false; label: "CLASS"; value: root.s.cls !== undefined ? root.s.cls.toUpperCase() : "--" }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 216
                title: "SCOPE"; code: "02-C"
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    FieldRow {
                        label: "Beam azimuth"
                        labelWidth: 130
                        ASegment {
                            current: prefs.ppiScan
                            options: [
                                { value: "auto", label: "AUTO", tip: "Rotate in SIM, fixed boresight otherwise" },
                                { value: "fixed", label: "FIXED", tip: "Beam fixed at the site heading" },
                                { value: "rotate", label: "ROTATE", tip: "Assume a constant mechanical rotation rate" }
                            ]
                            onActivated: function(v) { prefs.ppiScan = v; }
                        }
                    }
                    FieldRow {
                        label: "Rotation period"
                        labelWidth: 130
                        enabled: radar.scanMode === "rotate"
                        ASlider { Layout.fillWidth: true; from: 1; to: 30; stepSize: 0.5; value: prefs.ppiPeriod; onMoved: prefs.ppiPeriod = value }
                        Text { text: prefs.ppiPeriod.toFixed(1) + " s"; color: theme.textBright; font.family: theme.mono; font.pixelSize: 12; Layout.preferredWidth: 52 }
                    }
                    FieldRow {
                        label: "Persistence"
                        labelWidth: 130
                        ASlider { Layout.fillWidth: true; from: 0.2; to: 20; stepSize: 0.2; value: prefs.ppiPersistence; onMoved: prefs.ppiPersistence = value }
                        Text { text: prefs.ppiPersistence.toFixed(1) + " s"; color: theme.textBright; font.family: theme.mono; font.pixelSize: 12; Layout.preferredWidth: 52 }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        AButton { compact: true; text: "CLEAR VIDEO"; onClicked: video.clearPpi() }
                        AButton { compact: true; text: "ADD SIM TARGET"; enabled: radar.mode === "SIM"; tip: "SIM mode: inject a random target"; onClicked: radar.addSimTarget() }
                        Item { Layout.fillWidth: true }
                    }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                title: "CONTACTS"; code: "02-D"
                accent: theme.amber
                tools: [ Text { text: tracks.count + " ACTIVE"; color: theme.textDim; font.family: theme.mono; font.pixelSize: 11; anchors.verticalCenter: parent ? parent.verticalCenter : undefined } ]
                TrackTable { anchors.fill: parent; compact: true }
            }

            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 150
                title: "CLASSIFICATION"; code: "02-E"
                visible: radar.mode === "SIM"
                Column {
                    anchors.fill: parent
                    spacing: 5
                    Repeater {
                        model: tracks.classCounts
                        Item {
                            required property var modelData
                            width: parent.width; height: 20
                            Text { width: 100; height: 20; verticalAlignment: Text.AlignVCenter; text: parent.modelData.name.toUpperCase(); color: theme.text; font.family: theme.mono; font.pixelSize: 12 }
                            Rectangle { x: 104; y: 4; height: 12; width: parent.width - 150; color: Qt.rgba(1, 1, 1, 0.03); border.color: theme.grid }
                            Rectangle {
                                x: 104; y: 4; height: 12
                                width: (parent.width - 150) * parent.modelData.count / Math.max(1, tracks.count)
                                Behavior on width { NumberAnimation { duration: 300 } }
                                color: theme.cyan
                            }
                            Text { x: parent.width - 36; height: 20; verticalAlignment: Text.AlignVCenter; text: parent.modelData.count; color: theme.textBright; font.family: theme.mono; font.pixelSize: 13; font.bold: true }
                        }
                    }
                }
            }
        }
    }
}
