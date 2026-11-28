// GPU-tessellated polyline trace (Qt Quick Shapes) for normalised values in [0, 1].
// Optional glow underlay, gradient area fill, step rendering and right-aligned
// scrolling (capacity > 0) for strip charts.
import QtQuick
import QtQuick.Shapes

Shape {
    preferredRendererType: Shape.CurveRenderer
    id: root
    property var values: []
    property color color: theme.cyan
    property real lineWidth: 2
    property bool glow: true
    property bool filled: false
    property real fillOpacity: 0.28
    property bool stepped: false
    property int capacity: 0

    readonly property var pts: build()
    readonly property var areaPts: buildArea()

    function build() {
        var v = root.values;
        var n = v ? v.length : 0;
        var out = [];
        if (n < 2 || width <= 0 || height <= 0)
            return out;
        var cap = root.capacity > 0 ? Math.max(root.capacity, n) : n;
        var dx = width / (cap - 1);
        var x0 = (cap - n) * dx;
        for (var i = 0; i < n; ++i) {
            var y = height - Math.max(0, Math.min(1, v[i])) * height;
            var x = x0 + i * dx;
            if (root.stepped && i > 0)
                out.push(Qt.point(x, out[out.length - 1].y));
            out.push(Qt.point(x, y));
        }
        return out;
    }
    function buildArea() {
        if (!root.filled || root.pts.length < 2)
            return [];
        var a = root.pts.slice();
        a.push(Qt.point(a[a.length - 1].x, height));
        a.push(Qt.point(a[0].x, height));
        a.push(a[0]);
        return a;
    }

    ShapePath {
        strokeColor: "transparent"
        fillGradient: LinearGradient {
            x1: 0; y1: 0; x2: 0; y2: root.height
            GradientStop { position: 0.0; color: Qt.rgba(root.color.r, root.color.g, root.color.b, root.fillOpacity) }
            GradientStop { position: 1.0; color: Qt.rgba(root.color.r, root.color.g, root.color.b, 0.0) }
        }
        PathPolyline { path: root.areaPts }
    }
    ShapePath {
        strokeColor: root.glow ? Qt.rgba(root.color.r, root.color.g, root.color.b, 0.16) : "transparent"
        strokeWidth: root.lineWidth * 4.5
        fillColor: "transparent"
        joinStyle: ShapePath.RoundJoin
        capStyle: ShapePath.RoundCap
        PathPolyline { path: root.glow ? root.pts : [] }
    }
    ShapePath {
        strokeColor: root.color
        strokeWidth: root.lineWidth
        fillColor: "transparent"
        joinStyle: ShapePath.RoundJoin
        capStyle: ShapePath.RoundCap
        PathPolyline { path: root.pts }
    }
}
