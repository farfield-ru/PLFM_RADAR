// A-scope: range profile with decaying max-hold (vector traces) and hover readout.
import QtQuick

Chart {
    id: chart
    property bool showHold: true
    property real hoverX: -1
    yTitle: qsTr("dB")
    xTitle: qsTr("RANGE (m)")
    yTicks: ticks(4, video.rpLoDb, video.rpHiDb, 0, "")
    xTicks: ticks(4, 0, radar.maxRange, 0, "")

    LineTrace {
        anchors.fill: parent
        visible: chart.showHold
        values: video.rangeHold
        color: theme.amber
        lineWidth: 1.2
        glow: false
        stepped: true
    }
    LineTrace {
        anchors.fill: parent
        values: video.rangeProfile
        color: theme.cyan
        lineWidth: 2
        filled: true
        stepped: true
    }
    Row {
        x: 8; y: 6; spacing: 16
        Row { spacing: 6; Rectangle { width: 14; height: 3; color: theme.cyan; anchors.verticalCenter: parent.verticalCenter }
              Text { text: qsTr("LIVE"); color: theme.text; font.family: theme.mono; font.pixelSize: 11 } }
        Row { visible: chart.showHold; spacing: 6; Rectangle { width: 14; height: 3; color: theme.amber; anchors.verticalCenter: parent.verticalCenter }
              Text { text: qsTr("MAX HOLD"); color: theme.text; font.family: theme.mono; font.pixelSize: 11 } }
    }
    Rectangle {
        visible: chart.hoverX >= 0
        x: chart.hoverX; width: 1; height: chart.plot.height
        color: theme.textBright; opacity: 0.6
    }
    Rectangle {
        visible: chart.hoverX >= 0
        readonly property int bin: Math.max(0, Math.min(radar.rangeBins - 1, Math.floor(chart.hoverX / chart.plot.width * radar.rangeBins)))
        readonly property real lvl: video.rangeProfile.length > bin ? video.rangeProfile[bin] : 0
        x: Math.min(chart.hoverX + 8, chart.plot.width - width - 4); y: 26
        width: hr.implicitWidth + 14; height: hr.implicitHeight + 8
        color: "#0b151bE8"; border.color: theme.cyanDim
        Text {
            id: hr
            x: 7; y: 4
            text: "R" + parent.bin + "  " + qsTr("%1 m").arg((parent.bin * radar.rangePerBin).toFixed(0)) + "  "
                  + qsTr("%1 dB").arg((video.rpLoDb + parent.lvl * (video.rpHiDb - video.rpLoDb)).toFixed(1))
            color: theme.textBright; font.family: theme.mono; font.pixelSize: 11
        }
    }
    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        onPositionChanged: function(ev) { chart.hoverX = ev.x; }
        onExited: chart.hoverX = -1
        onDoubleClicked: video.resetHold()
    }
}
