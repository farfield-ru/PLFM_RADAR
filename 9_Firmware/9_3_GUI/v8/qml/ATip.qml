// Themed tooltip.
import QtQuick
import QtQuick.Controls.Basic

ToolTip {
    id: tip
    delay: 600
    timeout: 8000
    font.family: theme.mono
    font.pixelSize: 12
    contentItem: Text {
        text: tip.text
        font: tip.font
        color: theme.textBright
        wrapMode: Text.Wrap
    }
    background: Rectangle {
        color: "#0d1a20"
        border.color: theme.cyanDim
        border.width: 1
    }
}
