// 24x24 stroke icons (vector, scaled by the scene graph).
import QtQuick
import QtQuick.Shapes

Shape {
    id: root
    property string name: ""
    property color color: theme.text
    property real stroke: 1.6
    width: 24; height: 24
    preferredRendererType: Shape.CurveRenderer

    readonly property var paths: ({
        "overview": "M3 3h8v8H3z M13 3h8v8h-8z M3 13h8v8H3z M13 13h8v8h-8z",
        "ppi": "M12 2a10 10 0 1 0 0.01 0 M12 7a5 5 0 1 0 0.01 0 M12 12L19 5",
        "signal": "M3 21V3 M3 21h18 M6 18v-5 M10 18V8 M14 18v-8 M18 18V5",
        "time": "M3 4h18 M3 9h18 M3 14h18 M3 19h18 M8 4v15 M16 9v10",
        "map": "M12 21s-7-6.5-7-12a7 7 0 0 1 14 0c0 5.5-7 12-7 12z M12 6.5a2.5 2.5 0 1 0 0.01 0",
        "agc": "M2 12h3l2-6 3 12 3-14 3 10 2-2h4",
        "control": "M4 6h10 M18 6h2 M4 12h4 M12 12h8 M4 18h12 M20 18h0 M16 4v4 M10 10v4 M18 16v4",
        "antenna": "M5 3h14v6H5z M5 15h14v6H5z M9 3v6 M15 3v6 M9 15v6 M15 15v6 M12 9v6",
        "diag": "M3 12h4l2-5 4 10 2-5h6 M3 4h18v16H3z",
        "settings": "M12 8a4 4 0 1 0 0.01 0 M12 2v3 M12 19v3 M2 12h3 M19 12h3 M4.9 4.9l2.1 2.1 M17 17l2.1 2.1 M4.9 19.1L7 17 M17 7l2.1-2.1",
        "play": "M7 4l13 8-13 8z",
        "pause": "M7 4v16 M17 4v16",
        "stepf": "M5 4l10 8-10 8z M19 4v16",
        "stepb": "M19 4L9 12l10 8z M5 4v16",
        "rewind": "M20 4l-8 8 8 8z M12 4l-8 8 8 8z",
        "record": "M12 5a7 7 0 1 0 0.01 0",
        "power": "M12 2v9 M6.3 6.3a8 8 0 1 0 11.4 0",
        "folder": "M3 6h7l2 2h9v11H3z",
        "target": "M12 4a8 8 0 1 0 0.01 0 M12 1v6 M12 17v6 M1 12h6 M17 12h6",
        "plus": "M12 4v16 M4 12h16",
        "minus": "M4 12h16",
        "home": "M3 11l9-8 9 8 M6 9v12h12V9",
        "alert": "M12 3l10 18H2z M12 10v5 M12 17.5v1",
        "close": "M5 5l14 14 M19 5L5 19",
        "save": "M4 4h13l3 3v13H4z M8 4v5h8V4 M8 20v-6h8v6",
        "open": "M3 7h7l2 2h9v10H3z M3 7V5h6",
        "crosshair": "M12 3v6 M12 15v6 M3 12h6 M15 12h6",
        "snow": "M12 2v20 M3.3 7l17.4 10 M3.3 17L20.7 7"
    })

    ShapePath {
        strokeColor: root.color
        strokeWidth: root.stroke
        fillColor: "transparent"
        capStyle: ShapePath.RoundCap
        joinStyle: ShapePath.RoundJoin
        PathSvg { path: root.paths[root.name] || "" }
    }
}
