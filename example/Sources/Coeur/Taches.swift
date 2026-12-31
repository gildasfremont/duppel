import AppKit
import Foundation
import Pont

struct TaskList: Codable {
    var id: String
    var name: String
}

struct TaskItem: Codable {
    var id: String
    var title: String
    var list: String
    var note: String?
    var due: String?
    var priority: String?
    var doneAt: String?
}

struct Seed: Codable {
    var lists: [TaskList]
    var tasks: [TaskItem]
}

/// The app's core: lists, tasks, and where you are. Everything stays in memory, nothing is written to disk.
/// It knows nothing about the interface.
@MainActor public final class Tasks: Coeur {
    /// A place in the app, as the history remembers it.
    private struct Place: Equatable {
        var view = "list", list: String?
    }
    private let start: Seed, now: () -> Date
    private var d: Seed
    private var here = Place(), back: [Place] = [], forward: [Place] = []
    private var month = "", search = "", open: String?, next = 1
    private var modal: [String: Any]?, toDelete: String?, deleted: (task: TaskItem, index: Int)?
    /// The tasks opened in separate windows, in the order they were opened.
    private var detached: [String] = []
    /// A task already open in its own window is asked for again: nothing changes in the core, its window comes back to the front.
    public var bringBack: (String) -> Void = { _ in }
    public var fullScreen = false

    public init(data: URL?, now: @escaping () -> Date = Date.init) {
        start = data.flatMap { try? Data(contentsOf: $0) }.flatMap { try? JSONDecoder().decode(Seed.self, from: $0) }
            ?? Seed(lists: [TaskList(id: "l1", name: "To Do")], tasks: [])
        self.now = now
        d = start
        remettreANeuf()
    }

    public func remettreANeuf() {
        d = start
        (here, back, forward) = (Place(view: "list", list: d.lists.first?.id), [], [])
        (month, search, open, next) = (String(ISO8601DateFormatter().string(from: now()).prefix(7)), "", nil, 1)
        (modal, toDelete, deleted, detached) = (nil, nil, nil, [])
    }

    // MARK: Objects

    public func lire(_ object: String, _ params: [String: Any]) throws -> Any {
        switch object {
        case "screen": return ["view": here.view, "list": (here.list as Any?) ?? NSNull(), "month": month]
        case "history": return ["back": !back.isEmpty, "forward": !forward.isEmpty]
        case "lists": return d.lists.map { ["id": $0.id, "name": $0.name] }
        case "tasks": return d.tasks.map(json)
        case "open": return open.map { ["id": $0] } ?? NSNull()
        case "detached": return detached.map { ["id": $0] }
        case "search": return ["text": search]
        case "modal": return modal ?? NSNull()
        case "confirmation": return toDelete.map { ["id": $0] } ?? NSNull()
        case "deleted": return deleted.map { ["title": $0.task.title] } ?? NSNull()
        case "window": return ["fullScreen": fullScreen]
        // The first day of the week, set in macOS: 1 for Sunday, 2 for Monday.
        case "week": return ["firstDay": Calendar.current.firstWeekday]
        case "holidays":
            guard let y = params["year"] as? Int else { throw Refus("invalid") }
            return ["year": y, "days": [["date": "\(y)-01-01", "name": "New Year's Day"], ["date": "\(y)-05-01", "name": "May Day"], ["date": "\(y)-12-25", "name": "Christmas Day"]]]
        default: throw Refus("inconnu")
        }
    }

    private func json(_ t: TaskItem) -> [String: Any] {
        ["id": t.id, "title": t.title, "list": t.list, "note": t.note ?? "", "priority": t.priority ?? "normal",
         "due": (t.due as Any?) ?? NSNull(), "doneAt": (t.doneAt as Any?) ?? NSNull()]
    }

    // MARK: Actions

    public func faire(_ action: String, _ args: [String: Any]) throws {
        let id = args["id"] as? String
        func index() throws -> Int {
            guard let i = d.tasks.firstIndex(where: { $0.id == id }) else { throw Refus("not-found") }
            return i
        }
        func text(_ name: String) throws -> String {
            let t = (args[name] as? String ?? "").trimmingCharacters(in: .whitespaces)
            guard !t.isEmpty else { throw Refus("invalid") }
            return t
        }
        func list() throws -> String {
            guard let l = args["list"] as? String, d.lists.contains(where: { $0.id == l }) else { throw Refus("not-found") }
            return l
        }
        switch action {
        case "screen.go":
            var e = Place()
            switch args["view"] as? String {
            case "list": e = Place(view: "list", list: try list())
            case "calendar": e = Place(view: "calendar", list: nil)
            default: throw Refus("invalid")
            }
            guard e != here else { return }
            back.append(here)
            forward = []
            go(e)
        case "screen.setMonth":
            guard let m = args["month"] as? String, m.range(of: #"^\d{4}-(0[1-9]|1[0-2])$"#, options: .regularExpression) != nil else { throw Refus("invalid") }
            month = m
        case "history.back":
            guard let e = back.popLast() else { throw Refus("nothing") }
            forward.append(here)
            go(e)
        case "history.forward":
            guard let e = forward.popLast() else { throw Refus("nothing") }
            back.append(here)
            go(e)
        case "search.set":
            search = args["text"] as? String ?? ""
        case "task.open":
            open = d.tasks[try index()].id
        case "task.close":
            open = nil
        case "task.openDetached":
            let t = d.tasks[try index()].id
            if detached.contains(t) { bringBack(t) } else { detached.append(t) }
        case "task.closeDetached":
            guard let i = detached.firstIndex(where: { $0 == id }) else { throw Refus("not-found") }
            detached.remove(at: i)
        case "task.toggleDone":
            let i = try index()
            d.tasks[i].doneAt = d.tasks[i].doneAt == nil ? ISO8601DateFormatter().string(from: now()) : nil
        case "task.move":
            let i = try index()
            d.tasks[i].list = try list()
        case "task.setPriority":
            let i = try index()
            guard let p = args["priority"] as? String, ["low", "normal", "high"].contains(p) else { throw Refus("invalid") }
            d.tasks[i].priority = p
        case "modal.open":
            switch args["kind"] as? String {
            case "task": modal = ["kind": "task", "id": id == nil ? NSNull() as Any : d.tasks[try index()].id]
            case "list": modal = ["kind": "list", "id": NSNull()]
            default: throw Refus("invalid")
            }
        case "modal.close":
            modal = nil
        case "task.create":
            let t = TaskItem(id: "n\(next)", title: try text("title"), list: try list(), due: args["due"] as? String)
            d.tasks.append(t)
            next += 1
            modal = nil
        case "task.edit":
            let i = try index(), title = try text("title"), l = try list()
            d.tasks[i].title = title
            d.tasks[i].list = l
            d.tasks[i].note = args["note"] as? String
            d.tasks[i].due = args["due"] as? String
            modal = nil
        case "list.create":
            let l = TaskList(id: "n\(next)", name: try text("name"))
            d.lists.append(l)
            next += 1
            modal = nil
            back.append(here)
            forward = []
            go(Place(view: "list", list: l.id))
        case "confirmation.open":
            toDelete = d.tasks[try index()].id
        case "confirmation.close":
            toDelete = nil
        case "task.delete":
            let i = try index()
            deleted = (d.tasks.remove(at: i), i)
            (toDelete, modal) = (nil, nil)
            if open == id { open = nil }
            // Its window goes with it.
            detached.removeAll { $0 == id }
        case "deletion.undo":
            guard let s = deleted else { throw Refus("nothing") }
            d.tasks.insert(s.task, at: min(s.index, d.tasks.count))
            deleted = nil
        case "deletion.dismiss":
            deleted = nil
        case "help.open":
            // The browser comes to the front: this action takes over the screen, so no check runs it.
            NSWorkspace.shared.open(URL(string: "https://example.com/help")!)
        default: throw Refus("inconnu")
        }
    }

    private func go(_ e: Place) { (here, search, open) = (e, "", nil) }
}
