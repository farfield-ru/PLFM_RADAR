// 01 Overview: PPI, range-Doppler, A-scope, targets and key figures at a glance.
import QtQuick
import QtQuick.Layouts

Item {
    id: root
    property var shell

    RowLayout {
        anchors.fill: parent
        spacing: 12

        Panel {
            Layout.fillHeight: true
            Layout.preferredWidth: Math.min(parent.height, parent.width * 0.5)
            title: "SURVEILLANCE // PPI"; code: "01-A"
            accent: theme.green
            source: radar.scanMode === "rotate" ? "beam azimuth: assumed rotation" : "beam azimuth: site heading"
            PPIScope { anchors.fill: parent }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 12

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                StatTile { Layout.fillWidth: true; big: false; label: "STATE"; value: radar.running ? radar.mode : "IDLE"; level: radar.running ? "ok" : "idle" }
                StatTile { Layout.fillWidth: true; big: false; label: "FRAME RATE"; value: radar.fps.toFixed(1); unit: "fps"; level: radar.running && radar.fps === 0 ? "warn" : "ok" }
                StatTile { Layout.fillWidth: true; big: false; label: "DETECTIONS"; value: radar.detections; level: radar.detections > 0 ? "warn" : "ok" }
                StatTile { Layout.fillWidth: true; big: false; label: "TARGETS"; value: tracks.count }
                StatTile { Layout.fillWidth: true; big: false; label: "AGC " + agc.source; value: (agc.now.gain > 0 ? "+" : "") + agc.now.gain; unit: "pk " + agc.now.peak; level: agc.source === "NONE" ? "idle" : (agc.now.sat > 0 ? "bad" : "ok") }
            }
            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredHeight: 3
                title: "RANGE-DOPPLER MAP"; code: "01-B"
                source: radar.sourceLabel
                RangeDopplerView { anchors.fill: parent; interactive: true }
            }
            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: root.height * 0.22
                title: "A-SCOPE // RANGE PROFILE"; code: "01-C"
                RangeProfileView { anchors.fill: parent; bottomPad: 22; xTitle: ""; showHold: false }
            }
            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: root.height * 0.24
                title: "TARGETS"; code: "01-D"
                accent: theme.amber
                TrackTable { anchors.fill: parent }
            }
        }
    }
}
