import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

ApplicationWindow {
    id: root
    visible: true
    width: 1600; height: 1000
    minimumWidth: 800; minimumHeight: 600
    title: "AYAT — Horizon · Native design review"
    color: "#0b1119"
    property color bg: "#0b1119"
    property color panel: "#121d29"
    property color line: "#263747"
    property color ink: "#edf4f5"
    property color subtle: "#91a5b5"
    property color accent: "#a8d9d2"
    property color gold: "#d7bc89"
    property int page: 0
    property bool muted: false
    property bool speaker: true
    property bool stopped: false
    property bool motion: true
    property bool showRail: width >= 1220
    property bool cinema: false
    property bool radarMode: false
    property int qualityMode: 1
    property real visualSensitivity: 0.55
    property int stateIndex: 0
    property string uiState: stopped ? "Emergency stop" : muted ? "Microphone muted" : ["Standby", "Listening", "Thinking", "Speaking"][stateIndex]
    property string clock: Qt.formatTime(new Date(), "hh:mm AP")
    property string dateText: Qt.formatDate(new Date(), "ddd, dd MMM")
    property string feedback: ""
    property string draft: ""
    property var sections: [
      ["Home","house","Your personal AI companion",["Daily briefing","Continue conversation","Review current work"]],
      ["Personal assistant","message-circle","Your conversations, preferences and routines",["Conversations","Personal preferences","Daily briefing","Reminders"]],
      ["Brain & intelligence","brain","Model routing, intelligence and provider health",["Engine & providers","Free-first policy","Model routing","Provider diagnostics"]],
      ["Memory & knowledge","database","Personal memory and searchable knowledge",["Memory explorer","Knowledge library","Import documents","Retention & deletion"]],
      ["Voice & conversation","mic","Natural voice, wake word and interruptions",["Microphone","Female voice selection","Wake word enrollment","Audio diagnostics"]],
      ["World & local awareness","globe","Earth, weather, radar and contextual awareness",["Earth & rainfall radar","Local awareness","Weather sources","Location permission"]],
      ["Computer workbench","monitor","Live browser, files and approved desktop work",["Browser preview","Active tasks","File workspace","Desktop control"]],
      ["Vision & camera","scan-eye","Camera and screen analysis under your control",["Camera permission","Screen capture","Vision history","Privacy review"]],
      ["Research centre","search","Research, source discovery and evidence",["New research","Sources & citations","Research history","Knowledge export"]],
      ["Agents & tools","bot","Agents, tools and MCP service connectivity",["Agent registry","MCP servers","Tool permissions","Execution history"]],
      ["Automation centre","workflow","Routines, schedules and reviewable effects",["Scheduled routines","Automation builder","Task queue","Approvals"]],
      ["Communication & social","messages-square","Messaging, mail, calls and social channels",["Connected accounts","Message drafts","Call history","Publishing approvals"]],
      ["Devices & connections","smartphone","Phone, watch, Bluetooth and device pairing",["Paired devices","Mobile access","Watch integration","Connection diagnostics"]],
      ["Evolution & upgrades","sparkles","Capability evaluation and safe upgrades",["Upgrade candidates","Evaluation history","Review changes","Rollback"]],
      ["System diagnostics","activity","Hardware, resource use and runtime health",["CPU & memory","Audio performance","Provider health","Logs"]],
      ["Security & privacy","shield-check","Permission controls, emergencies and auditing",["Emergency stop","Permission review","Approvals","Backup & recovery"]],
      ["Settings & customization","settings","Configure AYAT to suit your environment",["Appearance","Performance mode","Language & voice","Accessibility"]],
      ["Calendar & reminders","calendar","Your schedule and daily planning",["Calendar","Reminders","Recurring routines","Notifications"]],
      ["Entertainment","radio","Media and cinema experiences",["Media library","Cinema mode","Playback controls","Sources"]]
    ]
    function navigate(i) { page=i; feedback=""; cinema=false; radarMode=false }
    function review(s) { feedback=s+" — design preview; runtime connection required." }
    Timer { interval: 1000; running: true; repeat: true; onTriggered: root.clock=Qt.formatTime(new Date(),"hh:mm AP") }
    Shortcut { sequence: "Ctrl+K"; onActivated: findDialog.open() }
    Shortcut { sequence: "F11"; onActivated: { root.cinema=!root.cinema; if(root.cinema) root.page=0 } }
    Shortcut { sequence: "Escape"; onActivated: { if(root.cinema) root.cinema=false; else root.stopped=true } }

    component Ico: Image {
        property string name: "house"
        source: "icons/"+name+".svg"
        sourceSize.width: 48; sourceSize.height: 48
        width: 18; height: 18
        fillMode: Image.PreserveAspectFit
    }
    component Txt: Text { color: root.ink; font.family: "Segoe UI"; font.pixelSize: 14; renderType: Text.NativeRendering }
    component Small: Txt { color: root.subtle; font.pixelSize: 12 }
    component Panel: Rectangle { color: root.panel; border.color: root.line; radius: 15 }
    component B: Button {
        id: b
        property string iconName: ""
        property bool primary: false
        property bool danger: false
        property bool chosen: false
        implicitHeight: 38; implicitWidth: Math.max(72, text.length*7+35+(iconName.length?23:0))
        hoverEnabled: true
        contentItem: RowLayout {
            spacing: 8
            Ico { name: b.iconName || "house"; visible: b.iconName.length>0; Layout.preferredWidth: 16; Layout.preferredHeight: 16 }
            Txt { text: b.text; font.pixelSize: 13; color: b.danger?"#ffaaa5":b.primary?"#0d2023":b.chosen?root.accent:root.ink; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }
        }
        background: Rectangle {
            radius: 8
            color: b.primary?(b.hovered?"#d0ece5":root.accent):b.danger?(b.hovered?"#572a31":"#30202a"):b.chosen?"#223b40":b.hovered?"#223240":"#192735"
            border.color: b.danger?"#694049":b.chosen?"#52736e":b.primary?root.accent:root.line
        }
    }
    component SectionTitle: RowLayout {
        property string label: ""
        property string link: ""
        signal selected()
        Layout.fillWidth: true
        Txt { text: parent.label; font.pixelSize: 17; font.weight: Font.DemiBold; Layout.fillWidth: true }
        B { text: parent.link; visible: parent.link.length>0; implicitHeight: 30; onClicked: parent.selected() }
    }
    component Nav: Button {
        id: n
        objectName: "nav-"+index
        property int index: 0
        property bool compact: false
        implicitHeight: 35
        Layout.fillWidth: true
        hoverEnabled: true
        contentItem: RowLayout {
            spacing: 11
            Ico { name: root.sections[n.index][1]; Layout.preferredWidth: 18; Layout.preferredHeight: 18 }
            Txt { visible: !n.compact; text: root.sections[n.index][0]; font.pixelSize: 12; color: root.page===n.index?root.accent:root.subtle; font.weight: root.page===n.index?Font.DemiBold:Font.Normal; Layout.fillWidth: true; elide: Text.ElideRight }
        }
        background: Rectangle {
            radius: 7; color: root.page===n.index?"#233b42":n.hovered?"#1b2b39":"transparent"
            Rectangle { width: 3; height: parent.height-12; radius: 2; color: root.accent; visible: root.page===n.index; anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter }
        }
        ToolTip.visible: hovered && compact
        ToolTip.text: root.sections[index][0]
        onClicked: root.navigate(index)
    }
    component StatusCard: Panel {
        property string label: ""
        property string value: ""
        property string note: ""
        property string iconName: "activity"
        property int target: 0
        Layout.fillWidth: true
        Layout.preferredHeight: 112
        ColumnLayout {
            anchors.fill: parent; anchors.margins: 13; spacing: 5
            RowLayout {
                Layout.fillWidth: true
                Ico { name: iconName; Layout.preferredWidth: 16; Layout.preferredHeight: 16 }
                Small { text: label; Layout.fillWidth: true }
                Ico { name: "arrow-up-right"; Layout.preferredWidth: 14; Layout.preferredHeight: 14 }
            }
            Txt { text: value; font.pixelSize: 18; font.weight: Font.DemiBold; Layout.fillWidth: true; elide: Text.ElideRight }
            Small { text: note; Layout.fillWidth: true; elide: Text.ElideRight }
        }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.navigate(target) }
    }
    component Orb: Item {
        id: orb
        property real phase: 0
        property color hue: root.stopped?"#df817e":root.stateIndex===3?root.gold:root.accent
        Timer { interval: 45; running: root.motion && orb.visible; repeat: true; onTriggered: {orb.phase+=0.023; art.requestPaint()} }
        Canvas {
            id: art; anchors.fill: parent
            onPaint: {
                var c=getContext("2d"); c.reset()
                var cx=width/2, cy=height/2, r=Math.min(width,height)*0.36; if(r<10)return
                var p=orb.phase
                var grad=c.createRadialGradient(cx,cy,r*.08,cx,cy,r*1.5)
                grad.addColorStop(0,"#213c46"); grad.addColorStop(.42,"#172b37"); grad.addColorStop(1,"#0e1822")
                c.fillStyle=grad; c.fillRect(0,0,width,height)
                function circle(rad,col,w){c.beginPath();c.arc(cx,cy,rad,0,Math.PI*2);c.strokeStyle=col;c.lineWidth=w;c.stroke()}
                circle(r*1.28,"#263d49",1);circle(r*1.25,"#314d57",1);circle(r*1.14,"#243c49",1);circle(r*.91,"#52726f",1);circle(r*.66,"#36505a",.6)
                for(var t=0;t<96;t++){var a=t*Math.PI/48;var r2=r*1.25;var l=t%8===0?9:3;c.beginPath();c.moveTo(cx+Math.cos(a)*r2,cy+Math.sin(a)*r2);c.lineTo(cx+Math.cos(a)*(r2-l),cy+Math.sin(a)*(r2-l));c.strokeStyle=t%8===0?"#799c9b":"#354b56";c.lineWidth=1;c.stroke()}
                for(var ring=0;ring<3;ring++){c.save();c.translate(cx,cy);c.rotate(-.6+ring*.67+p*.13);c.beginPath();c.ellipse(-r*1.08,-r*(.27+ring*.125),2*r*1.08,2*r*(.27+ring*.125));c.strokeStyle=["#4c6a70","#6c9290","#56676e"][ring];c.lineWidth=1;c.stroke();c.restore()}
                // Original bounded Fibonacci sphere, visual motion only, not measured speech.
                var n=root.qualityMode===0?220:root.qualityMode===2?950:650, ga=Math.PI*(3-Math.sqrt(5))
                for(var i=0;i<n;i++){var y=1-2*i/(n-1), q=Math.sqrt(1-y*y), a=i*ga+p*.55, x=Math.cos(a)*q, z=Math.sin(a)*q
                    var yr=y*.91-z*.42,zr=y*.42+z*.91
                    if(zr<-.25)continue
                    var pulse=root.stopped?0:(root.stateIndex===0?.012:root.stateIndex===2?.03:.055)*(.4+root.visualSensitivity);var wave=1+pulse*Math.sin(p*6+y*9);var px=cx+x*r*.86*wave,py=cy+yr*r*.86*wave
                    var bright=.23+.65*Math.max(0,zr), rr=1.0+1.85*bright
                    c.beginPath();c.arc(px,py,rr,0,Math.PI*2);c.globalAlpha=bright;c.fillStyle=orb.hue;c.fill();c.globalAlpha=1
                }
                for(var j=0;j<4;j++){var a2=p*.4+j*1.57;c.beginPath();c.arc(cx,cy,r*1.145,a2,a2+.37);c.strokeStyle=orb.hue;c.lineWidth=2;c.stroke()}
                for(var k=0;k<3;k++){var a3=-p*.26+k*2.094;c.beginPath();c.arc(cx,cy,r*1.205,a3,a3+.19);c.strokeStyle=root.gold;c.lineWidth=1.5;c.stroke()}
                c.beginPath();c.arc(cx,cy,r*.18,0,Math.PI*2);c.fillStyle="#101b26";c.fill();c.strokeStyle=orb.hue;c.lineWidth=1;c.stroke()
                c.font="bold "+Math.round(r*.25)+"px sans-serif";c.fillStyle=orb.hue;c.textAlign="center";c.textBaseline="middle";c.fillText("A",cx,cy)
            }
        }
        Connections { target: root; function onStateIndexChanged(){art.requestPaint()} function onStoppedChanged(){art.requestPaint()} function onMotionChanged(){art.requestPaint()} }
    }
    component EarthView: Item {
        id: ev
        property real lon: 82
        property real lat: 18
        property real startX: 0
        property real startY: 0
        property real baseLon: 82
        property real baseLat: 18
        Image {
            anchors.centerIn: parent
            width: Math.min(parent.width,parent.height)*.88
            height: width
            source: "image://earth/"+Math.round(ev.lon/3)*3+"/"+Math.round(ev.lat/3)*3
            cache: false; asynchronous: false; smooth: true
        }
        Rectangle { anchors.centerIn: parent; width: Math.min(parent.width,parent.height)*.92; height: width; radius: width/2; color: "transparent"; border.color: "#567b7d" }
        MouseArea {
            anchors.fill: parent; cursorShape: Qt.OpenHandCursor
            onPressed: function(m){ev.startX=m.x;ev.startY=m.y;ev.baseLon=ev.lon;ev.baseLat=ev.lat}
            onPositionChanged: function(m){if(pressed){ev.lon=ev.baseLon+(m.x-ev.startX)*.7;ev.lat=Math.max(-78,Math.min(78,ev.baseLat+(m.y-ev.startY)*.55))}}
            onDoubleClicked: {ev.lon=82;ev.lat=18}
        }
    }
    Dialog {
        id: findDialog; objectName:"findDialog"; title: "Find a workspace"; modal: true; width: 420; anchors.centerIn: parent
        background: Panel {}
        contentItem: ColumnLayout {
            TextField { id: query; placeholderText: "Search AYAT"; Layout.fillWidth: true; color: root.ink; background: Rectangle {color:root.bg;radius:8;border.color:root.line} }
            ScrollView {
                Layout.fillWidth: true; Layout.preferredHeight: 350; clip: true
                ColumnLayout {
                    width: 380
                    Repeater { model: root.sections.length
                        Nav { index: modelData; visible: root.sections[index][0].toLowerCase().indexOf(query.text.toLowerCase())>=0; onClicked: findDialog.close() }
                    }
                }
            }
        }
    }
    Dialog {
        id: stopDialog; objectName:"stopDialog"; title: "Resume preview?"; modal: true; width: 420; anchors.centerIn: parent
        standardButtons: Dialog.Ok | Dialog.Cancel
        background: Panel {}
        contentItem: Txt { text: "This only resets the visual preview. The real AYAT safety gate is not changed."; wrapMode: Text.WordWrap; width: 350 }
        onAccepted: root.stopped=false
    }

    ColumnLayout {
        anchors.fill: parent; spacing: 0
        Rectangle {
            color: "#0f1923"; Layout.fillWidth: true; Layout.preferredHeight: 64
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 22; anchors.rightMargin: 20; spacing: 14
                Rectangle {width:34;height:34;radius:11;color:"#263c42";border.color:"#537870";Txt{anchors.centerIn:parent;text:"A";font.pixelSize:23;font.weight:Font.Bold;color:root.accent}}
                ColumnLayout {spacing:2; Txt{text:"AYAT";font.pixelSize:22;font.weight:Font.Bold;font.letterSpacing:2} Small{text:root.width>1000?"PERSONAL INTELLIGENCE":"DESIGN PREVIEW";font.pixelSize:9} }
                Rectangle {Layout.preferredWidth:1;Layout.preferredHeight:29;color:root.line}
                Small {text:"DESIGN PREVIEW";color:root.gold;visible: root.width>1000}
                Item {Layout.fillWidth:true}
                Rectangle {radius:16;color:root.stopped?"#38262b":"#1d3b3d"; implicitWidth:status.width+32; implicitHeight:30;Row{anchors.centerIn:parent;spacing:8;Rectangle{width:7;height:7;radius:4;color:root.stopped?"#f18484":root.accent;anchors.verticalCenter:parent.verticalCenter}Txt{id:status;text:root.uiState;font.pixelSize:12;color:root.stopped?"#ffb7af":root.accent}}}
                B {text:"Find   Ctrl+K";iconName:"search";visible:root.width>1000;onClicked:findDialog.open()}
                B {text:"";iconName:"bell";implicitWidth:38;onClicked:root.review("Notifications")}
                B {objectName:"stopButton";text:root.stopped?"Review stop":"Stop all";danger:true;iconName:"square";onClicked:root.stopped?stopDialog.open():root.stopped=true}
                ColumnLayout {spacing:2;Txt{text:root.clock;font.pixelSize:19;font.weight:Font.DemiBold}Small{text:root.dateText}}
            }
        }
        Rectangle {Layout.fillWidth:true;Layout.preferredHeight:1;color:root.line}
        RowLayout {
            Layout.fillWidth:true; Layout.fillHeight:true; spacing:0
            Rectangle {
                visible:!root.cinema; Layout.fillHeight:true;Layout.preferredWidth:root.width>=1100?224:62;color:"#101b26"
                ScrollView {
                    anchors.fill:parent; anchors.margins:8;clip:true;contentWidth:availableWidth
                    ColumnLayout {
                        width:parent.width;spacing:3
                        Nav {index:0;compact:root.width<1100}
                        Small {text:"PERSONAL";font.pixelSize:10;visible:root.width>=1100;Layout.topMargin:12;Layout.leftMargin:10}
                        Repeater {model:[1,4,17,18]; Nav{index:modelData;compact:root.width<1100}}
                        Small {text:"INTELLIGENCE & WORK";font.pixelSize:10;visible:root.width>=1100;Layout.topMargin:12;Layout.leftMargin:10}
                        Repeater {model:[2,3,6,7,8,9,10];Nav{index:modelData;compact:root.width<1100}}
                        Small {text:"WORLD & CONNECTIONS";font.pixelSize:10;visible:root.width>=1100;Layout.topMargin:12;Layout.leftMargin:10}
                        Repeater {model:[5,11,12];Nav{index:modelData;compact:root.width<1100}}
                        Small {text:"SYSTEM";font.pixelSize:10;visible:root.width>=1100;Layout.topMargin:12;Layout.leftMargin:10}
                        Repeater {model:[13,14,15,16];Nav{index:modelData;compact:root.width<1100}}
                    }
                }
            }
            Rectangle {visible:!root.cinema;Layout.fillHeight:true;Layout.preferredWidth:1;color:root.line}
            ScrollView {
                id: contentScroll
                Layout.fillHeight:true;Layout.fillWidth:true;clip:true;contentWidth:availableWidth
                ColumnLayout {
                    width:contentScroll.availableWidth; spacing:16
                    Item {Layout.preferredHeight:5}
                    RowLayout {
                        Layout.fillWidth:true;Layout.leftMargin:22;Layout.rightMargin:22
                        ColumnLayout {
                            Layout.fillWidth:true;spacing:5
                            Txt {text:root.page===0?"Good evening, Tarik.":root.sections[root.page][0];font.pixelSize:root.cinema?42:30;font.weight:Font.DemiBold;Layout.fillWidth:true;elide:Text.ElideRight}
                            Small {text:root.page===0?"Your companion, workspace and world — in one place.":root.sections[root.page][2];font.pixelSize:14;Layout.fillWidth:true;elide:Text.ElideRight}
                        }
                        B {objectName:"cinemaButton";text:root.cinema?"Exit cinema":"Cinema";iconName:"maximize";onClicked:{root.cinema=!root.cinema;root.page=0}}
                    }

                    Panel {
                        visible:!root.showRail && !root.cinema;Layout.fillWidth:true;Layout.leftMargin:22;Layout.rightMargin:22;Layout.preferredHeight:56
                        RowLayout{anchors.fill:parent;anchors.margins:8
                            TextField{text:root.draft;onTextChanged:root.draft=text;placeholderText:"Ask AYAT… (preview)";color:root.ink;placeholderTextColor:root.subtle;Layout.fillWidth:true;background:Rectangle{color:root.bg;radius:8;border.color:root.line}}
                            B{text:"Preview";primary:true;enabled:!root.stopped && root.draft.length>0;onClicked:root.review("Command draft preserved")}
                        }
                    }
                    Panel {
                        visible:root.page===0;Layout.fillWidth:true;Layout.leftMargin:22;Layout.rightMargin:22;Layout.preferredHeight:root.cinema?Math.max(480,root.height-245):365;color:"#0e1822";clip:true
                        RowLayout {
                            anchors.fill:parent;anchors.margins:18;spacing:18
                            ColumnLayout {
                                Layout.preferredWidth:Math.max(200,parent.width*.36);Layout.maximumWidth:Math.max(200,parent.width*.36);Layout.fillHeight:true;spacing:8
                                Small{text:"AYAT  /  COMPANION";font.pixelSize:11;color:root.accent}
                                Item{Layout.fillHeight:true}
                                Txt{text:root.uiState; font.pixelSize:root.cinema?52:29;font.weight:Font.DemiBold;Layout.fillWidth:true;wrapMode:Text.WordWrap}
                                Small{text:root.stopped?"Operations blocked. Review Security.":"Visual state preview. No real voice session attached.";Layout.fillWidth:true;wrapMode:Text.WordWrap;font.pixelSize:13}
                                RowLayout{Layout.fillWidth:true;B{text:root.muted?"Unmute":"Microphone";iconName:"mic";chosen:!root.muted;onClicked:root.muted=!root.muted} B{text:"Interrupt";iconName:"square";onClicked:root.stateIndex=0}}
                                Item {Layout.fillHeight:true}
                                RowLayout {B{text:"Voice settings";onClicked:root.navigate(4)} B{text:"Providers";onClicked:root.navigate(2)}}
                            }
                            Orb {Layout.fillWidth:true;Layout.fillHeight:true;Layout.minimumWidth:190;Layout.preferredWidth:Math.max(190,parent.width*.60)}
                        }
                        Row {anchors.right:parent.right;anchors.top:parent.top;anchors.margins:18;spacing:6
                            Repeater {model:4;Rectangle{width:7;height:7;radius:4;color:root.stateIndex===index?root.accent:"#455663"}}
                        }
                    }
                    RowLayout {
                        visible:root.page===0 && !root.cinema;Layout.fillWidth:true;Layout.leftMargin:22;Layout.rightMargin:22;spacing:10
                        StatusCard {label:"World awareness";value:"Earth & radar";note:"Historical imagery";iconName:"globe";target:5}
                        StatusCard {label:"Mission control";value:"Workspaces";note:"Tasks & live preview";iconName:"monitor";target:6}
                        StatusCard {label:"Your day";value:"Schedule";note:"Calendar & routines";iconName:"calendar";target:17}
                    }
                    RowLayout {
                        visible:root.page===0 && !root.cinema;Layout.fillWidth:true;Layout.leftMargin:22;Layout.rightMargin:22;spacing:10
                        Panel {
                            Layout.fillWidth:true;Layout.preferredHeight:183
                            ColumnLayout {anchors.fill:parent;anchors.margins:14;spacing:10
                                SectionTitle{label:"World view";link:"Explore";onSelected:root.navigate(5)}
                                RowLayout{Layout.fillWidth:true;Layout.fillHeight:true;EarthView{Layout.fillHeight:true;Layout.preferredWidth:136}
                                    ColumnLayout{Layout.fillWidth:true;Txt{text:"Earth";font.pixelSize:19;font.weight:Font.DemiBold}Small{text:"Offline NASA imagery";Layout.fillWidth:true;wrapMode:Text.WordWrap}B{text:"Radar";iconName:"cloud-rain";onClicked:root.navigate(5)}}}
                            }
                        }
                        Panel {
                            Layout.fillWidth:true;Layout.preferredHeight:183
                            ColumnLayout{anchors.fill:parent;anchors.margins:14;spacing:10
                                SectionTitle{label:"Runtime health";link:"Details";onSelected:root.navigate(14)}
                                Repeater{model:[["Engine","Not connected"],["Permissions","Review required"],["Audio","No session"]]
                                    RowLayout{Layout.fillWidth:true;Small{text:modelData[0];Layout.fillWidth:true}Txt{text:modelData[1];font.pixelSize:12;color:root.gold}}}
                                Item{Layout.fillHeight:true}
                                Small{text:"Preview data · connect the real controller";Layout.fillWidth:true;elide:Text.ElideRight}
                            }
                        }
                    }
                    Panel {
                        visible:root.page===5;Layout.fillWidth:true;Layout.leftMargin:22;Layout.rightMargin:22;Layout.preferredHeight:470
                        ColumnLayout{anchors.fill:parent;anchors.margins:18;spacing:8
                            RowLayout{Layout.fillWidth:true;Txt{text:"Earth observation";font.pixelSize:20;font.weight:Font.DemiBold;Layout.fillWidth:true}B{text:"Earth";chosen:!root.radarMode;iconName:"globe";onClicked:root.radarMode=false} B{objectName:"radarButton";text:"Radar";chosen:root.radarMode;iconName:"cloud-rain";onClicked:root.radarMode=true}}
                            RowLayout{
                                Layout.fillWidth:true;Layout.fillHeight:true;spacing:20
                                EarthView{visible:!root.radarMode;Layout.fillWidth:true;Layout.fillHeight:true}
                                Rectangle{visible:root.radarMode;Layout.fillWidth:true;Layout.fillHeight:true;radius:12;color:"#0c1720";border.color:root.line
                                    Canvas{anchors.fill:parent;onPaint:{var c=getContext("2d");c.reset();var cx=width/2,cy=height/2,r=Math.min(width,height)*.42;c.strokeStyle="#263b48";c.lineWidth=1;for(var i=1;i<=4;i++){c.beginPath();c.arc(cx,cy,r*i/4,0,2*Math.PI);c.stroke()}for(var a=0;a<8;a++){var q=a*Math.PI/4;c.beginPath();c.moveTo(cx,cy);c.lineTo(cx+r*Math.cos(q),cy+r*Math.sin(q));c.stroke()}}}
                                    Column{anchors.centerIn:parent;spacing:8;Ico{name:"cloud-rain";width:36;height:36;anchors.horizontalCenter:parent.horizontalCenter}Txt{text:"No radar observations";font.pixelSize:17;anchors.horizontalCenter:parent.horizontalCenter}Small{text:"No coverage or rainfall is simulated";anchors.horizontalCenter:parent.horizontalCenter}}
                                }
                                ColumnLayout{Layout.preferredWidth:200;Layout.maximumWidth:200;Layout.fillHeight:true
                                    Txt{text:root.radarMode?"Radar sources":"Earth inspection";font.pixelSize:18;font.weight:Font.DemiBold}
                                    Small{text:root.radarMode?"RainViewer · not connected":"NASA Blue Marble · offline";Layout.fillWidth:true;wrapMode:Text.WordWrap}
                                    Rectangle{Layout.fillWidth:true;Layout.preferredHeight:1;color:root.line}
                                    Small{text:"Location";color:root.accent}Txt{text:"Not granted"} B{text:"Review permission";iconName:"map-pin";onClicked:root.review("Location permission")}
                                    Small{text:"Observation time";color:root.accent;Layout.topMargin:8}Txt{text:"Unavailable"} Small{text:"No live feed attached";Layout.fillWidth:true;wrapMode:Text.WordWrap}
                                    Item{Layout.fillHeight:true}
                                }
                            }
                            Small{text:root.radarMode?"Radar design surface • no observations loaded":"Drag to rotate • Double-click to reset • Historical imagery, not current weather";Layout.alignment:Qt.AlignHCenter}
                        }
                    }
                    Panel {
                        visible:root.page===6;Layout.fillWidth:true;Layout.leftMargin:22;Layout.rightMargin:22;Layout.preferredHeight:280
                        ColumnLayout{anchors.fill:parent;anchors.margins:17;spacing:12
                            SectionTitle{label:"Live workbench";link:"Browser tabs";onSelected:root.review("Browser tabs")}
                            Rectangle{Layout.fillWidth:true;Layout.fillHeight:true;radius:10;color:"#0d1721";border.color:root.line
                                Column{anchors.centerIn:parent;spacing:10;Ico{name:"monitor";width:38;height:38;anchors.horizontalCenter:parent.horizontalCenter}Txt{text:"No browser session attached";font.pixelSize:17}Small{text:"Select an authorized browser tab in the production application.";anchors.horizontalCenter:parent.horizontalCenter}}}
                        }
                    }
                    Panel {
                        visible:root.page===2;Layout.fillWidth:true;Layout.leftMargin:22;Layout.rightMargin:22;Layout.preferredHeight:290
                        ColumnLayout{anchors.fill:parent;anchors.margins:16;spacing:10;SectionTitle{label:"Provider routing";link:"Configure";onSelected:root.review("Provider configuration")}
                            Repeater{model:["Gemini Live","Groq","OpenRouter","NVIDIA","DeepSeek"]
                                RowLayout{Layout.fillWidth:true;Ico{name:"brain";Layout.preferredWidth:17;Layout.preferredHeight:17} Txt{text:modelData;Layout.fillWidth:true}Small{text:"Unverified";color:root.gold}B{text:"Review";implicitHeight:29;onClicked:root.review(modelData)}}}
                        }
                    }
                    Panel {
                        visible:root.page===4;Layout.fillWidth:true;Layout.leftMargin:22;Layout.rightMargin:22;Layout.preferredHeight:320
                        ColumnLayout{anchors.fill:parent;anchors.margins:16;spacing:12
                            SectionTitle{label:"Voice studio";link:"Device review";onSelected:root.review("Audio device review")}
                            RowLayout{Layout.fillWidth:true;Orb{Layout.preferredWidth:230;Layout.preferredHeight:210}ColumnLayout{Layout.fillWidth:true;Txt{text:root.uiState;font.pixelSize:22;font.weight:Font.DemiBold}Small{text:"No microphone or speaker session attached."}
                                RowLayout{Small{text:"Visual sensitivity"}Slider{from:0;to:1;value:root.visualSensitivity;onMoved:root.visualSensitivity=value;Layout.fillWidth:true}}
                                Small{text:"Preferred conversation language"}ComboBox{model:["Hindi / Hinglish","Urdu","English"];Layout.fillWidth:true}
                                RowLayout{B{text:"Female voice";iconName:"volume-2";onClicked:root.review("Female voice selection")}B{text:"Wake word";iconName:"mic";onClicked:root.review("Wake word enrollment")}}
                            }}
                            Small{text:"Listening and speaking are simulated presentation states, not audio capture."}
                        }
                    }
                    Panel {
                        visible:root.page===16;Layout.fillWidth:true;Layout.leftMargin:22;Layout.rightMargin:22;Layout.preferredHeight:240
                        ColumnLayout{anchors.fill:parent;anchors.margins:16;spacing:12
                            SectionTitle{label:"Appearance & performance"}
                            RowLayout{Layout.fillWidth:true;Txt{text:"Animated core";Layout.fillWidth:true}Switch{checked:root.motion;onToggled:root.motion=checked}}
                            RowLayout{Layout.fillWidth:true;Txt{text:"Rendering quality";Layout.fillWidth:true}ComboBox{model:["Efficiency","Balanced","High detail"];currentIndex:root.qualityMode;onActivated:root.qualityMode=currentIndex}}
                            RowLayout{Layout.fillWidth:true;Txt{text:"Cinema mode";Layout.fillWidth:true}B{text:"Open";onClicked:{root.page=0;root.cinema=true}}}
                            Small{text:"Preview quality settings affect only this design."}
                            Item{Layout.fillHeight:true}
                        }
                    }
                    Panel {
                        visible:root.page===15;Layout.fillWidth:true;Layout.leftMargin:22;Layout.rightMargin:22;Layout.preferredHeight:190
                        ColumnLayout{anchors.fill:parent;anchors.margins:16;spacing:12;SectionTitle{label:"Security state"}
                            Txt{text:root.stopped?"Emergency stop active":"Review all permissions";font.pixelSize:22;color:root.stopped?"#ff9e97":root.accent}
                            Small{text:"This is a preview only. Real permissions remain unchanged.";Layout.fillWidth:true;wrapMode:Text.WordWrap}
                            B{text:root.stopped?"Review reset":"Stop preview";danger:true;onClicked:root.stopped?stopDialog.open():root.stopped=true}
                            Item{Layout.fillHeight:true}
                        }
                    }
                    Panel {
                        visible:root.page!==0;Layout.fillWidth:true;Layout.leftMargin:22;Layout.rightMargin:22;Layout.preferredHeight:265
                        ColumnLayout {
                            anchors.fill:parent;anchors.margins:16;spacing:8
                            SectionTitle{label:"Workspace controls"}
                            Repeater{model:root.sections[root.page][3]
                                Rectangle {
                                    Layout.fillWidth:true;Layout.preferredHeight:43;radius:8;color:"#192837";border.color:root.line
                                    RowLayout {anchors.fill:parent;anchors.margins:10;Ico{name:root.sections[root.page][1];Layout.preferredWidth:16;Layout.preferredHeight:16}Txt{text:modelData;Layout.fillWidth:true}Small{text:"Review"}Ico{name:"chevron-right";Layout.preferredWidth:16;Layout.preferredHeight:16}}
                                    MouseArea{anchors.fill:parent;cursorShape:Qt.PointingHandCursor;onClicked:root.review(modelData)}
                                }}
                            Item{Layout.fillHeight:true}
                        }
                    }
                    Panel {
                        visible:root.page===0 && !root.cinema;Layout.fillWidth:true;Layout.leftMargin:22;Layout.rightMargin:22;Layout.preferredHeight:70
                        RowLayout{anchors.fill:parent;anchors.margins:14;Ico{name:"shield-check";Layout.preferredWidth:23;Layout.preferredHeight:23}ColumnLayout{Layout.fillWidth:true;Txt{text:"Privacy and permissions";font.weight:Font.DemiBold}Small{text:"Review what AYAT can access before enabling tools."}}B{text:"Security";onClicked:root.navigate(15)}}
                    }
                    Rectangle {visible:root.feedback.length>0;Layout.fillWidth:true;Layout.preferredHeight:50;Layout.leftMargin:22;Layout.rightMargin:22;radius:8;color:"#253c42";Txt{anchors.fill:parent;anchors.margins:12;text:root.feedback;wrapMode:Text.WordWrap;font.pixelSize:13}}
                    Item{Layout.preferredHeight:14}
                }
            }
            Rectangle {
                visible:root.showRail && !root.cinema;Layout.fillHeight:true;Layout.preferredWidth:1;color:root.line
            }
            Rectangle {
                visible:root.showRail && !root.cinema;Layout.preferredWidth:340;Layout.fillHeight:true;color:"#101a25"
                ColumnLayout {
                    anchors.fill:parent;anchors.margins:16;spacing:12
                    RowLayout{Txt{text:"Conversation";font.pixelSize:19;font.weight:Font.DemiBold;Layout.fillWidth:true}Ico{name:"message-circle";Layout.preferredWidth:19;Layout.preferredHeight:19}}
                    RowLayout{B{text:"Chat";chosen:tabs.currentIndex===0;onClicked:tabs.currentIndex=0;Layout.fillWidth:true}B{text:"Activity";chosen:tabs.currentIndex===1;onClicked:tabs.currentIndex=1;Layout.fillWidth:true}B{text:"Logs";chosen:tabs.currentIndex===2;onClicked:tabs.currentIndex=2;Layout.fillWidth:true}}
                    StackLayout {
                        id:tabs;Layout.fillHeight:true;Layout.fillWidth:true
                        ColumnLayout {
                            spacing:12
                            Small{text:"TODAY · DESIGN PREVIEW";Layout.topMargin:10;Layout.alignment:Qt.AlignHCenter}
                            Panel {Layout.fillWidth:true;Layout.preferredHeight:130;color:"#1b303a";ColumnLayout{anchors.fill:parent;anchors.margins:15;Txt{text:"AYAT";font.pixelSize:12;color:root.accent;font.weight:Font.DemiBold}Txt{text:"I'm here when you need me. What would you like to work on?";font.pixelSize:16;wrapMode:Text.WordWrap;Layout.fillWidth:true}Small{text:"Example greeting · not generated live"}}}
                            Panel{Layout.fillWidth:true;Layout.preferredHeight:120;ColumnLayout{anchors.fill:parent;anchors.margins:12;Txt{text:"Quick actions";font.weight:Font.DemiBold}B{text:"Explore world awareness";iconName:"globe";Layout.fillWidth:true;onClicked:root.navigate(5)}B{text:"Review my schedule";iconName:"calendar";Layout.fillWidth:true;onClicked:root.navigate(17)}}}
                            Item{Layout.fillHeight:true}
                        }
                        ColumnLayout{Small{text:"No real tasks connected."}B{text:"Mission workspace";onClicked:root.navigate(10)}Item{Layout.fillHeight:true}}
                        ColumnLayout{Small{text:"No runtime log attached."}B{text:"System diagnostics";onClicked:root.navigate(14)}Item{Layout.fillHeight:true}}
                    }
                    Small{text:root.stopped?"Emergency stop preview active. Draft retained.":"Design only — text will not be executed.";color:root.stopped?"#ffaaa5":root.subtle;Layout.fillWidth:true;wrapMode:Text.WordWrap}
                    Panel {
                        Layout.fillWidth:true;Layout.preferredHeight:112;color:"#182633"
                        ColumnLayout{anchors.fill:parent;anchors.margins:9;spacing:5
                            TextArea{id:command;objectName:"commandDraft";text:root.draft;onTextChanged:root.draft=text;placeholderText:"Ask AYAT anything…";placeholderTextColor:root.subtle;color:root.ink;wrapMode:TextEdit.Wrap;Layout.fillWidth:true;Layout.fillHeight:true;background:Rectangle{color:"transparent"}}
                            RowLayout{Layout.fillWidth:true;B{text:"";iconName:"mic";chosen:!root.muted;implicitWidth:34;onClicked:root.muted=!root.muted}B{text:"";iconName:"camera";implicitWidth:34;onClicked:root.review("Camera permission")}Item{Layout.fillWidth:true}B{objectName:"commandPreview";text:"Preview";primary:true;iconName:"send";enabled:!root.stopped && root.draft.length>0;onClicked:root.review("Command draft preserved")}}
                        }
                    }
                }
            }
        }
        Rectangle {
            Layout.fillWidth:true;Layout.preferredHeight:55;color:"#131f2a";border.color:root.line
            RowLayout {
                anchors.fill:parent;anchors.leftMargin:18;anchors.rightMargin:18;spacing:10
                B{text:root.muted?"Mic off":"Mic on";iconName:"mic";chosen:!root.muted;onClicked:root.muted=!root.muted}
                B{text:root.speaker?"Speaker on":"Speaker off";iconName:"volume-2";chosen:root.speaker;onClicked:root.speaker=!root.speaker}
                B{text:"Camera";iconName:"camera";onClicked:root.navigate(7)}
                B{text:"Privacy";iconName:"lock";onClicked:root.navigate(15)}
                Item{Layout.fillWidth:true}
                Small{text:"VISUAL STATE";visible:root.width>=1000}
                ComboBox{ id: stateBox; model:["Standby","Listening","Thinking","Speaking"];currentIndex:root.stateIndex;onActivated:root.stateIndex=currentIndex;implicitWidth:124;implicitHeight:38; background:Rectangle{radius:8;color:"#192735";border.color:root.line} contentItem:Txt{text:stateBox.displayText;verticalAlignment:Text.AlignVCenter;leftPadding:10;rightPadding:25;font.pixelSize:13} }
                B{text:root.motion?"Motion on":"Motion off";onClicked:root.motion=!root.motion;visible:root.width>=1000}
                B{text:"Settings";iconName:"settings";onClicked:root.navigate(16)}
            }
        }
    }
}
