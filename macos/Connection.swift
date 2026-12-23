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

// Only press the close button of a verified Apple captive window. Never quit the process.
func closeCampusWindow(_ link: Link) {
    guard link.wifi, AXIsProcessTrusted(),
          let app = NSRunningApplication.runningApplications(withBundleIdentifier:
            "com.apple.CaptiveNetworkAssistant").first,
          app.bundleURL?.path == "/System/Library/CoreServices/Captive Network Assistant.app" else { return }
    let root = AXUIElementCreateApplication(app.processIdentifier)
    AXUIElementSetMessagingTimeout(root, 0.25)
    guard let windows = attribute(root, "AXWindows") as? [AXUIElement], windows.count == 1,
          let window = windows.first else { return }
    var queue = [window]
    for _ in 0..<60 {
        guard let node = queue.popLast() else { return }
        if attribute(node, "AXRole") as? String == "AXWebArea" {
            guard let url = attribute(node, "AXURL") as? URL, campusPage(url),
                  let button = attribute(window, "AXCloseButton"),
                  CFGetTypeID(button) == AXUIElementGetTypeID(),
                  Link.current() == link, !app.isTerminated else { return }
            AXUIElementPerformAction(button as! AXUIElement, kAXPressAction as CFString)
            return
        }
        queue += attribute(node, "AXChildren") as? [AXUIElement] ?? []
    }
}

final class ConnectionEvents {
    private let location = CLLocationManager()
    private let notifications = UNUserNotificationCenter.current()
    private var pending: Link?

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
                    case 66: self.pending = Link.current() // B: before campus login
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
        let content = UNMutableNotificationContent()
        content.title = "校园网已连接"
        content.body = link.label
        notifications.add(UNNotificationRequest(identifier: "campus-connected",
                                                 content: content, trigger: nil))
        DispatchQueue.global(qos: .utility).async { closeCampusWindow(link) }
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

func reportLink() {
    guard let link = Link.current(),
          let name = link.wifi ? link.ssid : link.service,
          !name.isEmpty, name != "<redacted>" else { return }
    let fields = ["device": link.device, "ip": link.address, "router": link.router,
                  "kind": link.wifi ? "Wi-Fi" : "以太网", "name": name]
    if let data = try? JSONEncoder().encode(fields) {
        FileHandle.standardOutput.write(data)
    }
}
