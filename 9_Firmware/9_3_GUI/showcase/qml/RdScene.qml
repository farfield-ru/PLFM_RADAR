// Scene 03: range-Doppler map with CFAR overlay, Doppler cut and peak readouts.
import QtQuick

Item {
    id: root
    property bool smoothTexture: false

    Panel {
        x: 0; y: 0; width: 1220; height: 920
        title: "RANGE-DOPPLER MAGNITUDE // CFAR OVERLAY"; code: "03-A"
        source: radar.sourceTag
        RangeDopplerView { anchors.fill: parent; smoothTexture: root.smoothTexture }
    }

    Panel {
        x: 1236; y: 0; width: 636; height: 440
        title: "DOPPLER SPECTRUM @ PEAK RANGE"; code: "03-B"
        source: radar.sourceTag
        Chart {
            id: dop
            anchors.fill: parent
            yTitle: "REL"
            xTitle: "DOPPLER BIN"
            leftPad: 44
            yTicks: ticks(4, 0, 1, 2, "")
            xTicks: [{ pos: 0, label: "0" }, { pos: 0.25, label: "8" }, { pos: 0.5, label: "16" }, { pos: 0.75, label: "24" }, { pos: 1, label: "32" }]
            Row {
                anchors.fill: parent
                Repeater {
                    model: radar.dopplerBins
                    Item {
                        readonly property real level: radar.dopplerSpectrum.length > index ? radar.dopplerSpectrum[index] : 0
                        width: dop.plot.width / radar.dopplerBins
                        height: dop.plot.height
                        Rectangle {
                            anchors.bottom: parent.bottom
                            x: 1; width: parent.width - 2
                            height: parent.level * parent.height
                            Behavior on height { NumberAnimation { duration: 120 } }
                            gradient: Gradient {
                                GradientStop { position: 0; color: index === radar.peakDopplerBin ? theme.amber : theme.cyan }
                                GradientStop { position: 1; color: index < 16 ? theme.cyanDim : "#0d4a5a" }
                            }
                        }
                    }
                }
            }
            Rectangle { x: dop.plot.width / 2 - 1; width: 2; height: dop.plot.height; color: Qt.rgba(1, 0.70, 0.25, 0.5) }
            Text { x: 8; y: 6; text: "LONG PRI"; color: theme.textDim; font.family: theme.mono; font.pixelSize: 11 }
            Text { x: dop.plot.width / 2 + 8; y: 6; text: "SHORT PRI"; color: theme.textDim; font.family: theme.mono; font.pixelSize: 11 }
        }
    }

    Panel {
        x: 1236; y: 452; width: 636; height: 468
        title: "CELL STATISTICS"; code: "03-C"
        accent: theme.amber
        Grid {
            anchors.fill: parent
            columns: 2; spacing: 12
            StatTile { width: 297; label: "PEAK RANGE BIN"; value: radar.peakRangeBin; unit: "(" + (radar.peakRangeBin * radar.rangePerBin).toFixed(0) + " m)" }
            StatTile { width: 297; label: "PEAK DOPPLER BIN"; value: radar.peakDopplerBin; unit: radar.peakDopplerBin < 16 ? "LONG" : "SHORT" }
            StatTile { width: 297; label: "DYNAMIC RANGE"; value: (radar.rdHiDb - radar.rdLoDb).toFixed(1); unit: "dB" }
            StatTile { width: 297; label: "PEAK LEVEL"; value: radar.rdHiDb.toFixed(1); unit: "dB" }
            StatTile { width: 297; label: "DETECTIONS"; value: radar.detectionCount; level: radar.detectionCount > 0 ? "warn" : "ok" }
            StatTile { width: 297; label: "FRAME"; value: radar.frameNumber }
            StatTile { width: 297; label: "RANGE BIN"; value: radar.rangePerBin.toFixed(2); unit: "m" }
            StatTile { width: 297; label: "VELOCITY BIN"; value: radar.velPerBin.toFixed(2); unit: "m/s" }
        }
    }
}
