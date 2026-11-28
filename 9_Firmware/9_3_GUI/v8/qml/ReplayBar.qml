// Replay transport: play/pause, step, seek, speed, loop.
import QtQuick
import QtQuick.Layouts

Rectangle {
    id: bar
    implicitHeight: 44
    color: Qt.rgba(0.05, 0.08, 0.10, 0.97)
    Rectangle { width: parent.width; height: 1; color: theme.amberDim }
    readonly property bool live: radar.running && radar.mode === "REPLAY"
    readonly property var speeds: [50, 100, 200, 500, 1000]

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 12; anchors.rightMargin: 12
        spacing: 8
        Text { text: qsTr("REPLAY"); color: theme.amber; font.family: theme.mono; font.pixelSize: 12; font.bold: true; font.letterSpacing: 2 }
        AButton { compact: true; enabled: bar.live; text: "|◂"; tip: qsTr("First frame"); onClicked: radar.replaySeek(0) }
        AButton { compact: true; enabled: bar.live; text: "◂"; tip: qsTr("Previous frame  [Left]"); onClicked: radar.replayStep(-1) }
        AButton {
            compact: true; enabled: bar.live; accent: theme.amber; primary: true
            implicitWidth: 64
            text: radar.replayPlaying ? "II" : "▶"
            tip: (radar.replayPlaying ? qsTr("Pause") : qsTr("Play")) + "  [Space]"
            onClicked: radar.replayToggle()
        }
        AButton { compact: true; enabled: bar.live; text: "▸"; tip: qsTr("Next frame  [Right]"); onClicked: radar.replayStep(1) }
        ASlider {
            id: seek
            Layout.fillWidth: true
            enabled: bar.live && radar.replayTotal > 1
            accent: theme.amber
            from: 0; to: Math.max(1, radar.replayTotal - 1); stepSize: 1
            value: radar.replayIndex
            onMoved: radar.replaySeek(Math.round(value))
        }
        Text {
            Layout.preferredWidth: 110
            horizontalAlignment: Text.AlignRight
            text: bar.live ? (radar.replayIndex + 1) + " / " + radar.replayTotal : "-- / --"
            color: theme.textBright; font.family: theme.mono; font.pixelSize: 12
        }
        Text { text: qsTr("FRAME"); color: theme.textDim; font.family: theme.mono; font.pixelSize: 10 }
        ACombo {
            implicitWidth: 100
            model: bar.speeds.map(function(v) { return qsTr("%1 ms").arg(v); })
            currentIndex: Math.max(0, bar.speeds.indexOf(prefs.replayInterval))
            onActivated: function(i) { radar.replaySetInterval(bar.speeds[i]); }
            tip: qsTr("Frame interval")
        }
        AToggle {
            text: qsTr("LOOP")
            accent: theme.amber
            checked: prefs.replayLoop
            onToggled: radar.replaySetLoop(checked)
        }
    }
}
