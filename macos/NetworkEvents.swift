import AppKit
import SystemConfiguration

// Send only event types, never network details. Exit if the daemon disappears.
func notify(_ event: String) {
    FileHandle.standardOutput.write(Data(event.utf8))
}
let app = NSApplication.shared
let center = NSWorkspace.shared.notificationCenter
let tokens = [NSWorkspace.didWakeNotification, NSWorkspace.screensDidWakeNotification].map {
    center.addObserver(forName: $0, object: nil, queue: .main) { _ in notify("W") }
}
let patterns = ["State:/Network/Interface/[^/]+/IPv4", "State:/Network/Global/IPv4"]
guard let store = SCDynamicStoreCreate(nil, "NetMaster" as CFString,
    { _, _, _ in notify("N") }, nil),
    SCDynamicStoreSetNotificationKeys(store, nil, patterns as CFArray),
    SCDynamicStoreSetDispatchQueue(store, .main) else { exit(1) }
let parent = getppid()
Timer.scheduledTimer(withTimeInterval: 10, repeats: true) { _ in
    if parent == 1 || getppid() != parent { exit(0) }
}
notify("R")
app.run()
