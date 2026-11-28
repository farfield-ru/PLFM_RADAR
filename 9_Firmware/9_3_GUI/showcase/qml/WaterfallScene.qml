// Scene 04: range/time waterfall + A-scope with max-hold.
import QtQuick

Item {
    id: root
    property bool smoothTexture: false

    Panel {
        x: 0; y: 0; width: 1100; height: 920
        title: "RANGE WATERFALL // RANGE x TIME"; code: "04-A"
        source: radar.sourceTag
        Chart {
            id: wf
            anchors.fill: parent
            anchors.rightMargin: 78
            yTitle: "FRAMES AGO"
            xTitle: "RANGE (m)"
            xTicks: ticks(4, 0, radar.maxRange, 0, "")
            yTicks: ticks(4, 64, 0, 0, "")
            Image {
                anchors.fill: parent
                source: "image://live/wf/" + radar.wfRev
                cache: false
                smooth: root.smoothTexture
            }
            // newest-row marker
            Rectangle { width: parent.width; height: 2; color: theme.amber; opacity: 0.8 }
            Text { x: 6; y: 6; text: "▼ NOW"; color: theme.amber; font.family: theme.mono; font.pixelSize: 11; font.bold: true }
        }
        ColorBar {
            anchors.right: parent.right
            height: parent.height - 30
            lut: "thermal"
            topLabel: "MAX"
            bottomLabel: "FLOOR"
        }
    }

    Panel {
        x: 1116; y: 0; width: 756; height: 520
        title: "A-SCOPE // LIVE + MAX HOLD"; code: "04-B"
        source: radar.sourceTag
        RangeProfileView { anchors.fill: parent }
    }

    Panel {
        x: 1116; y: 532; width: 756; height: 388
        title: "STREAM"; code: "04-C"
        accent: theme.amber
        Grid {
            anchors.fill: parent
            columns: 3; spacing: 12
            StatTile { width: 234; label: "SOURCE"; value: radar.sourceName; level: "warn" }
            StatTile { width: 234; label: "FRAME RATE"; value: radar.fps.toFixed(1); unit: "fps" }
            StatTile { width: 234; label: "FRAMES"; value: radar.framesTotal }
            StatTile { width: 234; label: "FRAME #"; value: radar.frameNumber }
            StatTile { width: 234; label: "DETECTIONS"; value: radar.detectionCount }
            StatTile { width: 234; label: "DEPTH"; value: "64"; unit: "rows" }
            StatTile { width: 234; label: "MAX RANGE"; value: radar.maxRange.toFixed(0); unit: "m" }
            StatTile { width: 234; label: "BINS"; value: radar.rangeBins + "x" + radar.dopplerBins }
            StatTile { width: 234; label: "UPTIME"; value: radar.uptime.toFixed(0); unit: "s" }
        }
    }
}
