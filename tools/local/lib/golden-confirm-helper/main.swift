// pybersdev-golden-confirm
//
// The background app that holds Accessibility and Screen Recording for
// tools/local/golden_confirm.py, so that Terminal holds neither (PYB-94 AC 11). macOS
// judges a program Terminal starts directly by Terminal's grants, so this is an app
// started with `open`, reading one request file and writing one result file.
//
// It performs only the operations named in `HelperOperation` and never runs a script
// or command it is given (PYB-94 AC 15). Every AppleScript it sends is written here,
// and the only values a request places into one are paths, cell names and cell values
// it escapes. An inspector value is only matched against a menu item or typed into a field,
// and a color or a count is parsed before it reaches a script.

import AppKit
import ApplicationServices
import CoreGraphics
import Foundation
import ImageIO
import ScreenCaptureKit
import UniformTypeIdentifiers

let numbersBundleIdentifier = "com.apple.Numbers"
let appleScriptTimeoutSeconds = 60
let windowAttempts = 20
let otherDesktopAttempts = 3
let connectionInvalidError = -609
// How long the automation check waits for Numbers to answer, so a prompt can be seen.
let automationProbeSeconds = 30
let quitTimeoutSeconds = 10
let retryPauseSeconds = 0.5
// A capture stream that failed to start stayed failed through 11 s of 0.5 s retries, 2026-09-22.
let streamRetryPauseSeconds = 2.0
let streamStartFailedError = -3811
// Numbers' blue corner chip, measured 2026-11-10 at (52, 104, 244) in a capture of a golden
// whose duration units Numbers corrected on opening, for PYB-145.
let chipColor = (red: 52, green: 104, blue: 244)
let chipColorTolerance = 28
// At 2x a chip's triangle covers about 150 pixels and half its bounding box, measured the same day.
let chipPixelRange = 40...800
let chipFillRange = 0.3...0.75
// How much of the sheet around a chip its close-up keeps, in points.
let chipContextPoints: CGFloat = 80
// The Numbers this run launched, which the deadline force-quits because nothing else will.
nonisolated(unsafe) var numbersLaunchedByRun: NSRunningApplication?
// The four-character code AppleScript uses for missing value, which Swift does not import.
let missingValueCode: OSType = 0x6D73_6E67

// MARK: Request and result

enum HelperOperation: String, Codable {
    case permissionsCheck
    case documentInspect
    case documentEdit
}

// Every menu item a step may press, each spelled here so a request names none of its own.
enum EditMenuItem: String, Codable {
    case copy
    case paste
    case delete
    case autofillDown
    case undo
    case bold
    case italic

    var path: [String] {
        switch self {
        // Numbers titles it after the action, "Undo Insert Table", so it is matched by prefix.
        case .undo: return ["Edit", "Undo"]
        case .copy: return ["Edit", "Copy"]
        case .paste: return ["Edit", "Paste"]
        case .delete: return ["Edit", "Delete"]
        case .autofillDown: return ["Table", "Autofill Cells", "Autofill Down"]
        case .bold: return ["Format", "Font", "Bold"]
        case .italic: return ["Format", "Font", "Italic"]
        }
    }
}

enum EditCellFormat: String, Codable {
    case checkbox
}

// Every drawable a step may add, each named by the AppleScript class Numbers makes.
enum EditDrawable: String, Codable {
    case textItem = "text item"
    case shape
    case line
    case chart
    case image
}

// Every class of drawable a step may act on, each named by its AppleScript class.
enum EditItemClass: String, Codable {
    case textItem = "text item"
    case shape
    case line
    case chart
    case image
    case group
    case table
    case movie
    case audioClip = "audio clip"
}

// One drawable on the step's sheet: a table by its name, any other by its position among
// its class, counted from one as AppleScript counts. `text` is how its object text must
// begin, so a step acting on the wrong drawable stops rather than measuring it.
struct EditItem: Codable {
    let drawable: EditItemClass
    var index: Int?
    var name: String?
    var text: String?
    // The group holding it, by its position among the sheet's groups, counted from one.
    var group: Int?
}

enum EditAction: String, Codable {
    case select
    case menuPress
    case formatSet
    case valueSet
    case labelSet
    case dataFormatSet
    case tableExtend
    case tableAdd
    case tableDelete
    case drawableAdd
    case drawableSet
    case drawableDelete
    case menuPathPress
    case sheetAdd
    case customFormatEdit
    case cellFillSet
    case cellBackgroundSet
    case tableBandSet
    case tableHeadersSet
    case tableControlSet
    case filterControlSet
    case sortControlSet
    case trackSet
    case trackRead
    case cellsMerge
    case fontSet
    case fontSizeSet
    case textControlSet
    case textColorSet
    case textSelect
    case textType
}

// `document` counts the request's `documentPaths` from zero; the first is the one saved.
struct EditStep: Codable {
    let action: EditAction
    let document: Int
    var sheet: String?
    var table: String?
    var range: String?
    var menuItem: EditMenuItem?
    var format: EditCellFormat?
    var drawable: EditDrawable?
    var value: String?
    var setting: String?
    // A paragraph style's row in Numbers' menu and the rows it lists, as measure resolves them.
    var row: Int?
    var rows: Int?
    // The characters to select, counted as measure counts them, one Right Arrow press each.
    var textStart: Int?
    var textLength: Int?
    // The characters the slice covers, which a copy of the selection must match.
    var text: String?
    // The one drawable a drawableSet or drawableDelete step acts on.
    var items: [EditItem]?
    // A drawable's frame in points, rotation in degrees, opacity in percent and lock.
    var left: Double?
    var top: Double?
    var width: Double?
    var height: Double?
    // The size Numbers shows when it clamps the size set, recorded by a measurement.
    var widthRead: Double?
    var heightRead: Double?
    // What a Table tab field shows when Numbers clamps the value typed into it.
    var valueRead: String?
    var rotation: Int?
    var opacity: Int?
    var locked: Bool?
    // The text VoiceOver reads for an image, its description in Numbers' Arrange tab.
    var description: String?
}

struct CellAddress: Codable {
    let sheet: String
    let table: String
    let cell: String
}

struct TableAddress: Codable {
    let sheet: String
    let table: String
}

struct HelperRequest: Codable {
    let operation: HelperOperation
    let resultPath: String
    let deadlineSeconds: Double
    var documentPath: String?
    var savedCopyPath: String?
    var captureDirectory: String?
    var cells: [CellAddress]?
    var tables: [TableAddress]?
    var maxCaptures: Int?
    // Read each cell through AppleScript alone, with no inspector and no capture.
    var textOnly: Bool?
    var freshNumbers: Bool?
    var documentPaths: [String]?
    var steps: [EditStep]?
    // Stored fills to convert as Numbers' scripting reads a cell's background.
    var colors: [StoredColor]?
    // Where an edit run also exports the document it saved as a PDF.
    var exportPdfPath: String?
}

// A color as a golden stores it: its space, `srgb` or `display-p3`, and its components.
struct StoredColor: Codable {
    let space: String
    let components: [Double]
}

struct HelperProblem: Codable {
    let kind: String
    let detail: String
    let remedy: String
}

struct CellValue: Codable {
    let kind: String
    let text: String
}

struct InspectorElement: Codable {
    let role: String
    let title: String
    let label: String
    var value: String
    var setting: String = ""
}

struct DataFormatControl {
    let element: AXUIElement
    let frame: CGRect
    var reading: InspectorElement
}

struct CellReading: Codable {
    let address: CellAddress
    var formattedValue: String?
    var formula: String?
    var formatKind: String?
    var value: CellValue?
    var dataFormat: [InspectorElement] = []
    var inspectorCapture: String?
}

// A covered cell answers with its anchor's name, which is how the script finds merges.
struct TableReading: Codable {
    let address: TableAddress
    let rowCount: Int
    let columnCount: Int
    let cellNames: [[String]]
    let cellFacts: [[CellFact]]
    // Each row's height, then each column's width, in points as Numbers draws them.
    let rowHeights: [Double]
    let columnWidths: [Double]
}

// What AppleScript answers for one cell without the inspector, so every cell is read.
struct CellFact: Codable {
    let value: CellValue
    let formula: String?
    let formatKind: String?
    // Generic RGB from 0 to 65535, nil where the cell shows no fill, findings-06.
    var background: [Int]?
    // The horizontal alignment Numbers applies, natural reading `auto align`.
    var alignment: String?
}

// A row's height or a column's width as Numbers' scripting reads it, `3` or `B`, and the
// size a step set, nil where the step only read it.
struct TrackReading: Codable {
    let document: Int
    let address: TableAddress
    let track: String
    var sizeSet: Double?
    let sizeRead: Double
}

struct SheetCapture: Codable {
    let sheet: String
    let path: String
}

// Where a chip sits, in points from the capture's top-left, and its close-up.
struct ChipCapture: Codable {
    let sheet: String
    let path: String
    let x: Double
    let y: Double
}

struct HelperResult: Codable {
    let sourceHash: String
    let operation: String
    var problems: [HelperProblem] = []
    var numbersVersion: String?
    var launchedNumbers: Bool?
    var openOutcome: String?
    var alertText: [String] = []
    var cells: [CellReading] = []
    var tables: [TableReading] = []
    var tracks: [TrackReading] = []
    var sheetCaptures: [SheetCapture] = []
    var chipCaptures: [ChipCapture] = []
    var savedCopy: Bool?
    var stepsDone: Int?
    var convertedColors: [[Int]] = []
}

struct HelperFailure: Error {
    let problem: HelperProblem
}

// Local time, so a log line matches the clock the developer was watching.
let logTimeFormatter: DateFormatter = {
    let formatter = DateFormatter()
    formatter.locale = Locale(identifier: "en_US_POSIX")
    formatter.dateFormat = "yyyy-MM-dd HH:mm:ss"
    return formatter
}()

func writeLog(_ message: String) {
    FileHandle.standardError.write(Data("\(logTimeFormatter.string(from: Date())) \(message)\n".utf8))
}

func readSourceHash() -> String {
    Bundle.main.object(forInfoDictionaryKey: "PybersSourceHash") as? String ?? ""
}

func writeResult(_ result: HelperResult, to path: String) {
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
    // A result that cannot be written leaves the script with no result file, which it reports.
    guard let data = try? encoder.encode(result) else { return }
    try? data.write(to: URL(fileURLWithPath: path), options: .atomic)
}

// MARK: Session and permissions

func findSessionProblems() -> [HelperProblem] {
    let session = CGSessionCopyCurrentDictionary() as? [String: Any] ?? [:]
    var problems: [HelperProblem] = []
    if session[kCGSessionOnConsoleKey as String] as? Bool != true {
        problems.append(HelperProblem(
            kind: "session",
            detail: "no logged-in desktop session is on the console",
            remedy: "log in at the Mac itself, not only over SSH"))
    }
    if session["CGSSessionScreenIsLocked"] as? Bool == true {
        problems.append(HelperProblem(
            kind: "session",
            detail: "the screen is locked",
            remedy: "unlock the Mac before running"))
    }
    return problems
}

func findGrantProblems() -> [HelperProblem] {
    var problems: [HelperProblem] = []
    if !AXIsProcessTrusted() {
        problems.append(HelperProblem(
            kind: "accessibility",
            detail: "pybersdev-golden-confirm does not hold Accessibility",
            remedy: "System Settings, Privacy & Security, Accessibility: add and enable "
                + Bundle.main.bundlePath))
    }
    if !CGPreflightScreenCaptureAccess() {
        problems.append(HelperProblem(
            kind: "screenRecording",
            detail: "pybersdev-golden-confirm does not hold Screen Recording",
            remedy: "System Settings, Privacy & Security, Screen & System Audio Recording: "
                + "add and enable " + Bundle.main.bundlePath))
    }
    return problems
}

// macOS kept listing a Numbers whose process had gone, not terminated, 2026-11-02.
func findRunningNumbers() -> NSRunningApplication? {
    NSRunningApplication.runningApplications(withBundleIdentifier: numbersBundleIdentifier)
        .first { kill($0.processIdentifier, 0) == 0 }
}

func findAutomationProblem() -> HelperProblem? {
    // AEDeterminePermissionToAutomateTarget answers -600 for a running Numbers Creator
    // Studio on macOS 26.6.1, 2026-11-02, so the check sends Numbers a harmless event.
    if findRunningNumbers() == nil {
        return HelperProblem(
            kind: "numbersNotRunning",
            detail: "Numbers is not running, so whether the helper may control it is unknown",
            remedy: "open Numbers, then rerun")
    }
    do {
        _ = try runAppleScript("get name", timeoutSeconds: automationProbeSeconds)
        return nil
    } catch let error as AppleScriptError {
        return HelperProblem(
            kind: "automation",
            detail: "pybersdev-golden-confirm may not control Numbers "
                + "(error \(error.number): \(error.message))",
            remedy: "System Settings, Privacy & Security, Automation: enable Numbers "
                + "under pybersdev-golden-confirm")
    } catch {
        return HelperProblem(
            kind: "automation",
            detail: "pybersdev-golden-confirm could not ask Numbers its name: \(error)",
            remedy: "System Settings, Privacy & Security, Automation: enable Numbers "
                + "under pybersdev-golden-confirm")
    }
}

func checkAutomationPermission() throws {
    if let problem = findAutomationProblem() { throw HelperFailure(problem: problem) }
}

// A damaged golden can crash Numbers, which would take unsaved work in other documents with it.
func checkNoUnsavedDocuments(timeoutSeconds: Int = appleScriptTimeoutSeconds) throws {
    let names = try runAppleScript(
        "set unsaved to {}\n"
            + "repeat with d in documents\n"
            + "if modified of d then set end of unsaved to name of d\n"
            + "end repeat\n"
            + "return unsaved",
        timeoutSeconds: timeoutSeconds)
    guard names.numberOfItems == 0 else {
        let listed = (1...names.numberOfItems).compactMap { names.atIndex($0)?.stringValue }
        throw HelperFailure(problem: HelperProblem(
            kind: "unsavedDocuments",
            detail: "Numbers holds unsaved changes in " + listed.joined(separator: ", "),
            remedy: "save or close those documents in Numbers, then rerun"))
    }
}

// MARK: Request validation

func resolvePath(_ path: String) -> String {
    URL(fileURLWithPath: path).resolvingSymlinksInPath().path
}

func checkTemporaryPath(_ path: String?, field: String, suffix: String = ".numbers") throws -> String {
    let temporary = resolvePath(NSTemporaryDirectory()) + "/"
    guard let path, path.hasSuffix(suffix), !path.contains("/../"),
          (resolvePath((path as NSString).deletingLastPathComponent) + "/").hasPrefix(temporary)
    else {
        throw HelperFailure(problem: HelperProblem(
            kind: "request",
            detail: "\(field) must be a \(suffix) path inside \(temporary)",
            remedy: "run the helper only through the golden confirmation"))
    }
    return path
}

func checkCaptureDirectory(_ path: String?) throws -> String {
    var isDirectory: ObjCBool = false
    // Resolved first, so `..` cannot walk a capture out of the report folder.
    guard let path, resolvePath(path).contains("/workarea/golden-confirm/"),
          !path.split(separator: "/").contains(".."),
          FileManager.default.fileExists(atPath: path, isDirectory: &isDirectory),
          isDirectory.boolValue
    else {
        throw HelperFailure(problem: HelperProblem(
            kind: "request",
            detail: "captureDirectory must be an existing folder under workarea/golden-confirm/",
            remedy: "run the helper only through the golden confirmation"))
    }
    return path
}

// MARK: AppleScript

func quoteAppleScript(_ text: String) -> String {
    "\"" + text.replacingOccurrences(of: "\\", with: "\\\\")
        .replacingOccurrences(of: "\"", with: "\\\"") + "\""
}

struct AppleScriptError: Error {
    let number: Int
    let message: String
}

func runAppleScript(
    _ body: String, timeoutSeconds: Int = appleScriptTimeoutSeconds
) throws -> NSAppleEventDescriptor {
    let source = """
        with timeout of \(timeoutSeconds) seconds
        tell application id "\(numbersBundleIdentifier)"
        \(body)
        end tell
        end timeout
        """
    guard let script = NSAppleScript(source: source) else {
        throw AppleScriptError(number: 0, message: "the helper wrote an AppleScript that does not compile")
    }
    var error: NSDictionary?
    let descriptor = script.executeAndReturnError(&error)
    if let error {
        throw AppleScriptError(
            number: error[NSAppleScript.errorNumber] as? Int ?? 0,
            message: error[NSAppleScript.errorMessage] as? String ?? "unknown")
    }
    return descriptor
}

func isMissingValue(_ descriptor: NSAppleEventDescriptor) -> Bool {
    descriptor.descriptorType == typeType && descriptor.typeCodeValue == missingValueCode
}

func readOptionalText(_ descriptor: NSAppleEventDescriptor) -> String? {
    isMissingValue(descriptor) ? nil : descriptor.stringValue
}

func readBackground(_ descriptor: NSAppleEventDescriptor) -> [Int]? {
    guard !isMissingValue(descriptor), descriptor.numberOfItems == 3 else { return nil }
    return (1...3).map { Int(descriptor.atIndex($0)?.int32Value ?? 0) }
}

// AppKit's conversion to Generic RGB reproduces every reading of `97b` within 1.
func convertStoredColor(_ color: StoredColor) -> [Int] {
    let red = color.components[0], green = color.components[1], blue = color.components[2]
    let stored = color.space == "display-p3"
        ? NSColor(displayP3Red: red, green: green, blue: blue, alpha: 1)
        : NSColor(srgbRed: red, green: green, blue: blue, alpha: 1)
    guard let read = stored.usingColorSpace(.genericRGB) else { return [] }
    return [read.redComponent, read.greenComponent, read.blueComponent].map { Int(($0 * 65535).rounded()) }
}

func readCellValue(_ descriptor: NSAppleEventDescriptor) -> CellValue {
    if isMissingValue(descriptor) {
        return CellValue(kind: "empty", text: "")
    }
    switch descriptor.descriptorType {
    case typeTrue, typeFalse, typeBoolean:
        return CellValue(kind: "boolean", text: descriptor.booleanValue ? "true" : "false")
    case typeIEEE64BitFloatingPoint, typeIEEE32BitFloatingPoint, typeSInt32, typeSInt16, typeSInt64:
        return CellValue(kind: "number", text: String(descriptor.doubleValue))
    case typeLongDateTime:
        // A fixed calendar and locale, so the text reads the same on every developer's Mac.
        let formatter = DateFormatter()
        formatter.calendar = Calendar(identifier: .gregorian)
        formatter.locale = Locale(identifier: "en_US_POSIX")
        // Numbers hands back a date built at today's offset, so a winter date read at its own
        // offset comes out an hour early wherever the zone keeps daylight saving time.
        formatter.timeZone = TimeZone(secondsFromGMT: TimeZone.current.secondsFromGMT())
        formatter.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
        return CellValue(kind: "date", text: descriptor.dateValue.map(formatter.string) ?? "")
    default:
        return CellValue(kind: "text", text: descriptor.stringValue ?? "")
    }
}

func formatCellReference(_ address: CellAddress, documentId: String) -> String {
    "cell \(quoteAppleScript(address.cell)) of table \(quoteAppleScript(address.table)) "
        + "of sheet \(quoteAppleScript(address.sheet)) "
        + "of document id \(quoteAppleScript(documentId))"
}

// MARK: Accessibility

func readAttribute(_ element: AXUIElement, _ attribute: String) -> AnyObject? {
    var value: AnyObject?
    let status = AXUIElementCopyAttributeValue(element, attribute as CFString, &value)
    return status == .success ? value : nil
}

func readText(_ element: AXUIElement, _ attribute: String) -> String {
    switch readAttribute(element, attribute) {
    case let text as String: return text
    case let number as NSNumber: return number.stringValue
    default: return ""
    }
}

func collectElements(_ root: AXUIElement) -> [AXUIElement] {
    var ordered: [AXUIElement] = [root]
    for child in readAttribute(root, kAXChildrenAttribute) as? [AXUIElement] ?? [] {
        ordered.append(contentsOf: collectElements(child))
    }
    return ordered
}

func findNumbersWindow(named title: String, pid: pid_t) -> AXUIElement? {
    let application = AXUIElementCreateApplication(pid)
    let windows = readAttribute(application, kAXWindowsAttribute) as? [AXUIElement] ?? []
    // The title bar may drop the extension that AppleScript's window name keeps.
    let stem = (title as NSString).deletingPathExtension
    let matching = windows.filter { [title, stem].contains(readText($0, kAXTitleAttribute)) }
    if matching.isEmpty {
        var raw: AnyObject?
        let status = AXUIElementCopyAttributeValue(application, kAXWindowsAttribute as CFString, &raw)
        writeLog("no Accessibility window titled '\(title)' among "
            + windows.map { "'\(readText($0, kAXTitleAttribute))'" }.joined(separator: ", ")
            + " (AXWindows status \(status.rawValue), trusted \(AXIsProcessTrusted()), "
            + describeWindowPlacement(pid: pid) + ")")
    }
    // Numbers keeps a second, empty window under the same title, so the fuller one is the document.
    return matching.max { collectElements($0).count < collectElements($1).count }
}

func countNumbersWindows(pid: pid_t) -> (all: Int, onScreen: Int) {
    let listed = CGWindowListCopyWindowInfo([.optionAll], kCGNullWindowID) as? [[String: Any]] ?? []
    let owned = listed.filter {
        ($0[kCGWindowOwnerPID as String] as? Int32) == pid
            && ($0[kCGWindowLayer as String] as? Int) == 0
    }
    return (owned.count, owned.filter { ($0[kCGWindowIsOnscreen as String] as? Bool) == true }.count)
}

// Accessibility lists only the windows on the current desktop, so a miss says where they are.
func describeWindowPlacement(pid: pid_t) -> String {
    let counts = countNumbersWindows(pid: pid)
    let front = NSWorkspace.shared.frontmostApplication?.localizedName ?? "unknown"
    return "Numbers windows \(counts.all), on screen \(counts.onScreen), frontmost app \(front)"
}

// Rejected rather than brought forward, so nothing the developer types can land in the copy.
func checkNumbersOnThisDesktop(pid: pid_t) throws {
    let counts = countNumbersWindows(pid: pid)
    guard counts.all > 0, counts.onScreen == 0 else { return }
    throw HelperFailure(problem: HelperProblem(
        kind: "otherDesktop",
        detail: "Numbers opened its window on another desktop, where the helper cannot reach it",
        remedy: "leave any full-screen app and stay on a regular desktop during the run, then rerun"))
}

func findButton(in root: AXUIElement, role: String, description: String) -> AXUIElement? {
    collectElements(root).first {
        readText($0, kAXRoleAttribute) == role
            && readText($0, kAXDescriptionAttribute) == description
    }
}

func readNumbersWindows(pid: pid_t) -> [AXUIElement] {
    readAttribute(AXUIElementCreateApplication(pid), kAXWindowsAttribute) as? [AXUIElement] ?? []
}

// Only windows that appeared after opening are searched, so a developer's own document is never
// read as an alert or has a button pressed in it.
func findAlerts(pid: pid_t, excluding existing: [AXUIElement]) -> [AXUIElement] {
    var alerts: [AXUIElement] = []
    for window in readNumbersWindows(pid: pid) where !existing.contains(where: { CFEqual($0, window) }) {
        let subrole = readText(window, kAXSubroleAttribute)
        // A document window can report a dialog subrole while hidden or minimized; an alert has no document.
        let isDocument = !readText(window, kAXDocumentAttribute).isEmpty
            || collectElements(window).contains { readText($0, kAXRoleAttribute) == kAXToolbarRole }
        writeLog("new window '\(readText(window, kAXTitleAttribute))': role \(readText(window, kAXRoleAttribute)), "
            + "subrole \(subrole), document \(isDocument), "
            + "hidden \(NSRunningApplication(processIdentifier: pid)?.isHidden ?? false)")
        if !isDocument, subrole == kAXDialogSubrole || subrole == kAXSystemDialogSubrole {
            alerts.append(window)
        }
        alerts += (readAttribute(window, kAXChildrenAttribute) as? [AXUIElement] ?? [])
            .filter { readText($0, kAXRoleAttribute) == kAXSheetRole }
    }
    return alerts
}

func readAlertText(_ alerts: [AXUIElement]) -> [String] {
    alerts.flatMap { alert in
        collectElements(alert)
            .filter { readText($0, kAXRoleAttribute) == kAXStaticTextRole }
            .map { readText($0, kAXValueAttribute) }
            .filter { !$0.isEmpty }
    }
}

// A panel of the inspector, by its toolbar button, and the tabs it holds.
struct InspectorPanel {
    let button: String
    let tabs: Set<String>
}

let formatPanel = InspectorPanel(button: "Format", tabs: ["Table", "Cell", "Text", "Arrange"])
let organizePanel = InspectorPanel(button: "Organize", tabs: ["Categories", "Sort", "Filter"])

// A tab of the inspector, such as Cell or Filter, which shows only while a table is selected.
func openInspectorTab(
    _ tab: String, of panel: InspectorPanel = formatPanel, in window: AXUIElement
) throws {
    if findButton(in: window, role: kAXRadioButtonRole, description: tab) == nil,
       let button = findButton(in: window, role: kAXRadioButtonRole, description: panel.button) {
        AXUIElementPerformAction(button, kAXPressAction as CFString)
        Thread.sleep(forTimeInterval: 0.5)
    }
    guard let tabButton = findButton(in: window, role: kAXRadioButtonRole, description: tab) else {
        // A screen that locks mid-run hides the inspector too, and says more than a language guess.
        if let locked = findSessionProblems().first { throw HelperFailure(problem: locked) }
        throw HelperFailure(problem: HelperProblem(
            kind: "language",
            detail: "the inspector's \(tab) tab was not found, so Numbers may run in a language "
                + "other than English",
            remedy: "set Numbers to English in System Settings, General, Language & Region, "
                + "Applications, then rerun"))
    }
    AXUIElementPerformAction(tabButton, kAXPressAction as CFString)
    Thread.sleep(forTimeInterval: 0.5)
}

// The format-kind popup sits before its own "Data Format" heading, so the walk starts at the tabs.
func findDataFormatStart(_ elements: [AXUIElement]) -> Int? {
    guard let start = elements.firstIndex(where: {
        readText($0, kAXRoleAttribute) == kAXRadioButtonRole
            && readText($0, kAXDescriptionAttribute) == "Arrange"
    }), elements[start...].contains(where: {
        readText($0, kAXRoleAttribute) == kAXStaticTextRole
            && readText($0, kAXValueAttribute) == "Data Format"
    }) else { return nil }
    return start
}

// The Cell tab can fill in after its press returns, so its section is awaited rather than assumed.
func readDataFormatControls(in window: AXUIElement) throws -> [DataFormatControl] {
    var elements = collectElements(window)
    var rereads = 0
    while findDataFormatStart(elements) == nil, rereads < windowAttempts {
        Thread.sleep(forTimeInterval: retryPauseSeconds)
        rereads += 1
        elements = collectElements(window)
    }
    if rereads > 0 { writeLog("Data Format section read again \(rereads) times") }
    guard let start = findDataFormatStart(elements) else {
        if let locked = findSessionProblems().first { throw HelperFailure(problem: locked) }
        let texts = elements.filter { readText($0, kAXRoleAttribute) == kAXStaticTextRole }
            .map { readText($0, kAXValueAttribute) }.filter { !$0.isEmpty }
        writeLog("no Data Format section; the window's texts begin " + texts.prefix(20).joined(separator: " | "))
        // The Cell tab was found by its English name, so a missing section is not a language problem.
        throw HelperFailure(problem: HelperProblem(
            kind: "inspector",
            detail: "the Cell tab showed no Data Format section within "
                + "\(Int(Double(windowAttempts) * retryPauseSeconds)) seconds",
            remedy: "rerun, then read helper.log"))
    }
    return collectSectionControls(elements[(start + 1)...], firstPopUp: "Data Format")
}

// A section ends at a disclosure triangle or at the heading of the section below it.
let sectionHeadings: Set<String> = ["Fill", "Border", "Conditional Highlighting"]

// The roles a section's controls take; the Text tab also offers menu buttons and buttons.
let sectionRoles: Set<String> = [
    kAXStaticTextRole, kAXTextFieldRole, kAXPopUpButtonRole, kAXCheckBoxRole,
    kAXRadioButtonRole, kAXSliderRole,
]

func collectSectionControls(
    _ elements: ArraySlice<AXUIElement>, firstPopUp: String,
    roles: Set<String> = sectionRoles
) -> [DataFormatControl] {
    var section: [DataFormatControl] = []
    for element in elements {
        let role = readText(element, kAXRoleAttribute)
        if role == kAXDisclosureTriangleRole { break }
        if role == kAXStaticTextRole, sectionHeadings.contains(readText(element, kAXValueAttribute)) {
            break
        }
        guard roles.contains(role) else { continue }
        section.append(DataFormatControl(
            element: element, frame: readFrame(element) ?? .zero,
            reading: InspectorElement(
                role: role,
                title: readText(element, kAXTitleAttribute),
                label: readText(element, kAXDescriptionAttribute),
                value: readText(element, kAXValueAttribute))))
    }
    section = orderOnScreen(section)
    nameSectionControls(&section, firstPopUp: firstPopUp)
    return section
}

// The Cell tab's Fill section, below Data Format, its heading a text or a disclosure triangle.
func readFillControls(in window: AXUIElement) throws -> [DataFormatControl] {
    let isFillHeading = { (element: AXUIElement) -> Bool in
        let role = readText(element, kAXRoleAttribute)
        return (role == kAXStaticTextRole && readText(element, kAXValueAttribute) == "Fill")
            || (role == kAXDisclosureTriangleRole && readText(element, kAXTitleAttribute) == "Fill")
    }
    var elements = collectElements(window)
    var rereads = 0
    while !elements.contains(where: isFillHeading), rereads < windowAttempts {
        Thread.sleep(forTimeInterval: retryPauseSeconds)
        rereads += 1
        elements = collectElements(window)
    }
    guard let start = elements.firstIndex(where: isFillHeading) else {
        if let locked = findSessionProblems().first { throw HelperFailure(problem: locked) }
        throw HelperFailure(problem: HelperProblem(
            kind: "inspector",
            detail: "the Cell tab showed no Fill section within "
                + "\(Int(Double(windowAttempts) * retryPauseSeconds)) seconds",
            remedy: "rerun, then read helper.log"))
    }
    // A collapsed section shows no controls, so its triangle is opened first.
    if readText(elements[start], kAXRoleAttribute) == kAXDisclosureTriangleRole,
       readText(elements[start], kAXValueAttribute) == "0" {
        AXUIElementPerformAction(elements[start], kAXPressAction as CFString)
        Thread.sleep(forTimeInterval: 0.5)
        return try readFillControls(in: window)
    }
    return collectSectionControls(elements[(start + 1)...], firstPopUp: "Fill")
}

// A tab's controls, read from its panel's last tab button down to its first collapsed section.
func readTabControls(
    _ tab: String, of panel: InspectorPanel = formatPanel, firstPopUp: String, in window: AXUIElement
) throws -> [DataFormatControl] {
    let isTabButton = { (element: AXUIElement) -> Bool in
        readText(element, kAXRoleAttribute) == kAXRadioButtonRole
            && panel.tabs.contains(readText(element, kAXDescriptionAttribute))
    }
    var elements = collectElements(window)
    var rereads = 0
    while !elements.contains(where: { readText($0, kAXRoleAttribute) == kAXPopUpButtonRole }),
          rereads < windowAttempts {
        Thread.sleep(forTimeInterval: retryPauseSeconds)
        rereads += 1
        elements = collectElements(window)
    }
    guard let start = elements.lastIndex(where: isTabButton) else {
        if let locked = findSessionProblems().first { throw HelperFailure(problem: locked) }
        throw HelperFailure(problem: HelperProblem(
            kind: "inspector", detail: "the \(panel.button) panel's tabs were not found",
            remedy: "rerun, then read helper.log"))
    }
    let section = collectSectionControls(
        elements[(start + 1)...], firstPopUp: firstPopUp,
        roles: sectionRoles.union([kAXMenuButtonRole, kAXButtonRole])
    )
    writeLog("\(tab) tab: " + describeDataFormat(section))
    return section
}

func readTextControls(in window: AXUIElement) throws -> [DataFormatControl] {
    try readTabControls("Text", firstPopUp: "Font", in: window)
}

// A Table tab field sits right of its label, which carries no colon, so it takes the text before it.
func readTableControls(in window: AXUIElement) throws -> [DataFormatControl] {
    var section = try readTabControls("Table", firstPopUp: "Table Styles", in: window)
    for position in section.indices.dropFirst()
    where section[position].reading.role == kAXTextFieldRole
        && section[position - 1].reading.role == kAXStaticTextRole {
        section[position].reading.setting = section[position - 1].reading.value
    }
    return section
}

// The Organize panel's Filter or Sort tab, whose rules both sit under the same kinds of control.
func readOrganizeControls(_ tab: String, in window: AXUIElement) throws -> [DataFormatControl] {
    // The panel's elements precede the toolbar's in the tree, so the toolbar is left out by position.
    guard let button = findButton(in: window, role: kAXRadioButtonRole, description: tab),
          let tabs = readFrame(button) else { return [] }
    let popover = listPopoverElements(in: window)
    var section = try readTabControls(tab, of: organizePanel, firstPopUp: tab, in: window)
        .filter { control in
            control.frame.minY >= tabs.maxY && !popover.contains { CFEqual($0, control.element) }
        }
    // Its buttons are titled, `Add a Filter…`, or described, `Predicate type`, and none has a label.
    // A rule's fields have neither, so each is counted from the rule it follows.
    var fields = 0
    for position in section.indices {
        let reading = section[position].reading
        switch reading.role {
        case kAXButtonRole, kAXMenuButtonRole:
            var name = reading.title.hasSuffix("…") ? String(reading.title.dropLast()) : reading.label
            if name.isEmpty, position > 0, section[position - 1].reading.role == kAXStaticTextRole {
                name = section[position - 1].reading.value
            }
            if !name.isEmpty { section[position].reading.setting = name }
            if name == filterRuleSetting {
                // The button's title is the rule it holds, which it gives as no value.
                section[position].reading.value = reading.title
                fields = 0
            }
        case kAXTextFieldRole:
            fields += 1
            section[position].reading.setting = "Value \(fields)"
        case kAXPopUpButtonRole:
            let help = readText(section[position].element, kAXHelpAttribute)
            if let name = sortPopUpNames[help] {
                section[position].reading.setting = name
            } else if !reading.label.isEmpty {
                section[position].reading.setting = reading.label
            }
        default:
            continue
        }
    }
    return section
}

let filterRuleSetting = "Predicate type"
// A sort rule's two pop-ups, told apart only by their help.
let sortPopUpNames = [
    "Change which column to sort by.": "Column",
    "Choose to sort this column in ascending or descending order.": "Direction",
]
let filterRuleKinds = ["Number", "Text", "Date", "Duration", "Cell"]

func listPopoverElements(in root: AXUIElement) -> [AXUIElement] {
    collectElements(root)
        .filter { readText($0, kAXRoleAttribute) == kAXPopoverRole }.flatMap(collectElements)
}

func describeElement(_ element: AXUIElement) -> String {
    let texts = [kAXTitleAttribute, kAXValueAttribute, kAXDescriptionAttribute]
        .map { readText(element, $0) }.filter { !$0.isEmpty }
    return "\(readText(element, kAXRoleAttribute).dropFirst(2)) '\(texts.joined(separator: " / "))'"
}

// The rules scroll, and a click on one out of view would land outside the popover and dismiss it.
func scrollIntoView(_ button: AXUIElement, in window: AXUIElement) -> CGRect? {
    let list = listPopoverElements(in: window)
        .first { readText($0, kAXRoleAttribute) == kAXScrollAreaRole }
    let scrolls = list.map { collectElements($0).contains { CFEqual($0, button) } } ?? false
    guard scrolls, let shown = list.flatMap(readFrame) else { return readFrame(button) }
    for _ in 0..<windowAttempts {
        guard let frame = readFrame(button) else { return nil }
        if shown.contains(frame) { return frame }
        let lines: Int32 = frame.maxY > shown.maxY ? -3 : 3
        let event = CGEvent(
            scrollWheelEvent2Source: nil, units: .line, wheelCount: 1, wheel1: lines, wheel2: 0, wheel3: 0)
        event?.location = CGPoint(x: shown.midX, y: shown.midY)
        event?.post(tap: .cghidEventTap)
        Thread.sleep(forTimeInterval: 0.3)
    }
    writeLog("\(describeElement(button)) stayed out of view, at \(readFrame(button) ?? .zero) in \(shown)")
    return nil
}

// The newest filter's rule opens a popover, one tab for each kind of value and a button for each rule.
func chooseFilterRule(_ rule: String, in window: AXUIElement) throws {
    if listPopoverElements(in: window).isEmpty {
        let section = try readOrganizeControls("Filter", in: window)
        guard let button = section.last(where: { $0.reading.setting == filterRuleSetting }) else {
            throw HelperFailure(problem: HelperProblem(
                kind: "inspector", detail: "no filter rule among: " + describeDataFormat(section),
                remedy: "add a filter before its rule, then rerun"))
        }
        AXUIElementPerformAction(button.element, kAXPressAction as CFString)
        Thread.sleep(forTimeInterval: 1.0)
    }
    let parts = rule.components(separatedBy: " > ")
    let findPopoverButton = { (title: String) -> AXUIElement? in
        listPopoverElements(in: window).first {
            // A rule's button also says what it takes, `Greater than: a number` or `Contains…`.
            readText($0, kAXRoleAttribute) == kAXButtonRole
                && [readText($0, kAXTitleAttribute), readText($0, kAXDescriptionAttribute)]
                    .contains { $0 == title || $0.hasPrefix(title + ":") || $0 == title + "…" }
        }
    }
    // The popover ignores a press through Accessibility, so it takes a real click.
    let clickPopoverButton = { (title: String) -> Bool in
        guard let button = findPopoverButton(title) else { return false }
        guard let frame = scrollIntoView(button, in: window) else { return false }
        clickPointer(at: CGPoint(x: frame.midX, y: frame.midY))
        Thread.sleep(forTimeInterval: 1.0)
        return true
    }
    if parts.count == 2 {
        _ = clickPopoverButton(parts[0])
        if clickPopoverButton(parts[1]) {
            let section = try readOrganizeControls("Filter", in: window)
            let taken = section.last { $0.reading.setting == filterRuleSetting }?.reading.value.lowercased()
            // The section spells some rules with their kind, `Text contains` or `Date is in this`.
            let spellings = [
                parts[1], parts.joined(separator: " "), parts.joined(separator: " is "),
                parts[1] == "Exactly" ? "\(parts[0]) is" : parts[1],
            ]
            guard spellings.contains(where: { $0.lowercased() == taken }) else {
                throw HelperFailure(problem: HelperProblem(
                    kind: "inspector", detail: "the rule was set to '\(rule)', and the Filter section now "
                        + "reads: " + describeDataFormat(section),
                    remedy: "spell the rule as the section reads it, then rerun"))
            }
            return
        }
    }
    guard filterRuleKinds.contains(where: { findPopoverButton($0) != nil }) else {
        let shown = listPopoverElements(in: window).map(describeElement)
        postKey(escapeKey)
        throw HelperFailure(problem: HelperProblem(
            kind: "inspector", detail: "the popover lists no kind of rule, among: "
                + shown.joined(separator: ", "),
            remedy: "look at the popover in Numbers, then rerun"))
    }
    let offered = filterRuleKinds.map { kind -> String in
        _ = clickPopoverButton(kind)
        let rules = listPopoverElements(in: window)
            .filter { readText($0, kAXRoleAttribute) == kAXButtonRole }
            .map { readText($0, kAXTitleAttribute) + readText($0, kAXDescriptionAttribute) }
            .filter { !$0.isEmpty && !filterRuleKinds.contains($0) }
        return "\(kind) > [" + rules.joined(separator: ", ") + "]"
    }
    postKey(escapeKey)
    throw HelperFailure(problem: HelperProblem(
        kind: "inspector", detail: "no filter rule '\(rule)' among: " + offered.joined(separator: "; "),
        remedy: "give a kind and a rule, such as Number > Greater than, then rerun"))
}

// A step sets "Paragraph Style" or "Character Style", because neither button has a label.
let paragraphStyleSetting = "Paragraph Style"
let characterStyleSetting = "Character Style"

// The paragraph style button is first in the Text tab, and the character style one follows its caption.
func findStyleButton(_ setting: String, in section: [DataFormatControl]) -> DataFormatControl? {
    guard setting == characterStyleSetting else {
        // Titled with the style it shows, the first button with a title heads the tab.
        return section.first {
            $0.reading.role == kAXButtonRole
                && !$0.reading.title.trimmingCharacters(in: .whitespaces).isEmpty
        }
    }
    guard let caption = section.firstIndex(where: {
        $0.reading.role == kAXStaticTextRole && $0.reading.value == "Character Styles"
    }) else { return nil }
    return section[(caption + 1)...].first { $0.reading.role == kAXButtonRole }
}

// Each button opens a popover listing the styles of its kind that Numbers' menu shows.
func chooseTextStyle(
    _ setting: String, name: String, row: Int, of expected: Int, in window: AXUIElement, pid: pid_t
) throws {
    let section = try readTextControls(in: window)
    guard let button = findStyleButton(setting, in: section) else {
        throw HelperFailure(problem: HelperProblem(
            kind: "inspector", detail: "the Text tab showed no \(setting) button, among: "
                + describeDataFormat(section),
            remedy: "rerun, then read the controls listed"))
    }
    AXUIElementPerformAction(button.element, kAXPressAction as CFString)
    Thread.sleep(forTimeInterval: 1.0)
    // The popover is a window of its own, so the whole application is searched.
    let listed = collectElements(AXUIElementCreateApplication(pid)).filter {
        [kAXRowRole, kAXCellRole, kAXButtonRole, kAXStaticTextRole]
            .contains(readText($0, kAXRoleAttribute))
    }
    let rows = listed.filter { readText($0, kAXRoleAttribute) == kAXRowRole }
    guard rows.count == expected, (1...rows.count).contains(row) else {
        postKey(escapeKey)
        let shown = listed.map { element -> String in
            let text = [kAXTitleAttribute, kAXValueAttribute, kAXDescriptionAttribute]
                .map { readText(element, $0) }.first { !$0.isEmpty } ?? ""
            return "\(readText(element, kAXRoleAttribute).dropFirst(2)) '\(text)'"
        }
        throw HelperFailure(problem: HelperProblem(
            kind: "inspector",
            detail: "the \(setting) popover shows \(rows.count) rows where the document "
                + "lists \(expected) styles, so row \(row) may not be '\(name)', among: "
                + shown.suffix(60).joined(separator: ", "),
            remedy: "rerun, then read the rows listed"))
    }
    AXUIElementSetAttributeValue(rows[row - 1], kAXSelectedAttribute as CFString, kCFBooleanTrue)
    Thread.sleep(forTimeInterval: 0.5)
    // Return confirms the row, since Escape would cancel a style previewed on text being edited.
    postKey(returnKey)
    Thread.sleep(forTimeInterval: 0.5)
    let stillOpen = collectElements(AXUIElementCreateApplication(pid))
        .contains { readText($0, kAXRoleAttribute) == kAXRowRole }
    writeLog("\(setting) '\(name)' chosen, popover \(stillOpen ? "still open" : "closed")")
    if stillOpen { postKey(escapeKey) }
    Thread.sleep(forTimeInterval: 0.5)
}

let rowTolerance: CGFloat = 8

let captionGap: CGFloat = 12

func orderOnScreen(_ section: [DataFormatControl]) -> [DataFormatControl] {
    let placed = section.sorted { $0.frame.midY < $1.frame.midY }
    var rows: [[DataFormatControl]] = []
    for control in placed {
        if let first = rows.last?.first, abs(control.frame.midY - first.frame.midY) < rowTolerance {
            rows[rows.count - 1].append(control)
        } else {
            rows.append([control])
        }
    }
    return rows.flatMap { $0.sorted { $0.frame.minX < $1.frame.minX } }
}

func readDataFormat(in window: AXUIElement) throws -> [InspectorElement] {
    try readDataFormatControls(in: window).map(\.reading)
}

// By position, since Currency lists its Decimals field last in the tree.
func nameSectionControls(_ section: inout [DataFormatControl], firstPopUp: String) {
    let texts = section.filter { $0.reading.role == kAXStaticTextRole }
    var namedFirstPopUp = false
    var unlabeled = 0
    for position in section.indices where section[position].reading.role != kAXStaticTextRole {
        let control = section[position]
        let reading = control.reading
        let name: String
        if reading.role == kAXPopUpButtonRole, !namedFirstPopUp {
            name = firstPopUp
            namedFirstPopUp = true
        } else if reading.role == kAXCheckBoxRole {
            name = (reading.title.isEmpty ? reading.label : reading.title)
                .trimmingCharacters(in: .whitespacesAndNewlines)
        } else if let label = findRowLabel(of: control, in: section) {
            name = label
        } else if let caption = texts.first(where: { isCaption($0, of: control) }) {
            name = caption.reading.value
        } else if reading.role == kAXTextFieldRole {
            name = "Items"
        } else {
            unlabeled += 1
            name = "Unlabeled \(reading.role.dropFirst(2)) \(unlabeled)"
        }
        section[position].reading.setting = name
    }
}

let labelOverlap: CGFloat = 2

// Only the first control after a label takes it, so the negative style beside Decimals does not.
func findRowLabel(of control: DataFormatControl, in section: [DataFormatControl]) -> String? {
    let left = section.filter {
        abs($0.frame.midY - control.frame.midY) < rowTolerance && $0.frame.maxX <= control.frame.minX + labelOverlap
    }
    guard let nearest = left.max(by: { $0.frame.maxX < $1.frame.maxX }),
          nearest.reading.role == kAXStaticTextRole, nearest.reading.value.hasSuffix(":")
    else { return nil }
    return String(nearest.reading.value.dropLast())
}

func isCaption(_ text: DataFormatControl, of control: DataFormatControl) -> Bool {
    let value = text.reading.value
    return !value.hasSuffix(":") && value != "–" && !value.isEmpty
        && text.frame.minY >= control.frame.maxY - rowTolerance
        && text.frame.minY - control.frame.maxY < captionGap
        && text.frame.midX >= control.frame.minX && text.frame.midX <= control.frame.maxX
}

func describeDataFormat(_ section: [DataFormatControl]) -> String {
    section.map {
        let role = $0.reading.role.dropFirst(2)
        if $0.reading.setting.isEmpty { return "\(role) '\($0.reading.value)'" }
        let shown = "\($0.reading.setting) \(role) = '\($0.reading.value)'"
        guard $0.reading.setting.hasPrefix("Unlabeled") else { return shown }
        // What Numbers does say of a control with no label, so a recipe's author can tell which it is.
        let hints = [$0.reading.title, $0.reading.label, readText($0.element, kAXHelpAttribute)]
            .filter { !$0.isEmpty }
        return hints.isEmpty ? shown : "\(shown) (\(hints.joined(separator: " / ")))"
    }.joined(separator: ", ")
}

// MARK: Custom formats

let deleteKey: CGKeyCode = 51
let escapeKey: CGKeyCode = 53
let rightArrowKey: CGKeyCode = 124
let leftArrowKey: CGKeyCode = 123
let aKey: CGKeyCode = 0
let returnKey: CGKeyCode = 36
let upArrowKey: CGKeyCode = 126
let downArrowKey: CGKeyCode = 125
let cKey: CGKeyCode = 8

func failCustomFormat(_ detail: String) -> HelperFailure {
    HelperFailure(problem: HelperProblem(
        kind: "customFormat", detail: detail, remedy: "look at the Create Custom Format dialog, then rerun"))
}

func openCustomFormat(in window: AXUIElement) throws {
    guard let popUp = try readDataFormatControls(in: window).first(where: { $0.reading.setting == "Data Format" })
    else { throw failCustomFormat("the Data Format menu was not found") }
    try choosePopUpItem(popUp.element, title: "Create Custom Format…", setting: "Data Format")
    Thread.sleep(forTimeInterval: 1.0)
    _ = try findCustomFormatSheet(in: window)
}

func findCustomFormatSheet(in window: AXUIElement) throws -> AXUIElement {
    let sheets = (readAttribute(window, kAXChildrenAttribute) as? [AXUIElement] ?? [])
        .filter { readText($0, kAXRoleAttribute) == kAXSheetRole }
    guard let sheet = sheets.first(where: { findFormatField(in: $0) != nil }) else {
        throw failCustomFormat("the Create Custom Format dialog is not open")
    }
    return sheet
}

// A format field carries this help text, one for the format and one per rule after it.
func listFormatFields(in sheet: AXUIElement) -> [AXUIElement] {
    collectElements(sheet).filter {
        readText($0, kAXRoleAttribute) == kAXTextFieldRole
            && readText($0, kAXHelpAttribute).hasPrefix("Drag tokens")
    }
}

// The newest rule's field, or the format's own while it has no rule, is the one a step edits.
func findFormatField(in sheet: AXUIElement) -> AXUIElement? {
    listFormatFields(in: sheet).last
}

func listRuleMenus(in sheet: AXUIElement) -> [AXUIElement] {
    collectElements(sheet).filter {
        readText($0, kAXRoleAttribute) == kAXPopUpButtonRole
            && readText($0, kAXHelpAttribute).hasPrefix("Change the rule")
    }
}

func listTokens(in field: AXUIElement) -> [AXUIElement] {
    collectElements(field).filter { readText($0, kAXSubroleAttribute) == "AXTextAttachment" }
}

func postKey(_ key: CGKeyCode, flags: CGEventFlags = []) {
    for isDown in [true, false] {
        let event = CGEvent(keyboardEventSource: nil, virtualKey: key, keyDown: isDown)!
        event.flags = flags
        event.post(tap: .cghidEventTap)
    }
    Thread.sleep(forTimeInterval: 0.1)
}

// Focus set through Accessibility stays on a token whose menu just closed, so inserting text starts with a click.
func clickPointer(at point: CGPoint) {
    for type in [CGEventType.leftMouseDown, .leftMouseUp] {
        CGEvent(mouseEventSource: nil, mouseType: type, mouseCursorPosition: point, mouseButton: .left)!
            .post(tap: .cghidEventTap)
    }
    Thread.sleep(forTimeInterval: 0.3)
}

// Accessibility offers no action that drops a token, so the drag is a real one.
func dragPointer(from start: CGPoint, to end: CGPoint) {
    CGEvent(mouseEventSource: nil, mouseType: .leftMouseDown, mouseCursorPosition: start, mouseButton: .left)!
        .post(tap: .cghidEventTap)
    for step in 1...20 {
        let fraction = CGFloat(step) / 20
        let point = CGPoint(x: start.x + (end.x - start.x) * fraction, y: start.y + (end.y - start.y) * fraction)
        CGEvent(mouseEventSource: nil, mouseType: .leftMouseDragged, mouseCursorPosition: point, mouseButton: .left)!
            .post(tap: .cghidEventTap)
        Thread.sleep(forTimeInterval: 0.03)
    }
    CGEvent(mouseEventSource: nil, mouseType: .leftMouseUp, mouseCursorPosition: end, mouseButton: .left)!
        .post(tap: .cghidEventTap)
    Thread.sleep(forTimeInterval: 1.0)
}

// A Number palette labels each token, and the Date & Time palette shows only examples.
func findPaletteToken(_ name: String, in sheet: AXUIElement) throws -> AXUIElement {
    let fields = listFormatFields(in: sheet)
    let inField = fields.flatMap(listTokens)
    let placed = collectElements(sheet).filter {
        readText($0, kAXRoleAttribute) == kAXStaticTextRole
            || readText($0, kAXSubroleAttribute) == "AXTextAttachment"
    }.map { element in DataFormatControl(
        element: element, frame: readFrame(element) ?? .zero,
        reading: InspectorElement(role: readText(element, kAXRoleAttribute), title: "", label: "",
                                  value: readText(element, kAXValueAttribute))) }
    let fieldFrames = fields.compactMap(readFrame)
    let palette = placed.filter { control in
        readText(control.element, kAXSubroleAttribute) == "AXTextAttachment"
            && !inField.contains { CFEqual($0, control.element) }
            && !fieldFrames.contains { $0.intersects(control.frame) }
    }
    let named = palette.map { (control: $0, label: findRowLabel(of: $0, in: placed)) }
    guard let token = named.first(where: { $0.label == name || $0.control.reading.value == name }) else {
        let offered = named.map { ($0.label.map { "\($0): " } ?? "") + "'\($0.control.reading.value)'" }
        throw failCustomFormat("the palette holds no \(name) token, among: " + offered.joined(separator: ", "))
    }
    return token.control.element
}

// A token's menu, or a menu button's, opens inside the document window, which keeps the menu bar out.
func listWindowMenuItems(_ window: AXUIElement) -> [AXUIElement] {
    collectElements(window).filter { readText($0, kAXRoleAttribute) == kAXMenuRole }
        .flatMap(collectElements).filter { readText($0, kAXRoleAttribute) == kAXMenuItemRole }
}

func chooseTokenItem(_ token: AXUIElement, title: String, window: AXUIElement) throws {
    AXUIElementPerformAction(token, "AXShowMenu" as CFString)
    Thread.sleep(forTimeInterval: 0.5)
    let items = listWindowMenuItems(window)
    guard let item = items.first(where: { readText($0, kAXTitleAttribute) == title }) else {
        postKey(escapeKey)
        let titles = items.map { readText($0, kAXTitleAttribute) }.filter { !$0.isEmpty }
        throw failCustomFormat("the token's menu holds no '\(title)', among: " + titles.joined(separator: ", "))
    }
    AXUIElementPerformAction(item, kAXPressAction as CFString)
    Thread.sleep(forTimeInterval: 0.5)
}

// Nil when the menu marks no item at all, as the date tokens' menus do, so nothing can be read back.
func readTokenItemMarked(_ token: AXUIElement, title: String, window: AXUIElement) -> Bool? {
    AXUIElementPerformAction(token, "AXShowMenu" as CFString)
    Thread.sleep(forTimeInterval: 0.5)
    let items = listWindowMenuItems(window)
    let marked = items.filter { !readText($0, kAXMenuItemMarkCharAttribute).isEmpty }
    postKey(escapeKey)
    return marked.isEmpty ? nil : marked.contains { readText($0, kAXTitleAttribute) == title }
}

// A toggle such as Hide Separator is retitled rather than marked, so a changed token also counts.
func applyTokenItem(_ title: String, to token: AXUIElement, field: AXUIElement, window: AXUIElement) throws {
    let before = readText(token, kAXValueAttribute)
    try chooseTokenItem(token, title: title, window: window)
    guard let after = listTokens(in: field).last else { throw failCustomFormat("the token vanished") }
    if readText(after, kAXValueAttribute) != before { return }
    guard readTokenItemMarked(after, title: title, window: window) != false else {
        throw failCustomFormat("the token did not take '\(title)', and still reads '\(before)'")
    }
}

// Each part reads back what it changed, so a dialog that ignored a step fails it.
func editCustomFormat(_ part: String, value: String, in window: AXUIElement) throws {
    let sheet = try findCustomFormatSheet(in: window)
    guard let field = findFormatField(in: sheet) else { throw failCustomFormat("the format field is missing") }
    switch part {
    case "Name":
        guard let name = collectElements(sheet).first(where: {
            readText($0, kAXRoleAttribute) == kAXTextFieldRole
                && readText($0, kAXHelpAttribute).hasPrefix("Type a name")
        }) else { throw failCustomFormat("the Name field is missing") }
        AXUIElementSetAttributeValue(name, kAXValueAttribute as CFString, value as CFString)
        guard readText(name, kAXValueAttribute) == value else {
            throw failCustomFormat("the Name field reads '\(readText(name, kAXValueAttribute))'")
        }
    case "Type":
        guard let menu = collectElements(sheet).first(where: {
            readText($0, kAXRoleAttribute) == kAXPopUpButtonRole
                && readText($0, kAXHelpAttribute).hasPrefix("Choose a type")
        }) else { throw failCustomFormat("the Type menu is missing") }
        try choosePopUpItem(menu, title: value, setting: "Type")
        Thread.sleep(forTimeInterval: 0.5)
        guard readText(menu, kAXValueAttribute) == value else {
            throw failCustomFormat("the Type menu reads '\(readText(menu, kAXValueAttribute))'")
        }
    case "Clear":
        AXUIElementSetAttributeValue(field, kAXFocusedAttribute as CFString, kCFBooleanTrue)
        postKey(aKey, flags: .maskCommand)
        postKey(deleteKey)
        guard readText(field, kAXValueAttribute).isEmpty else {
            throw failCustomFormat("the format field still reads '\(readText(field, kAXValueAttribute))'")
        }
    case "Text", "TextBefore":
        guard let frame = readFrame(field) else { throw failCustomFormat("the format field has no position") }
        clickPointer(at: CGPoint(x: frame.maxX - 4, y: frame.midY))
        postKey(part == "Text" ? rightArrowKey : leftArrowKey, flags: .maskCommand)
        AXUIElementSetAttributeValue(field, kAXSelectedTextAttribute as CFString, value as CFString)
        Thread.sleep(forTimeInterval: 0.5)
        let shown = readText(field, kAXValueAttribute)
        guard part == "Text" ? shown.hasSuffix(value) : shown.hasPrefix(value) else {
            throw failCustomFormat("the format field reads '\(readText(field, kAXValueAttribute))'")
        }
    case "Rule":
        let rulesBefore = listRuleMenus(in: sheet).count
        guard let add = collectElements(sheet).first(where: {
            readText($0, kAXRoleAttribute) == kAXButtonRole && readText($0, kAXTitleAttribute) == "Add a Rule"
        }) else { throw failCustomFormat("the Add a Rule button is missing") }
        AXUIElementPerformAction(add, kAXPressAction as CFString)
        Thread.sleep(forTimeInterval: 1.0)
        let menus = listRuleMenus(in: try findCustomFormatSheet(in: window))
        guard menus.count == rulesBefore + 1, let menu = menus.last else {
            throw failCustomFormat("Add a Rule left \(menus.count) rules")
        }
        try choosePopUpItem(menu, title: value, setting: "Rule")
        Thread.sleep(forTimeInterval: 0.5)
        guard readText(menu, kAXValueAttribute) == value else {
            throw failCustomFormat("the rule reads '\(readText(menu, kAXValueAttribute))'")
        }
    case "RuleValue":
        guard let input = collectElements(sheet).last(where: {
            readText($0, kAXRoleAttribute) == kAXTextFieldRole
                && readText($0, kAXHelpAttribute).hasPrefix("Type a value for this rule")
        }) else { throw failCustomFormat("no rule has a value field") }
        AXUIElementSetAttributeValue(input, kAXFocusedAttribute as CFString, kCFBooleanTrue)
        AXUIElementSetAttributeValue(input, kAXValueAttribute as CFString, value as CFString)
        AXUIElementPerformAction(input, kAXConfirmAction as CFString)
        Thread.sleep(forTimeInterval: 0.5)
        // The field groups its digits as it shows them, so 1000 reads back as 1,000.
        guard readText(input, kAXValueAttribute).replacingOccurrences(of: ",", with: "") == value else {
            throw failCustomFormat("the rule's value reads '\(readText(input, kAXValueAttribute))'")
        }
    case "Token":
        guard let last = listTokens(in: field).last else { throw failCustomFormat("the format field holds no token") }
        try applyTokenItem(value, to: last, field: field, window: window)
    case "OK":
        guard let ok = collectElements(sheet).first(where: {
            readText($0, kAXRoleAttribute) == kAXButtonRole && readText($0, kAXTitleAttribute) == "OK"
        }) else { throw failCustomFormat("the OK button is missing") }
        AXUIElementPerformAction(ok, kAXPressAction as CFString)
        Thread.sleep(forTimeInterval: 1.0)
        let open = (readAttribute(window, kAXChildrenAttribute) as? [AXUIElement] ?? [])
            .contains { readText($0, kAXRoleAttribute) == kAXSheetRole && findFormatField(in: $0) != nil }
        if open { throw failCustomFormat("the dialog stayed open after OK: " + readAlertText([sheet]).joined(separator: " ")) }
    default:
        let before = listTokens(in: field).count
        let token = try findPaletteToken(part, in: sheet)
        guard let from = readFrame(token), let to = readFrame(field) else {
            throw failCustomFormat("the \(part) token has no position on screen")
        }
        dragPointer(from: CGPoint(x: from.midX, y: from.midY), to: CGPoint(x: to.maxX - 8, y: to.midY))
        let tokens = listTokens(in: field)
        guard tokens.count == before + 1, let dropped = tokens.last else {
            throw failCustomFormat("dragging the \(part) token left the field with \(tokens.count) tokens")
        }
        if !value.isEmpty { try applyTokenItem(value, to: dropped, field: field, window: window) }
    }
}

// Two negative styles are both titled (100), red and plain, so `(100) #2` names the second.
func readItemChoice(_ value: String) -> (title: String, occurrence: Int) {
    guard let marker = value.range(of: " #", options: .backwards),
          let occurrence = Int(value[marker.upperBound...]), occurrence > 0
    else { return (value, 1) }
    return (String(value[..<marker.lowerBound]), occurrence)
}

func choosePopUpItem(_ popUp: AXUIElement, title choice: String, setting: String) throws {
    let (title, occurrence) = readItemChoice(choice)
    AXUIElementPerformAction(popUp, kAXPressAction as CFString)
    Thread.sleep(forTimeInterval: 0.5)
    var items = (readAttribute(popUp, kAXChildrenAttribute) as? [AXUIElement] ?? [])
        .filter { readText($0, kAXRoleAttribute) == kAXMenuRole }
        .flatMap { readAttribute($0, kAXChildrenAttribute) as? [AXUIElement] ?? [] }
    if items.isEmpty, let window = readAttribute(popUp, kAXWindowAttribute) {
        items = listWindowMenuItems(window as! AXUIElement)
    }
    let matching = items.filter { readText($0, kAXTitleAttribute) == title }
    guard matching.count >= occurrence else {
        // A menu left open blocks every AppleScript after it, so Escape follows the cancel.
        AXUIElementPerformAction(popUp, kAXCancelAction as CFString)
        postKey(escapeKey)
        let titles = items.map { readText($0, kAXTitleAttribute) }.filter { !$0.isEmpty }
        throw HelperFailure(problem: HelperProblem(
            kind: "dataFormat",
            detail: "the '\(setting)' menu holds no '\(choice)', among: " + titles.joined(separator: ", "),
            remedy: "name an item the menu lists, then rerun"))
    }
    AXUIElementPerformAction(matching[occurrence - 1], kAXPressAction as CFString)
}

// Read back afterward, so a control Numbers did not take fails the step rather than the fixture.
func setSectionControl(
    _ setting: String, to value: String, showing valueRead: String? = nil, section name: String,
    newest: Bool = false, read: () throws -> [DataFormatControl]
) throws {
    // Rules repeat the same controls, so a step on them acts on the newest rule's.
    let find = { (section: [DataFormatControl]) in
        newest ? section.last { $0.reading.setting == setting }
            : section.first { $0.reading.setting == setting }
    }
    let section = try read()
    guard let control = find(section) else {
        throw HelperFailure(problem: HelperProblem(
            kind: "inspector",
            detail: "no \(name) setting '\(setting)' among: " + describeDataFormat(section),
            remedy: "name a setting the \(name) section shows, then rerun"))
    }
    switch control.reading.role {
    case kAXPopUpButtonRole, kAXMenuButtonRole:
        try choosePopUpItem(control.element, title: value, setting: setting)
    case kAXButtonRole where control.reading.value.isEmpty:
        AXUIElementPerformAction(control.element, kAXPressAction as CFString)
    case kAXCheckBoxRole, kAXRadioButtonRole, kAXButtonRole:
        if control.reading.value != value {
            AXUIElementPerformAction(control.element, kAXPressAction as CFString)
        }
    case kAXTextFieldRole:
        AXUIElementSetAttributeValue(control.element, kAXFocusedAttribute as CFString, kCFBooleanTrue)
        AXUIElementSetAttributeValue(control.element, kAXValueAttribute as CFString, value as CFString)
        AXUIElementPerformAction(control.element, kAXConfirmAction as CFString)
    default:
        throw HelperFailure(problem: HelperProblem(
            kind: "inspector",
            detail: "'\(setting)' is a \(control.reading.role), which a step cannot set",
            remedy: "set a pop-up, a checkbox, a radio button or a field"))
    }
    Thread.sleep(forTimeInterval: 1.0)
    let after = try read()
    // A button that adds or removes a rule shows no value, so the section changes or a popover asks for the rule.
    if control.reading.role == kAXMenuButtonRole
        || control.reading.role == kAXButtonRole && control.reading.value.isEmpty {
        writeLog("\(name) section after '\(setting)': " + describeDataFormat(after))
        let window = readAttribute(control.element, kAXWindowAttribute)
        let isRuleAsked = window.map { !listPopoverElements(in: $0 as! AXUIElement).isEmpty } ?? false
        guard isRuleAsked || after.map(\.reading.setting) != section.map(\.reading.setting) else {
            throw HelperFailure(problem: HelperProblem(
                kind: "inspector", detail: "'\(setting)' was pressed and the \(name) section still reads: "
                    + describeDataFormat(after),
                remedy: "look at the section in Numbers, then rerun"))
        }
        return
    }
    let wanted = control.reading.role == kAXPopUpButtonRole ? readItemChoice(value).title : valueRead ?? value
    guard let shown = find(after), shown.reading.value == wanted
    else {
        throw HelperFailure(problem: HelperProblem(
            kind: "inspector",
            detail: "'\(setting)' was set to '\(value)', and the \(name) section now reads: "
                + describeDataFormat(after),
            remedy: "spell the value as the section reads it, then rerun"))
    }
}

let bandCheckBoxName = "Alternating Row Color"

// The Table tab names the checkbox by its title or its description, so either matches.
func findBandCheckBox(in window: AXUIElement) -> AXUIElement? {
    collectElements(window).first {
        readText($0, kAXRoleAttribute) == kAXCheckBoxRole
            && [readText($0, kAXTitleAttribute), readText($0, kAXDescriptionAttribute)]
                .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }.contains(bandCheckBoxName)
    }
}

func setTableBand(_ value: String, in window: AXUIElement) throws {
    guard let wanted = ["on": "1", "off": "0"][value] else {
        throw HelperFailure(problem: HelperProblem(
            kind: "request", detail: "a tableBandSet step takes on or off, and was given '\(value)'",
            remedy: "give on or off as the step's value"))
    }
    try openInspectorTab("Table", in: window)
    var checkBox = findBandCheckBox(in: window)
    var rereads = 0
    while checkBox == nil, rereads < windowAttempts {
        Thread.sleep(forTimeInterval: retryPauseSeconds)
        rereads += 1
        checkBox = findBandCheckBox(in: window)
    }
    guard let checkBox else {
        if let locked = findSessionProblems().first { throw HelperFailure(problem: locked) }
        let boxes = collectElements(window).filter { readText($0, kAXRoleAttribute) == kAXCheckBoxRole }
            .map { "'\(readText($0, kAXTitleAttribute))' / '\(readText($0, kAXDescriptionAttribute))'" }
        throw HelperFailure(problem: HelperProblem(
            kind: "inspector",
            detail: "the Table tab holds no '\(bandCheckBoxName)' checkbox, among: "
                + boxes.joined(separator: ", "),
            remedy: "correct bandCheckBoxName in the helper, then rebuild it"))
    }
    if readText(checkBox, kAXValueAttribute) != wanted {
        AXUIElementPerformAction(checkBox, kAXPressAction as CFString)
        Thread.sleep(forTimeInterval: 1.0)
    }
    guard readText(checkBox, kAXValueAttribute) == wanted else {
        throw HelperFailure(problem: HelperProblem(
            kind: "inspector",
            detail: "'\(bandCheckBoxName)' was pressed and still reads '\(readText(checkBox, kAXValueAttribute))'",
            remedy: "select a cell of the table before the step, then rerun"))
    }
}

// Each table property a step may set, by the name Numbers' scripting gives it.
let tableHeaderProperties: Set<String> = ["header row count", "header column count", "footer row count"]

// `#RRGGBB` as the 16-bit components Numbers' scripting takes, or nil for any other text.
func readHexColor(_ text: String) -> [Int]? {
    guard text.count == 7, text.first == "#", let packed = Int(text.dropFirst(), radix: 16) else {
        return nil
    }
    return [packed >> 16, (packed >> 8) & 0xFF, packed & 0xFF].map { $0 * 257 }
}

// MARK: Capture

func readFrame(_ element: AXUIElement) -> CGRect? {
    guard let position = readAttribute(element, kAXPositionAttribute),
          let size = readAttribute(element, kAXSizeAttribute)
    else { return nil }
    var origin = CGPoint.zero
    var extent = CGSize.zero
    // Both attributes are AXValue by the Accessibility contract, so the casts cannot fail.
    AXValueGetValue(position as! AXValue, .cgPoint, &origin)
    AXValueGetValue(size as! AXValue, .cgSize, &extent)
    return CGRect(origin: origin, size: extent)
}

// Captured at the display's own pixels and kept lossless, so graphical detail stays sharp.
// ScreenCaptureKit captures one window whether it is hidden or covered, which `screencapture -l` cannot.
// Every error ScreenCaptureKit reports, the underlying ones included, so a log says why.
func describeError(_ error: Error) -> String {
    let error = error as NSError
    var parts = ["\(error.domain) \(error.code): \(error.localizedDescription)"]
    if let underlying = error.userInfo[NSUnderlyingErrorKey] as? Error {
        parts.append("underlying " + describeError(underlying))
    }
    for each in (error.userInfo[NSMultipleUnderlyingErrorsKey] as? [Error]) ?? [] {
        parts.append("underlying " + describeError(each))
    }
    return parts.joined(separator: "; ")
}

func captureWindowImage(id windowId: Int) -> (CGImage?, String, Bool) {
    var image: CGImage?
    var said = ""
    var streamFailed = false
    let done = DispatchSemaphore(value: 0)
    SCShareableContent.getExcludingDesktopWindows(true, onScreenWindowsOnly: false) { content, error in
        guard let window = content?.windows.first(where: { Int($0.windowID) == windowId }) else {
            said = error.map { "\($0)" } ?? "ScreenCaptureKit lists no window \(windowId)"
            done.signal()
            return
        }
        let filter = SCContentFilter(desktopIndependentWindow: window)
        let configuration = SCStreamConfiguration()
        configuration.width = Int(filter.contentRect.width * CGFloat(filter.pointPixelScale))
        configuration.height = Int(filter.contentRect.height * CGFloat(filter.pointPixelScale))
        configuration.ignoreShadowsSingleWindow = true
        configuration.showsCursor = false
        SCScreenshotManager.captureImage(contentFilter: filter, configuration: configuration) { captured, error in
            image = captured
            let state = "window \(windowId) on screen \(window.isOnScreen), frame \(window.frame), "
                + "layer \(window.windowLayer), owner \(window.owningApplication?.bundleIdentifier ?? "none"), "
                + "requested \(configuration.width)x\(configuration.height)"
            said = error.map { "\(describeError($0)); \(state)" } ?? state
            streamFailed = (error as NSError?).map {
                $0.domain == SCStreamErrorDomain && $0.code == streamStartFailedError
            } ?? false
            done.signal()
        }
    }
    done.wait()
    return (image, said, streamFailed)
}

func writePng(_ image: CGImage, to path: String) -> Bool {
    guard let destination = CGImageDestinationCreateWithURL(
        URL(fileURLWithPath: path) as CFURL, UTType.png.identifier as CFString, 1, nil)
    else { return false }
    CGImageDestinationAddImage(destination, image, nil)
    return CGImageDestinationFinalize(destination)
}

@discardableResult
func captureWindow(
    id windowId: Int, window: AXUIElement, crop: CGRect?, to path: String, pid: pid_t
) throws -> CGImage {
    var captured: CGImage?
    var said = ""
    var streamFailed = false
    // ScreenCaptureKit rejects a hidden app's window, measured 2026-10-29 on macOS 26.6.1,
    // so Numbers is shown for the capture alone and hidden again.
    let hidden = NSRunningApplication(processIdentifier: pid)?.isHidden ?? false
    // Showing Numbers leaves the developer's app in front, measured 2026-10-29, logged.
    let front = NSWorkspace.shared.frontmostApplication
    if hidden { setNumbersHidden(pid: pid, false) }
    defer {
        if hidden { setNumbersHidden(pid: pid, true) }
        writeLog("front before capture \(front?.bundleIdentifier ?? "none"), after "
            + "\(NSWorkspace.shared.frontmostApplication?.bundleIdentifier ?? "none")")
    }
    // A window not yet drawn captures on a later try.
    for _ in 0..<windowAttempts {
        (captured, said, streamFailed) = captureWindowImage(id: windowId)
        if captured != nil { break }
        Thread.sleep(forTimeInterval: streamFailed ? streamRetryPauseSeconds : retryPauseSeconds)
    }
    let counts = countNumbersWindows(pid: pid)
    writeLog("captured \((path as NSString).lastPathComponent): \(captured != nil) (\(said)), "
        + "Numbers hidden before \(hidden), windows on screen \(counts.onScreen) of \(counts.all)")
    let failure = HelperFailure(problem: HelperProblem(
        kind: "capture",
        detail: "the Numbers window could not be captured to \((path as NSString).lastPathComponent): \(said)",
        remedy: "check Screen Recording for pybersdev-golden-confirm, then rerun"))
    guard var image = captured else { throw failure }
    if let crop, let frame = readFrame(window), frame.width > 0 {
        let scale = CGFloat(image.width) / frame.width
        let pixels = CGRect(
            x: (crop.minX - frame.minX) * scale, y: (crop.minY - frame.minY) * scale,
            width: crop.width * scale, height: crop.height * scale).integral
        guard let cropped = image.cropping(to: pixels) else { throw failure }
        image = cropped
    }
    guard writePng(image, to: path) else { throw failure }
    return image
}

// Every cluster of the chip's blue left of `width` pixels with a triangle's size and fill.
func findChips(in image: CGImage, width: Int) -> [CGRect] {
    let columns = image.width, rows = image.height
    var pixels = [UInt8](repeating: 0, count: columns * rows * 4)
    guard let context = CGContext(
        data: &pixels, width: columns, height: rows, bitsPerComponent: 8,
        bytesPerRow: columns * 4, space: CGColorSpaceCreateDeviceRGB(),
        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
    else { return [] }
    context.draw(image, in: CGRect(x: 0, y: 0, width: columns, height: rows))
    let scanned = min(width, columns)
    var marked = [Bool](repeating: false, count: columns * rows)
    for row in 0..<rows {
        for column in 0..<scanned {
            let at = (row * columns + column) * 4
            marked[row * columns + column] =
                abs(Int(pixels[at]) - chipColor.red) <= chipColorTolerance
                && abs(Int(pixels[at + 1]) - chipColor.green) <= chipColorTolerance
                && abs(Int(pixels[at + 2]) - chipColor.blue) <= chipColorTolerance
        }
    }
    var chips: [CGRect] = []
    for start in marked.indices where marked[start] {
        var stack = [start], count = 0
        var (left, top, right, bottom) = (columns, rows, 0, 0)
        marked[start] = false
        while let at = stack.popLast() {
            count += 1
            let (row, column) = (at / columns, at % columns)
            (left, top) = (min(left, column), min(top, row))
            (right, bottom) = (max(right, column), max(bottom, row))
            for next in [at - 1, at + 1, at - columns, at + columns]
            where next >= 0 && next < marked.count && marked[next]
                && abs(next % columns - column) <= 1 {
                marked[next] = false
                stack.append(next)
            }
        }
        let box = CGRect(x: left, y: top, width: right - left + 1, height: bottom - top + 1)
        let fill = Double(count) / Double(box.width * box.height)
        if chipPixelRange.contains(count) && chipFillRange.contains(fill) {
            chips.append(box)
        }
    }
    return chips
}

// The inspector's left edge, so a chip is looked for on the sheet alone.
func findInspectorLeft(in window: AXUIElement) -> CGFloat? {
    collectElements(window).first(where: {
        readText($0, kAXRoleAttribute) == kAXRadioButtonRole
            && readText($0, kAXDescriptionAttribute) == "Table"
    }).flatMap(readFrame).map { $0.minX - 6 }
}

func recordChips(
    in image: CGImage, sheet: String, window: AXUIElement, captureDirectory: String,
    result: inout HelperResult
) {
    guard let frame = readFrame(window), frame.width > 0 else { return }
    let scale = CGFloat(image.width) / frame.width
    let width = findInspectorLeft(in: window).map { Int(($0 - frame.minX) * scale) } ?? image.width
    for (index, chip) in findChips(in: image, width: width).enumerated() {
        let margin = chipContextPoints * scale
        let area = chip.insetBy(dx: -margin, dy: -margin / 2)
            .intersection(CGRect(x: 0, y: 0, width: image.width, height: image.height)).integral
        let path = (captureDirectory as NSString).appendingPathComponent(
            formatCaptureName(["chip", sheet, String(index + 1)]))
        guard let closeUp = image.cropping(to: area), writePng(closeUp, to: path) else { continue }
        result.chipCaptures.append(ChipCapture(
            sheet: sheet, path: path, x: Double(chip.midX / scale), y: Double(chip.midY / scale)))
    }
}

func findDataFormatFrame(in window: AXUIElement) -> CGRect? {
    let elements = collectElements(window)
    guard let tabs = elements.first(where: {
        readText($0, kAXRoleAttribute) == kAXRadioButtonRole
            && readText($0, kAXDescriptionAttribute) == "Table"
    }).flatMap(readFrame),
          let windowFrame = readFrame(window)
    else { return nil }
    let end = elements.first(where: {
        readText($0, kAXRoleAttribute) == kAXDisclosureTriangleRole
    }).flatMap(readFrame)
    let top = tabs.minY - 8
    let bottom = (end?.minY ?? windowFrame.maxY) - 8
    let left = tabs.minX - 6
    return CGRect(x: left, y: top, width: windowFrame.maxX - left, height: bottom - top)
}

func formatCaptureName(_ parts: [String]) -> String {
    let joined = parts.joined(separator: "-").lowercased()
    let kept = joined.map { $0.isLetter || $0.isNumber ? $0 : "-" }
    return String(kept) + ".png"
}

// MARK: Operations

func runPermissionsCheck(_ request: HelperRequest) -> HelperResult {
    var result = HelperResult(sourceHash: readSourceHash(), operation: request.operation.rawValue)
    result.problems = findSessionProblems() + findGrantProblems()
    if let automation = findAutomationProblem() { result.problems.append(automation) }
    return result
}

func readNumbersHidden(pid: pid_t) -> Bool {
    (readAttribute(AXUIElementCreateApplication(pid), kAXHiddenAttribute) as? Bool) ?? false
}

// Hidden, Numbers stays out of the developer's way between captures, which show it.
@discardableResult
func setNumbersHidden(pid: pid_t, _ hidden: Bool) -> Bool {
    let status = AXUIElementSetAttributeValue(
        AXUIElementCreateApplication(pid), kAXHiddenAttribute as CFString,
        (hidden ? kCFBooleanTrue : kCFBooleanFalse) as CFTypeRef)
    writeLog("set Numbers hidden \(hidden): status \(status.rawValue)")
    return status == .success
}

func launchNumbers() throws -> (NSRunningApplication, Bool) {
    if let running = findRunningNumbers() {
        return (running, false)
    }
    guard let url = NSWorkspace.shared.urlForApplication(withBundleIdentifier: numbersBundleIdentifier)
    else {
        throw HelperFailure(problem: HelperProblem(
            kind: "numbers",
            detail: "Numbers is not installed",
            remedy: "install Numbers from the App Store"))
    }
    let configuration = NSWorkspace.OpenConfiguration()
    configuration.activates = false
    configuration.hides = true
    var launched: NSRunningApplication?
    let done = DispatchSemaphore(value: 0)
    NSWorkspace.shared.openApplication(at: url, configuration: configuration) { application, _ in
        launched = application
        done.signal()
    }
    done.wait()
    guard let launched else {
        throw HelperFailure(problem: HelperProblem(
            kind: "numbers", detail: "Numbers did not launch", remedy: "open Numbers once by hand"))
    }
    // Numbers answers Apple Events only once it has finished launching.
    var attempts = 0
    while (try? runAppleScript("get name")) == nil, attempts < 60 {
        Thread.sleep(forTimeInterval: 0.5)
        attempts += 1
    }
    return (launched, true)
}

// Addressing Numbers after it has crashed would launch it again, so its process is checked.
func checkProcessEnded(pid: pid_t) -> Bool {
    for _ in 0..<windowAttempts {
        if kill(pid, 0) != 0 { return true }
        Thread.sleep(forTimeInterval: retryPauseSeconds)
    }
    return false
}

// A run that launched Numbers quits it, unless someone has since begun unsaved work there.
func quitNumbersLaunched(_ launched: Bool, numbers: NSRunningApplication) {
    let pid = numbers.processIdentifier
    guard launched, kill(pid, 0) == 0 else { return }
    do {
        try checkNoUnsavedDocuments(timeoutSeconds: quitTimeoutSeconds)
        _ = try runAppleScript("close every document saving no\nquit", timeoutSeconds: quitTimeoutSeconds)
        if checkProcessEnded(pid: pid) {
            writeLog("quit Numbers")
            return
        }
    } catch is HelperFailure {
        writeLog("left Numbers running: it holds unsaved work")
        return
    } catch {
        writeLog("Numbers did not answer: \(error)")
    }
    // A damaged golden can leave the Numbers this run launched hung, holding nothing of anyone's.
    numbers.forceTerminate()
    writeLog("force-quit the Numbers this run launched: \(checkProcessEnded(pid: pid))")
}

func dismissAlerts(_ alerts: [AXUIElement]) {
    for alert in alerts {
        let cancel = readAttribute(alert, kAXCancelButtonAttribute)
        let fallback = readAttribute(alert, kAXDefaultButtonAttribute)
        if let button = (cancel ?? fallback).map({ $0 as! AXUIElement }) {
            AXUIElementPerformAction(button, kAXPressAction as CFString)
        }
    }
}

func runDocumentInspect(_ request: HelperRequest) -> HelperResult {
    var result = HelperResult(sourceHash: readSourceHash(), operation: request.operation.rawValue)
    result.problems = findSessionProblems() + findGrantProblems()
    guard result.problems.isEmpty else { return result }
    result.convertedColors = (request.colors ?? []).map(convertStoredColor)
    do {
        let documentPath = try checkTemporaryPath(request.documentPath, field: "documentPath")
        let savedCopyPath = try checkTemporaryPath(request.savedCopyPath, field: "savedCopyPath")
        let captureDirectory = try checkCaptureDirectory(request.captureDirectory)
        let cells = request.cells ?? []
        let tables = request.tables ?? []
        let sheets = (tables.map(\.sheet) + cells.map(\.sheet))
            .reduce(into: [String]()) { if !$0.contains($1) { $0.append($1) } }
        let textOnly = request.textOnly ?? false
        let captureCount = textOnly ? 0 : sheets.count + cells.count
        guard captureCount <= (request.maxCaptures ?? 0) else {
            throw HelperFailure(problem: HelperProblem(
                kind: "captureLimit",
                detail: "this run needs \(captureCount) captures, over the limit of \(request.maxCaptures ?? 0)",
                remedy: "check fewer cells in one run"))
        }
        if request.freshNumbers == true, findRunningNumbers() != nil {
            throw HelperFailure(problem: HelperProblem(
                kind: "numbersRunning",
                detail: "Numbers is already running, and a damaged document can hang it",
                remedy: "quit Numbers, then rerun"))
        }
        writeLog("launching Numbers")
        let (numbers, launched) = try launchNumbers()
        result.launchedNumbers = launched
        if launched { numbersLaunchedByRun = numbers }
        writeLog("Numbers pid \(numbers.processIdentifier), launched by this run: \(launched)")
        defer { quitNumbersLaunched(launched, numbers: numbers) }
        let wasHidden = readNumbersHidden(pid: numbers.processIdentifier)
        var hideAttempts = 0
        while !setNumbersHidden(pid: numbers.processIdentifier, true), hideAttempts < windowAttempts {
            Thread.sleep(forTimeInterval: retryPauseSeconds)
            hideAttempts += 1
        }
        // A Numbers the developer already had open is shown again as it was found.
        defer {
            if !launched, !wasHidden, kill(numbers.processIdentifier, 0) == 0 {
                setNumbersHidden(pid: numbers.processIdentifier, false)
            }
        }
        writeLog("checking Automation")
        try checkAutomationPermission()
        try checkNoUnsavedDocuments()
        result.numbersVersion = try? runAppleScript("get version").stringValue
        try inspectDocument(
            documentPath: documentPath, savedCopyPath: savedCopyPath,
            captureDirectory: captureDirectory, cells: cells, tables: request.tables ?? [],
            sheets: textOnly ? [] : sheets, textOnly: textOnly, numbers: numbers,
            result: &result)
    } catch let failure as HelperFailure {
        result.problems.append(failure.problem)
    } catch let failure as AppleScriptError {
        result.problems.append(HelperProblem(
            kind: "appleScript",
            detail: "Numbers answered error \(failure.number): \(failure.message)",
            remedy: "look at Numbers for a dialog, then rerun"))
    } catch {
        result.problems.append(HelperProblem(
            kind: "helper", detail: String(describing: error), remedy: "rerun, then read the log"))
    }
    return result
}

// Opens one document, rejecting it and saying why when Numbers crashes, rejects it or warns.
func openDocument(
    _ documentPath: String, numbers: NSRunningApplication, result: inout HelperResult
) throws -> String {
    let documentId: String
    let existingWindows = readNumbersWindows(pid: numbers.processIdentifier)
    do {
        let opened = try runAppleScript(
            "set opened to open (POSIX file \(quoteAppleScript(documentPath)))\n"
                + "if opened is missing value then return missing value\n"
                + "return id of opened")
        Thread.sleep(forTimeInterval: 1.0)
        let alerts = findAlerts(pid: numbers.processIdentifier, excluding: existingWindows)
        result.alertText = readAlertText(alerts)
        guard let id = readOptionalText(opened) else {
            result.openOutcome = result.alertText.isEmpty ? "rejected" : "alert"
            dismissAlerts(alerts)
            throw HelperFailure(problem: HelperProblem(
                kind: "open",
                detail: "Numbers did not open the document"
                    + (result.alertText.isEmpty ? "" : ": " + result.alertText.joined(separator: " ")),
                remedy: "open a copy by hand to see what Numbers reports"))
        }
        documentId = id
    } catch let failure as AppleScriptError {
        // A dropped connection means Numbers died, however long its crash report keeps the process.
        let crashed = failure.number == connectionInvalidError
            || checkProcessEnded(pid: numbers.processIdentifier)
        writeLog("open failed with \(failure.number), process alive: \(kill(numbers.processIdentifier, 0) == 0)")
        if !crashed {
            let alerts = findAlerts(pid: numbers.processIdentifier, excluding: existingWindows)
            result.alertText = readAlertText(alerts)
            dismissAlerts(alerts)
        }
        result.openOutcome = crashed ? "crashed" : result.alertText.isEmpty ? "rejected" : "alert"
        let alert = result.alertText.joined(separator: " ")
        throw HelperFailure(problem: HelperProblem(
            kind: "open",
            detail: crashed
                ? "Numbers crashed while opening the document (error \(failure.number))"
                : alert.isEmpty
                    ? "Numbers rejected the document: \(failure.message)"
                    : "Numbers showed an alert while opening: \(alert)",
            remedy: "open a copy by hand to see what Numbers reports"))
    }
    guard result.alertText.isEmpty else {
        result.openOutcome = "alert"
        dismissAlerts(findAlerts(pid: numbers.processIdentifier, excluding: existingWindows))
        _ = try? runAppleScript("close (document id \(quoteAppleScript(documentId))) saving no")
        throw HelperFailure(problem: HelperProblem(
            kind: "open",
            detail: "Numbers warned while opening: " + result.alertText.joined(separator: " "),
            remedy: "open a copy by hand to read the whole alert"))
    }
    result.openOutcome = "opened"
    writeLog("opened \(documentId)")
    return documentId
}

func inspectDocument(
    documentPath: String, savedCopyPath: String, captureDirectory: String,
    cells: [CellAddress], tables: [TableAddress], sheets: [String], textOnly: Bool,
    numbers: NSRunningApplication, result: inout HelperResult
) throws {
    let documentId = try openDocument(documentPath, numbers: numbers, result: &result)
    // Opening a document can bring Numbers back into view.
    setNumbersHidden(pid: numbers.processIdentifier, true)
    defer {
        if kill(numbers.processIdentifier, 0) == 0 {
            _ = try? runAppleScript("close (document id \(quoteAppleScript(documentId))) saving no")
        }
    }

    let document = "document id \(quoteAppleScript(documentId))"
    let (windowId, window) = try findDocumentWindow(documentId: documentId, pid: numbers.processIdentifier)

    for sheet in sheets {
        // Any cell of the sheet brings it forward, and A1 exists in every table.
        let first = cells.first { $0.sheet == sheet }
            ?? tables.first { $0.sheet == sheet }.map { CellAddress(sheet: $0.sheet, table: $0.table, cell: "A1") }!
        try selectCell(first, documentId: documentId)
        let path = (captureDirectory as NSString).appendingPathComponent(
            formatCaptureName(["sheet", sheet]))
        // A capture that fails is recorded, and the readings that need none go on.
        do {
            let image = try captureWindow(
                id: Int(windowId), window: window, crop: nil, to: path,
                pid: numbers.processIdentifier)
            result.sheetCaptures.append(SheetCapture(sheet: sheet, path: path))
            recordChips(
                in: image, sheet: sheet, window: window,
                captureDirectory: captureDirectory, result: &result)
        } catch let failure as HelperFailure {
            result.problems.append(failure.problem)
        }
    }

    for address in cells {
        var reading = CellReading(address: address)
        let facts = try runAppleScript(
            "set c to \(formatCellReference(address, documentId: documentId))\n"
                + "return {formatted value of c, formula of c, (format of c) as text, value of c}")
        reading.formattedValue = facts.atIndex(1).flatMap(readOptionalText)
        reading.formula = facts.atIndex(2).flatMap(readOptionalText)
        reading.formatKind = facts.atIndex(3)?.stringValue
        reading.value = facts.atIndex(4).map(readCellValue)
        if textOnly {
            result.cells.append(reading)
            continue
        }
        try selectCell(address, documentId: documentId)
        try openInspectorTab("Cell", in: window)
        reading.dataFormat = try readDataFormat(in: window)
        let path = (captureDirectory as NSString).appendingPathComponent(
            formatCaptureName(["cell", address.sheet, address.table, address.cell]))
        do {
            try captureWindow(
                id: Int(windowId), window: window, crop: findDataFormatFrame(in: window),
                to: path, pid: numbers.processIdentifier)
            reading.inspectorCapture = path
        } catch let failure as HelperFailure {
            result.problems.append(failure.problem)
        }
        result.cells.append(reading)
    }

    for address in tables {
        result.tables.append(try readTable(address, documentId: documentId))
    }

    _ = try runAppleScript("save \(document) in (POSIX file \(quoteAppleScript(savedCopyPath)))")
    result.savedCopy = FileManager.default.fileExists(atPath: savedCopyPath)
}

// A document's window appears a moment after `open` returns, so the lookup waits for it.
func findDocumentWindow(documentId: String, pid: pid_t) throws -> (Int32, AXUIElement) {
    // A `whose document is` filter fails on Numbers' document-less windows, so each is tried.
    let lookup = "repeat with w in windows\n"
        + "try\n"
        + "if id of document of w is \(quoteAppleScript(documentId)) then return {id of w, name of w}\n"
        + "end try\n"
        + "end repeat\n"
        + "return {0, \"\"}"
    var seen = ""
    for attempt in 0..<windowAttempts {
        let facts = try runAppleScript(lookup)
        seen = facts.atIndex(2)?.stringValue ?? ""
        if let windowId = facts.atIndex(1)?.int32Value, windowId != 0,
           let window = findNumbersWindow(named: seen, pid: pid) {
            return (windowId, window)
        }
        // A window just opened can be off screen for a moment, so the desktop check waits.
        if attempt >= otherDesktopAttempts { try checkNumbersOnThisDesktop(pid: pid) }
        Thread.sleep(forTimeInterval: retryPauseSeconds)
    }
    throw HelperFailure(problem: HelperProblem(
        kind: "window",
        detail: "the opened document's window \(seen.isEmpty ? "never appeared" : "'\(seen)' was not reachable through Accessibility")",
        remedy: "keep the Numbers window out of full screen and not minimized, then rerun"))
}

// Row by row, so each name's position in the grid is explicit rather than inferred from order.
func readTable(_ address: TableAddress, documentId: String) throws -> TableReading {
    let facts = try runAppleScript(
        "set t to table \(quoteAppleScript(address.table)) of sheet \(quoteAppleScript(address.sheet)) "
            + "of document id \(quoteAppleScript(documentId))\n"
            + "set names to {}\n"
            + "set grid to {}\n"
            + "repeat with r in rows of t\n"
            + "set end of names to name of cells of r\n"
            + "set kinds to {}\n"
            + "set aligns to {}\n"
            + "repeat with c in cells of r\n"
            + "set end of kinds to (format of c) as text\n"
            + "set end of aligns to (alignment of c) as text\n"
            + "end repeat\n"
            + "set end of grid to {value of cells of r, formula of cells of r, kinds, "
            + "background color of cells of r, aligns}\n"
            + "end repeat\n"
            + "return {row count of t, column count of t, names, grid, "
            + "height of every row of t, width of every column of t}")
    let readSizes = { (position: Int) -> [Double] in
        let sizes = facts.atIndex(position)
        return (0..<(sizes?.numberOfItems ?? 0)).map { sizes?.atIndex($0 + 1)?.doubleValue ?? .nan }
    }
    let rows = facts.atIndex(3)
    let cellNames = (0..<(rows?.numberOfItems ?? 0)).map { row in
        let names = rows?.atIndex(row + 1)
        return (0..<(names?.numberOfItems ?? 0)).map { names?.atIndex($0 + 1)?.stringValue ?? "" }
    }
    let grid = facts.atIndex(4)
    let cellFacts = (0..<(grid?.numberOfItems ?? 0)).map { row -> [CellFact] in
        let columns = grid?.atIndex(row + 1)
        let values = columns?.atIndex(1), formulas = columns?.atIndex(2), kinds = columns?.atIndex(3)
        let backgrounds = columns?.atIndex(4), alignments = columns?.atIndex(5)
        return (0..<(values?.numberOfItems ?? 0)).map { column in
            CellFact(
                value: values?.atIndex(column + 1).map(readCellValue) ?? CellValue(kind: "empty", text: ""),
                formula: formulas?.atIndex(column + 1).flatMap(readOptionalText),
                formatKind: kinds?.atIndex(column + 1)?.stringValue,
                background: backgrounds?.atIndex(column + 1).flatMap(readBackground),
                alignment: alignments?.atIndex(column + 1)?.stringValue)
        }
    }
    return TableReading(
        address: address, rowCount: Int(facts.atIndex(1)?.int32Value ?? 0),
        columnCount: Int(facts.atIndex(2)?.int32Value ?? 0), cellNames: cellNames,
        cellFacts: cellFacts, rowHeights: readSizes(5), columnWidths: readSizes(6))
}

func selectCell(_ address: CellAddress, documentId: String) throws {
    let document = "document id \(quoteAppleScript(documentId))"
    _ = try runAppleScript(
        "set t to table \(quoteAppleScript(address.table)) of sheet \(quoteAppleScript(address.sheet)) of \(document)\n"
            + "set active sheet of \(document) to sheet \(quoteAppleScript(address.sheet)) of \(document)\n"
            + "set selection range of t to range \(quoteAppleScript(address.cell + ":" + address.cell)) of t")
    Thread.sleep(forTimeInterval: 0.5)
}

// MARK: Editing

// A menu bar lists its items directly, and every other item holds its own inside one AXMenu.
func listMenuItems(_ element: AXUIElement) -> [AXUIElement] {
    (readAttribute(element, kAXChildrenAttribute) as? [AXUIElement] ?? []).flatMap { child in
        readText(child, kAXRoleAttribute) == kAXMenuRole
            ? readAttribute(child, kAXChildrenAttribute) as? [AXUIElement] ?? [] : [child]
    }
}

func pressMenuItem(_ item: EditMenuItem, pid: pid_t) throws {
    try pressMenuPath(item.path, pid: pid)
}

// A menu path a recipe gives, `Insert > Shape > Oval`, each title as Numbers shows it.
func pressMenuPath(_ path: [String], pid: pid_t) throws {
    guard let bar = readAttribute(AXUIElementCreateApplication(pid), kAXMenuBarAttribute) else {
        throw HelperFailure(problem: HelperProblem(
            kind: "menu", detail: "Numbers' menu bar was not reachable through Accessibility",
            remedy: "bring Numbers forward, then rerun"))
    }
    var element = bar as! AXUIElement
    for title in path {
        let items = listMenuItems(element)
        let matches = { (each: AXUIElement) -> Bool in
            let shown = readText(each, kAXTitleAttribute)
            return shown == title || (title == "Undo" && shown.hasPrefix("Undo "))
        }
        guard let found = items.first(where: matches) else {
            let titles = items.map { readText($0, kAXTitleAttribute) }.filter { !$0.isEmpty }
            throw HelperFailure(problem: HelperProblem(
                kind: "menu",
                detail: "no menu item '\(title)' on the way to \(path.joined(separator: " > ")), "
                    + "among: " + titles.joined(separator: ", "),
                remedy: "correct the menu path, then rerun"))
        }
        element = found
    }
    guard readAttribute(element, kAXEnabledAttribute) as? Bool != false else {
        throw HelperFailure(problem: HelperProblem(
            kind: "menu", detail: "\(path.joined(separator: " > ")) is disabled",
            remedy: "check the selection the step before it makes"))
    }
    AXUIElementPerformAction(element, kAXPressAction as CFString)
    Thread.sleep(forTimeInterval: 1.0)
}

func formatTableReference(_ step: EditStep, documentId: String) throws -> String {
    guard let sheet = step.sheet, let table = step.table else {
        throw HelperFailure(problem: HelperProblem(
            kind: "request", detail: "a \(step.action.rawValue) step needs a sheet and a table",
            remedy: "run the helper only through the golden confirmation"))
    }
    return "table \(quoteAppleScript(table)) of sheet \(quoteAppleScript(sheet)) "
        + "of document id \(quoteAppleScript(documentId))"
}

func formatRangeReference(_ step: EditStep, documentId: String) throws -> (table: String, range: String) {
    let table = try formatTableReference(step, documentId: documentId)
    guard let range = step.range else {
        throw HelperFailure(problem: HelperProblem(
            kind: "request", detail: "a \(step.action.rawValue) step needs a range",
            remedy: "run the helper only through the golden confirmation"))
    }
    return (table, "range \(quoteAppleScript(range))")
}

// Only letters then digits parse, so nothing else from a request reaches the script.
func readCellPosition(_ cell: String) -> (row: Int, column: Int)? {
    let letters = cell.prefix { $0.isASCII && $0.isUppercase }
    guard !letters.isEmpty, let row = Int(cell.dropFirst(letters.count)), row > 0 else { return nil }
    let column = letters.reduce(0) { $0 * 26 + Int($1.asciiValue! - 64) }
    return (row, column)
}

func selectRange(_ step: EditStep, documentId: String) throws {
    let (table, range) = try formatRangeReference(step, documentId: documentId)
    endTextEditing()
    _ = try runAppleScript(
        "set t to \(table)\n"
            + "set active sheet of document id \(quoteAppleScript(documentId)) to sheet "
            + "\(quoteAppleScript(step.sheet ?? "")) of document id \(quoteAppleScript(documentId))\n"
            + "set selection range of t to \(range) of t")
    Thread.sleep(forTimeInterval: 0.5)
}

// Whether a textSelect step left a cell open for editing, which must end before cells are selected.
nonisolated(unsafe) var isEditingText = false

// Command-Return stops editing and selects the cell, as Numbers' shortcuts list it.
func endTextEditing() {
    guard isEditingText else { return }
    postKey(returnKey, flags: .maskCommand)
    Thread.sleep(forTimeInterval: 0.5)
    isEditingText = false
}

// Option-Return begins editing a selected cell, and also breaks a paragraph once editing.
func beginTextEditing(_ step: EditStep, documentId: String) throws {
    try selectRange(step, documentId: documentId)
    postKey(returnKey, flags: .maskAlternate)
    Thread.sleep(forTimeInterval: 0.5)
    isEditingText = true
}

func typeCharacters(_ text: String) {
    let units = Array(text.utf16)
    for isDown in [true, false] {
        let event = CGEvent(keyboardEventSource: nil, virtualKey: 0, keyDown: isDown)!
        event.keyboardSetUnicodeString(stringLength: units.count, unicodeString: units)
        event.post(tap: .cghidEventTap)
    }
    Thread.sleep(forTimeInterval: 0.1)
}

// A paragraph break is Option-Return and a line break Shift-Option-Return, as a person types them.
func typeCellText(_ step: EditStep, documentId: String) throws {
    guard let value = step.value, !value.isEmpty else {
        throw HelperFailure(problem: HelperProblem(
            kind: "request", detail: "a textType step needs the text to type as its value",
            remedy: "give the text, a paragraph break as \\n and a line break as \\u2028"))
    }
    try beginTextEditing(step, documentId: documentId)
    postKey(downArrowKey, flags: .maskCommand)
    var pending = ""
    for character in value {
        guard character == "\n" || character == "\u{2028}" else {
            pending.append(character)
            continue
        }
        if !pending.isEmpty { typeCharacters(pending) }
        pending = ""
        postKey(returnKey, flags: character == "\n" ? .maskAlternate : [.maskAlternate, .maskShift])
    }
    if !pending.isEmpty { typeCharacters(pending) }
    Thread.sleep(forTimeInterval: 0.3)
    // Autocorrect can replace a typed word, so the cell is read back and the run stops if it changed.
    endTextEditing()
    let (table, _) = try formatRangeReference(step, documentId: documentId)
    let held = try runAppleScript(
        "set t to \(table)\nget value of cell \(quoteAppleScript(step.range ?? "")) of t").stringValue ?? ""
    guard held == step.text else {
        throw HelperFailure(problem: HelperProblem(
            kind: "edit",
            detail: "\(step.range ?? "") holds \(held.debugDescription) after typing, not "
                + "\((step.text ?? "").debugDescription)",
            remedy: "type words autocorrect leaves alone, then rerun"))
    }
}

// The pasteboard is restored afterward, so a copy made to check a selection leaves nothing behind.
func readSelectedText() -> String {
    let pasteboard = NSPasteboard.general
    let kept = pasteboard.string(forType: .string)
    pasteboard.clearContents()
    postKey(cKey, flags: .maskCommand)
    Thread.sleep(forTimeInterval: 0.5)
    let copied = pasteboard.string(forType: .string) ?? ""
    pasteboard.clearContents()
    if let kept { pasteboard.setString(kept, forType: .string) }
    return copied
}

// Accessibility shows no text inside a cell, so the keys a person presses select the slice.
func selectCellText(_ step: EditStep, documentId: String) throws {
    guard let start = step.textStart, let length = step.textLength, let expected = step.text,
          start >= 0, length > 0 else {
        throw HelperFailure(problem: HelperProblem(
            kind: "request", detail: "a textSelect step needs its slice in characters and its text",
            remedy: "run it through measure, which reads the slice from the document"))
    }
    try beginTextEditing(step, documentId: documentId)
    postKey(upArrowKey, flags: .maskCommand)
    for _ in 0..<start { postKey(rightArrowKey) }
    for _ in 0..<length { postKey(rightArrowKey, flags: .maskShift) }
    Thread.sleep(forTimeInterval: 0.3)
    // A selection of other characters would style the wrong ones, so the run stops.
    let copied = readSelectedText()
    guard copied == expected else {
        throw HelperFailure(problem: HelperProblem(
            kind: "edit",
            detail: "the selection in \(step.range ?? "") holds \(copied.debugDescription), "
                + "not \(expected.debugDescription)",
            remedy: "check the slice against the cell's text, then rerun"))
    }
}

// The AppleScript properties a step states for a drawable, in the order Numbers applies them.
func formatDrawableProperties(_ step: EditStep) -> [(name: String, value: String)] {
    var properties: [(name: String, value: String)] = []
    if let width = step.width { properties.append(("width", "\(width)")) }
    if let height = step.height { properties.append(("height", "\(height)")) }
    if let left = step.left, let top = step.top { properties.append(("position", "{\(left), \(top)}")) }
    if let rotation = step.rotation { properties.append(("rotation", "\(rotation)")) }
    if let opacity = step.opacity { properties.append(("opacity", "\(opacity)")) }
    if let description = step.description { properties.append(("description", quoteAppleScript(description))) }
    // Locked last, since Numbers declines to change a locked drawable.
    if let locked = step.locked { properties.append(("locked", "\(locked)")) }
    return properties
}

func formatItemReference(_ item: EditItem, step: EditStep, documentId: String) throws -> String {
    guard let sheet = step.sheet else {
        throw HelperFailure(problem: HelperProblem(
            kind: "request", detail: "a \(step.action.rawValue) step needs a sheet",
            remedy: "name the sheet the drawables sit on"))
    }
    let holder = item.group.map { "group \($0) of " } ?? ""
    let target = "\(holder)sheet \(quoteAppleScript(sheet)) of document id \(quoteAppleScript(documentId))"
    if item.drawable == .table, let name = item.name {
        return "table \(quoteAppleScript(name)) of \(target)"
    }
    guard let index = item.index, index >= 1 else {
        throw HelperFailure(problem: HelperProblem(
            kind: "request", detail: "a \(item.drawable.rawValue) item needs its index, counted from one",
            remedy: "give the index, or a table's name"))
    }
    return "\(item.drawable.rawValue) \(index) of \(target)"
}

// A drawable whose text differs from the step's is the wrong one, so the run stops.
func checkItemText(_ item: EditItem, specifier: String) throws {
    guard let expected = item.text else { return }
    let shown = try runAppleScript("get object text of \(specifier) as text").stringValue ?? ""
    guard shown.hasPrefix(expected) else {
        throw HelperFailure(problem: HelperProblem(
            kind: "edit", detail: "\(specifier) holds '\(shown)', not text beginning '\(expected)'",
            remedy: "correct the item's index in the recipe, then rerun"))
    }
}

// Numbers rounds a frame to whole points in its scripting, so a frame within one point agrees.
func checkDrawableProperties(_ step: EditStep, item specifier: String, named item: EditItem) throws {
    try checkItemText(item, specifier: specifier)
    let read = try runAppleScript(
        "set d to \(specifier)\nset p to position of d\n"
            + "return {item 1 of p, item 2 of p, width of d, height of d}")
    let number = { (index: Int) -> Double in read.atIndex(index)?.doubleValue ?? .nan }
    var differing: [String] = []
    if let left = step.left, abs(number(1) - left) > 1 { differing.append("left \(number(1)) for \(left)") }
    if let top = step.top, abs(number(2) - top) > 1 { differing.append("top \(number(2)) for \(top)") }
    if let width = step.widthRead ?? step.width, abs(number(3) - width) > 1 { differing.append("width \(number(3)) for \(width)") }
    if let height = step.heightRead ?? step.height, abs(number(4) - height) > 1 { differing.append("height \(number(4)) for \(height)") }
    // Numbers' scripting gives a group no locked property, so it is read only when set.
    if let locked = step.locked {
        let shown = try runAppleScript("get locked of \(specifier)").booleanValue
        if shown != locked { differing.append("locked for \(locked)") }
    }
    if let rotation = step.rotation {
        let shown = try runAppleScript("get rotation of \(specifier)").int32Value
        if Int(shown) != rotation { differing.append("rotation \(shown) for \(rotation)") }
    }
    if let opacity = step.opacity {
        let shown = try runAppleScript("get opacity of \(specifier)").int32Value
        if Int(shown) != opacity { differing.append("opacity \(shown) for \(opacity)") }
    }
    if let description = step.description {
        let shown = try runAppleScript("get description of \(specifier)").stringValue ?? ""
        if shown != description { differing.append("description '\(shown)' for '\(description)'") }
    }
    guard differing.isEmpty else {
        throw HelperFailure(problem: HelperProblem(
            kind: "edit", detail: "\(specifier) reads " + differing.joined(separator: ", "),
            remedy: "check the drawable in Numbers, then rerun the recipe"))
    }
}

// `3` as `row 3` and `B` as `column "B"`, with the property giving its size.
func formatTrackReference(_ track: String) -> (track: String, property: String)? {
    if let row = Int(track), row > 0 { return ("row \(row)", "height") }
    guard !track.isEmpty, track.allSatisfy({ $0.isASCII && $0.isUppercase }) else { return nil }
    return ("column \(quoteAppleScript(track))", "width")
}

func setTrackSize(_ step: EditStep, documentId: String) throws -> TrackReading {
    let table = try formatTableReference(step, documentId: documentId)
    guard let name = step.range, let (track, property) = formatTrackReference(name),
          let size = property == "height" ? step.height : step.width else {
        throw HelperFailure(problem: HelperProblem(
            kind: "request", detail: "a trackSet step needs a row such as 3 and its height, or a "
                + "column such as B and its width",
            remedy: "name the row or column as the step's range"))
    }
    let read = try runAppleScript(
        "set t to \(table)\nset \(property) of \(track) of t to \(size)\nget \(property) of \(track) of t"
    ).doubleValue
    // The size is recorded rather than required, since what Numbers clamps is the measurement.
    if let expected = property == "height" ? step.heightRead : step.widthRead,
       abs(read - expected) > 0.01 {
        throw HelperFailure(problem: HelperProblem(
            kind: "edit", detail: "\(track) was set to \(size) and reads \(read), not \(expected)",
            remedy: "correct the size the recipe records, then rerun"))
    }
    return TrackReading(
        document: step.document, address: TableAddress(sheet: step.sheet!, table: step.table!),
        track: name, sizeSet: size, sizeRead: read)
}

func readTracks(_ step: EditStep, documentId: String) throws -> [TrackReading] {
    let table = try formatTableReference(step, documentId: documentId)
    let sizes = try runAppleScript(
        "set t to \(table)\nreturn {name of every row of t, height of every row of t, "
            + "name of every column of t, width of every column of t}")
    return [(1, 2), (3, 4)].flatMap { names, values -> [TrackReading] in
        let count = sizes.atIndex(names)?.numberOfItems ?? 0
        return (0..<count).map { position in
            TrackReading(
                document: step.document, address: TableAddress(sheet: step.sheet!, table: step.table!),
                track: sizes.atIndex(names)?.atIndex(position + 1)?.stringValue ?? "",
                sizeRead: sizes.atIndex(values)?.atIndex(position + 1)?.doubleValue ?? .nan)
        }
    }
}

func runEditStep(
    _ step: EditStep, documentId: String, numbers: NSRunningApplication, result: inout HelperResult
) throws {
    let (_, window) = try findDocumentWindow(documentId: documentId, pid: numbers.processIdentifier)
    AXUIElementPerformAction(window, kAXRaiseAction as CFString)
    numbers.activate()
    Thread.sleep(forTimeInterval: 0.5)
    switch step.action {
    case .select:
        try selectRange(step, documentId: documentId)
    case .dataFormatSet:
        guard let setting = step.setting, let value = step.value else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a dataFormatSet step needs a setting and a value",
                remedy: "run the helper only through the golden confirmation"))
        }
        try selectRange(step, documentId: documentId)
        try openInspectorTab("Cell", in: window)
        try setSectionControl(setting, to: value, section: "Data Format") {
            try readDataFormatControls(in: window)
        }
    case .cellFillSet:
        guard let setting = step.setting, let value = step.value else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a cellFillSet step needs a setting and a value",
                remedy: "name a Fill control, such as Fill, and the value to give it"))
        }
        try selectRange(step, documentId: documentId)
        try openInspectorTab("Cell", in: window)
        try setSectionControl(setting, to: value, section: "Fill") { try readFillControls(in: window) }
    case .textControlSet:
        guard let setting = step.setting, let value = step.value else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a textControlSet step needs a setting and a value",
                remedy: "name a Text tab control, such as Paragraph Style, and its value"))
        }
        // A step with no range acts on the text a textSelect step selected.
        if step.range != nil { try selectRange(step, documentId: documentId) }
        try openInspectorTab("Text", in: window)
        if [paragraphStyleSetting, characterStyleSetting].contains(setting) {
            guard let row = step.row, let rows = step.rows else {
                throw HelperFailure(problem: HelperProblem(
                    kind: "request", detail: "a \(setting) step needs its menu row",
                    remedy: "run it through measure, which reads the row from the document"))
            }
            try chooseTextStyle(
                setting, name: value, row: row, of: rows, in: window, pid: numbers.processIdentifier
            )
        } else {
            try setSectionControl(setting, to: value, section: "Text") {
                try readTextControls(in: window)
            }
        }
    case .cellBackgroundSet:
        let (table, range) = try formatRangeReference(step, documentId: documentId)
        guard let color = step.value.flatMap(readHexColor) else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a cellBackgroundSet step needs a color such as #FF3B30",
                remedy: "give the color as # and six hex digits"))
        }
        _ = try runAppleScript(
            "set t to \(table)\nset background color of \(range) of t to "
                + "{\(color.map(String.init).joined(separator: ", "))}")
    case .textColorSet:
        let (table, range) = try formatRangeReference(step, documentId: documentId)
        guard let color = step.value.flatMap(readHexColor) else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a textColorSet step needs a color such as #FF0000",
                remedy: "give the color as # and six hex digits"))
        }
        _ = try runAppleScript(
            "set t to \(table)\nset text color of \(range) of t to "
                + "{\(color.map(String.init).joined(separator: ", "))}")
    case .textSelect:
        try selectCellText(step, documentId: documentId)
    case .textType:
        try typeCellText(step, documentId: documentId)
    case .cellsMerge:
        let (table, range) = try formatRangeReference(step, documentId: documentId)
        _ = try runAppleScript("set t to \(table)\nmerge \(range) of t")
    case .fontSet:
        let (table, range) = try formatRangeReference(step, documentId: documentId)
        guard let font = step.value else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a fontSet step needs a PostScript name as its value",
                remedy: "give the font as its PostScript name, such as AvenirNext-Medium"))
        }
        let shown = try runAppleScript(
            "set t to \(table)\nset font name of \(range) of t to \(quoteAppleScript(font))\n"
                + "get font name of \(range) of t").stringValue ?? ""
        // A font Numbers did not take would measure the wrong one, so the run stops.
        guard shown == font else {
            throw HelperFailure(problem: HelperProblem(
                kind: "edit", detail: "Numbers set the font to '\(shown)', not '\(font)'",
                remedy: "check the font is installed, then rerun the recipe"))
        }
    case .fontSizeSet:
        let (table, range) = try formatRangeReference(step, documentId: documentId)
        guard let size = step.value.flatMap(Double.init), size > 0 else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a fontSizeSet step needs a size in points as its value",
                remedy: "give the size as a number, such as 24"))
        }
        let shown = try runAppleScript(
            "set t to \(table)\nset font size of \(range) of t to \(size)\n"
                + "get font size of \(range) of t").doubleValue
        guard abs(shown - size) < 0.01 else {
            throw HelperFailure(problem: HelperProblem(
                kind: "edit", detail: "Numbers set the font size to \(shown), not \(size)",
                remedy: "give a size Numbers offers, then rerun the recipe"))
        }
    case .trackSet:
        result.tracks.append(try setTrackSize(step, documentId: documentId))
    case .trackRead:
        result.tracks += try readTracks(step, documentId: documentId)
    case .tableControlSet:
        guard let setting = step.setting, let value = step.value else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a tableControlSet step needs a setting and a value",
                remedy: "name a Table tab control, such as Height, and the value to type"))
        }
        try selectRange(step, documentId: documentId)
        try openInspectorTab("Table", in: window)
        try setSectionControl(setting, to: value, showing: step.valueRead, section: "Table") {
            try readTableControls(in: window)
        }
    case .filterControlSet, .sortControlSet:
        let tab = step.action == .filterControlSet ? "Filter" : "Sort"
        guard let setting = step.setting, let value = step.value else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a \(step.action.rawValue) step needs a setting and a value",
                remedy: "name a \(tab) tab control and the value to give it"))
        }
        // A step with no range continues the rule before it, which selecting cells would discard.
        if step.range != nil {
            try selectRange(step, documentId: documentId)
            try openInspectorTab(tab, of: organizePanel, in: window)
        }
        if setting == filterRuleSetting {
            try chooseFilterRule(value, in: window)
            return
        }
        try setSectionControl(
            setting, to: value, showing: step.valueRead, section: tab, newest: true
        ) {
            try readOrganizeControls(tab, in: window)
        }
    case .tableBandSet:
        try selectRange(step, documentId: documentId)
        try setTableBand(step.value ?? "", in: window)
    case .tableHeadersSet:
        let table = try formatTableReference(step, documentId: documentId)
        guard let property = step.setting, tableHeaderProperties.contains(property),
              let count = step.value.flatMap({ Int($0) }), count >= 0 else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request",
                detail: "a tableHeadersSet step needs a count and one of: "
                    + tableHeaderProperties.sorted().joined(separator: ", "),
                remedy: "name the property as its setting and the count as its value"))
        }
        let read = try runAppleScript("set t to \(table)\nset \(property) of t to \(count)\nget \(property) of t")
        guard read.int32Value == count else {
            throw HelperFailure(problem: HelperProblem(
                kind: "inspector",
                detail: "\(property) was set to \(count) and reads \(read.int32Value)",
                remedy: "check the table holds enough rows and columns, then rerun"))
        }
    case .customFormatEdit:
        guard let part = step.setting else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a customFormatEdit step needs a setting",
                remedy: "name a part of the Create Custom Format dialog"))
        }
        if part == "Open" {
            try selectRange(step, documentId: documentId)
            try openInspectorTab("Cell", in: window)
            try openCustomFormat(in: window)
        } else {
            try editCustomFormat(part, value: step.value ?? "", in: window)
        }
    case .tableExtend:
        let (table, _) = try formatRangeReference(step, documentId: documentId)
        guard let (row, column) = step.range.flatMap(readCellPosition) else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a tableExtend step needs one cell, such as I2",
                remedy: "name the last cell the table must reach"))
        }
        _ = try runAppleScript(
            "set t to \(table)\n"
                + "if row count of t < \(row) then set row count of t to \(row)\n"
                + "if column count of t < \(column) then set column count of t to \(column)")
    case .sheetAdd:
        // A new sheet holds a table with a header row and column, which a measurement has none of.
        guard let sheet = step.sheet else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a sheetAdd step needs the new sheet's name",
                remedy: "name the sheet in the step's sheet"))
        }
        let document = "document id \(quoteAppleScript(documentId))"
        _ = try runAppleScript(
            "tell \(document) to set s to make new sheet with properties {name:\(quoteAppleScript(sheet))}\n"
                + "set t to table 1 of s\n"
                + "set header row count of t to 0\nset header column count of t to 0\nset footer row count of t to 0")
    case .tableAdd:
        guard let sheet = step.sheet, let table = step.table,
              let (row, column) = step.range.flatMap(readCellPosition) else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a tableAdd step needs a sheet, a table and its last cell, such as B3",
                remedy: "name the sheet, the new table and the cell it must reach"))
        }
        let target = "sheet \(quoteAppleScript(sheet)) of document id \(quoteAppleScript(documentId))"
        _ = try runAppleScript(
            "tell \(target) to set t to make new table with properties {name:\(quoteAppleScript(table))}\n"
                + "set header row count of t to 0\nset header column count of t to 0\nset footer row count of t to 0\n"
                + "set row count of t to \(row)\nset column count of t to \(column)")
    case .drawableAdd:
        guard let sheet = step.sheet, let drawable = step.drawable else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a drawableAdd step needs a sheet and a drawable",
                remedy: "name the sheet and one of text item, shape, line, chart or image"))
        }
        let target = "sheet \(quoteAppleScript(sheet)) of document id \(quoteAppleScript(documentId))"
        guard drawable == .image else {
            // A shape or a text item takes its value as its object text.
            let holdsText = drawable == .shape || drawable == .textItem
            var properties = formatDrawableProperties(step).map { "\($0.name):\($0.value)" }
            if holdsText, let text = step.value { properties.append("object text:\(quoteAppleScript(text))") }
            let made = properties.isEmpty ? "" : " with properties {\(properties.joined(separator: ", "))}"
            _ = try runAppleScript("tell \(target) to make new \(drawable.rawValue)\(made)")
            let item = EditItem(
                drawable: EditItemClass(rawValue: drawable.rawValue)!, index: nil, name: nil,
                text: holdsText ? step.value : nil)
            try checkDrawableProperties(step, item: "last \(drawable.rawValue) of \(target)", named: item)
            return
        }
        // An image is made from a PNG or SVG the request staged in the temporary folder.
        let temporary = resolvePath(NSTemporaryDirectory()) + "/"
        guard let file = step.value, file.hasSuffix(".png") || file.hasSuffix(".svg"),
              !file.contains("/../"),
              (resolvePath((file as NSString).deletingLastPathComponent) + "/").hasPrefix(temporary)
        else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "an image step needs a .png or .svg inside \(temporary) as its value",
                remedy: "stage the image in the temporary folder"))
        }
        _ = try runAppleScript(
            "tell \(target) to make new image with properties {file:(POSIX file \(quoteAppleScript(file)))}")
    case .drawableSet:
        guard let item = step.items?.first, step.items?.count == 1 else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a drawableSet step needs exactly one item",
                remedy: "name the drawable as items = [{ drawable = \"shape\", index = 1 }]"))
        }
        let specifier = try formatItemReference(item, step: step, documentId: documentId)
        try checkItemText(item, specifier: specifier)
        let settings = formatDrawableProperties(step)
        guard !settings.isEmpty else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a drawableSet step sets nothing",
                remedy: "give it left and top, width, height, rotation, opacity, description or locked"))
        }
        _ = try runAppleScript(
            "set d to \(specifier)\n" + settings.map { "set \($0.name) of d to \($0.value)" }.joined(separator: "\n"))
        try checkDrawableProperties(step, item: specifier, named: item)
    case .drawableDelete:
        guard let item = step.items?.first, step.items?.count == 1 else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a drawableDelete step needs exactly one item",
                remedy: "name the drawable as items = [{ drawable = \"shape\", index = 1 }]"))
        }
        let specifier = try formatItemReference(item, step: step, documentId: documentId)
        try checkItemText(item, specifier: specifier)
        _ = try runAppleScript("delete \(specifier)")
    case .tableDelete:
        guard let sheet = step.sheet, let table = step.table else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a tableDelete step needs a sheet and a table",
                remedy: "name the sheet and the table to delete"))
        }
        let target = "sheet \(quoteAppleScript(sheet)) of document id \(quoteAppleScript(documentId))"
        _ = try runAppleScript("tell \(target) to delete table \(quoteAppleScript(table))")
    case .menuPathPress:
        let titles = (step.setting ?? "").components(separatedBy: " > ").filter { !$0.isEmpty }
        guard titles.count >= 2 else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a menuPathPress step needs a menu path as its setting",
                remedy: "give the path as `Insert > Shape > Oval`"))
        }
        try pressMenuPath(titles, pid: numbers.processIdentifier)
    case .menuPress:
        guard let item = step.menuItem else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a menuPress step needs a menuItem",
                remedy: "run the helper only through the golden confirmation"))
        }
        try pressMenuItem(item, pid: numbers.processIdentifier)
    case .formatSet:
        let (table, range) = try formatRangeReference(step, documentId: documentId)
        guard let format = step.format else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a formatSet step needs a format",
                remedy: "run the helper only through the golden confirmation"))
        }
        _ = try runAppleScript("set t to \(table)\nset format of \(range) of t to \(format.rawValue)")
    case .valueSet:
        // Numbers parses a value starting with "=" as a formula, storing it as typed.
        let (table, _) = try formatRangeReference(step, documentId: documentId)
        guard let value = step.value, let cell = step.range else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a valueSet step needs a value and a single cell",
                remedy: "run the helper only through the golden confirmation"))
        }
        _ = try runAppleScript(
            "set t to \(table)\nset value of cell \(quoteAppleScript(cell)) of t to \(quoteAppleScript(value))")
    case .labelSet:
        // A label wraps, so it reads in full in the sheet rather than in the formula bar.
        let (table, _) = try formatRangeReference(step, documentId: documentId)
        guard let value = step.value, let cell = step.range else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "a labelSet step needs a value and a single cell",
                remedy: "run the helper only through the golden confirmation"))
        }
        let target = "cell \(quoteAppleScript(cell)) of t"
        let wrapped = try runAppleScript(
            "set t to \(table)\nset value of \(target) to \(quoteAppleScript(value))\n"
                + "set text wrap of \(target) to true\nget text wrap of \(target)")
        guard wrapped.booleanValue else {
            throw HelperFailure(problem: HelperProblem(
                kind: "edit", detail: "Numbers did not wrap the label in \(cell)",
                remedy: "check the cell in Numbers, then rerun the recipe"))
        }
    }
}

// Numbers stays in view, since a menu acts on the frontmost window and its selection.
func runDocumentEdit(_ request: HelperRequest) -> HelperResult {
    var result = HelperResult(sourceHash: readSourceHash(), operation: request.operation.rawValue)
    result.problems = findSessionProblems() + findGrantProblems()
    guard result.problems.isEmpty else { return result }
    do {
        let paths = try (request.documentPaths ?? []).map { try checkTemporaryPath($0, field: "documentPaths") }
        let savedCopyPath = try checkTemporaryPath(request.savedCopyPath, field: "savedCopyPath")
        let steps = request.steps ?? []
        guard !paths.isEmpty, steps.allSatisfy({ paths.indices.contains($0.document) }) else {
            throw HelperFailure(problem: HelperProblem(
                kind: "request", detail: "every step must name one of the documentPaths",
                remedy: "run the helper only through the golden confirmation"))
        }
        let (numbers, launched) = try launchNumbers()
        if launched { numbersLaunchedByRun = numbers }
        defer { quitNumbersLaunched(launched, numbers: numbers) }
        try checkAutomationPermission()
        try checkNoUnsavedDocuments()
        result.numbersVersion = try? runAppleScript("get version").stringValue
        var documentIds: [String] = []
        defer {
            for id in documentIds where kill(numbers.processIdentifier, 0) == 0 {
                _ = try? runAppleScript("close (document id \(quoteAppleScript(id))) saving no")
            }
        }
        for path in paths {
            documentIds.append(try openDocument(path, numbers: numbers, result: &result))
        }
        result.stepsDone = 0
        for step in steps {
            writeLog("step \(step.action.rawValue) in document \(step.document)")
            try runEditStep(step, documentId: documentIds[step.document], numbers: numbers, result: &result)
            result.stepsDone = (result.stepsDone ?? 0) + 1
        }
        endTextEditing()
        _ = try runAppleScript(
            "save document id \(quoteAppleScript(documentIds[0])) in (POSIX file \(quoteAppleScript(savedCopyPath)))")
        result.savedCopy = FileManager.default.fileExists(atPath: savedCopyPath)
        if request.exportPdfPath != nil {
            let pdfPath = try checkTemporaryPath(request.exportPdfPath, field: "exportPdfPath", suffix: ".pdf")
            _ = try runAppleScript(
                "export document id \(quoteAppleScript(documentIds[0])) to (POSIX file "
                    + "\(quoteAppleScript(pdfPath))) as PDF")
            guard FileManager.default.fileExists(atPath: pdfPath) else {
                throw HelperFailure(problem: HelperProblem(
                    kind: "edit", detail: "Numbers exported no PDF to \(pdfPath)",
                    remedy: "look at Numbers for a dialog, then rerun"))
            }
        }
    } catch let failure as HelperFailure {
        result.problems.append(failure.problem)
    } catch let failure as AppleScriptError {
        result.problems.append(HelperProblem(
            kind: "appleScript",
            detail: "Numbers answered error \(failure.number): \(failure.message)",
            remedy: "look at Numbers for a dialog, then rerun"))
    } catch {
        result.problems.append(HelperProblem(
            kind: "helper", detail: String(describing: error), remedy: "rerun, then read the log"))
    }
    return result
}

func runRequest(at requestPath: String) {
    guard let data = FileManager.default.contents(atPath: requestPath),
          let request = try? JSONDecoder().decode(HelperRequest.self, from: data)
    else {
        FileHandle.standardError.write(Data("unreadable request: \(requestPath)\n".utf8))
        exit(2)
    }
    // Numbers can hang on a damaged file, so the helper owns its deadline rather than the script.
    DispatchQueue.global().asyncAfter(deadline: .now() + request.deadlineSeconds) {
        var result = HelperResult(sourceHash: readSourceHash(), operation: request.operation.rawValue)
        result.problems = [HelperProblem(
            kind: "deadline",
            detail: "the helper did not finish within \(Int(request.deadlineSeconds)) seconds",
            remedy: "look at Numbers for a dialog or a hang, then rerun")]
        numbersLaunchedByRun?.forceTerminate()
        writeResult(result, to: request.resultPath)
        exit(3)
    }
    let result: HelperResult
    switch request.operation {
    case .permissionsCheck:
        result = runPermissionsCheck(request)
    case .documentInspect:
        result = runDocumentInspect(request)
    case .documentEdit:
        result = runDocumentEdit(request)
    }
    writeResult(result, to: request.resultPath)
}

guard CommandLine.arguments.count == 2 else {
    FileHandle.standardError.write(Data("usage: pybersdev-golden-confirm <request.json>\n".utf8))
    exit(2)
}
runRequest(at: CommandLine.arguments[1])
