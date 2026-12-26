import Foundation
import Observation

/// Live state of runs, kept in sync by applying engine events.
@Observable
public final class RunStore {
    public var runs: [Int: Run] = [:]
    public var steps: [Int: [StepRun]] = [:]
    public var artifacts: [Int: [Artifact]] = [:]
    /// Log lines by step_run id.
    public var logs: [Int: [String]] = [:]
    /// Agent terminal ids by "runId/stepId".
    public var stepTerminals: [String: String] = [:]
    public private(set) var lastEventId = 0

    public init() {}

    /// Events up to `id` are already part of the snapshot about to be loaded.
    public func skipEvents(through id: Int) { lastEventId = max(lastEventId, id) }

    public func ingest(_ d: RunDetail) {
        runs[d.run.id] = d.run
        steps[d.run.id] = d.steps
        artifacts[d.run.id] = d.artifacts
        for (step, terminal) in d.terminals ?? [:] { stepTerminals["\(d.run.id)/\(step)"] = terminal }
    }

    public func ingest(_ list: [Run]) { for r in list { runs[r.id] = r } }

    public var sortedRuns: [Run] { runs.values.sorted { $0.id > $1.id } }

    public func apply(_ e: EngineEvent) {
        guard e.id > lastEventId else { return }
        lastEventId = e.id
        let p = e.payload
        guard let runId = p["run_id"]?.intValue else { return }
        switch e.type {
        case "run.updated":
            guard var r = runs[runId] else { return }
            if let s = p["status"]?.stringValue { r.status = RunStatus(rawValue: s) ?? .unknown }
            if let v = p["progress"]?.doubleValue { r.progress = v }
            if let v = p["current_step"] { r.currentStep = v.stringValue }
            if let v = p["error"] { r.error = v.stringValue }
            if let v = p["retry_at"] { r.retryAt = v.stringValue }
            if let v = p["started_at"] { r.startedAt = v.stringValue }
            if let v = p["finished_at"] { r.finishedAt = v.stringValue }
            runs[runId] = r
        case "step.updated":
            guard let sid = p["step_id"]?.stringValue, var list = steps[runId],
                  let i = list.firstIndex(where: { $0.stepId == sid }) else { return }
            var s = list[i]
            if let v = p["status"]?.stringValue { s.status = StepStatus(rawValue: v) ?? .unknown }
            if let v = p["progress"]?.doubleValue { s.progress = v }
            if let v = p["message"]?.stringValue { s.message = v }
            if let v = p["error"] { s.error = v.stringValue }
            if let v = p["attempts"]?.intValue { s.attempts = v }
            if let v = p["retry_at"] { s.retryAt = v.stringValue }
            if let v = p["started_at"] { s.startedAt = v.stringValue }
            if let v = p["finished_at"] { s.finishedAt = v.stringValue }
            list[i] = s
            steps[runId] = list
        case "step.log":
            guard let srid = p["step_run_id"]?.intValue, let line = p["line"]?.stringValue else { return }
            logs[srid, default: []].append(line)
        case "artifact.added":
            guard let id = p["id"]?.intValue,
                  artifacts[runId]?.contains(where: { $0.id == id }) != true else { return }
            let srid = steps[runId]?.first { $0.stepId == p["step_id"]?.stringValue }?.id
            artifacts[runId, default: []].append(Artifact(id: id, runId: runId, stepRunId: srid,
                kind: p["kind"]?.stringValue ?? "other", label: p["label"]?.stringValue ?? "",
                path: p["path"]?.stringValue ?? ""))
        case "step.terminal":
            if let sid = p["step_id"]?.stringValue, let tid = p["terminal_id"]?.stringValue {
                stepTerminals["\(runId)/\(sid)"] = tid
            }
        default: break
        }
    }
}
