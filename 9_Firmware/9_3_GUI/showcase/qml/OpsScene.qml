// Scene 01: operations overview: everything at a glance.
import QtQuick

Item {
    id: root
    property var trackModel

    Panel {
        x: 0; y: 0; width: 920; height: 920
        title: "SURVEILLANCE // PPI"; code: "01-A"
        source: radar.trackTag
        accent: theme.green
        PPIScope { anchors.fill: parent; trackModel: root.trackModel }
    }
    Panel {
        x: 936; y: 0; width: 936; height: 452
        title: "RANGE-DOPPLER MAP"; code: "01-B"
        source: radar.sourceTag
        RangeDopplerView { anchors.fill: parent }
    }
    Panel {
        x: 936; y: 464; width: 936; height: 214
        title: "A-SCOPE // RANGE PROFILE"; code: "01-C"
        source: radar.sourceTag
        RangeProfileView { anchors.fill: parent; bottomPad: 24; xTitle: ""; showHold: false }
    }
    Panel {
        x: 936; y: 690; width: 936; height: 230
        title: "TRACK TABLE"; code: "01-D"
        accent: theme.amber
        source: radar.trackTag
        TrackTable { anchors.fill: parent }
    }
}
