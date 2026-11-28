// Vertical colour scale: the LUT itself is a 1 x 256 texture published by Python.
import QtQuick

Item {
    id: root
    property string lut: "thermal"
    property string topLabel: ""
    property string bottomLabel: ""
    property string unit: qsTr("dB")
    width: 70

    Image {
        id: bar
        x: 0; y: 20
        width: 16; height: root.height - 40
        source: "image://live/cbar_" + root.lut + "/0"
        cache: false
        smooth: true
        fillMode: Image.Stretch
    }
    Rectangle {
        anchors.fill: bar
        color: "transparent"
        border.color: theme.gridHi; border.width: 1
    }
    Repeater {
        model: 5
        Rectangle {
            x: 16; width: 6; height: 1
            y: bar.y + index * (bar.height - 1) / 4
            color: theme.steel
        }
    }
    Text {
        x: 26; y: bar.y - 7
        text: root.topLabel
        color: theme.text; font.family: theme.mono; font.pixelSize: 12
    }
    Text {
        x: 26; y: bar.y + bar.height - 8
        text: root.bottomLabel
        color: theme.textDim; font.family: theme.mono; font.pixelSize: 12
    }
    Text {
        x: 0; y: 0
        text: root.unit
        color: theme.steel; font.family: theme.mono; font.pixelSize: 11
    }
}
