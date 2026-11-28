// A-scope: range profile with decaying max-hold (vector traces).
import QtQuick

Chart {
    id: chart
    property bool showHold: true
    yTitle: "REL dB"
    xTitle: "RANGE (m)"
    yTicks: ticks(4, 0, 1, 2, "")
    xTicks: ticks(4, 0, radar.maxRange, 0, "")

    LineTrace {
        anchors.fill: parent
        visible: chart.showHold
        values: radar.rangeHold
        color: theme.amber
        lineWidth: 1.2
        glow: false
        stepped: true
    }
    LineTrace {
        anchors.fill: parent
        values: radar.rangeProfile
        color: theme.cyan
        lineWidth: 2
        filled: true
        stepped: true
    }
    Row {
        x: 8; y: 6; spacing: 16
        Row { spacing: 6; Rectangle { width: 14; height: 3; color: theme.cyan; anchors.verticalCenter: parent.verticalCenter }
              Text { text: "LIVE"; color: theme.text; font.family: theme.mono; font.pixelSize: 11 } }
        Row { visible: chart.showHold; spacing: 6; Rectangle { width: 14; height: 3; color: theme.amber; anchors.verticalCenter: parent.verticalCenter }
              Text { text: "MAX HOLD"; color: theme.text; font.family: theme.mono; font.pixelSize: 11 } }
    }
}
