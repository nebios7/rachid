import AppKit

final class RunResult {
    let output: String
    let status: Int32

    init(output: String, status: Int32) {
        self.output = output
        self.status = status
    }

    var ok: Bool { status == 0 }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    private var statusItem: NSStatusItem?
    private var menu: NSMenu?
    private var statusMenuItem: NSMenuItem?
    private var lastOutput = "Pas de sortie pour l'instant."
    private var busy = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApplication.shared.setActivationPolicy(.accessory)

        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        item.button?.toolTip = "Rechid - Qwen4-35B-A3B"
        let menu = NSMenu()
        statusItem = item
        self.menu = menu
        item.menu = menu

        rebuildMenu()
        refreshFromDisk()

        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self else { return }
            let result = self.runScript(["status"])
            if !result.ok {
                _ = self.runScript(["start"])
            }
            DispatchQueue.main.async {
                self.lastOutput = result.output
                self.refreshMenu()
            }
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        false
    }

    private var bundleRoot: URL {
        Bundle.main.bundleURL.deletingLastPathComponent().deletingLastPathComponent()
    }

    private var scriptURL: URL {
        bundleRoot.appendingPathComponent("rechid")
    }

    private func runScript(_ args: [String]) -> RunResult {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/bash")
        process.arguments = [scriptURL.path] + args
        process.currentDirectoryURL = bundleRoot
        let out = Pipe()
        let err = Pipe()
        process.standardOutput = out
        process.standardError = err
        do {
            try process.run()
        } catch {
            return RunResult(output: "Impossible de lancer \(scriptURL.path): \(error)", status: 127)
        }
        process.waitUntilExit()
        let stdout = String(data: out.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
        let stderr = String(data: err.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
        let combined = stdout + (stderr.isEmpty ? "" : "\n" + stderr)
        return RunResult(output: combined.trimmingCharacters(in: .newlines), status: process.terminationStatus)
    }

    private func refreshFromDisk() {
        let result = runScript(["status"])
        lastOutput = result.output
    }

    private func rebuildMenu() {
        guard let menu else { return }
        for item in menu.items {
            menu.removeItem(item)
        }
        statusMenuItem = NSMenuItem(title: "Chargement...", action: nil, keyEquivalent: "")
        statusMenuItem?.isEnabled = false
        menu.addItem(statusMenuItem!)

        menu.addItem(withTitle: "Statut détaillé", action: #selector(showStatus), keyEquivalent: "")
        menu.addItem(withTitle: "Ouvrir la conversation", action: #selector(openChat), keyEquivalent: "o")
        menu.addItem(withTitle: "Arrêter le serveur", action: #selector(stopServer), keyEquivalent: "s")
        menu.addItem(.separator())
        menu.addItem(withTitle: "Quitter Rechid", action: #selector(quitApp), keyEquivalent: "q")
    }

    private func refreshMenu() {
        let running = lastOutput.contains("running on") || lastOutput.contains("ready")
        if busy {
            statusMenuItem?.title = "Statut: travail en cours..."
        } else if running {
            statusMenuItem?.title = "Statut: serveur en cours"
        } else {
            statusMenuItem?.title = "Statut: arrêté"
        }
        rebuildMenu()
    }

    @objc private func showStatus() {
        let alert = NSAlert()
        alert.messageText = "Rechid"
        alert.informativeText = lastOutput.isEmpty ? "Aucune sortie." : lastOutput
        alert.addButton(withTitle: "Fermer")
        alert.runModal()
    }

    @objc private func openChat() {
        guard !busy else { return }
        busy = true
        refreshMenu()
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self else { return }
            let status = self.runScript(["status"])
            var result = status
            if !status.ok {
                result = self.runScript(["start"])
            }
            DispatchQueue.main.async {
                self.busy = false
                self.lastOutput = result.output
                if result.ok {
                    NSWorkspace.shared.open(URL(string: "http://127.0.0.1:8087/")!)
                } else {
                    self.alert("Rechid n'a pas démarré", result.output)
                }
                self.refreshMenu()
            }
        }
    }

    @objc private func stopServer() {
        guard !busy else { return }
        busy = true
        refreshMenu()
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self else { return }
            let result = self.runScript(["stop"])
            DispatchQueue.main.async {
                self.busy = false
                self.lastOutput = result.output
                self.alert("Rechid", result.output)
                self.refreshMenu()
            }
        }
    }

    @objc private func quitApp() {
        NSApp.terminate(nil)
    }

    private func alert(_ title: String, _ text: String) {
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = text
        alert.addButton(withTitle: "OK")
        alert.runModal()
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.run()