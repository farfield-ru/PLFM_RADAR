// Range-Doppler magnitude heatmap (64 x 32 texture, GPU-scaled) + CFAR overlay.
import QtQuick
import QtQuick.Shapes

Item {
    id: root
    property bool smoothTexture: false
    property bool showColorBar: true
    property bool showPeak: true

    Chart {
        id: chart
        anchors.fill: parent
        anchors.rightMargin: root.showColorBar ? 78 : 0
        yTitle: "RANGE (m)"
        xTitle: "DOPPLER BIN   ◂ LONG PRI 0-15 │ SHORT PRI 16-31 ▸"
        yTicks: ticks(4, 0, radar.maxRange, 0, "")
        xTicks: {
            var out = [];
            for (var i = 0; i <= 32; i += 8)
                out.push({ pos: i / 32, label: i.toString() });
            return out;
        }

        Image {
            anchors.fill: parent
            source: "image://live/rd/" + radar.rdRev
            cache: false
            smooth: root.smoothTexture
            fillMode: Image.Stretch
        }
        // sub-frame divider
        Rectangle {
            x: parent.width / 2 - 1; width: 2; height: parent.height
            color: Qt.rgba(1, 0.70, 0.25, 0.55)
        }
        // CFAR / threshold detections (vector "x" markers like the V65 scatter overlay)
        Repeater {
            model: radar.detections
            Shape {
                property real cw: chart.plot.width / radar.dopplerBins
                property real ch: chart.plot.height / radar.rangeBins
                x: (modelData.d + 0.5) * cw - 6
                y: chart.plot.height - (modelData.r + 0.5) * ch - 6
                width: 12; height: 12
                ShapePath {
                    strokeColor: theme.green; strokeWidth: 2; fillColor: "transparent"
                    startX: 1; startY: 1
                    PathLine { x: 11; y: 11 }
                    PathMove { x: 11; y: 1 }
                    PathLine { x: 1; y: 11 }
                }
            }
        }
        // peak-cell reticle
        Item {
            visible: root.showPeak
            property real cw: chart.plot.width / radar.dopplerBins
            property real ch: chart.plot.height / radar.rangeBins
            x: (radar.peakDopplerBin + 0.5) * cw
            y: chart.plot.height - (radar.peakRangeBin + 0.5) * ch
            Behavior on x { NumberAnimation { duration: 160 } }
            Behavior on y { NumberAnimation { duration: 160 } }
            Shape {
                ShapePath {
                    strokeColor: theme.amber; strokeWidth: 1.5; fillColor: "transparent"
                    startX: -18; startY: -10
                    PathLine { x: -18; y: -18 }
                    PathLine { x: -10; y: -18 }
                    PathMove { x: 10; y: -18 }
                    PathLine { x: 18; y: -18 }
                    PathLine { x: 18; y: -10 }
                    PathMove { x: 18; y: 10 }
                    PathLine { x: 18; y: 18 }
                    PathLine { x: 10; y: 18 }
                    PathMove { x: -10; y: 18 }
                    PathLine { x: -18; y: 18 }
                    PathLine { x: -18; y: 10 }
                }
            }
            Text {
                x: 22; y: -24
                text: "PK R" + radar.peakRangeBin + " D" + radar.peakDopplerBin
                color: theme.amber; font.family: theme.mono; font.pixelSize: 11; font.bold: true
            }
        }
    }
    ColorBar {
        visible: root.showColorBar
        anchors.right: parent.right
        y: 0; height: parent.height - 30
        lut: "thermal"
        topLabel: radar.rdHiDb.toFixed(0)
        bottomLabel: radar.rdLoDb.toFixed(0)
    }
}
