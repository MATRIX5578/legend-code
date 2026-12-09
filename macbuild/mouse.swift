import CoreGraphics
import Foundation
let a = CommandLine.arguments
let p = CGPoint(x: Double(a[2])!, y: Double(a[3])!)
func post(_ t: CGEventType) { CGEvent(mouseEventSource: nil, mouseType: t, mouseCursorPosition: p, mouseButton: .left)?.post(tap: .cghidEventTap) }
if a[1] == "move" { post(.mouseMoved) }
if a[1] == "click" { post(.mouseMoved); usleep(80000); post(.leftMouseDown); usleep(60000); post(.leftMouseUp) }
