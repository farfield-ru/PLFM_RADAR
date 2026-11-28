// Transient notifications (bottom-right).  Errors stay longer and can be clicked away.
import QtQuick

Item {
    id: root
    width: 460
    height: col.implicitHeight

    function push(level, text) {
        var ttl = level === "error" ? 9000 : (level === "warn" ? 6000 : 3500);
        notes.append({ level: level, text: text, until: Date.now() + ttl });
        while (notes.count > 6)
            notes.remove(0);
    }

    ListModel { id: notes }
    Timer {
        interval: 250; repeat: true; running: notes.count > 0
        onTriggered: {
            var now = Date.now();
            for (var i = notes.count - 1; i >= 0; --i)
                if (notes.get(i).until < now) notes.remove(i);
        }
    }

    Column {
        id: col
        width: parent.width
        spacing: 6
        Repeater {
            model: notes
            Rectangle {
                required property int index
                required property string level
                required property string text
                readonly property color tint: level === "error" ? theme.red
                                            : level === "warn" ? theme.amber
                                            : level === "ok" ? theme.green : theme.cyan
                width: col.width
                height: msg.implicitHeight + 16
                color: "#0b151bF0"
                border.color: tint; border.width: 1
                Rectangle { width: 4; height: parent.height; color: parent.tint }
                Text {
                    id: msg
                    x: 14; y: 8
                    width: parent.width - 28
                    text: parent.text
                    wrapMode: Text.Wrap
                    maximumLineCount: 4
                    elide: Text.ElideRight
                    color: theme.textBright
                    font.family: theme.mono; font.pixelSize: 12
                }
                MouseArea { anchors.fill: parent; onClicked: notes.remove(parent.index) }
            }
        }
    }
}
