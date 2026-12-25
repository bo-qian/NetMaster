import AppKit
import SystemConfiguration

// The UI thread and embedded Python exchange only single-byte events.
@main
final class NetMaster: NSObject, NSApplicationDelegate {
    private let connections = ConnectionEvents()
    private var store: SCDynamicStore?
    private var tokens: [NSObjectProtocol] = []
    private var channel: FileHandle?

    private static func installIfNeeded() -> Bool {
        let bundle = Bundle.main
        guard let setup = bundle.resourceURL?.appendingPathComponent("setup/install.sh"),
              FileManager.default.fileExists(atPath: setup.path) else { return true }
        let home = FileManager.default.homeDirectoryForCurrentUser
        let installed = home.appendingPathComponent("Applications/NetMaster.app")
        if bundle.bundleURL.standardizedFileURL.path == installed.standardizedFileURL.path,
           FileManager.default.isExecutableFile(atPath: home.appendingPathComponent(".netmaster/python.sh").path) {
            return true
        }
        let alert = NSAlert()
        alert.messageText = "安装 NetMaster"
        alert.informativeText = "安装到 ~/Applications，保留账号和日志。\n\n首次使用请在面板按 4 配置账号。以后可在终端输入 netmaster 打开面板。"
        alert.addButton(withTitle: "安装并打开")
        alert.addButton(withTitle: "取消")
        NSApp.activate(ignoringOtherApps: true)
        guard alert.runModal() == .alertFirstButtonReturn else { return false }
        let task = Process()
        task.executableURL = URL(fileURLWithPath: "/bin/bash")
        task.arguments = [setup.path]
        do {
            try task.run()
            task.waitUntilExit()
            if task.terminationStatus == 0 { return true }
        } catch { NSLog("NetMaster installer could not start") }
        let failure = NSAlert()
        failure.messageText = "安装未完成"
        failure.informativeText = "请确认应用程序目录可写，或使用源码安装。"
        failure.runModal()
        return false
    }

    private static func openPanel() {
        guard installIfNeeded() else { return }
        let script = Bundle.main.url(forResource: "NetMaster", withExtension: "command")!
        NSWorkspace.shared.open(script)
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows: Bool) -> Bool {
        Self.openPanel()
        return false
    }

    func send(_ event: UInt8) {
        guard let fd = channel?.fileDescriptor else { return }
        var byte = event
        _ = Darwin.send(fd, &byte, 1, MSG_DONTWAIT)
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        var pair: [Int32] = [-1, -1]
        guard socketpair(AF_UNIX, SOCK_STREAM, 0, &pair) == 0 else { exit(1) }
        for fd in pair { _ = fcntl(fd, F_SETFD, FD_CLOEXEC) }
        let native = FileHandle(fileDescriptor: pair[0], closeOnDealloc: true)
        channel = native
        let center = NSWorkspace.shared.notificationCenter
        tokens = [NSWorkspace.didWakeNotification, NSWorkspace.screensDidWakeNotification].map {
            center.addObserver(forName: $0, object: nil, queue: .main) { [weak self] _ in self?.send(87) }
        }
        let patterns = ["State:/Network/Interface/[^/]+/IPv4", "State:/Network/Global/IPv4"]
        store = SCDynamicStoreCreate(nil, "NetMaster" as CFString, { _, _, _ in
            (NSApp.delegate as? NetMaster)?.send(78)
        }, nil)
        if let store = store, SCDynamicStoreSetNotificationKeys(store, nil, patterns as CFArray) {
            _ = SCDynamicStoreSetDispatchQueue(store, .main)
        }
        connections.start(channel: native)
        let fd = pair[1]
        let worker = Thread { exit(runDaemon(fd)) }
        worker.stackSize = 8 * 1024 * 1024
        worker.start()
    }

    static func main() {
        let action = CommandLine.arguments.dropFirst().first
        if action == "validate" { exit(runDaemon(-1)) }
        let app = NSApplication.shared
        if action == "--link" { reportLink(); return }
        if action == "--campus-link" { reportLink(campusCandidate()); return }
        if action == "--dismiss-campus" { dismissCampus(); return }
        if action == "--access" { reportAccess(); return }
        guard action == "run" else { openPanel(); return }
        let delegate = NetMaster()
        app.delegate = delegate
        withExtendedLifetime(delegate) { app.run() }
    }
}
