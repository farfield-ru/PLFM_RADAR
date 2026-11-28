// Scrolling strip chart panel (newest sample at the right edge).
import QtQuick

Panel {
    id: strip
    property var values: []
    property int capacity: 256
    property color traceColor: theme.cyan
    property bool stepped: false
    property bool filled: false
    property var refLines: []          // [{pos, color, label}]
    property string readout: ""
    property var yTicksIn: []

    Chart {
        id: ch
        anchors.fill: parent
        bottomPad: 20
        yTicks: strip.yTicksIn
        xTicks: ch.ticks(8, -strip.capacity, 0, 0, "")
        Repeater {
            model: strip.refLines
            Item {
                required property var modelData
                width: ch.plot.width; height: ch.plot.height
                Rectangle {
                    y: ch.plot.height - parent.modelData.pos * ch.plot.height
                    width: parent.width; height: 1.5
                    color: parent.modelData.color; opacity: 0.8
                }
                Text {
                    x: parent.width - width - 6
                    y: ch.plot.height - parent.modelData.pos * ch.plot.height - height - 1
                    text: parent.modelData.label; color: parent.modelData.color
                    font.family: theme.mono; font.pixelSize: 10
                }
            }
        }
        LineTrace {
            anchors.fill: parent
            values: strip.values
            capacity: strip.capacity
            color: strip.traceColor
            stepped: strip.stepped
            filled: strip.filled
            lineWidth: 1.6
        }
    }
    tools: [
        Text {
            anchors.verticalCenter: parent ? parent.verticalCenter : undefined
            text: strip.readout
            color: strip.traceColor; font.family: theme.mono; font.pixelSize: 13; font.bold: true
        }
    ]
}
