// Plot frame: grid, axis ticks/labels and titles.  Children go into the plot area.
import QtQuick

Item {
    id: root
    property var yTicks: []      // [{pos: 0..1 (0 = bottom), label: qsTr("…")}]
    property var xTicks: []      // [{pos: 0..1 (0 = left),   label: qsTr("…")}]
    property string xTitle: ""
    property string yTitle: ""
    property int leftPad: 62
    property int bottomPad: 34
    property int rightPad: 10
    property int topPad: 6
    property bool showGrid: true
    default property alias content: plot.data
    property alias plot: plot

    Rectangle {
        x: plot.x - 1; y: plot.y - 1
        width: plot.width + 2; height: plot.height + 2
        color: "transparent"
        border.color: theme.gridHi; border.width: 1
    }

    Item {
        id: plot
        x: root.leftPad + (root.yTitle !== "" ? 18 : 0)
        y: root.topPad
        width: root.width - x - root.rightPad
        height: root.height - root.topPad - root.bottomPad

        Repeater {
            model: root.showGrid ? root.yTicks : []
            Rectangle {
                x: 0; width: plot.width; height: 1
                y: Math.round(plot.height - modelData.pos * plot.height)
                color: theme.grid
            }
        }
        Repeater {
            model: root.showGrid ? root.xTicks : []
            Rectangle {
                y: 0; height: plot.height; width: 1
                x: Math.round(modelData.pos * plot.width)
                color: theme.grid
            }
        }
    }

    Repeater {
        model: root.yTicks
        Text {
            x: plot.x - width - 8
            y: plot.y + plot.height - modelData.pos * plot.height - height / 2
            text: modelData.label
            color: theme.textDim
            font.family: theme.mono; font.pixelSize: 12
        }
    }
    Repeater {
        model: root.xTicks
        Text {
            x: plot.x + modelData.pos * plot.width - width / 2
            y: plot.y + plot.height + 6
            text: modelData.label
            color: theme.textDim
            font.family: theme.mono; font.pixelSize: 12
        }
    }
    Text {
        visible: root.xTitle !== ""
        anchors.horizontalCenter: plot.horizontalCenter
        anchors.bottom: parent.bottom
        text: root.xTitle
        color: theme.steel
        font.family: theme.mono; font.pixelSize: 12; font.letterSpacing: 1.5
    }
    Text {
        visible: root.yTitle !== ""
        text: root.yTitle
        color: theme.steel
        font.family: theme.mono; font.pixelSize: 12; font.letterSpacing: 1.5
        rotation: -90
        transformOrigin: Item.Center
        x: -width / 2 + 8
        y: plot.y + plot.height / 2 - height / 2
    }

    // helper used by callers to build evenly spaced ticks
    function ticks(n, lo, hi, digits, suffix) {
        var out = [];
        for (var i = 0; i <= n; ++i) {
            var v = lo + (hi - lo) * i / n;
            out.push({ pos: i / n, label: v.toFixed(digits) + (suffix || "") });
        }
        return out;
    }
}
