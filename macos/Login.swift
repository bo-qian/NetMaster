import AppKit

// Only communicate with the parent through anonymous pipes.
func isPipe(_ fd: Int32) -> Bool {
    var info = stat()
    return fstat(fd, &info) == 0 && (info.st_mode & S_IFMT) == S_IFIFO
}

let updateSmoke = CommandLine.arguments.dropFirst().elementsEqual(["--smoke-update"])
let saveSmoke = CommandLine.arguments.dropFirst().elementsEqual(["--smoke-save"])
let saveOnly = saveSmoke || CommandLine.arguments.dropFirst().elementsEqual(["--save-only"])
let smoke = saveSmoke || updateSmoke || CommandLine.arguments.dropFirst().elementsEqual(["--smoke"])
guard smoke || ((CommandLine.arguments.count == 1 || saveOnly) && isPipe(0) && isPipe(1)) else { exit(2) }
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
app.finishLaunching()
let alert = NSAlert()
alert.messageText = "NetMaster · 校园网登录"
alert.informativeText = "上海大学  ·  shu\n学校门户使用 HTTP，请仅在可信校园网登录。保存后将使用该账号自动重连。"
if let icon = Bundle.main.url(forResource: "NetMaster", withExtension: "icns").flatMap({ NSImage(contentsOf: $0) }) {
    app.applicationIconImage = icon
    alert.icon = icon
}
let panel = NSView(frame: NSRect(x: 0, y: 0, width: 330, height: 176))
// AppKit shares the field editor. Reset the restriction for the account field.
func configureEditor(_ field: NSTextField, password: Bool) {
    guard let editor = field.currentEditor() as? NSTextView else { return }
    editor.allowedInputSourceLocales = password ? [NSAllRomanInputSourcesLocaleIdentifier] : nil
    editor.isAutomaticQuoteSubstitutionEnabled = false
    editor.isAutomaticDashSubstitutionEnabled = false
    editor.isAutomaticSpellingCorrectionEnabled = false
}
final class LoginField: NSTextField {
    var isPassword = false
    override func becomeFirstResponder() -> Bool {
        let result = super.becomeFirstResponder()
        configureEditor(self, password: isPassword)
        return result
    }
}
final class SecretField: NSSecureTextField {
    override func becomeFirstResponder() -> Bool {
        let result = super.becomeFirstResponder()
        configureEditor(self, password: true)
        return result
    }
}
let account = LoginField(frame: NSRect(x: 0, y: 129, width: 330, height: 24))
if !smoke || updateSmoke {
    let input = updateSmoke ? Data("fixture".utf8) : FileHandle.standardInput.readDataToEndOfFile()
    if !input.isEmpty {
        guard let name = String(data: input, encoding: .utf8) else { exit(2) }
        account.stringValue = name
        account.isEditable = false
        alert.messageText = "NetMaster · 更新已保存的密码"
    }
}
let password = SecretField(frame: NSRect(x: 0, y: 70, width: 330, height: 24))
for (field, title) in [(account, "校园网账号"), (password as NSTextField, "密码")] {
    let label = NSTextField(labelWithString: title)
    label.sizeToFit()
    label.setFrameOrigin(NSPoint(x: 0, y: field.frame.maxY + 3))
    field.setAccessibilityLabel(title)
    field.cell?.usesSingleLineMode = true
    panel.addSubview(label)
    panel.addSubview(field)
}
final class PasswordVisibility: NSObject {
    let masked: NSSecureTextField
    let plain: LoginField
    var active: NSTextField { masked.isHidden ? plain : masked }

    init(_ field: NSSecureTextField) {
        masked = field
        plain = LoginField(frame: field.frame)
        plain.isPassword = true
        super.init()
        plain.isHidden = true
        plain.cell?.usesSingleLineMode = true
        plain.setAccessibilityLabel("明文密码")
        field.superview?.addSubview(plain)
    }

    @objc func toggle(_ button: NSButton) {
        let source = active
        let target: NSTextField = button.state == .on ? plain : masked
        guard source !== target else { return }
        let window = source.window
        window?.makeFirstResponder(nil)
        target.stringValue = source.stringValue
        source.stringValue = ""
        source.isHidden = true
        target.isHidden = false
        window?.makeFirstResponder(target)
        if let editor = target.currentEditor() as? NSTextView {
            editor.isAutomaticQuoteSubstitutionEnabled = false
            editor.isAutomaticDashSubstitutionEnabled = false
            editor.isAutomaticSpellingCorrectionEnabled = false
            editor.setSelectedRange(NSRange(location: editor.string.utf16.count, length: 0))
        }
    }
}
let visibility = PasswordVisibility(password)
let reveal = NSButton(checkboxWithTitle: "显示密码", target: visibility, action: #selector(PasswordVisibility.toggle(_:)))
reveal.frame = NSRect(x: 0, y: 32, width: 160, height: 24)
panel.addSubview(reveal)
let remember = NSButton(checkboxWithTitle: "保存到 macOS 钥匙串，用于自动重连", target: nil, action: nil)
remember.state = .on
remember.frame = NSRect(x: 0, y: 4, width: 330, height: 24)
panel.addSubview(remember)
alert.accessoryView = panel
if saveOnly {
    alert.messageText = "NetMaster · 保存账号"
    alert.informativeText = "仅保存到本机钥匙串，不注销或验证账号。守护将在需要校园网认证时使用该账号。"
    remember.state = .on
    remember.isEnabled = false
}
let submit = alert.addButton(withTitle: saveOnly ? "保存" : "登录")
let cancel = alert.addButton(withTitle: "取消")
cancel.keyEquivalent = "\u{1b}"
alert.window.initialFirstResponder = account.isEditable ? account : password
account.nextKeyView = password
password.nextKeyView = reveal
visibility.plain.nextKeyView = reveal
reveal.nextKeyView = remember
app.activate(ignoringOtherApps: true)
if smoke {
    if updateSmoke {
        guard !account.isEditable, account.stringValue == "fixture" else { exit(7) }
    } else { account.stringValue = "fixture" }
    password.stringValue = "demo"
    DispatchQueue.main.asyncAfter(deadline: .now() + 0.7) {
        if !alert.window.isVisible { exit(3) }
        alert.window.makeFirstResponder(password)
        guard (password.currentEditor() as? NSTextView)?.allowedInputSourceLocales == [NSAllRomanInputSourcesLocaleIdentifier] else { exit(8) }
        reveal.performClick(nil)
        guard (visibility.plain.currentEditor() as? NSTextView)?.allowedInputSourceLocales == [NSAllRomanInputSourcesLocaleIdentifier] else { exit(9) }
        guard visibility.active === visibility.plain, visibility.plain.stringValue == "demo" else { exit(5) }
        reveal.performClick(nil)
        guard visibility.active === password, visibility.plain.stringValue.isEmpty else { exit(6) }
        submit.performClick(nil)
    }
}
while true {
    guard alert.runModal() == .alertFirstButtonReturn else { exit(1) }
    let password = visibility.active
    let user = account.stringValue.trimmingCharacters(in: .whitespacesAndNewlines)
    if !user.isEmpty && !password.stringValue.isEmpty {
        if smoke { exit(user == "fixture" && password.stringValue == "demo" ? 0 : 4) }
        let values: [String: Any] = ["user": user, "password": password.stringValue, "save": remember.state == .on]
        let payload = try JSONSerialization.data(withJSONObject: values)
        password.stringValue = ""
        FileHandle.standardOutput.write(payload)
        break
    }
    alert.informativeText = "请输入账号和密码。"
    alert.window.initialFirstResponder = user.isEmpty ? account : password
}
