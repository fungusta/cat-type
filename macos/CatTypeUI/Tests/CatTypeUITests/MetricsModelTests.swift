import XCTest
@testable import CatTypeUI

@MainActor
final class MetricsModelTests: XCTestCase {
    private var events: [UIEvent] = []

    private func metrics(canGoNext: Bool = false, offset: Int = 0, values: [Double] = [3, 0, 5, 9]) -> JSONValue {
        .object([
            "totals": .object(["today": .number(40), "week": .number(340), "all_time": .number(5000)]),
            "range_days": .number(7),
            "offset": .number(Double(offset)),
            "view": .string("line"),
            "chart": .object([
                "values": .array(values.map { .number($0) } + [.number(0)]),
                "labels": .array([.string("Mon"), .null, .string("Wed"), .null, .null]),
                "exact_labels": .array((0..<5).map { .string("Day \($0)") }),
                "visible_count": .number(Double(values.count)),
                "start": .string("2026-12-12"),
                "end": .string("2026-12-18"),
                "interval_label": .string("Last 7 days · 12–18 Dec 2026"),
                "short_interval_label": .string("12–18 Dec"),
                "empty_message": .string("No activity recorded this week"),
                "can_go_next": .bool(canGoNext),
            ]),
        ])
    }

    private func model(_ metrics: JSONValue) throws -> SettingsModel {
        var payload = SettingsModelTests.payload()
        if case .object(var fields) = payload {
            fields["metrics"] = metrics
            payload = .object(fields)
        }
        return try SettingsModel(payload: payload) { [weak self] in self?.events.append($0) }
    }

    func testDecodesMetrics() throws {
        let chart = try model(metrics()).chart
        XCTAssertEqual(chart.totals.today, 40)
        XCTAssertEqual(chart.totals.allTime, 5000)
        XCTAssertEqual(chart.points.map(\.value), [3, 0, 5, 9], "only the visible points are drawn")
        XCTAssertEqual(chart.points.first?.exactLabel, "Day 0")
        XCTAssertEqual(chart.view, "line")
        XCTAssertFalse(chart.isEmpty)
    }

    func testYAxisLeavesRoomAboveTheBusiestPointForTheCallout() throws {
        let chart = try model(metrics(values: [3, 0, 20, 9])).chart
        XCTAssertEqual(chart.yDomainTop, 27, accuracy: 0.001)
    }

    func testYAxisOfAnEmptyChartIsNotDegenerate() throws {
        let chart = try model(metrics(values: [0, 0, 0])).chart
        XCTAssertEqual(chart.yDomainTop, 1)
    }

    func testNextDisabledWhenCannotGoNext() throws {
        let model = try model(metrics(canGoNext: false))
        XCTAssertFalse(model.chart.canGoNext)
        model.nextPeriod()
        XCTAssertTrue(events.isEmpty)
        model.previousPeriod()
        XCTAssertEqual(events, [UIEvent("metrics-period", ["range_days": .number(7), "offset": .number(-1)])])
    }

    func testNextMovesForwardWhenAllowed() throws {
        let model = try model(metrics(canGoNext: true, offset: -2))
        model.nextPeriod()
        XCTAssertEqual(events, [UIEvent("metrics-period", ["range_days": .number(7), "offset": .number(-1)])])
    }

    func testChoosingRangeResetsOffset() throws {
        let model = try model(metrics(canGoNext: true, offset: -2))
        model.selectRange(30)
        XCTAssertEqual(events, [UIEvent("metrics-period", ["range_days": .number(30), "offset": .number(0)])])
    }

    func testChoosingViewSavesSetting() throws {
        let model = try model(metrics())
        model.selectMetricsView("columns")
        XCTAssertEqual(events.first?.name, "settings-changed")
        XCTAssertEqual(events.first?.fields["settings"]?["metrics_view"]?.stringValue, "columns")
    }

    func testKeyboardSelectionClampsToVisiblePoints() throws {
        let model = try model(metrics())
        XCTAssertNil(model.chartSelection)
        model.moveSelection(by: 1)
        XCTAssertEqual(model.chartSelection, 0)
        model.moveSelection(by: -5)
        XCTAssertEqual(model.chartSelection, 0)
        model.selectLastPoint()
        XCTAssertEqual(model.chartSelection, 3)
        model.moveSelection(by: 1)
        XCTAssertEqual(model.chartSelection, 3)
        model.selectFirstPoint()
        XCTAssertEqual(model.chartSelection, 0)
    }

    func testNewChartDropsOutOfRangeSelection() throws {
        let model = try model(metrics())
        model.selectLastPoint()
        model.apply(.object(["metrics": metrics(values: [1, 2])]))
        XCTAssertNil(model.chartSelection)
    }

    func testAllZeroIsEmpty() throws {
        XCTAssertTrue(try model(metrics(values: [0, 0])).chart.isEmpty)
    }

    func testInspectionTextMatchesTk() throws {
        let current = try model(metrics(values: [1, 0, 1200])).chart
        XCTAssertEqual(current.inspectionText(at: 0), "Day 0\n1 keystroke")
        XCTAssertEqual(current.inspectionText(at: 2), "Day 2\n1,200 keystrokes · so far")
        let past = try model(metrics(offset: -1, values: [1, 0, 1200])).chart
        XCTAssertEqual(past.inspectionText(at: 2), "Day 2\n1,200 keystrokes")
        XCTAssertEqual(MetricsChartData.count(1234567), "1,234,567")
    }
}
