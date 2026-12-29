pragma Singleton
import QtQuick

// Colours from the board itself: green PCB and gold pads, by night or by day, with an accent
// the person chooses. Main.qml sets the first two.
QtObject {
    property bool light: false
    property string accentName: "raspberry"

    // White text goes on main, hover and deep. soft is for text on the dark theme.
    readonly property var accents: [
        { name: "raspberry", label: "Raspberry", main: "#d42a57", hover: "#db3763", deep: "#8e1a3b", soft: "#f58ba6" },
        { name: "copper", label: "Copper", main: "#bd4e0f", hover: "#c85616", deep: "#7f330a", soft: "#f3a57b" },
        { name: "green", label: "Green", main: "#1a7f4b", hover: "#218a54", deep: "#0f5230", soft: "#7fd6a6" },
        { name: "teal", label: "Teal", main: "#0d7a78", hover: "#138583", deep: "#0a5150", soft: "#74d0ce" },
        { name: "blue", label: "Blue", main: "#2563d9", hover: "#3570e2", deep: "#173f8d", soft: "#93b8f7" },
        { name: "violet", label: "Violet", main: "#7a46d8", hover: "#8653e0", deep: "#4c2a8c", soft: "#c0a4f5" }
    ]
    readonly property var chosen: accents.find(a => a.name === accentName) || accents[0]
    readonly property color accent: chosen.main
    readonly property color accentHover: chosen.hover
    readonly property color accentDeep: chosen.deep
    readonly property color accentSoft: light ? chosen.deep : chosen.soft

    readonly property color back: light ? "#dfe7df" : "#0d1511"
    readonly property color panel: light ? "#f4f8f3" : "#14201a"
    readonly property color card: light ? "#ffffff" : "#1a2821"
    readonly property color cardActive: light ? "#e8f0e8" : "#1f3028"
    readonly property color raised: light ? "#ffffff" : "#22342b"
    readonly property color field: light ? "#edf2ec" : "#0f1914"
    readonly property color line: light ? "#cfdacf" : "#2a3c32"
    readonly property color lineStrong: light ? "#a5b6a9" : "#3d5548"
    readonly property color shade: light ? "#8026332b" : "#b0070c09"
    readonly property color text: light ? "#17221c" : "#ecf2ec"
    readonly property color muted: light ? "#506358" : "#9db0a4"
    readonly property color gold: light ? "#7a5400" : "#e5bb5f"
    readonly property color leaf: light ? "#17683a" : "#55cc86"
    readonly property color sky: light ? "#185f87" : "#7cc4e8"
    readonly property color rose: light ? "#ad2048" : "#f58ba6"
    readonly property color plum: light ? "#6a48b8" : "#bda6f2"
    readonly property color live: light ? "#b01f1f" : "#ff7070"

    readonly property color keyboard: light ? "#d3ded4" : panel
    readonly property color capTop: light ? "#ffffff" : "#e8ebe3"
    readonly property color capSide: light ? "#a3b2a6" : "#a9b1a5"
    readonly property color capText: "#1b2420"
    readonly property color modTop: light ? "#bccbbf" : "#3a5145"
    readonly property color modSide: light ? "#8b9e90" : "#21312a"
    readonly property color modText: light ? "#1b2420" : "#e2ebe4"
    readonly property color dish: light ? "#08102018" : "#18ffffff"
    readonly property color dishHover: light ? "#18102018" : "#30ffffff"
}
