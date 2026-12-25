import AppKit
import CoreLocation
import CoreWLAN
import SystemConfiguration
import UserNotifications

struct Link: Equatable {
    let device, address, router, service: String
    let ssid: String?
    let wifi: Bool

    static func current() -> Link? {
        func state(_ key: String) -> [String: Any] {
            SCDynamicStoreCopyValue(nil, ("State:/Network/" + key) as CFString) as? [String: Any] ?? [:]
        }
        let global = state("Global/IPv4")
        guard let device = global["PrimaryInterface"] as? String,
              let id = global["PrimaryService"] as? String,
              let router = global["Router"] as? String,
              let ip = (state("Interface/\(device)/IPv4")["Addresses"] as? [String])?.first,
              let prefs = SCPreferencesCreate(nil, "NetMaster" as CFString, nil),
              let service = SCNetworkServiceCopy(prefs, id as CFString),
              let interface = SCNetworkServiceGetInterface(service),
              let type = SCNetworkInterfaceGetInterfaceType(interface) as String? else { return nil }
        let wifi = type == kSCNetworkInterfaceTypeIEEE80211 as String
        guard wifi || type == kSCNetworkInterfaceTypeEthernet as String else { return nil }
        let ssid = wifi ? CWWiFiClient.shared().interface(withName: device)?.ssid() : nil
        return Link(device: device, address: ip, router: router,
                    service: SCNetworkServiceGetName(service) as String? ?? device,
                    ssid: ssid, wifi: wifi)
    }

    // While the captive sheet is open macOS can withhold Global/IPv4.
    // This fallback is only for window identification, never for submitting credentials.
    static func captive() -> Link? {
        guard let wifi = CWWiFiClient.shared().interface(), let device = wifi.interfaceName,
              let name = wifi.ssid(), !name.isEmpty, name != "<redacted>" else { return nil }
        let global = SCDynamicStoreCopyValue(nil, "State:/Network/Global/IPv4" as CFString) as? [String: Any]
        if let primary = global?["PrimaryInterface"] as? String, primary != device { return nil }
        func option(_ args: [String]) -> String? {
            let p = Process(), output = Pipe()
            p.executableURL = URL(fileURLWithPath: "/usr/sbin/ipconfig")
            p.arguments = args
            p.standardOutput = output
            p.standardError = FileHandle.nullDevice
            do { try p.run() } catch { return nil }
            let data = output.fileHandleForReading.readDataToEndOfFile()
            p.waitUntilExit()
            guard p.terminationStatus == 0 else { return nil }
            return String(data: data, encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines)
        }
        guard let ip = option(["getifaddr", device]), !ip.isEmpty,
              let router = option(["getoption", device, "router"]), !router.isEmpty,
              wifi.ssid() == name else { return nil }
        return Link(device: device, address: ip, router: router, service: device, ssid: name, wifi: true)
    }

    var label: String {
        let name = ssid ?? "\(service) (\(device))"
        return (wifi ? "Wi-Fi：" : "以太网：") + name.components(separatedBy: .controlCharacters).joined()
    }
}

func campusPage(_ url: URL) -> Bool {
    guard let parts = URLComponents(url: url, resolvingAgainstBaseURL: false) else { return false }
    return parts.scheme == "http" && parts.host == "10.10.9.9" &&
        (parts.port == nil || parts.port == 80) && parts.user == nil && parts.password == nil &&
        ["/eportal/index.jsp", "/eportal/success.jsp"].contains(parts.path.lowercased())
}

private func attribute(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    guard AXUIElementCopyAttributeValue(node, key as CFString, &value) == .success else { return nil }
    return value
}

func campusLoginPage(_ url: URL) -> Bool {
    campusPage(url) && url.path.lowercased() == "/eportal/index.jsp" &&
        URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems?.contains {
            $0.name.lowercased() == "wlanuserip" && !($0.value ?? "").isEmpty
        } == true
}

func campusCandidate() -> Link? {
    guard AXIsProcessTrusted(), !NSRunningApplication.runningApplications(
        withBundleIdentifier: "com.apple.CaptiveNetworkAssistant").isEmpty else { return nil }
    return Link.captive()
}

func dismissCampus() {
    let input = FileHandle.standardInput.readDataToEndOfFile()
    guard let expected = try? JSONDecoder().decode([String:String].self, from: input),
          let link = campusCandidate(), let name = link.ssid,
          expected == ["kind":"Wi-Fi", "name":name, "ip":link.address,
                       "device":link.device, "router":link.router],
          closeCampusWindow(link, early: true) else { return }
    print("closed")
}

// Only press the close button of a verified Apple captive window. Never quit the process.
func closeCampusWindow(_ link: Link, early: Bool = false) -> Bool {
    guard link.wifi, let ssid = link.ssid, !ssid.isEmpty, ssid != "<redacted>",
          (early || Link.current() == link), AXIsProcessTrusted(),
          let app = NSRunningApplication.runningApplications(withBundleIdentifier:
            "com.apple.CaptiveNetworkAssistant").first,
          app.bundleURL?.path == "/System/Library/CoreServices/Captive Network Assistant.app" else { return false }
    let root = AXUIElementCreateApplication(app.processIdentifier)
    AXUIElementSetMessagingTimeout(root, 0.25)
    guard let windows = attribute(root, "AXWindows") as? [AXUIElement], windows.count == 1,
          let window = windows.first else { return false }
    var queue = [window]
    for _ in 0..<60 {
        guard let node = queue.popLast() else { return false }
        if attribute(node, "AXRole") as? String == "AXWebArea" {
            let raw = attribute(node, "AXURL")
            guard let url = (raw as? URL) ?? (raw as? String).flatMap({ URL(string: $0) }),
                  (early ? campusLoginPage(url) : campusPage(url)),
                  let button = attribute(window, "AXCloseButton"),
                  CFGetTypeID(button) == AXUIElementGetTypeID(),
                  (early ? Link.captive() : Link.current()) == link, !app.isTerminated else { return false }
            return AXUIElementPerformAction(button as! AXUIElement, kAXPressAction as CFString) == .success
        }
        queue += attribute(node, "AXChildren") as? [AXUIElement] ?? []
    }
    return false
}

final class ConnectionEvents {
    private let location = CLLocationManager()
    private let notifications = UNUserNotificationCenter.current()
    private var pending: Link?
    private var dismissed = false

    func start(channel: FileHandle) {
        notifications.requestAuthorization(options: [.alert]) { _, _ in }
        if Link.current()?.wifi == true && location.authorizationStatus == .notDetermined {
            location.requestWhenInUseAuthorization()
        }
        channel.readabilityHandler = { handle in
            let data = handle.availableData
            if data.isEmpty { handle.readabilityHandler = nil; return }
            DispatchQueue.main.async {
                for byte in data {
                    switch byte {
                    case 66, 98: self.dismissed = byte == 98; self.pending = Link.current() // B: before campus login
                    case 83: self.connected()             // S: verified success
                    default: break
                    }
                }
            }
        }
    }

    private func connected() {
        defer { pending = nil }
        guard let link = pending, link == Link.current() else { return }
        // The portal may finish loading just after connectivity returns.
        // Recheck the link and the Apple window on every attempt.
        if link.wifi && !dismissed {
            DispatchQueue.global(qos: .userInitiated).async {
                let start = ProcessInfo.processInfo.systemUptime
                for delay in [0.0, 0.35, 0.75] {
                    if delay > 0 { Thread.sleep(forTimeInterval: delay) }
                    guard ProcessInfo.processInfo.systemUptime - start < 2 else { return }
                    if closeCampusWindow(link) { return }
                }
            }
        }
        let content = UNMutableNotificationContent()
        content.title = "校园网已连接"
        content.body = link.label
        notifications.add(UNNotificationRequest(identifier: "campus-connected",
                                                 content: content, trigger: nil))
    }
}

// Local diagnostics return permission states, never the network name or address.
func reportAccess() {
    let link = Link.current()
    print("wifi=\(link?.wifi == true) ssid=\(link?.ssid != nil) accessibility=\(AXIsProcessTrusted()) location=\(CLLocationManager().authorizationStatus.rawValue)")
    UNUserNotificationCenter.current().getNotificationSettings { settings in
        print("notifications=\(settings.authorizationStatus.rawValue)")
        exit(0)
    }
    RunLoop.main.run()
}

func reportLink(_ candidate: Link? = Link.current()) {
    guard let link = candidate,
          let name = link.wifi ? link.ssid : link.service,
          !name.isEmpty, name != "<redacted>" else { return }
    let fields = ["device": link.device, "ip": link.address, "router": link.router,
                  "kind": link.wifi ? "Wi-Fi" : "以太网", "name": name]
    if let data = try? JSONEncoder().encode(fields) {
        FileHandle.standardOutput.write(data)
    }
}
