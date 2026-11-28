// Modal confirmation in the console style.  Call ask(title, text, callback).
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Popup {
    id: dlg
    property string heading: ""
    property string body: ""
    property string confirmText: qsTr("CONFIRM")
    property bool dangerous: false
    property var onAccept: null
    modal: true
    focus: true
    anchors.centerIn: Overlay.overlay
    width: 520
    padding: 20
    closePolicy: Popup.CloseOnEscape

    function ask(heading, body, callback, confirmText, dangerous) {
        dlg.heading = heading;
        dlg.body = body;
        dlg.onAccept = callback;
        dlg.confirmText = confirmText || qsTr("CONFIRM");
        dlg.dangerous = dangerous === undefined ? true : dangerous;
        open();
    }

    Overlay.modal: Rectangle { color: "#a0000000" }
    background: Rectangle {
        color: "#0b151b"
        border.color: dlg.dangerous ? theme.amber : theme.cyan
        border.width: 1
    }
    contentItem: ColumnLayout {
        spacing: 14
        Text {
            text: dlg.heading
            color: dlg.dangerous ? theme.amber : theme.cyan
            font.family: theme.mono; font.pixelSize: 15; font.bold: true; font.letterSpacing: 2
        }
        Text {
            Layout.fillWidth: true
            text: dlg.body
            wrapMode: Text.Wrap
            color: theme.text
            font.family: theme.mono; font.pixelSize: 13
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 10
            AButton { text: qsTr("CANCEL"); onClicked: dlg.close() }
            AButton {
                text: dlg.confirmText
                primary: true
                accent: dlg.dangerous ? theme.amber : theme.cyan
                onClicked: {
                    var cb = dlg.onAccept;
                    dlg.close();
                    if (cb) cb();
                }
            }
        }
    }
}
