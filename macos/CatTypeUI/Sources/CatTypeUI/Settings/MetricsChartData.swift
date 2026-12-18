import Foundation

/// The Metrics page's numbers, exactly as Python computed them
/// (`metrics_chart.chart_period`), so both windows show the same series.
struct MetricsChartData: Equatable {
    struct Totals: Equatable {
        var today = 0
        var week = 0
        var allTime = 0
    }

    struct Point: Identifiable, Equatable {
        let id: Int
        let value: Int
        let label: String?
        let exactLabel: String
    }

    var totals = Totals()
    var rangeDays = 7
    var offset = 0
    var view = "line"
    var points: [Point] = []
    var intervalLabel = ""
    var shortIntervalLabel = ""
    var emptyMessage = ""
    var canGoNext = false

    var isEmpty: Bool { points.allSatisfy { $0.value == 0 } }
    var maxValue: Int { points.map(\.value).max() ?? 0 }
    /// Top of the y axis: 35% above the busiest point, leaving a band at the
    /// top of the plot for the selection callout so it never covers the line.
    var yDomainTop: Double { max(1, Double(maxValue) * 1.35) }

    /// The current hour or day is still filling up: the last point of a
    /// period that ends today (the Tk chart's `partial_index`).
    var partialIndex: Int? { offset == 0 && !points.isEmpty ? points.count - 1 : nil }

    /// Counts are written as the Tk window writes them: 1,234.
    static func count(_ value: Int) -> String {
        value.formatted(.number.grouping(.automatic).locale(Locale(identifier: "en_US")))
    }

    func inspectionText(at index: Int) -> String {
        guard points.indices.contains(index) else { return "" }
        let point = points[index]
        let unit = point.value == 1 ? "keystroke" : "keystrokes"
        let suffix = index == partialIndex ? " · so far" : ""
        return "\(point.exactLabel)\n\(Self.count(point.value)) \(unit)\(suffix)"
    }

    init() {}

    init(_ json: JSONValue) {
        let totals = json["totals"]
        self.totals = Totals(
            today: totals?["today"]?.intValue ?? 0,
            week: totals?["week"]?.intValue ?? 0,
            allTime: totals?["all_time"]?.intValue ?? 0
        )
        rangeDays = json["range_days"]?.intValue ?? 7
        offset = json["offset"]?.intValue ?? 0
        view = json["view"]?.stringValue ?? "line"
        let chart = json["chart"]
        let values = chart?["values"]?.arrayValue ?? []
        let labels = chart?["labels"]?.arrayValue ?? []
        let exact = chart?["exact_labels"]?.arrayValue ?? []
        let visible = min(values.count, max(0, chart?["visible_count"]?.intValue ?? values.count))
        points = (0..<visible).map { index in
            Point(
                id: index,
                value: values[index].intValue ?? 0,
                label: index < labels.count ? labels[index].stringValue : nil,
                exactLabel: index < exact.count ? exact[index].stringValue ?? "" : ""
            )
        }
        intervalLabel = chart?["interval_label"]?.stringValue ?? ""
        shortIntervalLabel = chart?["short_interval_label"]?.stringValue ?? ""
        emptyMessage = chart?["empty_message"]?.stringValue ?? ""
        canGoNext = chart?["can_go_next"]?.boolValue ?? false
    }
}

extension SettingsModel {
    func selectRange(_ days: Int) {
        sendPeriod(rangeDays: days, offset: 0)
    }

    func previousPeriod() {
        sendPeriod(rangeDays: chart.rangeDays, offset: chart.offset - 1)
    }

    func nextPeriod() {
        guard chart.canGoNext else { return }
        sendPeriod(rangeDays: chart.rangeDays, offset: min(0, chart.offset + 1))
    }

    private func sendPeriod(rangeDays: Int, offset: Int) {
        emit(UIEvent("metrics-period", [
            "range_days": .number(Double(rangeDays)),
            "offset": .number(Double(offset)),
        ]))
    }

    func selectMetricsView(_ view: String) {
        setString("metrics_view", view)
        chart.view = view
    }

    func moveSelection(by step: Int) {
        guard !chart.points.isEmpty else { return }
        guard let current = chartSelection else {
            chartSelection = 0
            return
        }
        chartSelection = min(max(0, current + step), chart.points.count - 1)
    }

    func selectFirstPoint() { if !chart.points.isEmpty { chartSelection = 0 } }
    func selectLastPoint() { if !chart.points.isEmpty { chartSelection = chart.points.count - 1 } }
}
