import Cocoa
import WebKit
import Foundation
import Darwin

@main
enum ShenggaoMain {
    static func main() {
        let app = NSApplication.shared
        let delegate = AppDelegate()
        app.delegate = delegate
        app.setActivationPolicy(.regular)
        app.run()
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate, WKUIDelegate, WKNavigationDelegate {
    private var window: NSWindow?
    private var webView: WKWebView?
    private var serverTask: Process?
    private var startedServer = false
    private let port = 8741
    private var url: URL { URL(string: "http://127.0.0.1:\(port)")! }

    func applicationDidFinishLaunching(_ notification: Notification) {
        buildMenu()
        // Always take a fresh server so leftover processes cannot linger,
        // and so updated project code is actually loaded.
        stopServer(includingOrphans: true)
        if !ensureServer() {
            return
        }
        showWindow()
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if !flag {
            window?.makeKeyAndOrderFront(nil)
        }
        return true
    }

    func applicationWillTerminate(_ notification: Notification) {
        stopServer(includingOrphans: true)
    }

    private func projectRoot() -> URL? {
        let home = FileManager.default.homeDirectoryForCurrentUser
        let marker = home.appendingPathComponent("Library/Application Support/shenggao/project-path.txt")
        if let text = try? String(contentsOf: marker, encoding: .utf8) {
            let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
            if !trimmed.isEmpty {
                let url = URL(fileURLWithPath: trimmed)
                if FileManager.default.isExecutableFile(atPath: url.appendingPathComponent("start.sh").path) {
                    return url
                }
            }
        }
        let fallback = home.appendingPathComponent("Documents/ChatGPT/项目/shenggao")
        if FileManager.default.isExecutableFile(atPath: fallback.appendingPathComponent("start.sh").path) {
            return fallback
        }
        return nil
    }

    private func serverIsUp() -> Bool {
        var request = URLRequest(url: url)
        request.timeoutInterval = 1.5
        request.httpMethod = "GET"
        let sem = DispatchSemaphore(value: 0)
        var ok = false
        URLSession.shared.dataTask(with: request) { _, response, _ in
            if let http = response as? HTTPURLResponse, (200..<500).contains(http.statusCode) {
                ok = true
            }
            sem.signal()
        }.resume()
        _ = sem.wait(timeout: .now() + 2)
        return ok
    }

    private func pidsListening() -> [pid_t] {
        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: "/usr/sbin/lsof")
        proc.arguments = ["-nP", "-t", "-iTCP:127.0.0.1:\(port)", "-sTCP:LISTEN"]
        let pipe = Pipe()
        proc.standardOutput = pipe
        proc.standardError = FileHandle.nullDevice
        do {
            try proc.run()
        } catch {
            return []
        }
        proc.waitUntilExit()
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        let text = String(data: data, encoding: .utf8) ?? ""
        return text.split(whereSeparator: { $0.isNewline }).compactMap { pid_t($0.trimmingCharacters(in: .whitespacesAndNewlines)) }
    }

    private func stopServer(includingOrphans: Bool) {
        if let task = serverTask, task.isRunning {
            let pid = task.processIdentifier
            kill(pid, SIGTERM)
            let deadline = Date().addingTimeInterval(2)
            while task.isRunning && Date() < deadline {
                Thread.sleep(forTimeInterval: 0.05)
            }
            if task.isRunning {
                kill(pid, SIGKILL)
                task.waitUntilExit()
            }
        }
        serverTask = nil
        startedServer = false
        if includingOrphans {
            let first = pidsListening()
            for pid in first {
                kill(pid, SIGTERM)
            }
            let deadline = Date().addingTimeInterval(2)
            while Date() < deadline && !pidsListening().isEmpty {
                Thread.sleep(forTimeInterval: 0.05)
            }
            for pid in pidsListening() {
                kill(pid, SIGKILL)
            }
        }
    }

    private func logDirectory() -> URL {
        let dir = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Logs/声稿")
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir
    }

    @discardableResult
    private func ensureServer() -> Bool {
        guard let root = projectRoot() else {
            alert("找不到声稿程序文件夹。请确认它还在「文稿/ChatGPT/项目/shenggao」。")
            return false
        }
        let venvPython = root.appendingPathComponent(".venv/bin/python").path
        let uvPython = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent(".local/bin/python3.12").path
        let python: String
        if FileManager.default.isExecutableFile(atPath: venvPython) {
            python = venvPython
        } else if FileManager.default.isExecutableFile(atPath: uvPython) {
            python = uvPython
        } else {
            alert("找不到 Python。请先打开一次原来的启动方式，或告诉我帮你检查。")
            return false
        }

        let logFile = logDirectory().appendingPathComponent("server.log")
        FileManager.default.createFile(atPath: logFile.path, contents: nil)
        let logHandle = try? FileHandle(forWritingTo: logFile)
        logHandle?.seekToEndOfFile()

        let task = Process()
        task.executableURL = URL(fileURLWithPath: python)
        task.arguments = ["-m", "shenggao"]
        task.currentDirectoryURL = root
        var env = ProcessInfo.processInfo.environment
        env["SHENGGAO_PORT"] = "\(port)"
        env["PATH"] = "\(root.appendingPathComponent(".venv/bin").path):\(FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".local/bin").path):" + (env["PATH"] ?? "")
        task.environment = env
        if let logHandle {
            task.standardOutput = logHandle
            task.standardError = logHandle
        }
        do {
            try task.run()
        } catch {
            alert("无法启动声稿服务：\(error.localizedDescription)")
            return false
        }
        serverTask = task
        startedServer = true

        let deadline = Date().addingTimeInterval(60)
        while Date() < deadline {
            if !task.isRunning {
                alert("声稿服务启动失败。详细原因在日志里：\n\(logFile.path)")
                startedServer = false
                return false
            }
            if serverIsUp() { return true }
            Thread.sleep(forTimeInterval: 0.3)
        }
        alert("声稿服务启动超时。详细原因在日志里：\n\(logFile.path)")
        return false
    }

    private func showWindow() {
        let config = WKWebViewConfiguration()
        config.preferences.setValue(true, forKey: "allowFileAccessFromFileURLs")
        let webView = WKWebView(frame: .zero, configuration: config)
        webView.uiDelegate = self
        webView.navigationDelegate = self
        webView.load(URLRequest(url: url))
        self.webView = webView

        let window = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 1100, height: 760),
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        window.title = "声稿"
        window.contentView = webView
        window.center()
        window.makeKeyAndOrderFront(nil)
        self.window = window
    }

    private func buildMenu() {
        let mainMenu = NSMenu()
        let appItem = NSMenuItem()
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "隐藏声稿", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "退出声稿", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu
        mainMenu.addItem(appItem)

        let editItem = NSMenuItem()
        let editMenu = NSMenu(title: "编辑")
        editMenu.addItem(withTitle: "剪切", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        editMenu.addItem(withTitle: "拷贝", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        editMenu.addItem(withTitle: "粘贴", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        editMenu.addItem(withTitle: "全选", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = editMenu
        mainMenu.addItem(editItem)
        NSApp.mainMenu = mainMenu
    }

    private func alert(_ message: String) {
        let alert = NSAlert()
        alert.messageText = "声稿无法打开"
        alert.informativeText = message
        alert.alertStyle = .warning
        alert.addButton(withTitle: "好")
        alert.runModal()
    }

    @available(macOS 12.0, *)
    func webView(_ webView: WKWebView,
                 requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                 initiatedByFrame frame: WKFrameInfo,
                 type: WKMediaCaptureType,
                 decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(.grant)
    }
}
