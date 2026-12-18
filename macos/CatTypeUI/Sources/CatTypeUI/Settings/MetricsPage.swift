import Charts
import SwiftUI

struct MetricsPage: View {
    @Bindable var model: SettingsModel

    private var chart: MetricsChartData { model.chart }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            CardSection("Keystrokes") {
                HStack(spacing: 0) {
                    Stat(title: "Today", value: chart.totals.today)
                    Rectangle().fill(Theme.rowDivider).frame(width: 1)
                    Stat(title: "Last 7 days", value: chart.totals.week)
                    Rectangle().fill(Theme.rowDivider).frame(width: 1)
                    Stat(title: "All time", value: chart.totals.allTime)
                }
                .fixedSize(horizontal: false, vertical: true)
                .card()
            }
            CardSection("Activity") {
                VStack(spacing: 10) {
                    toolbar
                    ActivityChart(model: model)
                        .frame(maxHeight: .infinity)
                }
                .padding(.horizontal, 14)
                .padding(.vertical, 12)
                .frame(maxHeight: .infinity)
                .card()
            }
            .frame(maxHeight: .infinity)
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 16)
    }

    private var toolbar: some View {
        HStack(spacing: 8) {
            Chips(
                label: "Range",
                options: [("1d", 1), ("7d", 7), ("30d", 30)],
                selected: chart.rangeDays
            ) { model.selectRange($0) }
            Chips(
                label: "View",
                options: [("Line", "line"), ("Columns", "columns")],
                selected: chart.view
            ) { model.selectMetricsView($0) }
            Spacer(minLength: 8)
            periodControls
        }
        .frame(minHeight: 32)
    }

    private var periodControls: some View {
        HStack(spacing: 6) {
            Button { model.previousPeriod() } label: {
                Image(systemName: "chevron.left").font(.system(size: 11, weight: .semibold))
            }
            .buttonStyle(QuietButtonStyle(height: 26))
            .accessibilityLabel("Previous period")
            Text(chart.shortIntervalLabel)
                .font(.system(size: 12))
                .foregroundStyle(Theme.muted)
                .monospacedDigit()
                .lineLimit(1)
                .help(chart.intervalLabel)
                .accessibilityLabel(chart.intervalLabel)
            Button { model.nextPeriod() } label: {
                Image(systemName: "chevron.right").font(.system(size: 11, weight: .semibold))
            }
            .buttonStyle(QuietButtonStyle(height: 26))
            .disabled(!chart.canGoNext)
            .accessibilityLabel("Next period")
        }
    }
}

/// A row of joined choices; the chosen one is Butter Sun with bold ink.
private struct Chips<Value: Hashable>: View {
    let label: String
    let options: [(String, Value)]
    let selected: Value
    let choose: (Value) -> Void

    var body: some View {
        HStack(spacing: 0) {
            ForEach(Array(options.enumerated()), id: \.offset) { index, option in
                if index > 0 { Rectangle().fill(Theme.border).frame(width: 1) }
                let chosen = option.1 == selected
                Button { choose(option.1) } label: {
                    Text(option.0)
                        .font(.system(size: 12, weight: chosen ? .bold : .regular))
                        .foregroundStyle(chosen ? Theme.butterInk : Theme.ink)
                        .padding(.horizontal, 9)
                        .frame(height: 26)
                        .background(chosen ? Theme.butter : Color.clear)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(chosen ? .isSelected : [])
            }
        }
        .clipShape(RoundedRectangle(cornerRadius: 8, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 8, style: .continuous).strokeBorder(Theme.border))
        .fixedSize()
        .accessibilityElement(children: .contain)
        .accessibilityLabel(label)
    }
}

private struct Stat: View {
    let title: String
    let value: Int

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(title)
                .font(.system(size: 12))
                .foregroundStyle(Theme.muted)
            Text(MetricsChartData.count(value))
                .font(.system(size: 26, weight: .bold))
                .tracking(-0.26)
                .monospacedDigit()
                .lineLimit(1)
                .minimumScaleFactor(0.6)
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
    }
}

private struct ActivityChart: View {
    @Bindable var model: SettingsModel
    @FocusState private var focused: Bool

    private var chart: MetricsChartData { model.chart }

    private var hoverSelection: Binding<Int?> {
        Binding(
            get: { model.chartSelection },
            set: { value in
                guard let value else { model.chartSelection = nil; return }
                model.chartSelection = min(max(0, value), max(0, chart.points.count - 1))
            }
        )
    }

    var body: some View {
        Chart {
            ForEach(chart.points) { point in
                if chart.view == "columns" { column(point) } else { line(point) }
            }
            if let selected = model.chartSelection, chart.points.indices.contains(selected) {
                selection(selected)
            }
        }
        .chartXScale(domain: -0.5...(Double(max(chart.points.count, 1)) - 0.5))
        .chartYScale(domain: 0...chart.yDomainTop)
        .chartXAxis {
            AxisMarks(values: chart.points.filter { $0.label != nil }.map(\.id)) { value in
                AxisValueLabel(anchor: .top) {
                    if let index = value.as(Int.self), chart.points.indices.contains(index) {
                        Text(chart.points[index].label ?? "")
                    }
                }
                .foregroundStyle(Theme.muted)
            }
        }
        .chartYAxis {
            AxisMarks(position: .leading, values: .automatic(desiredCount: 4)) { value in
                AxisGridLine(stroke: StrokeStyle(lineWidth: 1)).foregroundStyle(Theme.rowDivider)
                AxisValueLabel {
                    if let count = value.as(Int.self) { Text(MetricsChartData.count(count)) }
                }
                .foregroundStyle(Theme.muted)
            }
        }
        .chartXSelection(value: hoverSelection)
        .overlay {
            if chart.isEmpty {
                Text(chart.emptyMessage)
                    .foregroundStyle(.secondary)
                    .padding(8)
                    .background(Theme.card.opacity(0.9), in: RoundedRectangle(cornerRadius: 6))
            }
        }
        .focusable()
        .focused($focused)
        .focusEffectDisabled(false)
        .onKeyPress(.leftArrow) { model.moveSelection(by: -1); return .handled }
        .onKeyPress(.rightArrow) { model.moveSelection(by: 1); return .handled }
        .onKeyPress(.home) { model.selectFirstPoint(); return .handled }
        .onKeyPress(.end) { model.selectLastPoint(); return .handled }
        .accessibilityLabel("Activity chart, \(chart.intervalLabel)")
        .accessibilityValue(model.chartSelection.map { chart.inspectionText(at: $0) } ?? "")
        .animation(.easeOut(duration: 0.2), value: chart)
    }

    private func column(_ point: MetricsChartData.Point) -> some ChartContent {
        let center = Double(point.id)
        let start: Double = center - 0.36
        let end: Double = center + 0.36
        let bottom: Int = 0
        let top: Int = point.value
        let dimmed = model.chartSelection != nil && model.chartSelection != point.id
        // Columns span their own slot on the numeric x scale, from zero up.
        let mark = RectangleMark(
            xStart: PlottableValue.value("Time", start),
            xEnd: PlottableValue.value("Time", end),
            yStart: PlottableValue.value("Keystrokes", bottom),
            yEnd: PlottableValue.value("Keystrokes", top)
        )
        return mark
            .cornerRadius(3)
            .foregroundStyle(Theme.butterStroke.gradient)
            .opacity(dimmed ? 0.55 : 1)
    }

    @ChartContentBuilder
    private func line(_ point: MetricsChartData.Point) -> some ChartContent {
        AreaMark(x: .value("Time", point.id), y: .value("Keystrokes", point.value))
            .foregroundStyle(Theme.butterWash.opacity(0.9))
            .interpolationMethod(.monotone)
        LineMark(x: .value("Time", point.id), y: .value("Keystrokes", point.value))
            .foregroundStyle(Theme.butterStroke)
            .lineStyle(StrokeStyle(lineWidth: 2.5, lineCap: .round, lineJoin: .round))
            .interpolationMethod(.monotone)
    }

    @ChartContentBuilder
    private func selection(_ index: Int) -> some ChartContent {
        RuleMark(x: .value("Time", index))
            .foregroundStyle(.secondary.opacity(0.5))
            .annotation(
                position: .top, spacing: 4,
                overflowResolution: .init(x: .fit(to: .plot), y: .fit(to: .chart))
            ) {
                Text(chart.inspectionText(at: index))
                    .font(.caption)
                    .multilineTextAlignment(.center)
                    .padding(.horizontal, 8)
                    .padding(.vertical, 5)
                    .background(Theme.card, in: RoundedRectangle(cornerRadius: 6))
                    .overlay(RoundedRectangle(cornerRadius: 6).strokeBorder(Theme.border))
            }
        if chart.view != "columns" {
            PointMark(x: .value("Time", index), y: .value("Keystrokes", chart.points[index].value))
                .foregroundStyle(Theme.butterStroke)
                .symbolSize(60)
        }
    }
}
